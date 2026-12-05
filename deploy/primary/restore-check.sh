#!/usr/bin/env bash
# Prove a backup restores: decrypt it, restore into an EMPTY throwaway container, then
# FAIL unless everything matches what backup.sh recorded at backup time:
#   - archive hashes (MANIFEST.sha256), schema head and row counts (COUNTS);
#   - every restored file, byte for byte (FILES.sha256);
#   - every file the database points to exists, with the size and hash the database holds.
# Never touches the running stack's volumes.
#
#   ./restore-check.sh backups/ezo-<stamp>.tar.age /path/to/owner-age-identity.txt
set -euo pipefail
ARCHIVE="${1:?backup archive}"; IDENTITY="${2:?owner age identity file}"
NAME="ezo-restore-check-$$"; WORK="$(mktemp -d)"; PW="$(python3 -c 'import secrets;print(secrets.token_hex(16))')"
trap 'docker rm -f "$NAME" >/dev/null 2>&1; rm -rf "$WORK"' EXIT
fail() { echo "RESTORE CHECK FAILED: $*" >&2; exit 1; }

age -d -i "$IDENTITY" "$ARCHIVE" | tar -C "$WORK" -xf -
( cd "$WORK" && sha256sum --check --strict --quiet <(grep -v '^created=' MANIFEST.sha256) ) \
  || fail "the archive does not match its manifest"
[ -f "$WORK/FILES.sha256" ] && [ -f "$WORK/COUNTS" ] \
  || fail "this backup was made by an older backup.sh (no FILES.sha256/COUNTS): take a new one"

docker run -d --name "$NAME" -e POSTGRES_PASSWORD="$PW" -e POSTGRES_DB=ezo pgvector/pgvector:pg16@sha256:7b822b0aac60967beb1ea5e576b8602c94c300a157d187f385ae3e0da199b90a >/dev/null
for _ in $(seq 1 60); do docker exec "$NAME" pg_isready -U postgres -d ezo >/dev/null 2>&1 && break; sleep 2; done
sleep 3
# Same extension and app role that initdb/10-ezo-app-role.sh creates on a real host.
docker exec "$NAME" psql -U postgres -d ezo -qc "create extension if not exists vector; create role ezo_app nologin"
docker exec -i "$NAME" pg_restore -U postgres -d ezo --no-owner --exit-on-error < "$WORK/ezo.dump"
sql() { docker exec "$NAME" psql -U postgres -d ezo -Atc "$1"; }

# 1. Schema head and row counts are exactly those of the backup moment.
expected_head="$(sed -n 's/^created=.* alembic_head=//p' "$WORK/MANIFEST.sha256")"
restored_head="$(sql 'select version_num from alembic_version')"
[ "$restored_head" = "$expected_head" ] \
  || fail "alembic head $restored_head, expected $expected_head"
sql "select 'artifacts='||count(*) from artifacts union all select 'users='||count(*) from users
     union all select 'artifact_versions='||count(*) from artifact_versions
     union all select 'knowledge_documents='||count(*) from knowledge_documents" > "$WORK/COUNTS.restored"
diff -u "$WORK/COUNTS" "$WORK/COUNTS.restored" || fail "row counts differ from the backup"

# 2. Every file comes back byte for byte.
mkdir "$WORK/files" && tar -C "$WORK/files" -xf "$WORK/storage.tar"
( cd "$WORK/files" && sha256sum --check --strict --quiet "$WORK/FILES.sha256" ) \
  || fail "restored files differ from the backup"

# 3. Every file the database points to is there, with the size and hash it records.
sql "select 'artifact_versions', storage_key, content_hash, file_size from artifact_versions
     union all select 'knowledge_documents', storage_key, content_hash, null
       from knowledge_documents where storage_key is not null
     union all select 'organization_assets', storage_key, sha256, size_bytes from organization_assets
     union all select 'document_revisions', storage_key, null, null
       from document_revisions where storage_key is not null" > "$WORK/REFERENCES"
python3 -I - "$WORK/files" "$WORK/REFERENCES" <<'PY' || fail "the database and the files do not match"
import hashlib, pathlib, sys
root, refs = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2])
problems, checked = [], 0
for line in refs.read_text().splitlines():
    table, key, digest, size = (line.split("|") + ["", "", ""])[:4]
    path = (root / key).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        problems.append(f"{table}: missing {key}")
        continue
    data = path.read_bytes()
    if size and int(size) != len(data):
        problems.append(f"{table}: {key} is {len(data)} bytes, the database says {size}")
    if digest and hashlib.sha256(data).hexdigest() != digest:
        problems.append(f"{table}: {key} does not match its recorded sha256")
    checked += 1
for problem in problems[:50]:
    print(problem, file=sys.stderr)
if problems:
    sys.exit(f"{len(problems)} referenced file(s) are missing or changed")
print(f"referenced files verified: {checked}")
PY

echo "alembic head: $restored_head"; cat "$WORK/COUNTS"
echo "restored files: $(find "$WORK/files" -type f | wc -l)"
echo "RESTORE CHECK PASSED (database and files restored and verified in a throwaway container)"
