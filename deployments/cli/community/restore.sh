#!/usr/bin/env bash

function print_header() {
clear

cat <<"EOF"
--------------------------------------------
 ____  _                          ///////// 
|  _ \| | __ _ _ __   ___         ///////// 
| |_) | |/ _` | '_ \ / _ \   /////    ///// 
|  __/| | (_| | | | |  __/   /////    ///// 
|_|   |_|\__,_|_| |_|\___|        ////      
                                  ////      
--------------------------------------------
Project management tool from the future
--------------------------------------------
EOF
}

function restoreSingleVolume() {
    selectedVolume=$1
    backupFolder=$2
    restoreFile=$3

    # A backup is readable only by the user who made it. With user namespace remapping Docker reads it as someone
    # else, so check before the volume is removed.
    if ! docker run --rm -e TAR_NAME="$restoreFile" -v "$backupFolder":/backup busybox sh -c 'test -r "/backup/${TAR_NAME}.tar.gz"'; then
        echo "Error: Docker cannot read ${restoreFile}.tar.gz in $backupFolder. Volume $selectedVolume was not changed."
        echo "Give the user that the Docker containers run as read access to the backup folder, then restore again."
        echo ""
        return 1
    fi

    docker volume rm "$selectedVolume" > /dev/null 2>&1
    
    if [ $? -ne 0 ]; then
        echo "Error: Failed to remove volume $selectedVolume"
        echo ""
        return 1
    fi

    docker volume create "$selectedVolume" > /dev/null 2>&1
    if [ $? -ne 0 ]; then
        echo "Error: Failed to create volume $selectedVolume"
        echo ""
        return 1
    fi

    docker run --rm \
        -e TAR_NAME="$restoreFile" \
        -v "$selectedVolume":"/vol" \
        -v "$backupFolder":/backup \
        busybox sh -c 'mkdir -p /restore && tar -xzf "/backup/${TAR_NAME}.tar.gz" -C /restore && mv /restore/${TAR_NAME}/* /vol'
    
    if [ $? -ne 0 ]; then
        echo "Error: Failed to restore volume ${selectedVolume} from ${restoreFile}.tar.gz"
        echo ""
        return 1
    fi
    echo ".....Successfully restored volume $selectedVolume from ${restoreFile}.tar.gz"
    echo ""
}

function restoreData() {
    print_header
    local BACKUP_FOLDER=${1:-$PWD}

    local dockerServiceStatus
    dockerServiceStatus=$($COMPOSE_CMD ls --filter name=plane-app --format=json | jq -r .[0].Status)
    local dockerServicePrefix
    dockerServicePrefix="running"

    if [[ $dockerServiceStatus == $dockerServicePrefix* ]]; then
        echo "Plane App is running. Please STOP the Plane App before restoring data."
        exit 1
    fi

    local volume_suffix
    volume_suffix="_pgdata|_redisdata|_uploads|_rabbitmq_data"
    local volumes
    volumes=$(docker volume ls -f "name=plane-app" --format "{{.Name}}" | grep -E "$volume_suffix")
    # Check if there are any matching volumes
    if [ -z "$volumes" ]; then
        echo ".....No volumes found starting with 'plane-app'"
        exit 1
    fi
    

    for BACKUP_FILE in $BACKUP_FOLDER/*.tar.gz; do
        if [ -e "$BACKUP_FILE" ]; then
            
            local restoreFileName
            restoreFileName=$(basename "$BACKUP_FILE")
            restoreFileName="${restoreFileName%.tar.gz}"

            local restoreVolName
            restoreVolName="plane-app_${restoreFileName}"
            echo "Found $BACKUP_FILE"

            local docVol
            docVol=$(docker volume ls -f "name=$restoreVolName" --format "{{.Name}}" | grep -E "$volume_suffix")

            if [ -z "$docVol" ]; then
                echo "Skipping: No volume found with name $restoreVolName"
            else
                echo ".....Restoring $docVol"
                restoreSingleVolume "$docVol" "$BACKUP_FOLDER" "$restoreFileName"
            fi
        else
            echo "No .tar.gz files found in the current directory."
            echo ""
            echo "Please provide the path to the backup file."
            echo ""
            echo "Usage: ./restore.sh /path/to/backup"
            exit 1
        fi
    done

    echo ""
    echo "Restore completed successfully."
    echo ""
}

function resolve_compose_cmd() {
    # Prefer the Docker Compose v2 plugin (`docker compose`) over standalone
    # `docker-compose`, since Linux distros often have legacy docker-compose v1
    # alongside modern Docker Engine.
    if command -v docker &> /dev/null && docker compose version &> /dev/null; then
        COMPOSE_CMD="docker compose"
        return 0
    fi

    # Accept standalone `docker-compose` only when it is Compose v2+.
    if command -v docker-compose &> /dev/null; then
        local compose_version
        compose_version=$(docker-compose version --short 2>/dev/null || docker-compose version 2>/dev/null || true)
        if [[ "$compose_version" =~ (^|[^0-9.])v?([2-9]|[1-9][0-9]+)\. ]]; then
            COMPOSE_CMD="docker-compose"
            return 0
        fi
        echo "Error: Legacy docker-compose v1 (${compose_version:-unknown}) is not supported. Please install Docker Compose v2 (docker-compose-plugin) so 'docker compose' is available." >&2
        exit 1
    fi

    echo "Error: Docker Compose v2 is required ('docker compose' not found). Please install Docker Compose v2 (docker-compose-plugin)." >&2
    exit 1
}

resolve_compose_cmd

restoreData "$@"