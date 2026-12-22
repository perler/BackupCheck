#!/usr/bin/env python3
"""BackupCheck air-gap scan, run ON the NAS (Synology DSM 7, Python 3.8, stdlib only).

Why this exists (RAHR, 2026-10-11): Monitor-Backups.ps1 used to read the USB
air-gap media over SMB from the Windows host. Samba serves one client
connection from one smbd process, and DSM's Samba (4.15, multichannel off)
gives a second TCP connection from the same Windows ClientGUID no process of
its own that it can keep apart from the first. When a USB disk wedged, that
smbd blocked in D-state on the read, and the backup shares (backup_srv,
backup_wks) carried by the same smbd froze with it: Macrium image backups died
with error 59. Here the media are read locally, so no smbd ever touches them.

Same assertion and same ping as Monitor-Backups.ps1 (Test-AirGapChain, Phase
1b/3): per machine, the newest image chain on the medium must have a -00-00
base and every member must carry the Macrium end-of-file marker in its last
64 bytes; a member without the marker written within the last hour is "in
progress", not a failure. One check gets one verdict; any failed machine fails
it. No reachable medium -> no ping, so the check goes late instead of lying.
Freshness (NAS only, 2026-12-22): a machine also fails when its newest complete
image on any reachable medium is older than --max-age-days (default 8).
Machines in --age-exempt (unused ones) skip that age rule, and an empty folder
(no image chain) of such a machine counts as OK; a broken chain still fails.

Isolation: every medium is scanned in its own child process with a hard
timeout. A child stuck on a wedged disk (D-state, unkillable) is abandoned and
the medium counted as not reachable; the child keeps holding the medium's
flock, so the next runs skip that medium at once instead of stacking more
stuck processes on it. The parent never touches a medium path itself.

Usage:
  airgap-check.py --root /volumeUSB1/usbshare=usbshare1 [--root ...]
                  --ping-url https://healthchecks.example/ping/<uuid>
                  [--timeout 900] [--dry-run] [--log FILE]
                  [--age-exempt NB003,NB008,NB004]
"""
import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time

VERSION = "1.2.0"
END_MARKER = b"__79241006_2651_11D4_"   # $script:MacriumEndMarker in Monitor-Backups.ps1
MEMBER_RE = re.compile(r"^([0-9A-Fa-f]{16})-\d{2}-\d{2}\.mrimg$", re.I)
LOCK_DIR = "/run/backupcheck-airgap"


def log(logfile, msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    print(line, flush=True)
    if logfile:
        try:
            if os.path.exists(logfile) and os.path.getsize(logfile) > 1024 * 1024:
                os.replace(logfile, logfile + ".1")
            with open(logfile, "a") as f:
                f.write(line + "\n")
        except OSError:
            pass


# --- child side: everything that touches the medium -------------------------

def has_end_marker(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            if f.tell() < 64:
                return False
            f.seek(-64, os.SEEK_END)
            return END_MARKER in f.read(64)
    except OSError:
        return False   # unreadable counts as unfinished, as on Windows


def skip_dir(name):
    # NAS housekeeping folders (#recycle, @eaDir, @tmp, $RECYCLE.BIN, SVI).
    # Samba hides @eaDir from Windows; locally it holds *.mrimg@SynoEAStream
    # files that would otherwise count as orphans.
    return name[:1] in "#@$" or name == "System Volume Information"


def test_chain(path, machine):
    res = {"MachineName": machine, "Status": "FAIL", "Detail": ""}
    chains, orphans, total = {}, 0, 0
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if not skip_dir(d)]
        for fn in filenames:
            if ".mrimg" not in fn.lower():          # -Filter "*.mrimg*"
                continue
            total += 1
            m = MEMBER_RE.match(fn)
            full = os.path.join(dirpath, fn)
            if m:
                chains.setdefault(m.group(1).upper(), []).append((fn, full, os.stat(full).st_mtime))
            else:
                orphans += 1

    if not chains:
        res["Detail"] = "no image chain on medium (%d file(s), none named as a chain member)" % total
        return res

    newest_id = max(chains, key=lambda i: max(t for _, _, t in chains[i]))
    members = sorted(chains[newest_id], key=lambda x: x[0].lower())
    newest_t = max(t for _, _, t in members)
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(newest_t))
    has_base = any(re.search(r"-00-00\.mrimg$", n, re.I) for n, _, _ in members)

    cutoff = time.time() - 3600
    unfinished, busy = [], []
    for name, full, mtime in members:
        if not has_end_marker(full):
            (busy if mtime > cutoff else unfinished).append(name)

    note = "; %d file(s) outside any chain (conflict/tmp artefacts)" % orphans if orphans else ""
    n = len(members)
    if not has_base:
        res["Detail"] = "newest chain %s has NO -00-00 base (%d file(s), newest %s)%s" % (newest_id, n, stamp, note)
    elif unfinished:
        res["Detail"] = "chain %s: %d of %d file(s) unfinished (no end marker): %s%s" % (
            newest_id, len(unfinished), n, ", ".join(unfinished), note)
    elif busy:
        res["Status"] = "BUSY"
        res["Detail"] = "chain %s: copy in progress (%s written within the last hour)%s" % (newest_id, ", ".join(busy), note)
    else:
        res["Status"] = "OK"
        res["NewestTime"] = newest_t
        res["Detail"] = "chain %s: base + %d file(s), %d/%d complete, newest %s%s" % (newest_id, n - 1, n, n, stamp, note)
    return res


