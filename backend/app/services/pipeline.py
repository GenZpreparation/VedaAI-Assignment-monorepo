"""
The end-to-end background job kicked off right after a successful upload.

Steps:
  1. Render both uploads into page images (PDF -> PNGs, or pass image through).
  2. Ask Gemini to extract the question list from the question paper pages.
  3. Ask Gemini to locate each question's answer on the answer sheet pages.
  4. Grade the answers (hybrid: rule-based for objective + answer key,
     AI for subjective / objective without an answer key).
  5. Store everything on the Session object so the frontend can poll for it.

Runs as a FastAPI BackgroundTask (in a worker thread), so raising here just
marks the session as "failed" with a message rather than crashing the server.
"""
import logging

from app.config import settings
from app.services import session_store
from app.services.extraction import extract_answer_mapping, extract_questions
from app.services.file_utils import render_upload_to_pages
from app.services.grading import build_summary, grade_session

logger = logging.getLogger("vedaai.pipeline")


def run_pipeline(
    session_id: str,
    question_paper_path: str,
    answer_sheet_path: str,
    grading_type: str = "subjective",
    answer_key_path: str | None = None,
) -> None:
    session = session_store.get_session(session_id)
    if session is None:
        logger.error("run_pipeline called for unknown session %s", session_id)
        return

    session.grading_type = grading_type if grading_type in ("objective", "subjective") else "subjective"

    try:
        session.stage = "Reading question paper..."
        session.progress = 10
        session.question_paper_pages = render_upload_to_pages(
            question_paper_path,
            f"{session.dir}/question_paper",
            dpi=settings.pdf_render_dpi,
        )

        session.stage = "Reading answer sheet..."
        session.progress = 20
        session.answer_sheet_pages = render_upload_to_pages(
            answer_sheet_path,
            f"{session.dir}/answer_sheet",
            dpi=settings.pdf_render_dpi,
        )

        answer_key_pages = None
        if session.grading_type == "objective" and answer_key_path:
            session.stage = "Reading answer key..."
            session.progress = 28
            session.answer_key_pages = render_upload_to_pages(
                answer_key_path,
                f"{session.dir}/answer_key",
                dpi=settings.pdf_render_dpi,
            )
            answer_key_pages = session.answer_key_pages

        session.stage = "Extracting questions from the question paper..."
        session.progress = 45
        session.questions = extract_questions(session.question_paper_pages)
        if not session.questions:
            raise ValueError("No questions could be extracted from the question paper.")

        session.stage = "Locating answers on the answer sheet..."
        session.progress = 65
        mapping_result = extract_answer_mapping(session.answer_sheet_pages, session.questions)
        session.mappings = {m["question_id"]: m for m in mapping_result["mappings"]}
        session.unmatched_answers = mapping_result["unmatched_answers"]

        answer_key_mappings = None
        if answer_key_pages:
            session.stage = "Reading correct answers from the answer key..."
            session.progress = 78
            key_mapping_result = extract_answer_mapping(answer_key_pages, session.questions)
            answer_key_mappings = {m["question_id"]: m for m in key_mapping_result["mappings"]}

        session.stage = (
            "Grading against the answer key..."
            if answer_key_mappings
            else "Grading answers with AI..."
        )
        session.progress = 90
        session.grading = grade_session(
            session.questions, session.mappings, session.grading_type, answer_key_mappings
        )
        session.grading_summary = build_summary(session.questions, session.grading)

        session.status = "completed"
        session.stage = "Done"
        session.progress = 100
    except Exception as exc:  # noqa: BLE001 - surface any failure to the frontend
        logger.exception("Processing failed for session %s", session_id)
        session.status = "failed"
        session.error = str(exc)
