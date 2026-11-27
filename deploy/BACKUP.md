# Backup metadata — wa-editor (VPS 77.216.130.96)

Status: restore-tested 2026-11-27. Two layers, neither is the Contabo
Auto Backup addon (not purchased):

1. **Drive backup (off-server)** — the files below. Refreshed by the editor's
   build agent on a 6-hourly wake while that agent exists (expires
   2026-11-28 04:45 IST); after expiry, Drive copies freeze at their last
   refresh unless ownership is handed over. Last Drive refresh: 2026-11-27
   07:22 IST (restore-tested).
2. **On-server snapshots** — cron `/etc/cron.d/wa-editor-backup` runs
   `/root/wa-backup.sh` daily at 04:17 server time into `/root/backups/`,
   7-file rotation, same slim scope. Last success is appended to
   `/root/backups/last-success.txt` after each run; check that file to
   confirm protection is actually live. Protects state on-server only;
   does not survive server loss.

## Drive folder

`1Iq3wJ1w_dUQ5LrEsn0fAFYGgJRuyNmTQ` (private, account sa0527603879@gmail.com)

## Contents (2026-11-27)

| Drive file id | Name | What it is |
|---|---|---|
| 1GHbjZpY0Y6mIpUCvT1LQOTPmvlpRz95y | wa-editor-20261127-0723.bundle | git bundle of the repo at HEAD 74f85c0 (full history) |
| 1qiMh8MNhrVDhk_3s4zGFYUacE0KFl8j- | wa-editor-20261127-0615.bundle | older bundle at HEAD 4a0167c (superseded) |
| 1cUC9HtcuRry7i8f_ay3lYfJCDOmFs6MQ | wa-editor-state-20261127.tgz.part00 | state archive part 1 of 3 |
| 1urp_H-abwdEkEQZuRYGTsmvplOju5gBZ | wa-editor-state-20261127.tgz.part01 | part 2 of 3 |
| 186eV5JTn2AUepXnoCC3qtRNJIneqJJIG | wa-editor-state-20261127.tgz.part02 | part 3 of 3 |

State archive = `/var/lib/wa-editor` (projects: sources, outputs, transcripts;
jobs; prefs; inbox; chat pairing state) with rebuildable `*/work/` dirs
excluded. 73,480,695 bytes reassembled. Split because the Drive upload tool
caps at 25MB.

## Restore procedure (verified 2026-11-27)

1. Download the bundle and the 3 parts from the Drive folder.
2. `cat wa-editor-state-20261127.tgz.part00 part01 part02 > state.tgz`
   (must total exactly 73,480,695 bytes)
3. Code: `git clone wa-editor-20261127-0723.bundle wa-editor`
4. State: `tar -xzf state.tgz -C /var/lib`
5. Rebuild venv per deploy notes, restore `/etc/wa-editor.env` from the vault,
   `systemctl enable --now wa-editor`.

NOT in the backup (by design): `/etc/wa-editor.env` secrets (vault only),
venv, `*/work/` intermediates, OS config.
