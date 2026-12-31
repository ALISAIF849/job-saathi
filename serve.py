"""Run the whole of Job Saathi as one service: the backend privately, the site on $PORT.

Used by the Dockerfile for single-service hosting (Render, Railway, Fly, Hugging Face Spaces).
The backend listens only inside the container, so it cannot be reached from the internet.
"""

import os
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = os.environ.get("PORT", "8507")
BACKEND_PORT = os.environ.get("BACKEND_PORT", "8001")

env = dict(os.environ)
if not env.get("INTERNAL_API_KEY"):
    env["INTERNAL_API_KEY"] = secrets.token_urlsafe(48)  # both halves start from here, so a fresh one each boot is fine
env["BACKEND_URL"] = f"http://127.0.0.1:{BACKEND_PORT}"

backend = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", BACKEND_PORT],
    cwd=ROOT / "backend", env=env)
frontend = subprocess.Popen(
    [sys.executable, "-m", "streamlit", "run", "streamlit_app.py", "--server.port", PORT,
     "--server.address", "0.0.0.0", "--server.headless", "true"],
    cwd=ROOT / "frontend", env=env)


def stop(*_):
    for process in (frontend, backend):
        if process.poll() is None:
            process.terminate()


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)

# If either half stops, stop the other and exit so the host restarts the service.
while backend.poll() is None and frontend.poll() is None:
    time.sleep(1)
stop()
for process in (frontend, backend):
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
sys.exit(backend.returncode or frontend.returncode or 0)
