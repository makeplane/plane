#!/bin/bash
set -e

python manage.py wait_for_db
# Wait for migrations
python manage.py wait_for_migrations
# Run the processes
# Also takes the assistant's turns, so they run where no dedicated assistant worker is deployed.
celery -A plane worker -l info -Q "${CELERY_QUEUES:-celery,assistant}"