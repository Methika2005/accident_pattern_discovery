# Builds the dashboard and serves it together with the API from one container.
#   docker build -t accident-pattern-discovery .
#   docker run --rm -p 8000:8000 accident-pattern-discovery   ->  http://localhost:8000

# ---- 1. build the React frontend -------------------------------------------
FROM node:25-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Flask API + built frontend -------------------------------------------
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=frontend /app/frontend/dist frontend/dist
RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
# One worker with threads: the dataset is held in memory once, which matters on
# small free-tier instances. Mining can take several seconds at low support.
CMD ["sh", "-c", "exec gunicorn --chdir backend --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 120 'app:create_app()'"]
