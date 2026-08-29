"""
Pydantic models describing the shape of every API response.
Keeping these separate makes the FastAPI /docs (OpenAPI) page self-explanatory.
"""
from typing import Optional
from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    session_id: str
    status: str = "processing"


class StatusResponse(BaseModel):
    session_id: str
    status: str  # "processing" | "completed" | "failed"
    stage: Optional[str] = None       # human readable progress, e.g. "Extracting questions..."
    progress: int = 0                 # 0-100, coarse progress for a progress bar
    error: Optional[str] = None


class PageInfo(BaseModel):
    page_number: int
    width: int
    height: int
    image_url: str


class DocumentInfo(BaseModel):
    total_pages: int
    pages: list[PageInfo]


class Question(BaseModel):
    id: str                 # stable id, e.g. "q1", "q11a"
    number: str             # display number, e.g. "1", "11"
    sub_part: Optional[str] = None   # e.g. "a", "b" for sub-questions
    text: str
    max_marks: Optional[float] = None


class BoundingBox(BaseModel):
    # Normalized (0-1) coordinates relative to the page image, so the frontend
    # can scale the highlight box to whatever zoom level it is rendering at.
    x: float
    y: float
    width: float
    height: float


class AnswerRegion(BaseModel):
    """One highlighted region of a student's answer on one page. An answer
    that continues across pages (e.g. a long response spilling onto the next
    sheet) is represented as multiple regions, one per page it touches."""
    page_number: int
    bbox: BoundingBox


class AnswerMapping(BaseModel):
    question_id: str
    matched: bool
    regions: list[AnswerRegion] = Field(default_factory=list)  # empty if not matched; 2+ if the answer spans multiple pages
    extracted_text: Optional[str] = None
    confidence: Optional[float] = None


class UnmatchedAnswer(BaseModel):
    """A handwritten answer block found on the answer sheet that couldn't be
    confidently tied to any question on the paper - e.g. rough work, an answer
    labelled with a number that isn't on the question paper, or illegible
    labelling. Surfaced separately so nothing on the answer sheet is silently
    dropped."""
    id: str
    page_number: int
    bbox: BoundingBox
    extracted_text: Optional[str] = None
    note: Optional[str] = None  # short reason it couldn't be matched, e.g. "labelled 'Q9', not on the question paper"


class GradingResult(BaseModel):
    """Grading outcome for a single question. `method` tells the frontend
    (and the teacher) how this number was arrived at, since objective and
    subjective questions are graded very differently in the hybrid flow."""
    question_id: str
    max_marks: Optional[float] = None
    marks_awarded: Optional[float] = None
    verdict: str = "ungraded"  # "correct" | "partial" | "incorrect" | "ungraded"
    feedback: Optional[str] = None
    method: str = "ungraded"   # "rule_based" | "ai_objective" | "ai_subjective" | "ungraded"


class GradingSummary(BaseModel):
    """Rolled-up totals across every graded question, for the summary bar."""
    total_marks_awarded: float
    total_max_marks: float
    percentage: Optional[float] = None
    graded_count: int
    total_count: int


class ResultResponse(BaseModel):
    session_id: str
    status: str
    question_paper: DocumentInfo
    answer_sheet: DocumentInfo
    questions: list[Question]
    mappings: dict[str, AnswerMapping]  # keyed by question_id
    unmatched_answers: list[UnmatchedAnswer] = Field(default_factory=list)
    grading_type: Optional[str] = None  # "objective" | "subjective"
    has_answer_key: bool = False
    grading: dict[str, GradingResult] = Field(default_factory=dict)  # keyed by question_id
    grading_summary: Optional[GradingSummary] = None


class ErrorResponse(BaseModel):
    detail: str
