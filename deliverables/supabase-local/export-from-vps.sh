#!/usr/bin/env bash
set -euo pipefail
umask 077
output_dir=$(cd "$(dirname "$0")" && pwd)
remote_host="${1:-helloiam-studio}"
tables=(workspaces users posts collections research_reports qa_logs channel_parse_jobs channel_voice_reports channel_watches)
table_args=()
for table in "${tables[@]}"; do table_args+=("--table=public.$table"); done
# A single pg_dump provides a consistent snapshot across the application tables.
ssh -o BatchMode=yes -o ConnectTimeout=20 "$remote_host" \
  docker exec bnb-supabase-db pg_dump -U postgres -d postgres \
  --data-only --no-owner --no-privileges --format=custom "${table_args[@]}" \
  > "$output_dir/data.dump.partial"
mv "$output_dir/data.dump.partial" "$output_dir/data.dump"
echo "Saved data.dump"
# Images live on disk, outside PostgreSQL.
ssh -o BatchMode=yes "$remote_host" \
  docker exec bnb-links-worker-1 tar -C /app/data -czf - post-photos \
  > "$output_dir/post-photos.tar.gz.partial"
mv "$output_dir/post-photos.tar.gz.partial" "$output_dir/post-photos.tar.gz"
echo "Saved post-photos.tar.gz"
