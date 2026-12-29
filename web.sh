#!/bin/sh

if [ "$FLASK_ENV" = "development" ]; then
  export FLASK_APP=api/app.py
  export FLASK_DEBUG=1
  flask run --host '0.0.0.0' --port 5000
else
  # Each worker is a full copy of the app (about 90 MB). Four of them sat just
  # under the pod's 512Mi limit and kept getting OOM-killed, so use threads.
  gunicorn api.app:app -b 0.0.0.0:5000 -w 2 --threads 4
fi