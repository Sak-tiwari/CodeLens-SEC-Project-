"""Vercel entrypoint: Vercel serves the Flask instance named `app` found in app.py.

Locally keep using `python -m backend.app`. See docs/vercel_deployment.md.
"""
from backend.app import create_app

app = create_app(seed_if_empty=True)
