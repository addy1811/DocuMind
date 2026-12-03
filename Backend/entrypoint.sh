#!/bin/sh
# Render mounts a fresh persistent disk owned by root, but the app runs as the unprivileged "appuser".
# So: start as root, make sure appuser owns the data folders, then hand over to appuser for good.
# (exec replaces this script, so uvicorn is PID 1 and receives shutdown signals normally.)
set -e

for dir in "$UPLOAD_FOLDER" "$CHROMA_DIR" "$AVATAR_FOLDER"; do
  [ -n "$dir" ] || continue
  mkdir -p "$dir"
  # only walk the whole tree when the owner is wrong (a big vector store makes a blanket chown slow)
  [ "$(stat -c %U "$dir")" = "appuser" ] || chown -R appuser:appuser "$dir"
done

exec setpriv --reuid=appuser --regid=appuser --init-groups "$@"