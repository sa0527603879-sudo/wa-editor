# Backup metadata — wa-editor (VPS 77.216.130.96)

Status: restore-tested 2026-11-27. Two layers, neither is the Contabo
Auto Backup addon (not purchased):

1. **Drive backup (off-server)** — the files below. Ownership: as of
   2026-11-27 12:05 IST a dedicated backup-continuity agent owns the
   6-hourly refresh (handoff via main). The editor's build agent keeps
   its own 6h wake running in parallel until the new owner reports a
   verified first cycle, then disables only its duplicate cadence.
   Last Drive refresh: 2026-11-27 07:48 IST (4 parts, readback-verified;
   manifest md5 5b285b9cf8dbe1adda58ee9f6ec8b5df; 07:22 set restore-tested).

   Refresh protocol (ordering matters — a failed refresh must never destroy
   the previous known-good set):
   a. snapshot + split into parts of at most 24MiB (upload tool cap is 25MB;
      part count is dynamic, never assumed)
   b. write a manifest of part names + byte sizes + md5 of each part
   c. upload all parts + the manifest under a dated name prefix
   d. read back EVERY uploaded part from Drive and compare size + md5
      against the manifest
   e. only after every part verifies, trash the superseded dated set
      (including superseded standalone bundles/tarballs from earlier sets)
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

## Server access

SSH `root@77.216.130.96` port 22. Password auth is enabled; the current
password lives ONLY in the vault entry "Contabo VPS root password
(pending order, VPS 4 cart)" (rotated 2026-11-27 12:07 IST after a
transcript exposure — always re-read the vault, never reuse a remembered
value). Agents authenticate with their own SSH key installed in
`/root/.ssh/authorized_keys` where possible; never put the password in a
command, script or message.

## Drive folder

`1Iq3wJ1w_dUQ5LrEsn0fAFYGgJRuyNmTQ` (private, account sa0527603879@gmail.com)

## Contents (2026-11-27, 07:48 set)

| Drive file id | Name | What it is |
|---|---|---|
| 1lXRDak3APP8Nnv1t3zh2tiOph2_wzkYk | wa-editor-20261127-0749.bundle | git bundle at HEAD eb66276 (full history) |
| 1OlTJtauEPM0a02k4uPtkDpp1Aet7C2hn | wa-editor-state-20261127-0748.manifest.txt | part names + sizes + md5s |
| 1sh5Rm5UcakBziNgGcCzA98uAubArx08C | wa-editor-state-20261127-0748.tgz.part00 | state part 1 of 4 |
| 17SQ0qX5eEH-atC2ISxK5ipO08O2LtyJ0 | wa-editor-state-20261127-0748.tgz.part01 | part 2 of 4 |
| 1ux0uRO2ijOuZSii8t9fIKy7YjGx5bVHd | wa-editor-state-20261127-0748.tgz.part02 | part 3 of 4 |
| 13F3ZM02OdNJD09eEuoF8PbkfzGvQDA_j | wa-editor-state-20261127-0748.tgz.part03 | part 4 of 4 |

State archive = `/var/lib/wa-editor` (projects: sources, outputs, transcripts;
jobs; prefs incl. learned style templates; inbox; chat pairing state) with
rebuildable `*/work/` dirs excluded. 83,502,583 bytes reassembled (07:48 set).
Split because the Drive upload tool caps at 25MB.

## Restore procedure (verified 2026-11-27)

1. Download the bundle and the 4 parts from the Drive folder.
2. Verify per-part md5 against the manifest, then
   `cat wa-editor-state-*.tgz.part00 part01 part02 part03 > state.tgz`
   (must total exactly 83,502,583 bytes for the 07:48 set).
3. Code: `git clone wa-editor-*.bundle wa-editor && cd wa-editor && git checkout <HEAD>`
4. State: `tar -xzf state.tgz -C /var/lib`
5. Rebuild venv: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`
   (see deploy/setup.sh), restore `/etc/wa-editor.env` from the vault,
   rebuild telegram-bot-api via /root/botapi-build.sh (~50 min) if needed,
   `systemctl enable --now wa-editor telegram-bot-api`.

NOT in the backup (by design): `/etc/wa-editor.env` secrets (vault only),
venv, `*/work/` intermediates, OS config, the telegram-bot-api source tree,
binary and `/var/lib/telegram-bot-api` (binary rebuildable via
/root/botapi-build.sh; its data dir is re-downloadable Telegram state).
