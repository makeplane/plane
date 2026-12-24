#!/bin/bash -e

print_header(){
    clear
    echo "------------------------------------------------"
    echo "Plane Community (All-In-One)"
    echo "------------------------------------------------"
    echo ""
    echo "You are required to pass below environment variables to the script"
    echo "    DOMAIN_NAME, DATABASE_URL, REDIS_URL, AMQP_URL"
    echo "    AWS_REGION, AWS_ACCESS_KEY_ID"
    echo "    AWS_SECRET_ACCESS_KEY, AWS_S3_BUCKET_NAME"
    echo ""
    echo "Other optional environment variables: "
    echo "    SITE_ADDRESS (default: ':80')"
    echo "    FILE_SIZE_LIMIT (default: 5242880)"
    echo "    APP_PROTOCOL (http or https)"
    echo "    CORS_ALLOWED_ORIGINS (default: http(s)://DOMAIN_NAME, comma-separated)"
    echo ""
    echo "Required secrets (no default, set a unique value for each):"
    echo "    SECRET_KEY, LIVE_SERVER_SECRET_KEY"
    echo ""
    echo ""
}

check_required_env(){
    echo "Checking required environment variables..."
    local keys=("DOMAIN_NAME" "DATABASE_URL" "REDIS_URL" "AMQP_URL" 
                "AWS_REGION" "AWS_ACCESS_KEY_ID" "AWS_SECRET_ACCESS_KEY" "AWS_S3_BUCKET_NAME")
    
    local missing_keys=()
    # Check if the environment variable is set and not empty
    for key in "${keys[@]}"; do
        if [ -z "${!key}" ]; then
            echo "  ❌  '$key' is not set or is empty"
            missing_keys+=("$key")
        fi
    done

    if [ ${#missing_keys[@]} -gt 0 ]; then
        echo ""
        exit 1
    fi
    # add checkmark
    echo "✅ Required environment variables are available"
    echo ""
}

update_env_value(){
    local key="$1"
    local value="$2"
    # Third argument: write an empty value over the stored record. Off by
    # default so an unset optional variable never blanks an operator's value.
    local allow_empty="${3:-}"

    # check if the file exists
    if [ ! -f "plane.env" ]; then
        echo "plane.env file not found"
        exit 1
    fi

    # check if the key exists and add it if it doesn't
    if ! grep -q "^$key=.*" plane.env; then
        echo "${key}=${value}" >> plane.env
        return 0
    fi

    # update the value when there is one, or when an empty override is allowed
    if [ -n "$key" ] && { [ -n "$value" ] || [ -n "$allow_empty" ]; }; then
        # awk reads key/value from the environment so the value is written verbatim
        UEV_KEY="$key" UEV_VAL="$value" awk '
            index($0, ENVIRON["UEV_KEY"] "=") == 1 { print ENVIRON["UEV_KEY"] "=" ENVIRON["UEV_VAL"]; next }
            { print }
        ' plane.env > plane.env.tmp && mv plane.env.tmp plane.env
        return 0
    fi

}

# Value from the environment, else from plane.env (variables.env), else empty.
resolved_value(){
    local key="$1"
    if [ -n "${!key}" ]; then
        printf '%s' "${!key}"
    else
        { grep -m1 "^$key=" plane.env || true; } | cut -d'=' -f2-
    fi
}

check_secrets(){
    echo "Checking required secrets..."
    local insecure_defaults=("60gp0byfz2dvffa45cxl20p1scy9xbpf6d8c5y0geejgkyp1b5"
                             "htbqvBJAgpm9bzvf3r4urJer0ENReatceh"
                             "change-this-key-on-deployment")
    local invalid_keys=()
    local key value default
    for key in "SECRET_KEY" "LIVE_SERVER_SECRET_KEY"; do
        value=$(resolved_value "$key")
        if [ -z "$value" ]; then
            echo "  ❌  '$key' is not set or is empty"
            invalid_keys+=("$key")
            continue
        fi
        for default in "${insecure_defaults[@]}"; do
            if [ "$value" = "$default" ]; then
                echo "  ❌  '$key' is set to a default/placeholder value"
                invalid_keys+=("$key")
                break
            fi
        done
    done

    if [ ${#invalid_keys[@]} -gt 0 ]; then
        echo ""
        echo "SECRET_KEY and LIVE_SERVER_SECRET_KEY must be set to unique, private values."
        echo "Set them in plane.env (variables.env) or pass them as environment variables,"
        echo "then start the container again."
        exit 1
    fi
    echo "✅ Required secrets are set"
    echo ""
}

check_pre_requisites(){
    check_required_env

    # check if the file exists
    if [ ! -f "plane.env" ]; then
        echo "plane.env file not found"
        exit 1
    fi
    check_secrets
    # add a new line to the end of the file
    echo "" >> plane.env
    echo "" >> plane.env
    echo "✅ Pre-requisites checked"
    echo ""
    
}

validate_domain_name() {
    local domain="$1"
    
    # Check if it's an IP address first
    if [[ "$domain" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        echo "IP"
        return 0
    fi
    
    # FQDN validation regex
    local fqdn_regex='^[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(\.[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*\.?$'
    
    if [[ "$domain" =~ $fqdn_regex ]]; then
        # Additional checks
        if [[ ${#domain} -le 253 ]] && [[ ! "$domain" =~ \.\. ]] && [[ ! "$domain" =~ ^- ]] && [[ ! "$domain" =~ -\. ]]; then
            echo "FQDN"
            return 0
        fi
    fi
    
    echo "INVALID"
    return 1
}

# Honor operator-supplied CORS_ALLOWED_ORIGINS. Overwriting it with DOMAIN_NAME on
# every boot made extra frontend origins, and an explicitly empty override, a
# no-op. An unset variable takes the hostname defaults; an empty one is kept as
# the operator's override, so it has to be written even when empty.
set_cors_allowed_origins(){
    if [ -z "${CORS_ALLOWED_ORIGINS+x}" ]; then
        update_env_value "CORS_ALLOWED_ORIGINS" "http://$DOMAIN_NAME,https://$DOMAIN_NAME"
    else
        update_env_value "CORS_ALLOWED_ORIGINS" "$CORS_ALLOWED_ORIGINS" allow-empty
    fi
}

update_env_file(){
    echo "Updating environment file..."
    # check if DOMAIN_NAME is valid IP address
    local domain_type=$(validate_domain_name "$DOMAIN_NAME")
    if [ "$domain_type" == "INVALID" ]; then
        echo "DOMAIN_NAME is not a valid FQDN or IP address"
        exit 1
    fi

    local app_protocol=${APP_PROTOCOL:-http}
    
    update_env_value "APP_PROTOCOL" "$app_protocol"
    update_env_value "DOMAIN_NAME" "$DOMAIN_NAME"
    update_env_value "APP_DOMAIN" "$DOMAIN_NAME"
    if [ -n "$SITE_ADDRESS" ]; then
        update_env_value "SITE_ADDRESS" "$SITE_ADDRESS"
    else
        update_env_value "SITE_ADDRESS" ":80"
    fi
    update_env_value "WEB_URL" "$app_protocol://$DOMAIN_NAME"
    set_cors_allowed_origins

    # update database url
    update_env_value "DATABASE_URL" "$DATABASE_URL"
    update_env_value "REDIS_URL" "$REDIS_URL"
    update_env_value "REDIS_SSL_CERT_REQS" "$REDIS_SSL_CERT_REQS"
    update_env_value "REDIS_SSL_CA_CERTS" "$REDIS_SSL_CA_CERTS"
    update_env_value "AMQP_URL" "$AMQP_URL"
    
    # update aws credentials
    update_env_value "AWS_REGION" "$AWS_REGION"
    update_env_value "AWS_ACCESS_KEY_ID" "$AWS_ACCESS_KEY_ID"
    update_env_value "AWS_SECRET_ACCESS_KEY" "$AWS_SECRET_ACCESS_KEY"
    update_env_value "AWS_S3_BUCKET_NAME" "$AWS_S3_BUCKET_NAME"
    update_env_value "AWS_S3_ENDPOINT_URL" "${AWS_S3_ENDPOINT_URL:-https://s3.${AWS_REGION}.amazonaws.com}"
    update_env_value "BUCKET_NAME" "$AWS_S3_BUCKET_NAME"
    update_env_value "USE_MINIO" "0"

    # Optional environment variables
    update_env_value "SECRET_KEY" "$SECRET_KEY"
    update_env_value "FILE_SIZE_LIMIT" "${FILE_SIZE_LIMIT:-5242880}"
    update_env_value "LIVE_SERVER_SECRET_KEY" "$LIVE_SERVER_SECRET_KEY"

    update_env_value "API_KEY_RATE_LIMIT" "${API_KEY_RATE_LIMIT:-60/minute}"

    echo "✅ Environment file updated"
    echo ""
}

main(){
    print_header
    check_pre_requisites
    update_env_file

    # load plane.env as exported variables
    # read line by line so values are exported verbatim (no word-splitting or quote stripping)
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            ""|\#*|"="*) continue ;;
            *=*) export "${line%%=*}=${line#*=}" ;;
        esac
    done < plane.env

    # Recreate log dirs at boot. A host bind of /app/logs replaces the
    # directories baked into the image, and supervisord refuses to start
    # if stdout_logfile's parent path is missing.
    mkdir -p /app/logs/access /app/logs/error

    exec /usr/local/bin/supervisord -c /etc/supervisor/conf.d/supervisor.conf
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi