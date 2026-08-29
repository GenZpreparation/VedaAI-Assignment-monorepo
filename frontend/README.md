# VedaAI — Exam Mapping Frontend

React + Vite + Tailwind frontend for the exam answer-mapping tool. It has three connected screens:

1. **Upload** (`/`) — upload a question paper and an answer sheet.
2. **Loading** (`/loading`) — polls the backend while extraction/OCR runs.
3. **Mapping** (`/mapping`) — review extracted questions side-by-side with the scanned answer sheet, with the matching region highlighted.

This repo is the **frontend only**. It talks to a separate FastAPI backend (`vedaai-backend`) over a small REST API — see `src/api.js`.

## Tech stack

- React 18
- React Router v6 (client-side routing)
- Tailwind CSS
- lucide-react (icons)
- Vite 5

## Project structure

```
├── index.html
├── vercel.json          # Vercel build + SPA routing config
├── vite.config.js        # Dev server + /api proxy to the backend
├── tailwind.config.js
├── postcss.config.js
├── .env.example           # VITE_API_BASE_URL
└── src/
    ├── main.jsx           # React root + BrowserRouter
    ├── App.jsx            # Routes: "/" "/loading" "/mapping"
    ├── api.js             # Only place that talks to the backend
    ├── index.css          # Tailwind directives
    └── pages/
        ├── UploadPage.jsx
        ├── LoadingPage.jsx
        └── MappingScreen.jsx
```

## How the frontend talks to the backend

`src/api.js` exports `uploadDocuments`, `getSessionStatus`, `getSessionResult`, `deleteSession`, and `resolveImageUrl`. Every request is prefixed with `VITE_API_BASE_URL` (empty string by default → relative URLs).

Flow:

`UploadPage` → (Start Mapping) uploads both files to `POST /api/upload` → `LoadingPage` polls `GET /api/sessions/{id}/status` every 1.5s → on `completed`, `MappingScreen` fetches `GET /api/sessions/{id}/result` and renders the extracted questions, page images, and bounding-box highlights.

If you land on `/loading` or `/mapping` directly (e.g. a page refresh with no `session_id` in router state), you're redirected back to `/`.

## Local development

```bash
npm install
npm run dev
```

This starts the Vite dev server at `http://localhost:5173`. In dev, `vite.config.js` proxies any `/api/...` request straight to the backend (`http://localhost:8000` by default, override with `VITE_BACKEND_URL`), so no `.env` file is needed locally — just make sure the FastAPI backend (`vedaai-backend`) is running first and allows CORS from `http://localhost:5173`.

## Production build (local check)

```bash
npm run build
npm run preview
```

`npm run build` outputs static files to `dist/`. `npm run preview` serves that build locally so you can sanity-check it before deploying.

## Deploying to Vercel

This is a static Vite SPA, so it deploys to Vercel as-is. The repo already includes a `vercel.json` that sets the framework, build command, output directory, and an SPA rewrite (so refreshing `/loading` or `/mapping` doesn't 404).

### Option A — Vercel dashboard (recommended)

1. Push this repo to GitHub/GitLab/Bitbucket.
2. Go to [vercel.com/new](https://vercel.com/new) and import the repo.
3. Vercel auto-detects the **Vite** framework preset from `vercel.json` — leave build settings as-is:
   - Build Command: `npm run build`
   - Output Directory: `dist`
   - Install Command: `npm install`
4. Add an environment variable (**Settings → Environment Variables**):
   - `VITE_API_BASE_URL` = the full URL of your deployed FastAPI backend (e.g. `https://vedaai-backend.onrender.com`). Do **not** leave this empty in production — there's no backend running on the Vercel domain itself.
5. Click **Deploy**.

### Option B — Vercel CLI

```bash
npm install -g vercel
vercel login
vercel                # first run: links/creates the project, deploys a preview
vercel env add VITE_API_BASE_URL production   # paste your backend URL when prompted
vercel --prod         # deploy to production with the env var applied
```

### Backend requirements (important)

The backend must allow CORS requests from your Vercel domain (both the `*.vercel.app` preview URL and your production domain, if custom). In the FastAPI backend, that typically means adding your Vercel URL(s) to `CORSMiddleware(allow_origins=[...])`.

The backend also needs to be reachable over HTTPS at a public URL (e.g. Render, Railway, Fly.io, an EC2 box behind a domain, etc.) — Vercel only hosts this static frontend, not the Python backend.

### Environment variables reference

| Variable | Where | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | Vercel project settings (and optional local `.env`) | Base URL the frontend prefixes onto every `/api/...` call. Required in production; leave unset for local dev (Vite proxy handles it). |
| `VITE_BACKEND_URL` | Local `.env` only (dev server) | Overrides the local Vite dev-server proxy target if your backend isn't on `http://localhost:8000`. Not used in the production build. |

After deploying, open the Vercel URL, try an upload, and check the browser Network tab if requests fail — a CORS error there almost always means the backend's `allow_origins` doesn't include your Vercel domain yet.
