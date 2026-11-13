#!/bin/sh
set -eu

alembic upgrade head
exec uvicorn ra_api.main:app --app-dir /app/src --host 0.0.0.0 --port 8000 --proxy-headers
