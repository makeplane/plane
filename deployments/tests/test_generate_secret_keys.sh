#!/usr/bin/env bash
# Regression test: installers replace the placeholder keys on a fresh install. On an existing
# install they replace LIVE_SERVER_SECRET_KEY only.
# Run from the repo root: bash deployments/tests/test_generate_secret_keys.sh
fail=0
for script in deployments/cli/community/install.sh deployments/swarm/community/swarm.sh; do
    for mode in true false; do
        dir=$(mktemp -d)
        env="$dir/plane.env"
        printf 'SECRET_KEY=change-this-key-on-deployment\nLIVE_SERVER_SECRET_KEY=change-this-key-on-deployment\n' > "$env"
        (
            OS_NAME=$(uname)
            DOCKER_ENV_PATH="$env"
            FRESH_ENV=$mode
            # load only the helper functions, not the installer's top-level code
            eval "$(awk '/^function (getEnvValue|updateEnvFile|generateSecretKeys)\(/{p=1} p{print} /^}/{p=0}' "$script")"
            type generateSecretKeys >/dev/null 2>&1 || exit 2
            generateSecretKeys
        )
        rc=$?
        s=$(grep '^SECRET_KEY=' "$env" | cut -d= -f2)
        l=$(grep '^LIVE_SERVER_SECRET_KEY=' "$env" | cut -d= -f2)
        if [ "$mode" == true ] && { [ $rc -ne 0 ] || [ "$s" == change-this-key-on-deployment ] || [ "$l" == change-this-key-on-deployment ] || [ "$s" == "$l" ] || [ ${#s} -lt 32 ]; }; then
            echo "FAIL $script: fresh install kept placeholder/weak keys"
            fail=1
        fi
        if [ "$mode" == false ] && { [ $rc -ne 0 ] || [ "$s" != change-this-key-on-deployment ] || [ "$l" == change-this-key-on-deployment ] || [ ${#l} -lt 32 ]; }; then
            echo "FAIL $script: existing install rotated SECRET_KEY, kept the live placeholder, or errored"
            fail=1
        fi
        rm -rf "$dir"
    done
done
[ $fail -eq 0 ] && echo OK
exit $fail
