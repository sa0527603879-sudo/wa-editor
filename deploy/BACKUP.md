# Backup metadata — wa-editor (VPS 77.216.130.96)

Status: restore-tested 2026-11-27. Two layers, neither is the Contabo
Auto Backup addon (not purchased):

1. **Drive backup (off-server)** — the files below. Currently refreshed by
   the editor's build agent on a 6-hourly wake (agent expires 2026-11-28
   04:45 IST); ownership handoff for continuity past expiry is being
   arranged by main — treat Drive copies as frozen at their last verified
   refresh until that handoff lands. Last Drive refresh: 2026-11-27 07:48 IST (4 parts, readback-verified;
   manifest md5 5b285b9cf8dbe1adda58ee9f6ec8b5df; 07:22 set restore-tested).

   Refresh protocol (ordering matters — a failed refresh must never destroy
   the previous known-good set):
   a. snapshot + split into parts of at most 24MB (upload tool cap is 25MB;
      part count is dynamic, never assumed)
   b. write a manifest of part names + byte sizes + md5 of each part
   c. upload all parts + the manifest under a dated name prefix
   d. read back EVERY uploaded part from Drive and compare size + md5
      against the manifest
   e. only after every part verifies, trash the superseded dated set
   f. record the refresh time + manifest hash here and in last-success
2. **On-server snapshots** — cron `/etc/cron.d/wa-editor-backup` runs
   `/root/wa-backup.sh` daily at 04:17 server time into `/root/backups/`,
   7-file rotation, same slim scope. Last success is appended to
   `/root/backups/last-success.txt` after each run; check that file to
   confirm protection is actually live. Protects state on-server only;
   does not survive server loss.

   Retention separation: the rotation deletes ONLY its own disposable
   copies under `/root/backups/`. Original sources and projects under
   `/var/lib/wa-editor/` are permanent per the user's no-auto-delete rule
   and are never rotated, pruned or touched by the backup job.

## Drive folder

`1Iq3wJ1w_dUQ5LrEsn0fAFYGgJRuyNmTQ` (private, account sa0527603879@gmail.com)

## Contents (2026-11-27)

| Drive file id | Name | What it is |
|---|---|---|
| 1lXRDak3APP8Nnv1t3zh2tiOph2_wzkYk | wa-editor-20261127-0749.bundle | git bundle at HEAD eb66276 (full history) |
| 1OlTJtauEPM0a02k4uPtkDpp1Aet7C2hn | wa-editor-state-20261127-0748.manifest.txt | part names + sizes + md5s |
| 1sh5Rm5UcakBziNgGcCzA98uAubArx08C | wa-editor-state-20261127-0748.tgz.part00 | state part 1 of 4 |
| 17SQ0qX5eEH-atC2ISxK5ipO08O2LtyJ0 | wa-editor-state-20261127-0748.tgz.part01 | part 2 of 4 |
| 1ux0uRO2ijOuZSii8t9fIKy7YjGx5bVHd | wa-editor-state-20261127-0748.tgz.part02 | part 3 of 4 |
| 13F3ZM02OdNJD09eEuoF8PbkfzGvQDA_j | wa-editor-state-20261127-0748.tgz.part03 | part 4 of 4 |

State archive = `/var/lib/wa-editor` (projects: sources, outputs, transcripts;
jobs; prefs; inbox; chat pairing state) with rebuildable `*/work/` dirs
excluded. 83,502,583 bytes reassembled (07:48 set). Split because the Drive upload tool
caps at 25MB.

## Restore procedure (verified 2026-11-27)

1. Download the bundle and the 3 parts from the Drive folder.
2. `cat wa-editor-state-20261127-0748.tgz.part00 part01 part02 part03 > state.tgz`
   (must total exactly 83,502,583 bytes; verify per-part md5 against the manifest first)
3. Code: `git clone wa-editor-20261127-0749.bundle wa-editor`
4. State: `tar -xzf state.tgz -C /var/lib`
5. Rebuild venv per deploy notes, restore `/etc/wa-editor.env` from the vault,
   `systemctl enable --now wa-editor`.

NOT in the backup (by design): `/etc/wa-editor.env` secrets (vault only),
venv, `*/work/` intermediates, OS config, the telegram-bot-api source tree,
binary and `/var/lib/telegram-bot-api` (binary rebuildable via
/root/botapi-build.sh; its data dir is re-downloadable Telegram state).
