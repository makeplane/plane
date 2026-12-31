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

run_backup() (
    umask 022
    PATH="$dir/bin:$PATH"
    COMPOSE_CMD="docker compose"
    PLANE_INSTALL_DIR="$dir"
    DOCKER_FILE_PATH="$dir/docker-compose.yaml"
    # every backup of this test falls in the same minute
    date() { echo 20260101-0000; }
    # load only the helper functions, not the installer's top-level code
    eval "$(awk '/^function (backup_container_dir|backupData)\(/{p=1} p{print} /^}/{p=0}' "$script")"
    backupData
) > "$dir/log" 2>&1

run_backup || { echo "FAIL $script: backup errored"; cat "$dir/log"; exit 1; }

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

# A second backup in the same minute gets no folder of its own, so it stops instead of writing into the first one
checksums() { cksum "$dir"/backup/*/*.tar.gz || { echo "FAIL $script: could not checksum the archives" >&2; exit 1; }; }
before=$(checksums) || exit 1
if run_backup; then
    echo "FAIL $script: a backup wrote into a folder that already existed"
    exit 1
fi
after=$(checksums) || exit 1
if [ "$before" != "$after" ]; then
    echo "FAIL $script: the earlier backup was changed"
    exit 1
fi

# A restore that cannot read the private archive, as with user namespace remapping, leaves the volume alone
cat > "$dir/bin/docker" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$dir/docker-calls"
[ "\$1" != run ]
EOF
(
    PATH="$dir/bin:$PATH"
    eval "$(awk '/^function restoreSingleVolume\(/{p=1} p{print} /^}/{p=0}' deployments/cli/community/restore.sh)"
    restoreSingleVolume plane-app_pgdata "$dir/backup/20260101-0000" pgdata
) > "$dir/log" 2>&1
if [ $? -eq 0 ] || grep -q "^volume" "$dir/docker-calls"; then
    echo "FAIL restore.sh: a volume was removed although its archive could not be read"
    cat "$dir/log" "$dir/docker-calls"
    exit 1
fi
echo OK
