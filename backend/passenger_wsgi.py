"""Phusion Passenger WSGI entry point for HakKerja AI FastAPI on cPanel."""

from __future__ import annotations

import os
import sys
import traceback

# Must be set before importing numpy/scipy/scikit-learn/pandas to avoid
# hitting CloudLinux LVE RLIMIT_NPROC on multi-core hosts (24+ OpenBLAS threads).
for _env_key, _env_val in (
    ("OPENBLAS_NUM_THREADS", "1"),
    ("OMP_NUM_THREADS", "1"),
    ("MKL_NUM_THREADS", "1"),
    ("NUMEXPR_NUM_THREADS", "1"),
    ("VECLIB_MAXIMUM_THREADS", "1"),
    ("BLIS_NUM_THREADS", "1"),
):
    os.environ.setdefault(_env_key, _env_val)

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from dotenv import load_dotenv

env_file = os.path.join(CURRENT_DIR, ".env")
if os.path.exists(env_file):
    load_dotenv(env_file, override=True)

_wsgi_app = None


def get_wsgi_app():
    global _wsgi_app
    if _wsgi_app is None:
        from a2wsgi import ASGIMiddleware
        from api.main import app as fastapi_app

        _wsgi_app = ASGIMiddleware(fastapi_app)
    return _wsgi_app


def application(environ, start_response):
    log_path = os.path.join(CURRENT_DIR, "request.log")
    try:
        script_name = environ.get("SCRIPT_NAME", "")
        path_info = environ.get("PATH_INFO", "")

        # When mounted under /api via PassengerBaseURI, preserve /api/... prefix for FastAPI routes
        if script_name and not path_info.startswith(script_name):
            environ["PATH_INFO"] = script_name.rstrip("/") + "/" + path_info.lstrip("/")
            environ["SCRIPT_NAME"] = ""

        app_instance = get_wsgi_app()
        return app_instance(environ, start_response)
    except Exception:
        error_trace = traceback.format_exc()
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"ERR: {error_trace}\n")
        except Exception:
            pass
        start_response("500 Internal Server Error", [("Content-Type", "application/json; charset=utf-8")])
        return [b'{"detail":"Internal server error while starting backend."}']

