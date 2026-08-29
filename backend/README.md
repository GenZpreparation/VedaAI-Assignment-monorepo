# VedaAI Backend

FastAPI service that powers VedaAI's **answer-sheet grading assistant**. A
teacher uploads a question paper and a student's handwritten answer sheet;
the backend reads both with Gemini's vision model, works out exactly *where*
on the answer sheet each question was answered, and (optionally) grades every
answer — so the frontend can show a highlighted, question-by-question review
instead of a wall of scanned pages.

## Features

- 📄 **PDF + image ingestion** — accepts PDF, PNG, or JPG for the question
  paper, answer sheet, and (optional) answer key; PDFs are rendered page by
  page to PNG at 200 DPI.
- 🧠 **AI question extraction** — Gemini reads the question paper and returns
  a structured list of questions, sub-parts, and max marks.
- 🎯 **Answer localization** — for every question, Gemini finds which page of
  the answer sheet it was answered on and returns a normalized bounding box,
  so the frontend can draw a highlight box at any zoom level.
- ✍️ **Handwriting transcription** — each located answer comes with an AI
  transcription and a confidence score.
- 🧩 **Unmatched-answer detection** — answers that don't map cleanly to a
  question (or look like rough/scratch work) are reported separately instead
  of being silently dropped.
- ✅ **Hybrid grading** — two modes:
  - `objective` — rule-based matching against an uploaded answer key (falls
    back to AI grading when no answer key is supplied)
  - `subjective` — AI grading with per-answer feedback
- 📊 **Grading summary** — an aggregated score/summary is built once every
  question has been graded.
