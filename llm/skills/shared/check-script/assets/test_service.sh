# shellcheck shell=bash
# Provide the server a check's tests use. check.sh sources it, then calls
# run_service_step before its tests.
#
# Template, written for PostgreSQL. For another server, change the settings block,
# the docker run arguments and service_is_ready. Rename the TEST_SERVICE_ variables
# to the project's prefix, such as MYAPP_TEST_POSTGRES_URL, and remove this
# paragraph.
#
# provide_test_service uses the server TEST_SERVICE_URL names when it is set.
# Otherwise it starts one throwaway container for the whole check, which every
# test worker shares, and removes it when the shell exits. That container listens
# only on 127.0.0.1, on a port Docker chooses, behind a password made for this
# check alone. Without a URL or a working Docker, it fails and says how to provide
# a server.
#
# When the build folder exists, the image is built from it and tagged by a hash of
# its contents, so a change there builds a new image and an unchanged folder
# reuses the last build. TEST_SERVICE_IMAGE names another image instead, which is
# never built. TEST_SERVICE_READY_SECONDS sets how long the server may take to
# start.

# ---- settings ---------------------------------------------------------------
SERVICE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
readonly SERVICE_ROOT
# A folder with a Dockerfile, or an empty string to use SERVICE_DEFAULT_IMAGE.
readonly SERVICE_BUILD_CONTEXT="$SERVICE_ROOT/docker/postgres"
readonly SERVICE_DEFAULT_IMAGE="postgres:16"
readonly SERVICE_IMAGE_NAME="myproject-test-postgres"
readonly SERVICE_PORT=5432
readonly SERVICE_USER="test"
# Test data is never kept, so the server skips the writes that make data survive
# a crash.
SERVICE_SETTINGS=(-c fsync=off -c synchronous_commit=off -c full_page_writes=off)
readonly SERVICE_SETTINGS
# -----------------------------------------------------------------------------

test_service_container=""
test_service_image=""

provide_test_service() {
    if [[ -n "${TEST_SERVICE_URL:-}" ]]; then
        echo "using the server TEST_SERVICE_URL names"
        return 0
    fi
    if ! docker info >/dev/null 2>&1; then
        echo "TEST_SERVICE_URL is not set, and Docker is not available to start a server."
        echo "Start Docker, or set TEST_SERVICE_URL to the URL of a server tests may use."
        return 1
    fi
    choose_service_image || return 1
    start_service_container
}

# choose_service_image sets test_service_image, building it if it is missing.
choose_service_image() {
    if [[ -n "${TEST_SERVICE_IMAGE:-}" ]]; then
        test_service_image="$TEST_SERVICE_IMAGE"
        return 0
    fi
    if [[ -z "$SERVICE_BUILD_CONTEXT" || ! -d "$SERVICE_BUILD_CONTEXT" ]]; then
        test_service_image="$SERVICE_DEFAULT_IMAGE"
        return 0
    fi
    test_service_image="$SERVICE_IMAGE_NAME:$(service_context_hash)"
    if docker image inspect "$test_service_image" >/dev/null 2>&1; then
        echo "reusing $test_service_image, built from the current build folder"
        return 0
    fi
    echo "building $test_service_image from $SERVICE_BUILD_CONTEXT"
    docker build --tag "$test_service_image" "$SERVICE_BUILD_CONTEXT" || {
        echo "Docker could not build $test_service_image from $SERVICE_BUILD_CONTEXT."
        return 1
    }
}

# The hash only names a build for reuse, so git's object hash is enough. It covers
# each file's path within the folder and its bytes.
service_context_hash() {
    local path digest
    digest="$(
        cd "$SERVICE_BUILD_CONTEXT" || exit 1
        find . -type f | LC_ALL=C sort | while IFS= read -r path; do
            printf '%s\0' "$path"
            cat "$path"
            printf '\0'
        done | git hash-object --stdin
    )"
    echo "${digest:0:12}"
}

start_service_container() {
    local password port
    password="$(od -An -tx1 -N16 /dev/urandom | tr -d ' \n')"
    # No --rm, so a server that dies at start keeps its logs for the report. The
    # exit trap removes the container either way.
    test_service_container="$(docker run --detach \
        --name "$SERVICE_IMAGE_NAME-check-$$-$RANDOM" \
        --env "POSTGRES_USER=$SERVICE_USER" --env "POSTGRES_PASSWORD=$password" \
        --env POSTGRES_DB=postgres --publish "127.0.0.1::$SERVICE_PORT" \
        --tmpfs /var/lib/postgresql/data "$test_service_image" postgres "${SERVICE_SETTINGS[@]}")" || {
        echo "Docker could not start $test_service_image."
        return 1
    }
    trap remove_service_container EXIT
    port="$(docker port "$test_service_container" "$SERVICE_PORT/tcp" 2>/dev/null | head -n 1)"
    port="${port##*:}"
    if [[ ! "$port" =~ ^[0-9]+$ ]]; then
        echo "Docker did not report the port $test_service_image listens on, so it may have stopped."
        report_service_logs
        return 1
    fi
    if ! wait_for_service; then
        report_service_logs
        return 1
    fi
    export TEST_SERVICE_URL="postgresql://$SERVICE_USER:$password@127.0.0.1:$port/postgres"
    echo "started $test_service_image on 127.0.0.1:$port, removed when the check ends"
}

# The postgres image's first start creates the database on a server that listens
# on no TCP port, then restarts it, so the server is ready once it answers over TCP.
service_is_ready() {
    docker exec "$test_service_container" pg_isready --quiet --host 127.0.0.1 \
        --username "$SERVICE_USER" --dbname postgres
}

wait_for_service() {
    local seconds="${TEST_SERVICE_READY_SECONDS:-60}"
    local waited
    for ((waited = 0; waited < seconds; waited++)); do
        service_is_ready && return 0
        sleep 1
    done
    echo "$test_service_image did not accept connections within $seconds seconds."
    return 1
}

report_service_logs() {
    echo "The server's last log lines:"
    docker logs --tail 20 "$test_service_container" 2>&1 | sed 's/^/  /'
}

remove_service_container() {
    if [[ -n "$test_service_container" ]]; then
        docker rm --force "$test_service_container" >/dev/null 2>&1
        test_service_container=""
    fi
}
