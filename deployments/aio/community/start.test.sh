#!/bin/bash
# Tests for the plane.env helpers in start.sh.
#
# Run with: bash deployments/aio/community/start.test.sh
#
# start.sh only starts supervisord when it is executed, so sourcing it here
# defines the helpers and nothing else.
set -u

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck source=start.sh
source "$script_dir/start.sh"

failures=0
checks=0

check(){
    local name="$1" expected="$2" actual="$3"
    checks=$((checks + 1))
    if [ "$expected" = "$actual" ]; then
        printf 'ok %d - %s\n' "$checks" "$name"
    else
        printf 'not ok %d - %s\n  expected: %q\n  actual:   %q\n' "$checks" "$name" "$expected" "$actual"
        failures=$((failures + 1))
    fi
}

# Last record for a key, which is the one the container would export.
record(){
    grep "^$1=" plane.env | tail -n 1 | cut -d= -f2-
}

reset_env_file(){
    workdir=$(mktemp -d)
    cd "$workdir" || exit 1
    printf 'UNTOUCHED=value\n' > plane.env
}

cleanup(){
    cd / || true
    rm -rf "$workdir"
}

# An unset CORS_ALLOWED_ORIGINS keeps the hostname defaults.
reset_env_file
unset CORS_ALLOWED_ORIGINS
DOMAIN_NAME=plane.example.com
set_cors_allowed_origins
check 'unset CORS_ALLOWED_ORIGINS falls back to the hostname' \
    'http://plane.example.com,https://plane.example.com' "$(record CORS_ALLOWED_ORIGINS)"
cleanup

# An explicitly empty one is the operator's override and must be written.
reset_env_file
CORS_ALLOWED_ORIGINS=''
DOMAIN_NAME=plane.example.com
set_cors_allowed_origins
check 'explicitly empty CORS_ALLOWED_ORIGINS is preserved' '' "$(record CORS_ALLOWED_ORIGINS)"
check 'the empty override does not duplicate the key' '1' \
    "$(grep -c '^CORS_ALLOWED_ORIGINS=' plane.env)"
cleanup

# Spaces after the commas are written verbatim; word splitting here used to end
# the script before supervisord started.
reset_env_file
CORS_ALLOWED_ORIGINS='https://plane.example.com, https://app.example.com'
DOMAIN_NAME=plane.example.com
set_cors_allowed_origins
check 'origins with a space survive verbatim' \
    'https://plane.example.com, https://app.example.com' "$(record CORS_ALLOWED_ORIGINS)"
cleanup

# Without allow-empty an empty value leaves an existing record alone.
reset_env_file
printf 'CORS_ALLOWED_ORIGINS=https://kept.example.com\n' >> plane.env
update_env_value 'CORS_ALLOWED_ORIGINS' ''
check 'an empty value without allow-empty keeps the stored record' \
    'https://kept.example.com' "$(record CORS_ALLOWED_ORIGINS)"
cleanup

# With allow-empty it replaces the record.
reset_env_file
printf 'CORS_ALLOWED_ORIGINS=https://replaced.example.com\n' >> plane.env
update_env_value 'CORS_ALLOWED_ORIGINS' '' allow-empty
check 'an empty value with allow-empty replaces the stored record' \
    '' "$(record CORS_ALLOWED_ORIGINS)"
cleanup

# A key that is not in the file yet is appended.
reset_env_file
update_env_value 'CORS_ALLOWED_ORIGINS' 'https://new.example.com'
check 'a missing key is appended' 'https://new.example.com' "$(record CORS_ALLOWED_ORIGINS)"
cleanup

printf '\n%d checks, %d failures\n' "$checks" "$failures"
[ "$failures" -eq 0 ]