def apply_freshness(results, max_age_days, exempt):
    """FAIL a machine whose newest complete image on any reachable medium is too old."""
    newest = {}
    for r in results:
        if r["Status"] == "OK":
            key = r["MachineName"].lower()
            newest[key] = max(newest.get(key, 0), r["NewestTime"])
    cutoff = time.time() - max_age_days * 86400
    for r in results:
        t = newest.get(r["MachineName"].lower())
        if r["MachineName"].lower() in exempt:
            if r["Status"] == "FAIL" and r["Detail"].startswith("no image chain"):
                # an unused machine with an empty folder has nothing to restore and nothing to protect
                r["Status"] = "OK"
            r["Detail"] += "; age not checked (unused per Pat 2026-12-22)"
        elif r["Status"] == "OK" and t < cutoff:
            r["Status"] = "FAIL"
            r["Detail"] = "newest restorable image %s, older than %d days (%s)" % (
                time.strftime("%Y-%m-%d", time.localtime(t)), max_age_days, r["Detail"])


def scan_medium(root, label):
    out = {"reachable": False, "reason": "", "results": []}
    if not os.path.ismount(root):
        out["reason"] = "not mounted (no disk attached?)"
        return out
    try:
        share_copies = sorted(e.name for e in os.scandir(root) if e.is_dir() and not skip_dir(e.name))
    except OSError as e:
        out["reason"] = str(e)
        return out
    out["reachable"] = True
    for sc in share_copies:
        sc_path = os.path.join(root, sc)
        try:
            machines = sorted(e.name for e in os.scandir(sc_path) if e.is_dir() and e.name[:1] not in "#@$")
        except OSError:
            machines = []
        for mach in machines:
            r = test_chain(os.path.join(sc_path, mach), mach)
            r["Medium"] = "%s\\%s" % (label, sc)
            out["results"].append(r)
    return out


# --- parent side: never touches a medium path --------------------------------

