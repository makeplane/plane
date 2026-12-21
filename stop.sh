#!/usr/bin/env bash
# Stop the Taskika backend and frontend processes started by start.sh.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$ROOT_DIR/.run"

kill_tree() {
  local pid="$1"
  local sig="$2"
  local child
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    kill_tree "$child" "$sig"
  done
  kill "-$sig" "$pid" 2>/dev/null || true
}

stopped=0
for pid_file in "$RUN_DIR"/*.pid; do
  [ -e "$pid_file" ] || continue
  pid="$(cat "$pid_file" 2>/dev/null || true)"
  name="$(basename "$pid_file" .pid)"
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    kill_tree "$pid" TERM
    for _ in $(seq 1 20); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.25
    done
    if kill -0 "$pid" 2>/dev/null; then
      kill_tree "$pid" KILL
    fi
    echo "Stopped $name (pid $pid)"
    stopped=1
  fi
  rm -f "$pid_file"
done

if [ "$stopped" -eq 0 ]; then
  echo "Nothing to stop (no running Taskika processes found)."
else
  echo "Taskika stopped."
fi
