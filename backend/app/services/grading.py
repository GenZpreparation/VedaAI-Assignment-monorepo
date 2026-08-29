"""
Hybrid grading.

Two independent paths feed the same GradingResult shape:

  1. RULE-BASED (objective questions, answer key provided)
     The teacher's answer key is run through the exact same
     `extract_answer_mapping()` used for the student's answer sheet (it just
     takes a list of pages + questions, so it's reused as-is here). That gives
     us a transcribed "correct answer" per question. We then compare the
     correct answer's text against the student's transcribed answer with a
     plain string-similarity check - no AI call, fast, cheap, deterministic.

  2. AI-BASED (subjective questions, OR objective questions with no answer
     key uploaded)
     One batched Gemini call per grading run: every question + the student's
     transcribed answer + its max_marks goes in, and marks/verdict/feedback
     come back for all of them at once (same batching pattern as
     `extract_answer_mapping`). Goes through `_generate_json`, so it gets the
     same transient-error retry (503/429) and MAX_TOKENS retry as the
     extraction calls.

Both paths use a 4th verdict, "unanswered", distinct from "incorrect": it
means the student didn't write anything for that question at all (vs.
writing something that turned out wrong). This is decided deterministically
from the mapping (not left to the AI to judge) - see the "unanswered" checks
in each path below.

`grade_session()` is the single entry point the pipeline calls; it picks the
right path per the session's grading_type/answer-key state.
"""
import difflib
import json
import re
import string
from typing import Literal

from pydantic import BaseModel

from app.config import settings
from app.services.extraction import _generate_json, _get_client


class _GradingItem(BaseModel):
    question_id: str
    marks_awarded: float
    verdict: Literal["correct", "partial", "incorrect", "unanswered"]
    feedback: str

# --- shared helpers -----------------------------------------------------

_PUNCT_TABLE = str.maketrans("", "", string.punctuation)


# Strips a leading answer/question-number label like "Ans 1.", "1)", "Q1:",
# "Answer 12 -" etc. Both the answer key and the student's answer sheet often
# repeat the question number as part of the transcribed line (e.g.
# "Ans 1. (B) Oxygen" on the sheet vs "1. (B) Oxygen" on the key), and the two
# sources don't always use the same label format. That mismatched boilerplate
# was previously counted as real text difference by the similarity check,
# pulling otherwise-identical answers down into "partial" (or even
# "incorrect") - most visibly on short answers, where a few extra label
# characters are a large fraction of the total string. Stripping the label
# first means only the actual answer content gets compared.
_LABEL_PREFIX_RE = re.compile(
    r"^\s*(?:ans(?:wer)?\.?\s*|q(?:uestion)?\.?\s*)?\d+\s*[\.\):\-]?\s*",
    re.IGNORECASE,
)


def _strip_label_prefix(text: str) -> str:
    return _LABEL_PREFIX_RE.sub("", text, count=1)


