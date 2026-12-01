#!/usr/bin/env bash
# Exit immediately if any command fails
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py bootstrap_initial_admin
