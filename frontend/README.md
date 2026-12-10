# Frontend

React 19 + Vite + Tailwind CSS + Plotly dashboard for the Accident Pattern Discovery project.
The project overview, setup steps and API are described in the [main README](../README.md).

## Requirements

Node.js **22.13 or newer** (see `.nvmrc`). `npm install` stops with a clear message on older versions.

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Dev server with hot reload. Requests to `/api` are proxied to Flask on `127.0.0.1:5000`, so start the backend first. |
| `npm run build` | Production build into `dist/`. Flask serves it automatically when it exists. |
| `npm run preview` | Serves the production build locally (also proxies `/api`). |
| `npm run lint` | ESLint. |

## Configuration

By default the dashboard calls the API on the same origin it was loaded from. Only set
`VITE_API_BASE_URL` when the API lives on a different host, and set it at **build time**:

```bash
VITE_API_BASE_URL=https://my-api.example.com npm run build
```

See [docs/deployment.md](../docs/deployment.md) for hosting options.
