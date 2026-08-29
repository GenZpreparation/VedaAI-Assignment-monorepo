"""
A simple in-memory session store.

Each session tracks:
- where the raw uploads and rendered page images live on disk
- the current processing status
- once completed: the extracted questions and the question -> answer-region mappings

This is intentionally in-memory (a dict keyed by session_id) since the scope of
this project is a single-teacher, single-session grading flow. Swapping this
for Redis/a database later would only mean changing this file.
"""
import os
import shutil
import threading
import uuid
from dataclasses import dataclass, field
from typing import Optional

from app.config import settings
from app.services.file_utils import RenderedPage

_lock = threading.Lock()
_sessions: dict[str, "Session"] = {}


@dataclass
class Session:
    id: str
    dir: str
    question_paper_pages: list[RenderedPage] = field(default_factory=list)
    answer_sheet_pages: list[RenderedPage] = field(default_factory=list)
    status: str = "processing"  # processing | completed | failed
    stage: str = "Uploading files..."
    progress: int = 5  # 0-100, coarse progress shown on the loading screen
    error: Optional[str] = None
    questions: list[dict] = field(default_factory=list)
    mappings: dict[str, dict] = field(default_factory=dict)
    unmatched_answers: list[dict] = field(default_factory=list)

    # --- Hybrid grading ---
    grading_type: str = "subjective"  # "objective" | "subjective", chosen by the teacher at upload time
    answer_key_pages: list[RenderedPage] = field(default_factory=list)  # only populated for objective + answer key upload
    grading: dict[str, dict] = field(default_factory=dict)  # keyed by question_id
    grading_summary: Optional[dict] = None


def create_session() -> Session:
    session_id = uuid.uuid4().hex
    session_dir = os.path.join(settings.data_dir, session_id)
    os.makedirs(session_dir, exist_ok=True)
    session = Session(id=session_id, dir=session_dir)
    with _lock:
        _sessions[session_id] = session
    return session


def get_session(session_id: str) -> Optional[Session]:
    with _lock:
        return _sessions.get(session_id)


def delete_session(session_id: str) -> bool:
    with _lock:
        session = _sessions.pop(session_id, None)
    if session and os.path.isdir(session.dir):
        shutil.rmtree(session.dir, ignore_errors=True)
    return session is not None
