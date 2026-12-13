# Recovery: backup and restore

What is backed up, how to prove a backup restores, and what the owner does. Local tooling
is implemented (`scripts/backup.ps1`, `scripts/restore.ps1`); the production part is a
**design only**: the cloud provider is not chosen yet (owner decision, deferred).

## Targets (proposal, for now)

| | Target | Met locally by |
|---|---|---|
| **RPO** (data you may lose) | 24 hours | one scheduled backup a day |
| **RTO** (time to be back) | 4 hours | `infra.ps1 up` + `restore.ps1 -Target live`; minutes at today's size, the rest is for finding the disk and the key |

## What is backed up, what is rebuilt

One Postgres server holds several databases; SeaweedFS holds the files.

| Store | Local size (2026-12-13, demo data) | Decision | Why |
|---|---|---|---|
| App database (`POSTGRES_DB`, `balady`) | 11 MB | **Backed up** (`pg_dump -Fc`) | Assets, cases, tasks, users and roles, `audit_log`: the system of record |
| Keycloak database (`keycloak`) | 14 MB | **Backed up** (`pg_dump -Fc`) | Accounts, credentials, MFA; without it nobody signs in and `sub` no longer matches the platform users |
| S3 bucket `documents` (`S3_BUCKET`) | 217 objects, 147 KB | **Backed up** (one tar) | License documents, proof uploads, robot screenshots |
| Temporal (`temporal`, `temporal_visibility`) | 12 + 16 MB | **Rebuilt** | The case state is in the app database. The relay starts the workflow of a case with signal-with-start and signals every running case once when the worker starts (`workflows/relay.py`), so after a restore the worker recreates the runs from the restored rows. A step that was in flight is asked again |
| Langfuse (`langfuse` DB, `langfuse` bucket, ClickHouse, Redis) | 14 MB + 1 MB + 300 MB | **Rebuilt** (lost) | LLM traces for debugging, optional profile; what the agent did on a case is in `agent_steps` in the app database |
| Mailpit | - | **Rebuilt** | Local test inbox |
| Demo data | - | **Rebuilt** | `python cli.py demo-seed` (skill `demo-setup`) |
| `.env`, the backup private key | - | **Owner keeps them** | Secrets: never in a backup folder, never in git. `infra.ps1 up` can generate new local secrets, but a restored Keycloak expects its old client secrets: keep a copy of `.env` in the password manager |

To verify at the first drill: after a live restore, start the worker and confirm that an
open case continues (the Temporal claim above is from the code, not yet from a drill).

## A backup

`powershell -File scripts/backup.ps1` (or `scripts/infra.ps1 backup`):

- Runs **online**: nothing is stopped. `pg_dump` runs inside the Postgres container, so
  Windows needs no Postgres client; each dump is a consistent snapshot.
- Writes a new folder `bw-<UTC timestamp>` under `BACKUP_DIR` (default
  `%USERPROFILE%\BaladyWatchBackups`). A `BACKUP_DIR` inside the repository is refused.
- Files: `db-<name>.dump.age`, `s3-<bucket>.tar.age`, `manifest.json` (SHA-256 and size of
  every file, row count of every table, the Alembic revision, tool versions) and
  `backup.log`. Names, manifest and log carry no secret, no object name and no row data.
- Checks the finished folder against its manifest, then deletes backup folders older than
  `BACKUP_RETENTION_DAYS` (default 14): only folders this script made (name and marker
  file), never the newest complete backup, never anything else in the folder.
- Exit code 0 only for a complete, verified backup. On a failure the message says why, the
  folder keeps `backup.log` and a `FAILED` note, and no partial dump stays on disk.

- Records the manifest's SHA-256 in `ledger.txt` in the backup root (see "Trust" below),
  and deletes the data files of any earlier run that never finished.

Measured on 2026-12-13 (local stack, demo data): 10 s, 756 KB for both databases (834 +
1,682 rows) and 218 objects.

## Encryption

Backups hold personal data (PDPL) and are always encrypted; the script refuses to write one
otherwise. Tool: **age** (owner decision 2026-12-13, compared with 7-Zip AES-256 in
`docs/DECISIONS.md`). Install once: `winget install --id FiloSottile.age -e`.

