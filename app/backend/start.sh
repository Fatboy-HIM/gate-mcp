#!/bin/sh
# Railway start command: prepare the database, optionally load demo data, then serve.
set -e
python manage.py migrate --noinput
python manage.py createcachetable
if [ "$CEELEDGER_ALLOW_DEMO" = "1" ]; then python manage.py seed_demo; fi
exec gunicorn ceeledger.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 2 --access-logfile -
