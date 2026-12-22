#!/usr/bin/env bash
# Regression test: an upgrade that keeps the old TRUSTED_PROXIES default says so, changes nothing and does not stop.
# Runs the real installers with docker, curl, sleep and clear stubbed.
# Run from the repo root: bash deployments/tests/test_trusted_proxies_notice.sh
repo=$PWD
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/bin"
cat > "$tmp/bin/curl" <<'EOF'
#!/usr/bin/env bash
case "$*" in
    *releases/latest*) echo '"tag_name": "v99.0.0"' ;;
    *variables.env*) cat "$TEMPLATE"; printf 'HTTPSTATUS:200' ;;
    *) printf 'services: {}\nHTTPSTATUS:200' ;;
esac
EOF
cat > "$tmp/bin/docker" <<'EOF'
#!/usr/bin/env bash
case "$*" in
    "manifest inspect"*) printf '"architecture": "amd64"\n"architecture": "arm64"\n' ;;
    "service ls"*_api*-q) echo api ;;
esac
EOF
printf '#!/bin/sh\n' | tee "$tmp/bin/sleep" > "$tmp/bin/clear"
chmod +x "$tmp"/bin/*
ln -s docker "$tmp/bin/docker-compose"
export PATH="$tmp/bin:$PATH"

# check <notice|silent> <script> <action> <TRUSTED_PROXIES line in the existing plane.env, or "fresh">
check() {
    local expected=$1 script=$2 action=$3 line=$4 dir env out rc kept
    local name="$script $action [$line]"
    dir=$(mktemp -d "$tmp/run.XXXXXX")
    env="$dir/plane-app/plane.env"
    if [ "$line" != fresh ]; then
        mkdir "$dir/plane-app"
        printf 'APP_RELEASE=stable\nSTACK_NAME=plane\n%s\n' "$line" > "$env"
    fi
    # one answer only: a second prompt would read end-of-file
    out=$(cd "$dir" && echo y | bash "$repo/$script" "$action" 2>&1)
    rc=$?
    kept=$(grep '^TRUSTED_PROXIES=' "$env")
    if [ $rc -ne 0 ] || ! grep -q '^APP_RELEASE=v99.0.0$' "$env"; then
        echo "FAIL $name: did not finish (exit $rc)"
    fi
    if [[ "$line" == TRUSTED_PROXIES=?* ]] && [ "$kept" != "$line" ]; then
        echo "FAIL $name: value changed to [$kept]"
    fi
    if [ "$expected" == notice ]; then
        if [ "$(grep -c 'NOTICE: TRUSTED_PROXIES' <<< "$out")" != 1 ] || [[ "$out" != *"$env"* ]] ||
            [[ "$out" != *TRUSTED_PROXIES=private_ranges* ]] || [[ "$out" != *"load balancer or CDN"* ]]; then
            echo "FAIL $name: notice missing or incomplete"
        fi
    elif [[ "$out" == *TRUSTED_PROXIES* ]]; then
        echo "FAIL $name: unexpected notice"
    fi
}

cli=deployments/cli/community/install.sh
swarm=deployments/swarm/community/swarm.sh
failures=$(
    export TEMPLATE="$repo/deployments/cli/community/variables.env"
    for script in $cli $swarm; do
        check notice $script upgrade 'TRUSTED_PROXIES=0.0.0.0/0' &
        check notice $script upgrade 'TRUSTED_PROXIES="0.0.0.0/0"' &
        check notice $script upgrade 'TRUSTED_PROXIES=0.0.0.0/0 ' &
        check notice $script upgrade 'TRUSTED_PROXIES=0.0.0.0/0 # all' &
        check notice $script upgrade 'TRUSTED_PROXIES="0.0.0.0/0"  # all' &
        check silent $script upgrade 'TRUSTED_PROXIES=private_ranges' &
        check silent $script upgrade 'TRUSTED_PROXIES="private_ranges 203.0.113.0/24"' &
        check silent $script upgrade 'TRUSTED_PROXIES=10.0.0.0/8' &
        check silent $script upgrade 'TRUSTED_PROXIES=10.0.0.0/8 # was 0.0.0.0/0' &
        check silent $script upgrade 'TRUSTED_PROXIES="0.0.0.0/0 ::/0"' &
        check silent $script upgrade 'TRUSTED_PROXIES=' &
        check silent $script upgrade '' &
    done
    # installing over an existing plane.env keeps its values too
    check notice $cli install 'TRUSTED_PROXIES=0.0.0.0/0' &

    # a new install of an earlier release gets that release's default: nothing was kept
    printf 'APP_RELEASE=stable\nTRUSTED_PROXIES=0.0.0.0/0\n' > "$tmp/old.env"
    export TEMPLATE="$tmp/old.env"
    check silent $cli install fresh &
    check silent $swarm deploy fresh &
    wait
)
if [ -n "$failures" ]; then
    echo "$failures"
    exit 1
fi
echo OK
