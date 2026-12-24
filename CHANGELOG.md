# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- **`nas/airgap-check.py` 1.3.0: an unreachable air-gap medium fails the check.** At RAHR on
  2026-11-17 one of two media was wedged and its scan abandoned after 900 s, but the ping still went
  out as success because no machine on the other medium had failed. Now any medium that cannot be read
  sends `/fail`, also when all of them are stuck. Only "no medium attached at all" still sends no
  ping. Tests: `nas/test_airgap_check.py`. Not installed on any NAS by this change.

### Changed
- **Workstation and notebook checks alert through the Asana webhook only.** With `HC_WKS_NB_CHANNELS`
  set to the webhook channel uuid, `ensure_hc_config` restricts `wks`/`nb` checks to that channel;
  auto-created checks otherwise inherit every project channel, email included. Servers are unchanged.
  Empty (the default) leaves channels alone. Not redeployed by this change.

### Added
- **`nas/airgap-check.py`: the air-gap scan can run on the NAS itself.** The scan used to read the
  USB media over SMB from the Windows host. At RAHR on 2026-10-09/10 a wedged USB disk left the smbd
  serving DC-001 blocked in D-state, and the backup shares on that same connection froze with it, so
  Macrium image backups died with error 59. The new script reads the media locally (Synology DSM 7,
  Python 3.8, stdlib only), runs the same assertion as `Test-AirGapChain` and pings the same
  `{companyId}-usb-copy` check with the same verdict rules. Each medium is scanned in its own child
  process under a hard timeout. A child stuck on a wedged disk is abandoned and the medium counts as
  not reachable, and the child's lock makes later runs skip that medium instead of stacking more stuck
  processes on it. To use it, remove `airGapRepositories` from the Windows `config.json`. The Windows
  script is unchanged and needs no release.

## [2.8.0] - 2026-10-05

### Added
- **`healthchecksApiUrl` config key: the Management API base is no longer hardcoded.** Ping URLs
  already came from `healthchecksBaseUrl`, but the call that sets tags, timeout and grace on a check
  went to `https://healthchecks.io/api/v1/checks/` regardless, so a self-hosted Healthchecks could
  be pinged but never configured. The key is the base only (`https://healthchecks.patsplanet.com`);
  the script appends `/api/v1/checks/`. A missing or empty key means `https://healthchecks.io`, so
  existing configs behave byte-for-byte as before.
- Coordinator (`coordinator/app.py`) reads `HC_API_URL` and `HC_PING_URL` from its environment with
  the same defaults (`https://healthchecks.io`, `https://hc-ping.com`); `pause-offline-checks.py`
  reads `HC_API_URL` from its `.env`. Neither is redeployed by this release.

## [2.7.0] - 2026-10-02

### Added
- **Hardware RAID check for Broadcom/LSI MegaRAID controllers.** On 2026-10-02 STPH SRV002's
  MegaRAID 9361-4i ran VD0 "Data" Degraded, with drive 252:0 rebuilding, and nothing alerted anyone:
  the monitor only looked at backup files. Where StorCLI is installed, every run now reads the VD and
  PD states with read-only `show ... J` commands and pings a separate check, the new `raidCheckUrl`
  config key: `/fail` while any VD is not `Optl` or any PD is not `Onln` or a controller-configured
  hot spare (`GHS`/`DHS`), with one line per bad drive in the body; a rebuild counts as a failure
  until it has finished and carries its progress and time estimate. StorCLI is found via the new
  optional `storcliPath` key, then the MegaRAID Storage Manager and StorCLI install folders, then
  `PATH`. No StorCLI means no check, silently; StorCLI without `raidCheckUrl` only logs the verdict.
  The RAID result never changes the backup checks, their pings or the exit code.
- **`-RaidCheckOnly` switch**: runs only the RAID check and exits, without update check, backup scan
  or `.env`. With no `raidCheckUrl` in the config it is a dry run.

## [2.6.5] - 2026-09-22

### Fixed
- **A merge-rewritten base image no longer counts as a fresh backup.** Freshness was "any `.mrimg`
  with a LastWriteTime inside `backupMaxAgeHours`". An incrementals-forever Macrium plan merges the
  oldest incremental into the `<ImageID>-00-00.mrimg` base before every run, so the base's mtime
  moves on every attempt, including attempts whose backup then fails. RAHR NB008 (newest real
  backup 2026-06-17) and RAHR WKS001 (2026-08-26) both reported green on 2026-09-21 on nothing but
  that rewritten base. Now only a new file counts: a new incremental/differential in the set, or a
  set whose only members are its full (a new full chain). The base of a set that already has later
  members is ignored. The same rule applies when deciding whether a newer backup has cleared a
  failed Macrium verify, so a merge can no longer clear one either. Files that don't follow the
  Macrium `<ImageID>-NN-NN.mrimg` naming keep the old mtime behaviour.
