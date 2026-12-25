#!/bin/bash
set -e

python manage.py wait_for_db
# Wait for migrations
python manage.py wait_for_migrations
# Turns of the assistant spend their time waiting for a model, so threads are enough. Run more
# containers to answer more people at once.
exec celery -A plane worker -l info -Q assistant -n "assistant@%h" --pool threads --concurrency "${ASSISTANT_CONCURRENCY:-16}"