- 🔄 **Async processing with polling** — uploads return immediately; a
  background job does the heavy lifting while the frontend polls a status
  endpoint and shows live progress ("Reading question paper...", "Grading
  answers with AI...", etc).
- 🖼️ **Page image serving** — rendered pages are served directly so the
  frontend can render them as `<img>` sources without touching raw PDFs.

## Architecture

```mermaid
flowchart LR
    FE["Frontend (React / Vite)"] -- "POST /api/upload" --> API[FastAPI app]
    API --> STORE[(In-memory<br/>Session Store)]
    API -- "background task" --> PIPE[Pipeline]

    subgraph Pipeline
        R["Render PDFs → PNG pages<br/>(PyMuPDF + Pillow)"] --> QX["Extract questions<br/>(Gemini vision)"]
        QX --> MAP["Map answers → questions<br/>+ bounding boxes<br/>(Gemini vision)"]
        MAP --> GR["Grade answers<br/>(rule-based / AI)"]
        GR --> SUM["Build grading summary"]
    end

    PIPE --> R
    SUM --> STORE
    FE -- "GET /status (poll)" --> API
    FE -- "GET /result" --> API
    FE -- "GET /images/{doc}/{page}" --> API
    API -- "reads" --> STORE
    MAP -. "calls" .-> GEMINI[("Google Gemini API")]
    QX -. "calls" .-> GEMINI
    GR -. "calls" .-> GEMINI
```

### Request lifecycle

```mermaid
sequenceDiagram
    participant FE as Frontend
    participant API as FastAPI
    participant BG as Background Job
    participant AI as Gemini API

    FE->>API: POST /api/upload (question_paper, answer_sheet, grading_type, answer_key?)
    API->>API: Validate files, create session
    API-->>FE: 200 { session_id, status: "processing" }
    API->>BG: kick off run_pipeline()

    BG->>BG: Render PDFs → page PNGs
    BG->>AI: Extract questions from question paper
    AI-->>BG: Structured question list
    BG->>AI: Locate + transcribe each answer
    AI-->>BG: Page + bbox + text per question
    BG->>AI: Grade answers (subjective) / rule-match (objective)
    AI-->>BG: Marks + feedback
    BG->>BG: Build grading summary, mark session "completed"

    loop every ~1.5s
        FE->>API: GET /sessions/{id}/status
        API-->>FE: { status, stage, progress }
    end

    FE->>API: GET /sessions/{id}/result
    API-->>FE: questions, mappings, unmatched_answers, grading, grading_summary
    FE->>API: GET /sessions/{id}/images/{doc_type}/{page}
    API-->>FE: PNG page image
```

## Tech stack

| Layer            | Choice                                              |
|-------------------|------------------------------------------------------|
| Web framework     | FastAPI + Uvicorn                                    |
| AI / Vision       | Google Gemini (`google-genai` SDK)                   |
| PDF → image       | PyMuPDF (`fitz`)                                     |
| Image handling    | Pillow                                               |
| Config            | `pydantic-settings` (`.env` file support)            |
| JSON repair       | `json-repair` (cleans up occasionally-malformed model output) |
| Session storage   | In-process dict (see [Limitations](#limitations))    |

## Project structure

```
vedaai-backend/
├── app/
│   ├── main.py              # FastAPI app, CORS, health check
│   ├── config.py            # Settings loaded from .env
│   ├── schemas.py           # Pydantic request/response models
│   ├── api/
│   │   └── routes.py        # All /api endpoints
│   └── services/
│       ├── file_utils.py    # PDF/image → rendered PNG pages
│       ├── extraction.py    # Gemini calls: question + answer extraction
│       ├── grading.py       # Rule-based + AI grading logic
│       ├── pipeline.py      # Orchestrates the full background job
│       └── session_store.py # In-memory session state
├── data/                     # Uploaded files + rendered pages (gitignored)
├── requirements.txt
├── render.yaml               # Render Blueprint (one-click deploy config)
├── Procfile                  # Start command for Render/Heroku-style hosts
└── .env.example
```

## Setup (local)

```bash
cd vedaai-backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# edit .env and set GEMINI_API_KEY=... (get a free key at https://aistudio.google.com/apikey)
```

### Run

```bash
uvicorn app.main:app --reload --port 8000
```

- API docs (Swagger UI): http://localhost:8000/docs
- Health check: http://localhost:8000/api/health

By default CORS is open for `http://localhost:5173` (the Vite dev server the
frontend runs on). Change `CORS_ORIGINS` in `.env` if needed — comma-separate
multiple origins.

## Environment variables

| Variable          | Required | Default                 | Notes                                          |
|-------------------|----------|--------------------------|-------------------------------------------------|
| `GEMINI_API_KEY`  | ✅       | —                        | From https://aistudio.google.com/apikey        |
| `GEMINI_MODEL`    | ❌       | `gemini-2.5-flash`      | Override to use a different Gemini model       |
| `CORS_ORIGINS`    | ❌       | `http://localhost:5173` | Comma-separated list of allowed origins        |
| `DATA_DIR`        | ❌       | `./data`                | Where uploads + rendered pages are stored      |
| `MAX_UPLOAD_MB`   | ❌       | `10`                     | Per-file upload size limit                     |

## API reference

### `POST /api/upload`
`multipart/form-data`:

| Field           | Type   | Required | Notes                                                 |
|------------------|--------|----------|--------------------------------------------------------|
| `question_paper` | file   | ✅       | PDF/PNG/JPG                                            |
| `answer_sheet`   | file   | ✅       | PDF/PNG/JPG                                            |
| `grading_type`   | string | ❌       | `objective` \| `subjective` (default `subjective`)     |
| `answer_key`     | file   | ❌       | PDF/PNG/JPG, used for rule-based grading when `objective` |

Kicks off background processing immediately and returns:
```json
{ "session_id": "abc123...", "status": "processing" }
```

### `GET /api/sessions/{session_id}/status`
Poll this from the loading screen.
```json
{ "session_id": "abc123...", "status": "processing", "stage": "Extracting questions from the question paper...", "progress": 45, "error": null }
```
`status` is one of `processing`, `completed`, `failed`.

### `GET /api/sessions/{session_id}/result`
Once `status` is `completed`, call this once to get everything the mapping
and grading screens need:
```json
{
  "session_id": "abc123...",
  "status": "completed",
  "question_paper": { "total_pages": 2, "pages": [ { "page_number": 1, "width": 1654, "height": 2339, "image_url": "/api/sessions/abc123/images/question_paper/1" } ] },
  "answer_sheet":   { "total_pages": 4, "pages": [ ... ] },
  "questions": [
    { "id": "q1", "number": "1", "sub_part": null, "text": "Which blood vessel carries blood away from the heart?", "max_marks": 2 }
  ],
  "mappings": {
    "q1": { "question_id": "q1", "matched": true, "regions": [ { "page_number": 2, "bbox": { "x": 0.08, "y": 0.12, "width": 0.85, "height": 0.18 } } ], "extracted_text": "...", "confidence": 0.91 }
  },
  "unmatched_answers": [],
  "grading_type": "subjective",
  "has_answer_key": false,
  "grading": {
    "q1": { "question_id": "q1", "max_marks": 2, "marks_awarded": 1.5, "feedback": "..." }
  },
  "grading_summary": { "total_marks": 2, "marks_awarded": 1.5 }
}
```
`bbox` values are normalized (0-1) relative to that page's `width`/`height`,
so the frontend can position the highlight at any zoom level:
```js
const pxLeft = bbox.x * pageWidthOnScreen;
const pxTop = bbox.y * pageHeightOnScreen;
const pxWidth = bbox.width * pageWidthOnScreen;
const pxHeight = bbox.height * pageHeightOnScreen;
```

### `GET /api/sessions/{session_id}/images/{doc_type}/{page_number}`
Serves the rendered PNG for a page. `doc_type` is `question_paper`,
`answer_sheet`, or `answer_key`. Used directly as `<img src=...>` for
`image_url` above.

### `DELETE /api/sessions/{session_id}`
Cleans up a session's files. Optional — call it to free disk space.

## Wiring into the frontend

- `UploadPage.jsx`: on "Start Mapping", `POST` the files to `/api/upload`,
  then navigate to `/loading` with the returned `session_id` in route state.
- `LoadingPage.jsx`: poll `GET /api/sessions/{session_id}/status` every
  ~1.5s and show `stage`/`progress`; navigate to `/mapping` once
  `status === "completed"`.
- `MappingScreen.jsx`: on mount, call `GET /api/sessions/{session_id}/result`
  and render `questions` in place of any mocked data. Load answer sheet
  pages from `answer_sheet.pages[i].image_url`. When a question is clicked,
  look up `mappings[question.id]`; if `matched`, jump to the right page and
  draw the highlight using the normalized `bbox` scaled to the rendered
  image's on-screen size.

## Deploying to Render

This repo ships with a `render.yaml` blueprint and a `Procfile`, so deployment
is mostly point-and-click:

1. Push this repo to GitHub (make sure `.env` is **not** committed —
   `.gitignore` already excludes it).
2. In the Render dashboard: **New → Blueprint** → select the repo.
   Render will read `render.yaml` and pre-fill the service.
3. Before the first deploy, set `GEMINI_API_KEY` in the **Environment** tab
   (left blank in the blueprint on purpose — secrets should never live in
   the repo).
4. Update `CORS_ORIGINS` to your deployed frontend's URL once you have one.
5. Deploy. Render builds with `pip install -r requirements.txt` and starts
   the app with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
6. Health checks hit `/api/health`.

## Limitations

- **In-memory sessions**: session state (status, extracted questions,
  mappings, grading) lives in a process-local dict — fine for a
  single-teacher demo/dev flow, but it means:
  - Only **one Uvicorn worker** should run per instance (multiple workers
    would each have their own, inconsistent session dict).
  - On free/auto-sleeping hosting tiers, an idle instance spinning down
    loses any in-flight or completed sessions.
  - For persistence across restarts or multi-instance/multi-worker scaling,
    swap `app/services/session_store.py` for Redis or a database.
- **Local disk storage**: uploaded files and rendered pages are written to
  `DATA_DIR` on local disk, which is ephemeral on most PaaS hosts (wiped on
  redeploy). Use a persistent disk or object storage (e.g. S3) if sessions
  need to survive redeploys.
