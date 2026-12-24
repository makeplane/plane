#!/usr/bin/env bash
# Regression test: a backup is readable only by the user who created it.
# Run from the repo root: bash deployments/tests/test_backup_permissions.sh
script=deployments/cli/community/install.sh
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT

# stub docker: "compose ps -q" prints a container id, "cp" writes a file into the destination
mkdir "$dir/bin"
cat > "$dir/bin/docker" <<'EOF'
#!/usr/bin/env bash
if [ "$1" == cp ]; then echo data > "${!#}/file"; else echo stub-id; fi
EOF
chmod +x "$dir/bin/docker"
touch "$dir/docker-compose.yaml"

(
    umask 022
    PATH="$dir/bin:$PATH"
    COMPOSE_CMD="docker compose"
    PLANE_INSTALL_DIR="$dir"
    DOCKER_FILE_PATH="$dir/docker-compose.yaml"
    # load only the helper functions, not the installer's top-level code
    eval "$(awk '/^function (backup_container_dir|backupData)\(/{p=1} p{print} /^}/{p=0}' "$script")"
    backupData
) > "$dir/log" 2>&1 || { echo "FAIL $script: backup errored"; cat "$dir/log"; exit 1; }

archives=$(find "$dir/backup" -type f -name '*.tar.gz' | wc -l)
open=$(find "$dir/backup" \( -perm -040 -o -perm -004 -o -perm -010 -o -perm -001 \))
if [ "$archives" -ne 4 ]; then
    echo "FAIL $script: expected 4 archives, found $archives"
    exit 1
fi
if [ -n "$open" ]; then
    echo "FAIL $script: backup is accessible to other users:"
    echo "$open"
    exit 1
fi
echo OK