age uses a key pair:

- The **public key** encrypts. It is in `%USERPROFILE%\.balady-watch\backup-recipients.txt`
  (or `BACKUP_AGE_RECIPIENTS`). It is not a secret: the PC and the scheduled task that make
  the daily backup hold nothing that can open a backup.
- The **private key** decrypts. `backup.ps1 -NewKey` writes it once to
  `%USERPROFILE%\.balady-watch\backup-identity.txt`. See "The private key" below.
  For a restore, set `BACKUP_AGE_IDENTITY` to its path for that terminal only.
- `-NewKey` never replaces an existing key. The key is a hybrid post-quantum key (age 1.4):
  restore with the same or a newer age.
- Each dump is in clear on disk only between `pg_dump` and its own encryption (seconds),
  inside the backup folder; a failed or interrupted run (Ctrl+C included) deletes it. A
  restore decrypts into a private folder in this PC's temp directory, never on the backup's
  disk, deletes it when it ends and fails loudly if it cannot.

## The private key (`backup-identity.txt`)

**The private key is the only way to open a backup. If it is lost, every backup made with
it is lost: there is no recovery, no reset and no second way in.** With the key and a
backup folder, anyone can read the data.

- Keep **two offline copies**: one in the password manager, one on a USB stick (not the
  disk that holds the backups). Check both when you run the monthly restore test.
- **Never** put it in git, a chat, an email or a cloud-synced folder (OneDrive, Google
  Drive, Dropbox), and never in a backup folder.
- The daily backup needs only the public key. **Before production the private key is
  removed from the backup machine** and kept only where restores happen; locally, remove
  it from the PC once both copies exist.
- `backup.ps1` looks for the key file in `%USERPROFILE%\.balady-watch` and at
  `BACKUP_AGE_IDENTITY`. If it finds one it prints a `WARNING` and writes it to
  `backup.log`; the backup still succeeds (exit code 0). The file is never opened.
- The key does not protect against losing the disk: **backups must also be copied to an
  external disk** (weekly step below), kept away from the PC.

## Trust: a backup folder is not signed

age keeps a backup secret; it does not prove who wrote it, and `manifest.json` is plain.
Someone who can write to the disk a backup is kept on could replace it. So:

- The **check** restore runs the dump as `bw_restore_check`, a role made for the run with
  no superuser, create-database or create-role rights, owning only the throwaway
  databases, and removed afterwards. A crafted dump cannot reach the live databases.
- The databases and the bucket a restore writes to come from **this environment's
  settings**; a manifest that names anything else is refused. A manifest that says "not
  encrypted" is refused too.
- `ledger.txt` (on the PC, in the backup root) holds the manifest hash of every backup
  this PC made. A copy whose manifest differs is refused; a backup the PC has no record of
  (another PC, or the PC was lost) is checked as usual, and `-Target live` shows a warning
  and the manifest hash before the typed confirmation. A **live** restore runs as the
  database owner: use a copy you trust (the disk kept under your control).
- Not done: signing the manifest (a second key to manage). Revisit with the production
  plan.

## Proving a backup restores

`powershell -File scripts/restore.ps1` (newest backup; `-From <folder>` for another):

1. Verifies every file against the manifest (size, SHA-256).
2. Restores each database into a **throwaway** database `<name>_restore_check`.
3. Compares every table's row count and the Alembic revision with the manifest, and the
   revision with this checkout's migration head.
4. Reads the object archive: count and bytes as recorded, plain objects only.
5. Starts the API against the restored app database: start-up checks pass, a protected
   route answers 401 without a token, the key tables load through the models.
6. Drops the throwaway databases and the work folder. The live data is never touched.

Result on 2026-12-13: `RESTORE CHECK PASSED`, 16 s (24 + 101 tables, row counts equal,
revision `0016_audit_outcome_request_id`, 218 objects, API smoke ok).

## Owner steps

**Once**
1. `winget install --id FiloSottile.age -e`
2. `powershell -File scripts/backup.ps1 -NewKey`, then make the two offline copies of the
   private key and remove it from the PC ("The private key" above). Until then every
   backup prints a warning.
