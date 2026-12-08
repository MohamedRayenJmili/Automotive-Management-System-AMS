# AMS web prototype

React + TypeScript + Vite interface for the local inventory API. Run from this
directory:

```powershell
npm.cmd install
npm.cmd run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` requests to
`http://127.0.0.1:8000`.

Build the static bundle with `npm.cmd run build`. When `frontend/dist` exists,
FastAPI serves the production UI at `/`.