def _normalize_text(text: str | None) -> str:
    if not text:
        return ""
    cleaned = _strip_label_prefix(text.strip())
    cleaned = cleaned.lower().translate(_PUNCT_TABLE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def _empty_result(question_id: str, max_marks: float | None) -> dict:
    return {
        "question_id": question_id,
        "max_marks": max_marks,
        "marks_awarded": None,
        "verdict": "ungraded",
        "feedback": None,
        "method": "ungraded",
    }


def _is_unanswered(mapping: dict | None) -> bool:
    """True only when the student's answer sheet has nothing for this
    question at all (no matched region / no transcribed text). Deliberately
    NOT true just because the answer didn't match the answer key or looked
    wrong - that's "incorrect", a different signal for the teacher than
    "didn't attempt it"."""
    return not mapping or not mapping.get("matched") or not mapping.get("extracted_text")


# --- 1. Rule-based objective grading (needs an answer key) --------------

# Similarity thresholds for the plain-text comparison. These are deliberately
# generous since both the answer key and the student sheet are OCR'd by the
# same vision model, so minor transcription noise on either side is common.
_FULL_MARKS_THRESHOLD = 0.85
_PARTIAL_MARKS_THRESHOLD = 0.6


def grade_objective_rule_based(
    questions: list[dict],
    student_mappings: dict[str, dict],
    answer_key_mappings: dict[str, dict],
) -> dict[str, dict]:
    """Compares the student's transcribed answer to the answer key's
    transcribed answer for each question, purely via text similarity - no
    API call. Returns a dict keyed by question_id."""
    results: dict[str, dict] = {}

    for q in questions:
        qid = q["id"]
        max_marks = q.get("max_marks")
        key_mapping = answer_key_mappings.get(qid)
        student_mapping = student_mappings.get(qid)

        correct_text = (key_mapping or {}).get("extracted_text")
        student_text = (student_mapping or {}).get("extracted_text")

        if not key_mapping or not key_mapping.get("matched") or not correct_text:
            # We couldn't find this question's correct answer on the answer
            # key at all - can't grade it, and we say so rather than guessing.
            result = _empty_result(qid, max_marks)
            result["feedback"] = "Couldn't find this question's answer on the uploaded answer key."
            results[qid] = result
            continue

        if _is_unanswered(student_mapping):
            # The student didn't write anything for this question - distinct
            # from writing something that turned out not to match the key.
            results[qid] = {
                "question_id": qid,
                "max_marks": max_marks,
                "marks_awarded": 0,
                "verdict": "unanswered",
                "feedback": "No answer found for this question on the student's answer sheet.",
                "method": "rule_based",
            }
            continue

        ratio = _similarity(_normalize_text(correct_text), _normalize_text(student_text))
        awardable = max_marks if isinstance(max_marks, (int, float)) else 1

        if ratio >= _FULL_MARKS_THRESHOLD:
            verdict, marks, note = "correct", awardable, "Matches the answer key."
        elif ratio >= _PARTIAL_MARKS_THRESHOLD:
            verdict, marks, note = "partial", round(awardable / 2, 2), "Close to the answer key, but not an exact match."
        else:
            verdict, marks, note = "incorrect", 0, "Does not match the answer key."

        results[qid] = {
            "question_id": qid,
            "max_marks": max_marks,
            "marks_awarded": marks,
            "verdict": verdict,
            "feedback": f"{note} Answer key: \"{correct_text.strip()}\" | Student wrote: \"{student_text.strip()}\"",
            "method": "rule_based",
        }

    return results


# --- 2. AI grading (subjective, or objective with no answer key) --------

AI_GRADING_SYSTEM_PROMPT = """You are an expert exam grader helping a teacher grade student answers.
You will be given a JSON array of items, each one question paired with the student's transcribed
answer to it. Grade each item independently and fairly, using standard exam-marking judgement for
its subject.

Respond with ONLY a JSON array, no prose, no markdown fences, one element per input item in the
SAME ORDER, shaped exactly like:
{
  "question_id": "q1",
  "marks_awarded": 1.5,      // number, 0 to max_marks (may use half marks). If max_marks is null, use a 0-1 scale instead.
  "verdict": "partial",      // one of: "correct", "partial", "incorrect", "unanswered"
  "feedback": "..."          // 1-3 short sentences: what was right/missing, specific to THIS answer
}

Rules:
- If the student's answer text is empty, missing, or says "no answer was found": marks_awarded = 0,
  verdict = "unanswered", feedback should say no answer was attempted.
- "incorrect" is only for an answer the student actually wrote that turns out to be wrong -
  never use it for a blank/missing answer, use "unanswered" for that instead.
- Judge subjective/long-form answers on correctness of content and completeness relative to what the
  question asks - not handwriting, spelling, or grammar, unless the question is specifically about those.
- For objective-style items (single correct answer, e.g. MCQ/fill-in-the-blank/short factual answer)
  with no answer key given, use your own subject knowledge to determine the correct answer and grade
  strictly against it.
- Keep feedback concise, specific, and constructive - written as if for the student to read.
- Every input item must produce exactly one output element with a matching "question_id".
"""


def _clamp_marks(value, max_marks) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if isinstance(max_marks, (int, float)):
        v = max(0.0, min(float(max_marks), v))
    else:
        v = max(0.0, v)
    return round(v, 2)


def grade_with_ai(
    questions: list[dict],
    student_mappings: dict[str, dict],
    method_label: str = "ai_subjective",
) -> dict[str, dict]:
    """Batched Gemini call: grades every given question against the
    student's transcribed answer. Used for subjective questions, and as the
    fallback for objective questions when no answer key was uploaded."""
    if not questions:
        return {}

    client = _get_client()

    items = []
    for q in questions:
        qid = q["id"]
        mapping = student_mappings.get(qid)
        student_text = (mapping or {}).get("extracted_text")
        if not mapping or not mapping.get("matched") or not student_text:
            student_text = "(no answer was found for this question)"
        items.append(
            {
                "question_id": qid,
                "question_text": q["text"],
                "max_marks": q.get("max_marks"),
                "student_answer": student_text,
            }
        )

    contents = [
        "Questions and the student's transcribed answers to grade:\n"
        + json.dumps(items, ensure_ascii=False),
        "Return the JSON array described now.",
    ]

    parsed = _generate_json(
        client,
        model=settings.gemini_model,
        contents=contents,
        system_instruction=AI_GRADING_SYSTEM_PROMPT,
        # Feedback text per question adds up fast across 20+ questions -
        # same truncation risk as the answer-mapping call, so give it the
        # same generous headroom.
        max_output_tokens=16000,
        label="grading answers",
        response_schema=list[_GradingItem],
    )
    if not isinstance(parsed, list):
        raise ValueError("Expected a JSON array of grading results from the model.")

    by_id = {
        str(item.get("question_id")): item
        for item in parsed
        if isinstance(item, dict) and item.get("question_id")
    }

    results: dict[str, dict] = {}
    for q in questions:
        qid = q["id"]
        max_marks = q.get("max_marks")
        mapping = student_mappings.get(qid)
        unanswered = _is_unanswered(mapping)
        item = by_id.get(qid)

        if not item:
            if unanswered:
                results[qid] = {
                    "question_id": qid,
                    "max_marks": max_marks,
                    "marks_awarded": 0,
                    "verdict": "unanswered",
                    "feedback": "No answer found for this question on the student's answer sheet.",
                    "method": method_label,
                }
            else:
                result = _empty_result(qid, max_marks)
                result["feedback"] = "The grading model did not return a result for this question."
                results[qid] = result
            continue

        verdict = str(item.get("verdict") or "").strip().lower()
        if verdict not in ("correct", "partial", "incorrect", "unanswered"):
            verdict = "incorrect"

        marks_awarded = _clamp_marks(item.get("marks_awarded"), max_marks)
        feedback = str(item["feedback"]).strip() if item.get("feedback") else None

        # Decided deterministically from the mapping, not left purely to the
        # AI's judgement call - guarantees "didn't attempt" is never
        # miscategorised as "incorrect" even if the model doesn't follow the
        # prompt's instruction on this exactly.
        if unanswered:
            verdict = "unanswered"
            marks_awarded = 0
            if not feedback:
                feedback = "No answer found for this question on the student's answer sheet."

        results[qid] = {
            "question_id": qid,
            "max_marks": max_marks,
            "marks_awarded": marks_awarded,
            "verdict": verdict,
            "feedback": feedback,
            "method": method_label,
        }

    return results


# --- entry point ----------------------------------------------------------


def grade_session(
    questions: list[dict],
    student_mappings: dict[str, dict],
    grading_type: str,
    answer_key_mappings: dict[str, dict] | None,
) -> dict[str, dict]:
    """Picks the right path per question:
      - grading_type == "objective" AND an answer key was supplied -> rule-based
      - grading_type == "objective" AND no answer key -> AI fallback (as objective)
      - grading_type == "subjective" -> AI grading
    """
    if grading_type == "objective":
        if answer_key_mappings:
            return grade_objective_rule_based(questions, student_mappings, answer_key_mappings)
        return grade_with_ai(questions, student_mappings, method_label="ai_objective")

    return grade_with_ai(questions, student_mappings, method_label="ai_subjective")


def build_summary(questions: list[dict], grading: dict[str, dict]) -> dict:
    total_awarded = 0.0
    total_max = 0.0
    graded_count = 0

    for q in questions:
        g = grading.get(q["id"])
        max_marks = q.get("max_marks")
        if isinstance(max_marks, (int, float)):
            total_max += max_marks
        if g and g.get("marks_awarded") is not None:
            total_awarded += g["marks_awarded"]
            graded_count += 1

    percentage = round((total_awarded / total_max) * 100, 1) if total_max > 0 else None

    return {
        "total_marks_awarded": round(total_awarded, 2),
        "total_max_marks": round(total_max, 2),
        "percentage": percentage,
        "graded_count": graded_count,
        "total_count": len(questions),
    }