3. Schedule the daily backup (Task Scheduler). In PowerShell, with the repository path:
   ```powershell
   schtasks /Create /TN "Balady Watch backup" /SC DAILY /ST 02:00 /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\path\to\balady-watch\scripts\backup.ps1"
   ```
   Then in Task Scheduler open the task: General → "Run only when user is logged on"
   (Docker Desktop runs in your session); Settings → tick "Run task as soon as possible
   after a scheduled start is missed"; Conditions → untick "Start the task only if the
   computer is on AC power" on a laptop. The stack must be running at that hour.
4. Check it the next morning: `schtasks /Query /TN "Balady Watch backup" /V /FO LIST`
   shows `Last Result: 0`, and the newest `bw-...` folder has a `manifest.json`. Any other
   result: read `backup.log` in that folder.

**Weekly**: copy `%USERPROFILE%\BaladyWatchBackups` to the external disk
(`robocopy "$env:USERPROFILE\BaladyWatchBackups" E:\BaladyWatchBackups /E`), and keep the
disk somewhere else than the PC. The files are encrypted; the key is not on that disk.

**Monthly restore test** (15 minutes): plug in the key, then
```powershell
$env:BACKUP_AGE_IDENTITY = "E:\keys\backup-identity.txt"
powershell -File scripts/restore.ps1
```
Expect `RESTORE CHECK PASSED`. Once a quarter run it from the external disk's copy
(`-From E:\BaladyWatchBackups\bw-...`). Write the date and the result in the PR or the
handoff notes; a failed check is an incident, not a note.

**A real restore** (data lost): `scripts/infra.ps1 up` on the machine, stop the API and the
worker, `docker compose -f infra/docker-compose.yml stop keycloak temporal`, then
`powershell -File scripts/restore.ps1 -Target live -From <folder>`. It runs every check
above first, lists what it will replace, asks you to type a phrase, replaces the two
databases and uploads the objects
(objects that exist only in the bucket are left). Then `infra.ps1 up`, start the API and
the worker. `-Target live` is refused when `APP_ENV=production` and without a terminal.

## Production plan (design only)

Provider-agnostic; it becomes a runbook when the owner picks the provider.

- **Database**: managed PostgreSQL with point-in-time recovery (continuous WAL archiving),
  RPO ≤ 5 minutes, automated daily snapshots kept 35 days, plus a monthly logical dump
  (`pg_dump -Fc`, this tooling in `client` mode) kept 12 months as a provider-independent
  copy. App and Keycloak databases both.
- **Objects**: bucket versioning and object lock on `documents`, replication to a second
  bucket in another zone.
- **Residency**: every copy, snapshot, replica and key stays **inside KSA** (PDPL); a
  provider without an in-Kingdom region for backups is not acceptable. No copy on staff
  laptops.
- **Encryption**: provider encryption at rest with a customer-managed key, and the logical
  dumps encrypted with age before they leave the database network; the age private key is
  split between the owner and one other person, in a secrets manager, not on the servers.
- **Access**: a backup role that can write but not read or delete backups; restore rights
  for two named people, with MFA; every access to a backup logged and reviewed; the app's
  own database role has no rights on backups (rule 4).
- **Retention**: PITR 7 days, daily 35 days, monthly 12 months; then deleted, and deletion
  requests under PDPL are replayed after a restore from the audit log of deletions.
- **Drills**: monthly automated restore-check into a throwaway database (this script, in
  CI or a scheduled job) with an alert on failure; a full restore drill every quarter,
  timed against the RTO, with the result recorded.
- **Open for the owner**: provider and region, the final RPO/RTO with the customer, who the
  second key holder is.

## Limits today

- One PC: the backup folder is on the same disk as the data until the weekly copy.
- The live restore is tested by the integration test on a test database, not yet by a
  drill on a full local stack; the Temporal rebuild is not yet drilled.
- Losing the private key loses every backup; only the owner's two offline copies protect
  against that.
- `.env` and the private key are the owner's to keep; losing both `.env` and Keycloak's
  client secrets means reconfiguring Keycloak clients after a restore.
