# Job Saathi as one service: the site on $PORT, the backend private inside the container.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt backend-requirements.txt
COPY frontend/requirements-streamlit.txt frontend-requirements.txt
RUN pip install --no-cache-dir -r backend-requirements.txt -r frontend-requirements.txt

COPY serve.py .
COPY backend/ backend/
COPY frontend/ frontend/

# Unprivileged user. Uid 1000 is what Hugging Face Spaces expects; other hosts do not mind.
RUN useradd --create-home --uid 1000 app && mkdir -p /app/backend/data && chown -R app:app /app
USER app

EXPOSE 8507

CMD ["python", "serve.py"]
