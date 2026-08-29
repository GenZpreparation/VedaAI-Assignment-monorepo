import os
import shutil

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.config import settings
from app.schemas import (
    AnswerMapping,
    AnswerRegion,
    BoundingBox,
    DocumentInfo,
    ErrorResponse,
    GradingResult,
    GradingSummary,
    PageInfo,
    Question,
    ResultResponse,
    StatusResponse,
    UnmatchedAnswer,
    UploadResponse,
)
from app.services import session_store
from app.services.file_utils import RenderedPage, is_supported_file
from app.services.pipeline import run_pipeline

router = APIRouter(prefix="/api")


def _save_upload(upload: UploadFile, dest_path: str) -> None:
    upload.file.seek(0, os.SEEK_END)
    size = upload.file.tell()
    upload.file.seek(0)
    if size > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"{upload.filename} exceeds the {settings.max_upload_mb}MB upload limit.",
        )
    with open(dest_path, "wb") as out:
        shutil.copyfileobj(upload.file, out)


@router.post(
    "/upload",
    response_model=UploadResponse,
    responses={400: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
    summary="Upload a question paper and one student's answer sheet",
)
async def upload_documents(
    background_tasks: BackgroundTasks,
    question_paper: UploadFile = File(..., description="PDF or image of the question paper"),
    answer_sheet: UploadFile = File(..., description="PDF or image of the student's answer sheet"),
    grading_type: str = Form(
        "subjective",
        description="How to grade: 'objective' (rule-based match against an answer key, "
        "or AI as a fallback) or 'subjective' (AI grading with feedback).",
    ),
    answer_key: UploadFile | None = File(
        None,
        description="Optional: PDF or image of the correct-answers sheet, used for "
        "rule-based grading when grading_type is 'objective'.",
    ),
) -> UploadResponse:
    grading_type = (grading_type or "subjective").strip().lower()
    if grading_type not in ("objective", "subjective"):
        raise HTTPException(
            status_code=400,
            detail="grading_type must be either 'objective' or 'subjective'.",
        )

    uploads_to_check = [question_paper, answer_sheet]
    if answer_key is not None and answer_key.filename:
        uploads_to_check.append(answer_key)

    for upload in uploads_to_check:
        if not upload.filename or not is_supported_file(upload.filename):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type for '{upload.filename}'. Use PDF, PNG, or JPG.",
            )

    session = session_store.create_session()

    raw_dir = os.path.join(session.dir, "raw")
    os.makedirs(raw_dir, exist_ok=True)
    qp_path = os.path.join(raw_dir, f"question_paper{os.path.splitext(question_paper.filename)[1]}")
    ans_path = os.path.join(raw_dir, f"answer_sheet{os.path.splitext(answer_sheet.filename)[1]}")

    _save_upload(question_paper, qp_path)
    _save_upload(answer_sheet, ans_path)

    key_path = None
    if grading_type == "objective" and answer_key is not None and answer_key.filename:
        key_path = os.path.join(raw_dir, f"answer_key{os.path.splitext(answer_key.filename)[1]}")
        _save_upload(answer_key, key_path)

    background_tasks.add_task(
        run_pipeline, session.id, qp_path, ans_path, grading_type, key_path
    )

    return UploadResponse(session_id=session.id, status="processing")


@router.get(
    "/sessions/{session_id}/status",
    response_model=StatusResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Poll processing status (used by the loading screen)",
)
async def get_status(session_id: str) -> StatusResponse:
    session = session_store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return StatusResponse(
        session_id=session.id,
        status=session.status,
        stage=session.stage,
        progress=session.progress,
        error=session.error,
    )


def _pages_to_document_info(session_id: str, doc_type: str, pages: list[RenderedPage]) -> DocumentInfo:
    return DocumentInfo(
        total_pages=len(pages),
        pages=[
            PageInfo(
                page_number=p.page_number,
                width=p.width,
                height=p.height,
                image_url=f"/api/sessions/{session_id}/images/{doc_type}/{p.page_number}",
            )
            for p in pages
        ],
    )


@router.get(
    "/sessions/{session_id}/result",
    response_model=ResultResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Get extracted questions + answer-sheet mapping once processing is complete",
)
async def get_result(session_id: str) -> ResultResponse:
    session = session_store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if session.status == "failed":
        raise HTTPException(status_code=409, detail=session.error or "Processing failed.")
    if session.status != "completed":
        raise HTTPException(status_code=409, detail="Processing is not complete yet.")

    questions = [
        Question(
            id=q["id"],
            number=q.get("number") or "",
            sub_part=q.get("sub_part"),
            text=q["text"],
            max_marks=q.get("max_marks"),
        )
        for q in session.questions
    ]

    mappings: dict[str, AnswerMapping] = {}
    for q in session.questions:
        m = session.mappings.get(q["id"])
        if not m:
            mappings[q["id"]] = AnswerMapping(question_id=q["id"], matched=False)
            continue
        regions = [
            AnswerRegion(
                page_number=r["page_number"],
                bbox=BoundingBox(**r["bbox"]),
            )
            for r in m.get("regions", [])
        ]
        mappings[q["id"]] = AnswerMapping(
            question_id=q["id"],
            matched=bool(m.get("matched")) and len(regions) > 0,
            regions=regions,
            extracted_text=m.get("extracted_text"),
            confidence=m.get("confidence"),
        )

    unmatched_answers = [
        UnmatchedAnswer(
            id=u["id"],
            page_number=u["page_number"],
            bbox=BoundingBox(**u["bbox"]),
            extracted_text=u.get("extracted_text"),
            note=u.get("note"),
        )
        for u in session.unmatched_answers
    ]

    grading: dict[str, GradingResult] = {}
    for q in session.questions:
        g = session.grading.get(q["id"])
        if g:
            grading[q["id"]] = GradingResult(**g)
        else:
            grading[q["id"]] = GradingResult(question_id=q["id"], max_marks=q.get("max_marks"))

    grading_summary = GradingSummary(**session.grading_summary) if session.grading_summary else None

    return ResultResponse(
        session_id=session.id,
        status=session.status,
        question_paper=_pages_to_document_info(session.id, "question_paper", session.question_paper_pages),
        answer_sheet=_pages_to_document_info(session.id, "answer_sheet", session.answer_sheet_pages),
        questions=questions,
        mappings=mappings,
        unmatched_answers=unmatched_answers,
        grading_type=session.grading_type,
        has_answer_key=bool(session.answer_key_pages),
        grading=grading,
        grading_summary=grading_summary,
    )


@router.get(
    "/sessions/{session_id}/images/{doc_type}/{page_number}",
    responses={404: {"model": ErrorResponse}},
    summary="Fetch a rendered page image (question_paper or answer_sheet)",
)
async def get_page_image(session_id: str, doc_type: str, page_number: int):
    session = session_store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    if doc_type not in ("question_paper", "answer_sheet"):
        raise HTTPException(status_code=404, detail="Unknown document type.")

    pages = session.question_paper_pages if doc_type == "question_paper" else session.answer_sheet_pages
    match = next((p for p in pages if p.page_number == page_number), None)
    if match is None or not os.path.isfile(match.path):
        raise HTTPException(status_code=404, detail="Page not found.")
    return FileResponse(match.path, media_type="image/png")


@router.delete(
    "/sessions/{session_id}",
    responses={404: {"model": ErrorResponse}},
    summary="Delete a session and its uploaded files",
)
async def delete_session(session_id: str):
    if not session_store.delete_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found.")
    return {"deleted": True}
