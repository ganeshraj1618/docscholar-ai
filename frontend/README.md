# DocScholar AI frontend

The React/Vite app connects directly to the local FastAPI backend. It does not contain a Gemini key or use mock answers.

From the project root, start the backend:

```bash
backend/.venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In another terminal, start the frontend:

```bash
cd frontend
npm run dev -- --host localhost --port 5173
```

Open `http://localhost:5173`. The default backend URL is `http://localhost:8000`. To change it, set `VITE_API_BASE_URL` in `frontend/.env.local` (see `.env.example`) and restart Vite. The backend's `ALLOWED_ORIGINS` must include the exact frontend origin. Keep `GEMINI_API_KEY` only in `backend/.env`.

The browser keeps a UUID v4 session token and per-document chat history in localStorage. The backend retains uploaded documents until deletion or expiry; expired documents must be re-uploaded. Answers are generated from extracted PDF text. Citations, source snippets, and LaTeX export are not supported in this local version.

Build and check the frontend with `npm run build` and `npm run lint`.
