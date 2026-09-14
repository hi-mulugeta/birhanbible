#!/usr/bin/env bash
set -e

# Wait for Postgres to accept connections
echo "? Waiting for Postgres..."
until python -c "
import os, sys, psycopg2
url = os.environ.get('DATABASE_URL', '')
# strip SQLAlchemy driver prefix
url = url.replace('postgresql+psycopg2://', 'postgresql://')
try:
    psycopg2.connect(url).close()
    sys.exit(0)
except Exception as e:
    sys.exit(1)
" ; do
    sleep 1
done
echo "? Postgres is up"

# Run migrations
echo "?? Applying migrations..."
alembic upgrade head
echo "? Migrations applied"

# Hand off to CMD
exec "$@"