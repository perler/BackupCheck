#!/usr/bin/env python3
"""Did this week's USB Copy runs finish? Runs ON the NAS as root (Synology DSM 7, Python 3.8, stdlib only).

airgap-check.py only sees whether the images on a disk are complete. A copy that never started leaves the
older, complete images in place and stays green there. This check asks DSM's USB Copy itself: for every
expected prefix (one disk each) the task of the attached disk must be "successful" and have finished
within --max-age-hours. Anything else pings /fail, also when no disk is attached.

--max-age-hours must be shorter than the copy interval: 144 h for a weekly copy (RAHR, 2026-12-25).

Usage:
  usbcopy-run-check.py --expect backup_wks_ --expect backup_srv_
                       --ping-url https://healthchecks.example/ping/<uuid>
                       [--max-age-hours 144] [--dry-run] [--log FILE]
"""
import argparse
import json
import subprocess
import sys
import time


def list_tasks():
    out = subprocess.run(["/usr/syno/bin/synowebapi", "--exec", "api=SYNO.USBCopy", "method=list", "version=1"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120).stdout
    return json.loads(out)["data"]["tasks"]


def verdict(tasks, expect, max_age_hours, now):
    """Return (all ok, one line per expected copy)."""
    ok, lines = True, []
    for prefix in expect:
        attached = [t for t in tasks if t["name"].startswith(prefix) and t["is_usb_mounted"]]
        if not attached:
            ok = False
            lines.append("FAIL %s*: no disk attached" % prefix)
        for t in attached:
            done = t["latest_finish_time"]
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(done)) if done else "never"
            good = t["status"] == "successful" and now - done <= max_age_hours * 3600
            ok = ok and good
            lines.append("%s %s: status %s, error %s, last finished %s" % (
                "OK  " if good else "FAIL", t["name"], t["status"], t["error_code"], when))
    return ok, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect", action="append", required=True, help="task name prefix, one per copy")
    ap.add_argument("--ping-url", required=True)
    ap.add_argument("--max-age-hours", type=int, default=144)
    ap.add_argument("--dry-run", action="store_true", help="print the verdict, do not ping")
    ap.add_argument("--log", help="append the verdict to this file")
    a = ap.parse_args()

    try:
        ok, lines = verdict(list_tasks(), a.expect, a.max_age_hours, time.time())
    except Exception as e:   # DSM did not answer: that is a failed check, not a silent one
        ok, lines = False, ["FAIL USB Copy could not be queried: %r" % e]
    message = "\n".join(lines)
    print(message)
    if a.log:
        with open(a.log, "a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + message.replace("\n", " | ") + "\n")
    if not a.dry_run:
        subprocess.run(["curl", "-fsS", "-m", "30", "--retry", "3", "-o", "/dev/null", "--data-binary", "@-",
                        a.ping_url.rstrip("/") + ("" if ok else "/fail")], input=message.encode(), check=True)
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
