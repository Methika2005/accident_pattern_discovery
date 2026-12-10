# Deployment

The app is deployed as **one web service**: Flask serves the API under `/api`
and the built React dashboard at `/`. Because both come from the same origin,
there is no CORS or API-URL configuration to get wrong.

```
browser ──► Flask (gunicorn) ──┬─ /api/*   mining API
                               └─ /*       built frontend (frontend/dist)
```

## 1. Try the production setup locally (no Docker)

```bash
# build the frontend
cd frontend
npm ci
npm run build
cd ..

# run the API + frontend with gunicorn (Linux/macOS)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
gunicorn --bind 127.0.0.1:8000 --workers 1 --threads 4 --timeout 120 "app:create_app()"
```

Open <http://127.0.0.1:8000>. On Windows, `gunicorn` does not run; use
`python app.py` (development server) or Docker/WSL instead.

## 2. Docker

```bash
docker build -t accident-pattern-discovery .
docker run --rm -p 8000:8000 accident-pattern-discovery
```

Open <http://localhost:8000>. The image builds the frontend in a Node stage and
runs gunicorn in a slim Python image as a non-root user. It listens on `$PORT`
(default 8000).

## 3. Render (free tier)

`render.yaml` in the repository root is a Render Blueprint.

1. Push the repository to GitHub.
2. In Render choose **New → Blueprint** and select the repository.
3. Render builds the Dockerfile and uses `/api/health` as the health check.
4. When it is live, open the `*.onrender.com` URL.

Things to know about Render's free tier (check their current
[free-tier docs](https://render.com/docs/free) before relying on them):

- The service **spins down after 15 minutes without traffic**, and the next
  request takes about a minute to wake it. The dashboard waits up to 90 seconds
  before showing an error, so the first visit after a pause is slow but works.
- Free services are intended for testing and hobby projects, not production.
- The dataset is part of the image, so nothing needs to be stored on disk.

Any other container host (Fly.io, Railway, Google Cloud Run, Azure Container
Apps, ...) works the same way: build the `Dockerfile`, expose `$PORT`, and use
`/api/health` for health checks.

## 4. Separate hosts (frontend on a static host, API elsewhere)

Only needed if you want, for example, the frontend on Netlify or Vercel and the
API on Render. Not recommended unless you have a reason: it adds two settings
that must agree.

1. Deploy the API (step 3). Set the environment variable
   `CORS_ORIGINS=https://your-frontend.example` on it.
2. Build the frontend with the API address:
   `VITE_API_BASE_URL=https://your-api.onrender.com npm run build` and upload
   `frontend/dist`. The address is baked in at build time.

## Environment variables

| Variable | Used by | Meaning |
|---|---|---|
| `PORT` | `python app.py`, Docker image | Port to listen on (default 5000 / 8000). Hosts set this automatically. |
| `FLASK_DEBUG` | `python app.py` | `1` enables the Werkzeug debugger and reloader. **Never set it on a public host.** |
| `CORS_ORIGINS` | backend | Comma-separated origins allowed to call `/api` from another site; `*` allows all. Default: the Vite dev server (`localhost:5173`). Unneeded when Flask serves the frontend. |
| `FRONTEND_DIST` | backend | Folder with the built frontend. Default: `frontend/dist`. |
| `VITE_API_BASE_URL` | frontend **build** | API address if it is on a different host. Default: same origin. |

## Operations notes

- **Memory:** one gunicorn worker holds the dataset in memory and uses roughly
  170 MB in testing, so it fits small instances.
- **Speed:** a mining request takes about 1 to 6 seconds at low support. Results are cached in
  memory per parameter set, so repeating a request returns immediately. The
  cache is cleared when the process restarts.
- **Health:** `GET /api/health` returns `200` when the dataset loaded and `503`
  otherwise.
- **Request limits:** request bodies over 64 KB are rejected, and the API
  returns at most 500 rules per request (the best by lift).