def run_scans(roots, timeout, logfile):
    os.makedirs(LOCK_DIR, exist_ok=True)
    procs = []
    unreachable = []
    for root, label in roots:
        lock_path = os.path.join(LOCK_DIR, re.sub(r"[^A-Za-z0-9]", "_", root) + ".lock")
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            msg = "an earlier scan of this medium is still stuck (wedged disk?)"
            log(logfile, "Air-gap medium not accessible: %s (%s)" % (label, msg))
            unreachable.append((label, msg))
            continue
        # The child inherits the locked open file description; closing ours
        # leaves the lock held until the child exits - even if it never does.
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--scan-one", root, label],
                             stdout=subprocess.PIPE, pass_fds=(fd,), close_fds=True)
        os.close(fd)
        procs.append((root, label, p))

    deadline = time.time() + timeout
    results, reachable = [], 0
    for root, label, p in procs:
        try:
            stdout, _ = p.communicate(timeout=max(1, deadline - time.time()))
            data = json.loads(stdout.decode() or "{}")
        except subprocess.TimeoutExpired:
            try:
                p.kill()          # no effect in D-state; never wait for it
            except OSError:
                pass
            msg = "scan did not finish within %ds (wedged disk?), abandoned" % timeout
            log(logfile, "Air-gap medium not accessible: %s (%s)" % (label, msg))
            unreachable.append((label, msg))
            continue
        except ValueError:
            data = {"reachable": False, "reason": "scanner exited %s without a result" % p.returncode}
        if not data.get("reachable"):
            log(logfile, "Air-gap medium not accessible: %s (%s)" % (label, data.get("reason")))
            unreachable.append((label, data.get("reason")))
            continue
        reachable += 1
        results += data["results"]
    return results, reachable, unreachable


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan-one", nargs=2, metavar=("ROOT", "LABEL"), help=argparse.SUPPRESS)
    ap.add_argument("--root", action="append", default=[], help="medium root, optionally =LABEL")
    ap.add_argument("--ping-url", help="Healthchecks ping URL of the air-gap check (uuid form)")
    ap.add_argument("--timeout", type=int, default=900, help="hard limit for all media, seconds")
    ap.add_argument("--max-age-days", type=int, default=8,
                    help="fail a machine whose newest complete image is older (rotation is weekly)")
    ap.add_argument("--age-exempt", default="NB003,NB008,NB004",
                    help="comma-separated unused machines the age rule skips")
    ap.add_argument("--dry-run", action="store_true", help="print the verdict, do not ping")
    ap.add_argument("--log", help="append log lines to this file")
    a = ap.parse_args()

    if a.scan_one:
        print(json.dumps(scan_medium(*a.scan_one)))
        return 0

    if not a.root or not (a.ping_url or a.dry_run):
        ap.error("--root and --ping-url (or --dry-run) are required")
    roots = [(r.split("=", 1)[0], r.split("=", 1)[1] if "=" in r else r) for r in a.root]

    log(a.log, "BackupCheck NAS air-gap v%s, media: %s" % (VERSION, ", ".join(l for _, l in roots)))
    results, reachable, unreachable = run_scans(roots, a.timeout, a.log)

    if reachable == 0:
        log(a.log, "No air-gap medium reachable - not pinging (check will go late)")
        return 1

    apply_freshness(results, a.max_age_days, set(a.age_exempt.lower().split(",")))
    for r in results:
        log(a.log, "  [%s] %s: %s" % ({"BUSY": "SKIP"}.get(r["Status"], r["Status"]), r["MachineName"], r["Detail"]))

    ok = sum(r["Status"] == "OK" for r in results)
    fail = sum(r["Status"] == "FAIL" for r in results)
    busy = sum(r["Status"] == "BUSY" for r in results)
    success = fail == 0 and len(results) > 0
    header = "[BackupCheck NAS air-gap v%s] Air-gap media: %d of %d reachable, %d machine(s): %d ok, %d fail, %d in progress" % (
        VERSION, reachable, len(roots), len(results), ok, fail, busy)
    if not results:
        header += " - FAIL: no image chain on any reachable medium"
    lines = ["%-4s %s: %s [%s]" % (r["Status"], r["MachineName"], r["Detail"], r["Medium"])
             for r in sorted(results, key=lambda r: (r["Status"], r["MachineName"].lower()))]
    lines += ["n/a  medium %s not reachable: %s" % u for u in unreachable]
    message = "\n".join([header] + lines)
    log(a.log, message)

    if a.dry_run:
        log(a.log, "Dry run - no ping (%s)" % ("success" if success else "FAIL"))
        return 0 if success else 2

    url = a.ping_url.rstrip("/") + ("" if success else "/fail")
    for attempt in range(3):
        rc = subprocess.run(["curl", "-fsS", "-m", "30", "-o", "/dev/null", "--data-binary", "@-", url],
                            input=message.encode()).returncode
        if rc == 0:
            log(a.log, "Air-gap ping sent (%s)" % ("success" if success else "FAIL"))
            break
        time.sleep(10)
    else:
        log(a.log, "Failed to send air-gap ping (curl rc %d)" % rc)
    return 0 if success else 2


if __name__ == "__main__":
    sys.exit(main())
