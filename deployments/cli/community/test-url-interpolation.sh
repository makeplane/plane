#!/usr/bin/env bash
# Checks the api env resolves the same under `docker compose config` and `docker stack config` (Swarm).
# shortcut: config-only, checks the env the api gets, not the URL Django builds from it; needs docker on PATH
set -u
dir=$(cd "$(dirname "$0")" && pwd)
file=$dir/docker-compose.yml
fail=0

# expect <case> "<ENV=value ...>" "<KEY: value lines>"
expect() {
  local name=$1 env=$2 want=$3 tool out line
  for tool in compose swarm; do
    if [ $tool = compose ]; then cmd="docker compose -f $file config"; else cmd="docker stack config -c $file"; fi
    out=$(env -i PATH="$PATH" HOME="$HOME" $env $cmd 2>/dev/null | sed -E 's/^ *//; s/"//g')
    while IFS= read -r line; do
      grep -Fxq -- "$line" <<<"$out" || { echo "FAIL $name [$tool]: missing '$line'"; fail=1; }
    done <<<"$want"
  done
}

expect default "" "POSTGRES_HOST: plane-db
POSTGRES_PASSWORD: plane
RABBITMQ_HOST: plane-mq
RABBITMQ_USER: plane
RABBITMQ_PASSWORD: plane
RABBITMQ_VHOST: plane"

expect custom-passwords "POSTGRES_PASSWORD=s3cret RABBITMQ_PASSWORD=mq-pass" "POSTGRES_PASSWORD: s3cret
RABBITMQ_PASSWORD: mq-pass"

expect explicit-urls "DATABASE_URL=postgresql://dbu:dbp@ext-db:5432/x AMQP_URL=amqp://mqu:mqp@ext-mq:5672/v" "DATABASE_URL: postgresql://dbu:dbp@ext-db:5432/x
AMQP_URL: amqp://mqu:mqp@ext-mq:5672/v"

[ $fail = 0 ] && echo "PASS: api URL inputs resolve under compose and swarm"
exit $fail