- Expect machines whose backups had silently stopped to turn red, or (workstations/notebooks that
  are offline in Atera) to go to the coordinator's `skipped_offline`/paused state, on the first run
  of 2.6.5. Those are real findings, not regressions.

## [2.6.4] - 2026-09-21

### Fixed
- `mrverify.exe` is also found under `C:\Program Files\Macrium\Agent\`. Servers that run only the
  Macrium Agent keep it there (FP, LTHX, PR, RAHR), so 2.6.3 skipped every verify on them.
- Files inside the install folder that still carry an explicit over-broad entry (LTHX SRV003:
  `BUILTIN\Users` read on `Monitor-Backups.ps1`) lose those entries and inherit the locked folder ACL.

## [2.6.3] - 2026-09-21

### Security
- **The whole install folder is now locked down, not just the secret files.** On NM CTL010,
  `C:\BackupCheck` inherited `Authenticated Users: Modify` from `C:\`, so any signed-in user
  could edit `Monitor-Backups.ps1`, which runs elevated every hour. The monitor now sets the folder
  to SYSTEM, Administrators and the BackupMonitor task's run-as account at the start of each run,
  and the files inherit that. The third identity is the task's account rather than whoever runs
  the script, so a manual run by another admin cannot lock the task out of its own folder.

## [2.6.2] - 2026-09-21

### Added
- **`verifyPassword` may now be a list of passwords, tried in order.** An image set can be
  encrypted with more than one password across its history (STPH has two Encryption credentials
  on one Macrium configuration in IT Portal). `config.json`'s `verifyPassword` still accepts a
  single string, unchanged; it can now also be a JSON array. Passwords are tried one at a time —
  the running verify launches with the first, and if it fails and every failure line in the
  mrverify log is a password error, the next one is launched against the same state (only the
  index is persisted, never a password, and it's never logged). Only once every password has
  failed does the monitor fall back to the existing "password-protected" WARN.
- **`config.json`, `.env` and `.verify-state` are locked down to SYSTEM, BUILTIN\Administrators and
  the scheduled task's own account.** `config.json` can hold `verifyPassword` and `.env` holds
  NAS/coordinator credentials, so on every run the monitor now checks each path's ACL and, if it
  grants read access to anyone else (BUILTIN\Users, Authenticated Users, Everyone, or anything
  else) or carries an inherited rule, disables inheritance and rewrites it to exactly those three
  identities — by SID, never by name, since these servers can be German-language Windows. Logged
  once, only when something actually had to change. A failure to set the ACL only WARNs; it never
  crashes the run.
- **`install-client.sh` now fetches and writes `verifyPassword` itself.** It looks up the client's
  Macrium image-set password(s) in IT Portal — AdditionalCredentials of type Encryption hanging off
  the client's Macrium Configuration (type Backup, name matching `/macrium|reflect/i`) — and writes
  them into the generated `config.json` as `verifyPassword` (a string for one, an array for
  several), through the same staged-JSON-file channel the AD\automat and NAS credentials already
  use — never an argv, never the ssh command line, never echoed. New `--update-verify-password`
  flag refreshes just that key on an already-installed target, leaving the rest of `config.json`
  alone; it fails without touching the target if IT Portal has no Encryption credential for the
  client.

## [2.6.1] - 2026-09-21

### Fixed
- **A verify of password-protected images no longer fails the check.** Without `verifyPassword`,
  `mrverify.exe` reports every file of an encrypted image set as "Password Error" and exits 1.
  2.6.0 counted that as a failed verify and would have kept the check DOWN until a newer backup
  appeared. When every failure line is a password error, the monitor now logs a WARN telling you
  to set `verifyPassword` and does not fail. Found on the first canary run (NM, 2026-09-21).
- Stale machines with non-standard names keep the plain v2.2.4 skip. The coordinator's
  online-hours budget only exists for wks/nb, so it would have failed them straight away.

## [2.6.0] - 2026-09-21

### Added
- **Leftover `.error_loading` files are now deleted automatically instead of only warned about.**
  The monitor has detected these since the corruption check was added, but the fix was always a
  human deleting them by hand — the WARN status message literally said "delete them". Once a
  `.error_loading`/`.error_loading<N>` file is at least `errorFileMinAgeHours` old (default 24h)
  and no backup is currently running for that machine (reusing the existing `skipIfRunning`
  detection), it is removed and the deletion is logged with the full path and size. A delete that
  fails (e.g. the task account has no delete right on the share) is logged as a WARN and the file
  is left in place, still counting as a corrupted file exactly as before. The health verdict and
  status message are recomputed after cleanup, so a machine whose only problem was leftover error
  files goes back to a plain OK, with a note ("removed N leftover .error_loading file(s)") in the
  status message. New optional config keys `deleteErrorFiles` (default `true`) and
  `errorFileMinAgeHours` (default `24`) — set `deleteErrorFiles` to `false` for the old
  detect-and-warn-only behaviour.
- **A deleted `.error_loading` file now triggers a Macrium verify of the image set it belonged to.**
  Interrupting a backup mid-write is exactly the situation Macrium's own `mrverify.exe` exists to
  check, so once the leftover error file(s) for a machine are gone, the monitor derives the image
  set's ID from the deleted file name(s) — or, if that can't be parsed, verifies the newest image
  set on disk — and launches `mrverify.exe` against it. A verify over SMB can run for hours and the
  monitor itself runs hourly, so it is launched **detached**: a hidden PowerShell child waits for
  `mrverify.exe` and writes its exit code to a result file, while the monitor's own run continues
  and finishes normally. One verify runs per machine at a time — a later run sees the previous one
  is still going and does not start a second. Once it finishes: exit code 0 logs "verify passed" and
  adds a note to the status message, once; exit code 1 **fails the machine's check** with "image set
  &lt;ID&gt; failed Macrium verification, see &lt;log&gt;" — and keeps failing every run until a
  newer image set exists, not just once. If the verify process is gone with no result (killed,
  crashed, box rebooted mid-run) it's logged as a WARN and retried once; a second silent death gives
  up without failing the check. `mrverify.exe` is looked up via an optional `mrverifyPath` config
  key, then the Macrium Reflect install location in the registry, then the default
  `C:\Program Files\Macrium\Reflect\mrverify.exe` — if none of those exist, verification is skipped
  with a WARN and the check behaves exactly as before (v2.6.0's cleanup still runs). Password-
  protected image sets are supported via an optional `verifyPassword` config key; the password is
  never written to a log line or to disk — it reaches the detached verify process only through a
  process environment variable set immediately before launch and cleared immediately after. New
  config key `verifyAfterErrorCleanup` (default `true`) turns the whole feature off.

### Fixed
- **Stale-but-intact workstations/notebooks no longer generate false DOWN alerts when offline for
  longer than their healthchecks.io period.** v2.2.4 (2026-07-03) made the monitor silently skip
  reporting these machines to avoid flooding `/fail` pings — but that skip happened *before* the
  coordinator ever saw them, so a notebook switched off for longer than its own HC period (8 days
  for `nb*`, 4 for `wks*`) alerted DOWN purely on elapsed calendar time, even though it had missed
  nothing (PR NB005 and RAHR NB007, 2026-09-20). These machines are now still added to the
  coordinator report as unhealthy, so the coordinator's existing Atera online/offline + online-hours
  logic — built for exactly this — can decide instead of the raw HC period. The v2.2.4 behaviour is
  kept, unchanged, in the **direct-to-healthchecks.io fallback path only** (no coordinator configured
  or reachable): there, stale workstation/notebook results are still filtered out before pinging, so
  the original false-DOWN flood cannot come back when there's no coordinator to make the call.
  Servers are unaffected — they still fail immediately as before.

## [2.5.1] - 2026-09-02

### Fixed
- **An unreachable air-gap medium now logs why.** The line read only "Air-gap medium not
  accessible: <path>", which cannot separate a medium that was pulled from one the monitor
  account may not read — and those need opposite actions. On RAHR's first live run after the
  NAS came back, both `\\nas001\usbshare1` and `\\nas001\usbshare2` were exported with the
  WD media attached, and the account (`nas001\backupadmin`) simply had no permission on them;
  the log looked identical to "no disk inserted". The underlying exception message is now
  appended.

## [2.5.0] - 2026-09-02

Client `Monitor-Backups.ps1` v2.5.0. Deployed by hand to RAHR DC-001 on 2026-09-02; **not**
published to the coordinator `stable` channel yet, so no other client picks it up on its own.
Both changes come from the RAHR air-gap backup failure (Asana `✨ 🔴 RAHR USB Copy`,
1218079300179580) and the 2026-09-02 NAS001 outage.

### Added
- **Air-gap media are walked and every machine's newest image chain is asserted restorable.**
  New optional config key `airGapRepositories`: a list of medium roots (the USB Copy targets,
  e.g. `\\nas001\usbshare1`), each holding `<share-copy>\<MACHINE>\...\*.mrimg`. Per
  machine the newest chain (by last-written member) must have a `-00-00` base **and** every
  member must carry the Macrium end-of-file marker `__79241006_2651_11D4_` in its last 64
  bytes — the test that separated four complete-but-misnamed base images from three copies
  that died mid-write on RAHR's media on 2026-08-16, at one 64-byte read per file. Files not
  named as chain members (USB Copy `_Conflict` artefacts, `.tmp` fragments) are counted but
  never satisfy the assertion, because Macrium cannot see them either. A member without the
  marker written within the last hour is reported as in progress rather than failed.
  The verdict goes to a single check `{companyId}-usb-copy` (tags `backup macrium <code>
  usbcopy`, HC default period/grace) with one line per machine in the ping body; any failing
  machine fails the check — a failed assertion is that machine's air-gap copy being
  unrestorable, and is never a skip. No medium reachable → no ping, so the check goes late.
  This replaces the paused hc.io check "RAHR USB Copy" (4094d7dc-…), which was fed by a DSM
  disk-warning webhook and could not see the backup it was named after.

### Changed
- **A run that reaches none of its configured repositories now reports the monitor FAILED.**
  On 2026-09-02 RAHR's NAS001 did not come back after a site power outage; the monitor logged
  "Repository not accessible" for both shares, summarised 0 healthy / 0 failed / 0 skipped and
  still pinged `rahr-monitor-health` healthy every hour, so a dead NAS raised no alert until the
  per-machine checks expired ~42 h later. The meta ping is now `/fail`, with the reason and the
  repository list in the body, whenever `repositories` is non-empty and zero of them passed
  `Test-Path`. The success body now also carries `N of M repositories reachable`. Exit code is
  1 in that case, as it is for any failed machine or failed air-gap assertion.

## [2.4.0] - 2026-08-20

Client `Monitor-Backups.ps1` v2.4.0, published to the `stable` channel on 2026-08-20.
All seven clients were on 2.3.0/stable at publish time and pick it up on their next
update check; that check is throttled to once per 24 h, so the rollout completes within
a day rather than immediately. STPH was used as the release check — it self-updated and
ran clean on Windows PowerShell 5.1 at 16:54 CEST, reporting five machines healthy.
Also carries the installer (`install-client.sh`) and coordinator (`coordinator/app.py`,
v2.2.6) changes below; orbit was already running coordinator 2.2.6, so no redeploy was
needed despite the earlier note to the contrary.

### Changed
- **Corrupt backup files no longer fail a check on their own — corrupt *and* stale
  still does.** A `.error_loading` file stays on disk until a human deletes it, and
  the verdict was `IsFresh -and -not HasErrorFiles`, so one corrupt leftover pinned a
  check DOWN indefinitely no matter how well the machine was backing up. STPH WKS011
  mailed a DOWN alert every day from 13. to 20.08.2026 with an unbroken, current image
  chain behind it — eleven leftovers from two corruption waves in July and August that
  Macrium had already recovered from on its own (new full 10.08., clean increments
  since). Worse than the noise: the alert body read `ERROR: 6 corrupted backup file(s)
  detected`, which is indistinguishable from a backup that is actually failing, and it
  sent an operator looking for a client to notify about a backup that was fine.
  Corrupt-but-fresh is now a **warning** — the check stays UP, the ping body leads with
  `WARNING: N corrupted backup file(s) left on disk (.error_loading) - delete them`, and
  the summary counts warnings separately. Corrupt with nothing fresh is the case this
  detection exists for and still fails, for every device type: the stale-workstation
  tolerance added in v2.2.4 deliberately does not apply to it.

### Added
- **Workgroup (non-domain-joined) targets are now supported.** The installer probed
  `Win32_ComputerSystem.Domain` and demanded an AD `automat` account. On a workgroup
  host that property returns `WORKGROUP`, which is not equal to the hostname, so the
  existing guard *passed* and the run then died in the AD lookup telling the operator
  to "create user automat in Active Directory" — impossible at a site with no AD.
  It now reads `PartOfDomain` and branches: domain hosts keep the AD path untouched,
  workgroup hosts resolve a **local** task account from an IT Portal Additional
  Credential on the target host's own Device.
- `--task-user USER` selects which credential to use when it is not named `automat`.
  Without it the installer prefers `automat` and refuses to guess between others.

### Fixed
- **Corrupted files with a collision suffix were not counted.** Macrium appends a
  number when the target name is taken, producing `.error_loading1`, `.error_loading2`
  and so on, but detection filtered on `*.error_loading` and the freshness scan
  excluded only `\.(error_loading|tmp)$`. On STPH WKS011 that reported 6 corrupted
  files when 11 were on disk — and the five it missed were the *newer* wave, so the
  count understated the problem in exactly the direction that matters. Both the filter
  and the exclusion regex now match `.error_loading` followed by optional digits.
- **The coordinator created healthchecks.io checks and left them at HC's defaults.**
  It provisions checks by pinging with `?create=1` but never called the management
  API afterwards, so an auto-created check kept timeout 86400 (1 day), grace 3600
  (1 hour) and no tags. The device-type profile (wks 4d/6h, nb 8d/6h, srv 1d/18h,
  plus `backup macrium <code> <type>` tags) existed only client-side in
  `Get-DeviceTypeSettings`, on the direct-ping path that stopped running for machine
  checks when the coordinator took over pinging in v2.1. It went unnoticed because
  every pre-existing check had been configured before that hand-over; NM was the
  first client onboarded since, and `nm-wks001` came out as the only check in the
  account at 86400/3600 with no tags. Left alone, every client onboarded from here
  would get a 1-day period and 1-hour grace on workstation checks — exactly the
  false-alarm pattern v2.2.4 was released to stop, firing at the weekend on a
  workstation that legitimately goes a few days between images. The profile now
  lives in `DEVICE_PROFILES` in the coordinator and is applied through the
  management API on the first report that follows a check being created. The result
  is cached per slug in a new `hc_check_config` table, so it costs one extra API
  call per check per lifetime, not one per report. Machines whose name matches no
  known device type are left untouched.
- **Scheduled task registration failed for local accounts.** `Register-ScheduledTask`
  rejects the `.\user` form with `0x80070534` ("No mapping between account names and
  security IDs was done"). Local task accounts are now qualified as `MACHINE\user`.
- **The staged `install-args.json` — which holds the task account's plaintext
  password — was left on the client when the remote install failed.** The remote
  script runs with `$ErrorActionPreference="Stop"`, so a mid-way failure skipped the
  inline tidy-up entirely. Staging is now removed from an `EXIT` trap, success or
  failure.
- **IT Portal lookups failed with a bare `401 Invalid API Key`** unless the caller
  happened to have `ITPORTAL_API_KEY` exported already. The key lives in the
  workstation-wide `~/.env`, not in the repo's `.env`; it is now sourced when absent,
  before the repo `.env` so repo values still win.
- Clearer failure output when the target's Device has *no* credentials at all, rather
  than reporting an empty list of candidate usernames.

## [2.3.0] - 2026-08-11

### Added
- **Flat repositories can now name their own machine.** A `config.json` repository entry may
  be an object `{ "path": ..., "machine": ... }` instead of a plain string: the directory
  itself IS the machine (named by `machine`), with no subdirectory enumeration. Some Macrium
  destinations write `.mrimg` files directly into the destination folder with no per-machine
  subdirectory, so there is no directory name to take a machine name from. `Get-BackupRepositories`
  normalises every entry to `{ Path; Machine }` so nothing downstream has to ask "is this a
  string?" — Machine is `$null` for plain strings and auto-detected repositories, unchanged.
  `Test-BackupHealth` gained an optional `-MachineName` that overrides `Split-Path -Leaf` when set.
- **`install-client.sh --repo <path>[=<machine>]`** (repeatable) supplies repositories directly
  and skips `mrserver.exe` detection entirely — for standalone Macrium Reflect installs with no
  Site Manager, or to name a flat repository's machine explicitly. Emits the object form in the
  generated `config.json` for specs carrying a machine name, a plain string otherwise.

### Fixed
- **Local repository paths no longer count as an extra NAS server.** The NAS hostname was
  derived by stripping `\\server\` off every repository path; a local path like `D:\srv001`
  survived the regex unchanged and counted as a second "NAS server", aborting the installer with
  "spans multiple NAS servers" even at a single-NAS site. The derivation now considers UNC
  repositories only. With zero UNC repositories the NAS credential lookup is skipped entirely and
  no `REPO_USERNAME`/`REPO_PASSWORD` are written to the generated `.env`.
- **Local repository paths no longer produce a spurious red "Failed" line at monitor startup.**
  The share-connect loop tried (and failed) to `net use` non-UNC paths; it now skips any path
  that isn't `\\...` before attempting a connection.
- **Share-connect dedupe bug.** The loop tested the *full* repository path against a hashtable
  keyed by the `\\server` prefix, so it never matched and `net use /delete` + reconnect ran once
  per repository instead of once per server sharing that repository. It now keys the lookup the
  same way it's populated.
- **One unreachable repository no longer aborts the entire scan.** On a UNC path the account
  cannot read, `Test-Path` *raises* "Access is denied" instead of returning `$false`, and the
  script-wide `$ErrorActionPreference = "Stop"` turned that into a fatal error — the run died
  before Phase 2, so every other machine, healthy ones included, silently stopped reporting.
  The unreachable repository is now logged and skipped, as was always intended.
- **Single-repository clients could have broken on upgrade.** `return @(...)` unrolls a
  one-element array back to the bare element, so a client with exactly one configured repository
  would have received a raw hashtable instead of an array of one, and `foreach` would have
  iterated its *keys*. Harmless while repositories were bare strings; fixed with `return ,@(...)`
  before it could bite.
- **IT Portal NAS device lookup now tolerates FQDN/short-name mismatch.** A repository reached as
  `\\nas003.ad.example.de\backup` failed to match a Device recorded as plain `NAS003`. The lookup
  tries the name as given, then its first DNS label.

## [2.2.5] - 2026-07-21

### Fixed
- **Corrupt repositories no longer mask backup staleness.** `HasErrorFiles` was
  evaluated before `IsHealthy` when building the status message, so a
  `.error_loading` file short-circuited the freshness verdict: a machine that had
  stopped backing up entirely reported the *same* message as one backing up
  normally with a corrupt file present. The two states were indistinguishable
  for as long as the corruption persisted — on PR SRV003 that was 34 days
  (2026-06-13 → 07-18). Freshness is now computed independently of corruption
  and both conditions are reported together, e.g. `ERROR: 1 corrupted backup
  file(s) detected (.error_loading); No backups found within last 24 hours`.
- `BackupAge` / `LatestBackup` are now populated even when error files are
  present (previously left `$null`), so the coordinator records a real age for
  corrupt repositories instead of nothing.

### Changed
- `Test-BackupHealth` gains an `IsFresh` field (recent backup present,
  regardless of corruption). `IsHealthy` keeps its existing meaning — recent
  backup **and** no corrupt files — so the coordinator decision matrix and all
  HC verdicts are unaffected: corrupt repositories still fail hard.

## [2.2.4] - 2026-07-03

### Fixed
- **No more explicit `/fail` flood for stale (but not corrupt) workstation and
  notebook backups.** When a machine is online and its newest image is older
  than `backupMaxAgeHours` (24h) but the repository is intact, the monitor no
  longer pings the healthchecks.io failure endpoint. An explicit failure signal
  flips the HC check DOWN immediately and defeats the check's own Period
  tolerance (wks 4d / nb 8d + grace), so laptops and workstations that
  legitimately go days between images were generating nightly waves of false
  "DOWN | ... — No backups found within last 24 hours" alerts across every
  client. These devices are now **skipped** (no ping sent); if backups genuinely
  stop, the HC Period+grace still raises the alarm within the intended window.
- **Servers (`srv*`) keep the explicit failure ping** — they are expected to
  back up daily and are latency-critical, so fast detection is preserved.
- Corrupt-backup detection (`.error_loading`) is unchanged and still fails hard.

## [2.2.1] - 2026-05-05

### Fixed
- **Coordinator URL-encodes slugs when pinging healthchecks.io.** Machine names
  containing spaces or other URL-unsafe characters previously caused a hard
  error and silent missed pings (e.g. `stph-storage analyzer`).

### Changed
- **Coordinator pauses HC checks on `skipped_offline`.** When a notebook/
  workstation's Atera agent is offline and no recent backup exists, the
  coordinator now calls the HC management API to pause the check so the
  dashboard reflects reality instead of stale "down". Checks auto-resume on
  the next ping (HC `manual_resume=false` default).
- Retires the orbit-cron `pause-offline-checks.py` job — its responsibility
  (suppressing alerts for offline machines) is now handled inline by the
  coordinator. The script remains in-repo for reference and one-shot recovery.

### Added
- New `hc_check_uuids` table caches slug→uuid lookups so pause is one API
  call per check after the first.

## [2.2.0] - 2026-05-01

### Added
- **Coordinator-hosted updates**: monitor self-update can now pull manifests
  and release zips from the coordinator (`/api/latest`, `/api/download/<file>`)
  using the coordinator API key, instead of GitHub. GitHub raw remains as
  fallback when no coordinator is configured.
- **Release channels**: `latest-{channel}.json` schema with `stable` and
  `canary` channels. Clients declare their channel via `config.channel`
  (default `stable`).
- **Admin publish endpoint** (`/api/admin/publish`): coordinator accepts
  multipart uploads, computes SHA256 of release files, and writes per-channel
  manifests. Gated by `COORDINATOR_ADMIN_KEY`.
- **Version inventory** in `/api/status`: per-company current monitor version,
  channel, and last-seen timestamp. Channel pointers also surfaced.
- **`release.sh`**: workstation-side release script. Builds zip, posts to
  `/api/admin/publish`. Replaces GitHub Actions for distribution.

### Changed
- Monitor reports `version` and `channel` in every `/api/report`.
- Coordinator stores `monitor_channel` per report (with one-shot ALTER TABLE
  migration on existing DBs).
- Default update source: coordinator if configured, else legacy GitHub raw.
- **Install path is now workstation-driven** (`install-client.sh`). The old
  interactive PowerShell installer (`Install-BackupMonitor.ps1`) has been
  removed.

### Removed
- `Install-BackupMonitor.ps1` — replaced by `install-client.sh`. Installs are
  fully non-interactive: credentials sourced from IT Portal (`automat` user,
  NAS account), workstation `.env` (HC keys, coordinator URL/key). Fails
  loudly if `AD\automat` is missing in IT Portal for the target client.

## [2.1.0] - 2026-02-19

### Added
- **Coordinator API** (`coordinator/`)
  - Flask app receiving backup scan results via `POST /api/report`
  - Correlates with Atera RMM agent status (cached, refreshed every 15 min)
  - Decision matrix: OK→success, Missing+Online→fail, Missing+Offline→skip ping
  - SQLite storage for reports and Atera agent cache
  - API key authentication, health check endpoint, status dashboard
  - Docker deployment with docker-compose
  - Replaces `pause-offline-checks.py` channel muting workaround
- **Coordinator integration in Monitor-Backups.ps1**
  - Scans repos first, then POSTs all results to coordinator in one request
  - Falls back to direct HC pings if coordinator is unreachable
  - Configured via `coordinatorUrl`/`coordinatorApiKey` in config or env

### Changed
- Monitor script refactored to two-phase: scan first, then report
- Version bumped to 2.1.0

## [2.0.0] - 2026-02-18

### Added
- **Self-updating mechanism** (`Monitor-Backups.ps1`)
  - Checks GitHub for new releases every 24 hours via `latest.json`
  - Downloads release zip, verifies SHA256 checksums for each file
  - Backs up current files to `.bak`, extracts new versions, re-launches
  - Graceful fallback: update failures log a warning and continue with current version
  - `-SkipUpdateCheck` flag to bypass update check (used during re-launch)
- **HC API caching** to reduce Management API calls
  - Configuration cache in `.configured-checks.json`
  - Only calls HC Management API when: slug not cached, settings differ, or cache >7 days old
  - Reduces ~480 redundant API calls/day to near zero for stable configurations
- **Structured logging** with `Write-Log` function
  - Console + `backupcheck.log` with timestamps and severity levels
  - Automatic 7-day log rotation on each run
- **Meta-monitoring**: pings `{companyId}-monitor-health` check after each run
  - Detects when the monitor itself stops running
- **Version in ping body**: `[BackupCheck v2.0.0] Last backup: 4.2h ago (3 files)`
- **Config version field**: `configVersion: 2` in config.json for future migration
- **`latest.json`** version pointer for auto-update mechanism
- **GitHub Actions release workflow** (`.github/workflows/release.yml`)
  - Builds release zip on tag push
  - Computes SHA256 checksums
  - Updates `latest.json` in master branch
  - Creates GitHub Release with zip artifact
- **Public repo preparation**
  - MIT License
  - Public-facing README.md
  - Sanitized all client-specific references from examples

### Changed
- Version bumped from 0.5.0 to 2.0.0 (major architecture upgrade)
- `Send-HealthCheck` now accepts and uses `ConfigCache` parameter
- Installer now writes `configVersion: 2` to config.json
- `.env.example` updated with coordinator fields (for v2.1)

## [0.7.0] - 2026-02-18

### Changed
- **Switched from HC pause to channel muting** (`pause-offline-checks.py`)
  - HC's "pause" gets undone by any ping - the backup monitor's hourly failure
    pings were un-pausing checks and triggering alerts every hour
  - Now removes notification channels (`channels: ""`) from offline machines' checks
  - Failure pings still come in but no alert emails are sent
  - Channels restored (`channels: "*"`) when Atera shows agent back online
  - Muted state tracked in persistent JSON file (`/cron/data/.muted-checks.json`)
  - This is a temporary workaround - long-term fix is integrating Atera checks
    into Monitor-Backups.ps1 directly (requires auto-update mechanism)

### Changed
- Cron schedule changed from every 6 hours to **every hour at :45**
- Deployed to orbit-cron container (moved from ai.patsplanet.com cron)
- orbit-cron container migrated from `alpine:latest` to `python:3.12-slim`
  with entrypoint.sh / packages.txt pattern for easy package management

## [0.6.0] - 2026-02-17

### Added
- **Auto-pause healthchecks for offline machines** (`pause-offline-checks.py`)
  - Detects offline workstations/notebooks via Atera RMM agent status
  - Two-path decision tree: preventive muting vs already-down handling
  - Dynamic threshold: derived from each check's own period minus 1 day
  - Dual-signal safety for preventive path: Atera offline AND no recent backup ping
  - Already-down path: requires agent offline >24h (protects against Atera blips)
  - Servers excluded: only `wks` and `nb` device types are eligible
  - `--dry-run` and `--verbose` flags for safe testing

## [0.5.0] - 2026-02-11

### Added
- **Auto-configure checks based on device naming convention**
  - WKS* devices: tag `wks`, period 4 days, grace 6 hours
  - NB* devices: tag `nb`, period 8 days, grace 6 hours
  - SRV* devices: tag `srv`, period 1 day, grace 18 hours
  - Settings applied automatically via Management API on each ping

## [0.4.2] - 2026-02-11

### Fixed
- **Critical:** Installer showed "created successfully!" even when scheduled task creation failed
  - `Register-ScheduledTask` threw non-terminating error that bypassed try/catch
  - Added `-ErrorAction Stop` to properly catch errors
  - Added verification that task actually exists after creation
  - Improved error message with common causes and troubleshooting hints

## [0.4.1] - 2026-02-06

### Fixed
- **Critical:** Script crash when no existing network connection exists
  - `net use /delete` throws exception when no connection to delete
  - Combined with `$ErrorActionPreference = "Stop"`, caused silent script failure
  - Wrapped disconnect command in nested try-catch to ignore "not found" errors
- Added outer try-catch block for better error reporting

## [0.4.0] - 2026-02-05

### Fixed
- **Critical:** Repository credentials now stored in .env file instead of Windows Credential Manager
  - Previous approach only stored credentials for installer user, not scheduled task user
  - Monitor script now uses `net use` with stored credentials to connect to shares
- Automatic cleanup of mounted shares after script completes

### Changed
- Credential storage moved from Windows Credential Manager to .env file
- Added `REPO_USERNAME` and `REPO_PASSWORD` fields to .env file
- Monitor script now explicitly connects to shares before scanning

## [0.3.9] - 2026-02-04

### Fixed
- Tags now work correctly using Management API v1 (ping endpoint doesn't support tags)
- Added `tags` field to installer config.json output
- Monitor script now loads HC_API_KEY for tag management

## [0.3.8] - 2026-02-04

### Fixed
- Show detailed error messages when repository access validation fails

## [0.3.7] - 2026-02-04

### Fixed
- Added missing `Get-EnvFile` function to installer (was causing error on existing .env)
- Synced version numbers across all scripts

## [0.3.6] - 2026-02-04

### Added
- Detection of corrupted backup files (`.mrimg.error_loading`)
- Check fails when error files are present (triggers cleanup notification)

### Fixed
- Exclude `.error_loading` and `.tmp` files from backup count
- Prevent false positives from Macrium temporary/error files

## [0.3.5] - 2026-02-04

### Changed
- Connection test always runs (even with existing .env keys)

## [0.3.4] - 2026-02-04

### Changed
- Installer detects and uses existing .env file (skips key prompts if present)
- Installer detects existing config.json and uses values as defaults

## [0.3.3] - 2026-02-04

### Changed
- Installer now asks for both Ping Key and API Key
- Test-connection check is automatically deleted after connection test
- Both keys stored in .env file

## [0.3.2] - 2026-02-04

### Changed
- Default scheduled task user changed to `AD\automat`

## [0.3.1] - 2026-02-04

### Fixed
- Force TLS 1.2 for HTTPS connections (fixes connection issues on older Windows)
- Improved error messages during ping key validation

## [0.3.0] - 2026-02-04

### Added
- Tag support for healthchecks.io checks
  - Automatic tags: "backup", "macrium", and companyId (lowercase)
  - Custom tags via `tags` array in config.json

## [0.2.0] - 2026-02-03

### Changed
- Installer now prompts for TWO separate credentials:
  - Repository credentials (for NAS/share access) - stored in .env file (changed in v0.4.0)
  - Scheduled task credentials (for running the task) - default username "automat", see IT-Portal
- Domain name for repository credentials is auto-extracted from share path (e.g., \\nas002\share → nas002)
- Updated version to 0.2.0

## [0.1.0] - 2026-02-03

### Added
- Initial release
- Monitor-Backups.ps1 - Main monitoring script that checks for recent .mrimg files
- Install-BackupMonitor.ps1 - Interactive installer with scheduled task setup
- Auto-detection of Macrium Reflect repositories via mrserver.exe
- healthchecks.io integration with auto-provisioning support
- Skip machines with backup_running file present
- Configurable backup age threshold (default 24 hours)
- Windows Scheduled Task creation (hourly execution)
- Credential validation during installation
