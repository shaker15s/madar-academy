#!/usr/bin/env bash
# Render build step: install, compile translations, collect static files,
# migrate the database and (re)seed the demo catalogue. Safe to run on every deploy.
set -o errexit

pip install -r requirements.txt
python manage.py compiletranslations
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_demo
