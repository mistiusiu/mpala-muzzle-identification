"""
Gunicorn settings for the image (read from /app, so the CMD only names the app).

One worker with several threads: each worker holds its own copy of the two ONNX networks
(about 140 MB of weights), and ONNX Runtime sessions are safe to call from many threads, so
threads add concurrency without adding copies. Raise WEB_CONCURRENCY only with the RAM for it.
"""

import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
worker_class = "gthread"

# A 24 MP photograph takes about a second on one CPU core; an enrolment of five, several.
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "120"))
graceful_timeout = int(os.environ.get("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = int(os.environ.get("GUNICORN_KEEPALIVE", "5"))

accesslog = os.environ.get("GUNICORN_ACCESS_LOG", "-")
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
forwarded_allow_ips = os.environ.get("FORWARDED_ALLOW_IPS", "*")
# Gunicorn 27's control socket defaults to the working directory (/app), which is read-only for
# the app user, and nothing here uses it.
control_socket_disable = True


def post_worker_init(worker):
    """Load the networks before the first request, so the first visitor does not wait for it."""
    from muzzles.runtime import EngineUnavailable, get_engine

    try:
        get_engine()
    except EngineUnavailable as e:
        worker.log.error("muzzle engine not loaded: %s", e)
