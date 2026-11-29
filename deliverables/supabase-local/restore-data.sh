#!/usr/bin/env bash
set -euo pipefail
package_dir=$(cd "$(dirname "$0")" && pwd)
: "${LOCAL_DATABASE_URL:?Set LOCAL_DATABASE_URL to the local Supabase PostgreSQL connection string}"
test -f "$package_dir/data.dump"
# Run against a fresh application schema. Duplicates cause rollback, not replacement.
pg_restore --dbname="$LOCAL_DATABASE_URL" --no-owner --no-privileges \
  --single-transaction --exit-on-error "$package_dir/data.dump"
