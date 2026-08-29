"""
Uses Gemini's vision capability to:
  1. Read the question paper images and extract a structured question list.
  2. Read the answer sheet images and, for every extracted question, locate the
     region on the answer sheet that contains the student's answer to it
     (page number + normalized bounding box), plus a transcription of it.

We ask Gemini to respond as JSON directly (response_mime_type="application/json"),
which is far more reliable than parsing prose. We still defensively strip
markdown code fences as a fallback in case a model ever wraps its output in them.
"""
import json
import re
import time

import json_repair
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.config import settings
from app.services.file_utils import RenderedPage


# --- Response schemas -----------------------------------------------------
#
# Passed to Gemini as `response_schema`. This is the real fix for the
# recurring "invalid JSON" errors (stray quotes, trailing commas, Python
# `None`/`True`/`False` literals, truncated strings): with a schema, Gemini
# uses constrained decoding to only ever emit tokens that are valid at that
# point in the grammar, so the string-level bugs we were patching with
# `_try_repair_json` mostly can't be produced in the first place. The text
# + repair path below is kept only as a fallback for the rare case the SDK
# can't give us a validated `.parsed` object.


class _QuestionItem(BaseModel):
    id: str
    number: str
    sub_part: str | None = None
    text: str
    max_marks: float | None = None


class _BBox(BaseModel):
    x: float
    y: float
    width: float
    height: float


class _Region(BaseModel):
    page_number: int
    bbox: _BBox


class _MappingItem(BaseModel):
    question_id: str
    matched: bool
    regions: list[_Region] = []
    extracted_text: str | None = None
    confidence: float | None = None


class _UnmatchedAnswer(BaseModel):
    page_number: int
    bbox: _BBox
    extracted_text: str | None = None
    note: str | None = None


class _AnswerMappingResponse(BaseModel):
    mappings: list[_MappingItem]
    unmatched_answers: list[_UnmatchedAnswer] = []


def _to_plain(obj):
    """Converts a pydantic model (or a list of them) from `response.parsed`
    into plain dicts/lists, so downstream code that does `.get(...)` on the
    parsed result doesn't need to change."""
    if isinstance(obj, BaseModel):
        return obj.model_dump()
    if isinstance(obj, list):
        return [_to_plain(x) for x in obj]
    return obj

_client: genai.Client | None = None


def _build_client() -> genai.Client:
    if not settings.gemini_api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Add it to your .env file."
        )
    return genai.Client(
        api_key=settings.gemini_api_key,
        # Vision-heavy calls (multi-page answer sheets) can take a while;
        # the SDK's default timeout is too tight for those and can also
        # contribute to stale pooled connections being reused right as
        # they're closed server-side (-> "Server disconnected without
        # sending a response"). 120s gives real requests enough room;
        # transient drops that still happen are retried in
        # _call_generate_content below with a fresh connection.
        http_options=types.HttpOptions(timeout=120_000),
    )


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = _build_client()
    return _client


def _reset_client() -> genai.Client:
    """Discards the cached client and builds a fresh one with a new
    connection pool. Used after a transient connection-level failure, since
    retrying on the same pooled connection tends to reproduce the drop."""
    global _client
    _client = _build_client()
    return _client


def _image_part(page: RenderedPage) -> types.Part:
    with open(page.path, "rb") as f:
        data = f.read()
    return types.Part.from_bytes(data=data, mime_type="image/png")


def _extract_json(text: str) -> dict | list:
    """Strips markdown code fences (```json ... ```) if the model added them."""
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if match:
        cleaned = match.group(1).strip()
    return json.loads(cleaned)


def _response_finish_reason(response) -> str | None:
    """Best-effort read of the first candidate's finish reason across SDK
    versions (it's sometimes a plain string, sometimes an enum)."""
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return None
        reason = getattr(candidates[0], "finish_reason", None)
        if reason is None:
            return None
        return getattr(reason, "name", str(reason))
    except Exception:
        return None


# --- Transient-error retry ------------------------------------------------
#
# Separate from the MAX_TOKENS retry in `_generate_json` below: this handles
# the API call itself failing before any response comes back at all - e.g.
# "503 UNAVAILABLE: This model is currently experiencing high demand" or a
# 429 rate limit. Those are transient and normally succeed a few seconds
# later, so we retry with exponential backoff instead of failing the whole
# pipeline on one busy moment.
_RETRYABLE_CODES = {429, 500, 502, 503, 504}
_MAX_CALL_ATTEMPTS = 5
_BASE_RETRY_DELAY_SECONDS = 2.0

# "Server disconnected without sending a response" and friends are raised by
# the underlying HTTP client (httpx), NOT google.genai.errors.APIError - so
# the except-block below never used to catch them, and they'd bubble straight
# up to the API layer as a raw, unhandled exception. They're almost always a
# stale pooled keep-alive connection or a brief mid-request network blip,
# both of which normally succeed on a retry with a fresh connection.
_TRANSIENT_CONNECTION_SUBSTRINGS = (
    "Server disconnected without sending a response",
    "RemoteProtocolError",
    "Connection reset",
    "Connection aborted",
    "ConnectionError",
    "ConnectionResetError",
    "EOF occurred in violation of protocol",
    "peer closed connection",
)


def _is_transient_connection_error(exc: Exception) -> bool:
    text = str(exc)
    return any(s in text for s in _TRANSIENT_CONNECTION_SUBSTRINGS) or isinstance(
        exc, (ConnectionError, TimeoutError)
    )


def _call_generate_content(client: genai.Client, *, model: str, contents: list, config):
    """Calls client.models.generate_content with retry + exponential backoff
    for transient server errors (model overloaded, rate limited, etc.) AND
    transient connection-level drops (stale/reset connections). The two are
    handled differently: API errors retry on the same client since the
    connection itself was fine; connection drops force a fresh client/
    connection pool first, since retrying on the same pooled connection tends
    to reproduce the exact same drop."""
    last_error: Exception | None = None
    for attempt in range(1, _MAX_CALL_ATTEMPTS + 1):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except errors.APIError as exc:
            last_error = exc
            code = getattr(exc, "code", None)
            is_retryable = code in _RETRYABLE_CODES
            if not is_retryable or attempt == _MAX_CALL_ATTEMPTS:
                if code == 503:
                    raise RuntimeError(
                        "The AI model is currently experiencing high demand and didn't "
                        "respond after several retries. Please wait a minute and try again."
                    ) from exc
                if code == 429:
                    raise RuntimeError(
                        "The AI model's rate limit was hit and didn't recover after "
                        "several retries. Please wait a moment and try again."
                    ) from exc
                raise
            # Exponential backoff: 2s, 4s, 8s, 16s...
            time.sleep(_BASE_RETRY_DELAY_SECONDS * (2 ** (attempt - 1)))
        except Exception as exc:
            if not _is_transient_connection_error(exc):
                raise
            last_error = exc
            if attempt == _MAX_CALL_ATTEMPTS:
                raise RuntimeError(
                    "Lost connection to the AI service repeatedly "
                    f"({exc}) after several retries. This is a network-level "
                    "issue (stale connection, brief upstream blip, or a "
                    "proxy/firewall closing the request mid-flight), not a "
                    "code bug - if it persists, check outbound network/proxy "
                    "settings, or try again in a moment."
                ) from exc
            # Force a fresh connection pool before retrying - reusing the
            # same one is what produced the drop in the first place.
            client = _reset_client()
            time.sleep(min(_BASE_RETRY_DELAY_SECONDS * (2 ** (attempt - 1)), 10.0))
    raise last_error  # pragma: no cover - unreachable, satisfies type checkers


def _generate_json(
    client: genai.Client,
    *,
    model: str,
    contents: list,
    system_instruction: str,
    max_output_tokens: int,
    label: str,
    response_schema=None,
):
    """Shared wrapper around a JSON-mode Gemini call used by every extraction/
    grading step. Three things routinely go wrong with a plain generate_content
    call, and all surface downstream in confusing ways rather than a clear error:

      1. The API call itself fails transiently (model overloaded/rate limited -
         e.g. "503 UNAVAILABLE ... currently experiencing high demand"). Handled
         by `_call_generate_content` above via retry with exponential backoff
         before we even get a response to look at.
      2. The response gets cut off mid-JSON because `max_output_tokens` was
         too low for how much content the model needed to return (this is
         what "Unterminated string" almost always means in practice - the
         model was still writing a string value when it ran out of tokens).
         We detect this via finish_reason == MAX_TOKENS and retry once with
         a doubled budget before giving up.
      3. The response is truncated/malformed for some other reason and
         json.loads() throws - we re-raise with a clear, actionable message
         instead of letting the raw JSONDecodeError (with no context about
         *which* Gemini call caused it) bubble up to the API layer.
    """
    budget = max_output_tokens
    last_response = None
    for attempt in range(2):
        config_kwargs = dict(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            max_output_tokens=budget,
        )
        if response_schema is not None:
            config_kwargs["response_schema"] = response_schema
        response = _call_generate_content(
            client,
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(**config_kwargs),
        )
        last_response = response
        finish_reason = _response_finish_reason(response)
        if finish_reason == "MAX_TOKENS" and attempt == 0:
            # Truncated - retry once with a much larger budget before
            # attempting to parse what we got.
            budget *= 2
            continue
        break

    # Primary path when a schema was given: Gemini's own schema-validated
    # parse. This is what actually prevents the recurring malformed-JSON
    # errors, since constrained decoding stops the bad tokens (stray quotes,
    # trailing commas, Python literals) from being generated at all.
    if response_schema is not None:
        try:
            parsed = last_response.parsed
        except Exception:
            parsed = None
        if parsed is not None:
            return _to_plain(parsed)

    text = getattr(last_response, "text", None) or ""
    try:
        return _extract_json(text)
    except json.JSONDecodeError as exc:
        # First try our own targeted sanitizer (fast, and precise for the
        # specific patterns we've seen: stray quotes, raw control chars,
        # trailing commas, Python literals).
        repaired = _try_repair_json(text)
        if repaired is not None:
            return repaired

        # Fall back to json_repair, a general-purpose JSON repair library -
        # it also handles cases our sanitizer doesn't (truncated/unterminated
        # strings, missing closing brackets, single-quoted JSON, etc.), so we
        # don't need to keep hand-patching new one-off malformed patterns
        # every time the model produces a new kind of broken output.
        try:
            cleaned = text.strip()
            match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
            if match:
                cleaned = match.group(1).strip()
            repaired = json_repair.loads(cleaned)
            # json_repair never raises on genuinely empty/unparseable input -
            # it just returns "" or {} - so treat those as "didn't help".
            if repaired not in ("", {}, []):
                return repaired
        except Exception:
            pass

        finish_reason = _response_finish_reason(last_response)
        hint = (
            " The model's response was cut off before it finished (likely too "
            "many questions/answers for one call) - try again, or split the "
            "document into smaller batches."
            if finish_reason == "MAX_TOKENS"
            else ""
        )
        # Show the text immediately around the failure point so the actual
        # malformed JSON is visible in logs instead of just a byte offset.
        start = max(0, exc.pos - 80)
        end = min(len(text), exc.pos + 80)
        snippet = text[start:end]
        raise ValueError(
            f"Gemini returned invalid JSON while {label} "
            f"(finish_reason={finish_reason!r}, {len(text)} chars received): "
            f"{exc.msg} at char {exc.pos}.{hint}\n"
            f"--- context around failure ---\n...{snippet}..."
        ) from exc


_PY_LITERAL_TO_JSON = {
    "None": "null",
    "True": "true",
    "False": "false",
    "NaN": "null",
    "Infinity": "null",
    "nan": "null",
    "undefined": "null",
}


def _sanitize_json_like(s: str) -> str:
    """Single character-level pass that fixes the most common ways Gemini's
    JSON-mode output breaks strict JSON parsing:
      1. A stray, unescaped `"` inside a string value (e.g. the model quoted
         a word in feedback text) - escaped unless it's genuinely closing
         the string (next non-space char is a JSON structural character).
      2. A raw/literal control character (newline, tab, carriage return)
         inside a string value instead of the escaped `\\n`/`\\t`/`\\r` -
         these are illegal inside JSON strings and abort the parse.
      3. Python-style literals (`None`/`True`/`False`/`NaN`) used outside of
         a string where JSON requires `null`/`true`/`false` - a frequent
         cause of "Expecting value" errors when the model lapses into
         Python syntax for a numeric-ish field.
    Structural whitespace (outside strings) is left untouched, and literal
    replacement only ever happens outside of string values, never inside one
    (so a feedback string that legitimately contains the word "None" is
    untouched).
    """
    out = []
    i = 0
    n = len(s)
    in_string = False
    ident_start = None

    def flush_ident(end: int):
        nonlocal ident_start
        if ident_start is None:
            return
        word = s[ident_start:end]
        out.append(_PY_LITERAL_TO_JSON.get(word, word))
        ident_start = None

    while i < n:
        ch = s[i]
        if ch == "\\" and in_string and i + 1 < n:
            out.append(ch)
            out.append(s[i + 1])
            i += 2
            continue
        if ch == '"':
            flush_ident(i)
            if not in_string:
                in_string = True
                out.append(ch)
                i += 1
                continue
            j = i + 1
            while j < n and s[j] in " \t\r\n":
                j += 1
            if j >= n or s[j] in ",:}]":
                in_string = False
                out.append(ch)
                i += 1
                continue
            out.append('\\"')
            i += 1
            continue
        if in_string:
            if ch in "\n\r\t":
                out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t"}[ch])
            else:
                out.append(ch)
            i += 1
            continue
        # Outside a string: buffer contiguous letters as a possible
        # Python-style literal token (None/True/False/NaN/...).
        if ch.isalpha() or ch == "_":
            if ident_start is None:
                ident_start = i
            i += 1
            continue
        flush_ident(i)
        out.append(ch)
        i += 1

    flush_ident(n)
    return "".join(out)


# Matches a comma followed by only whitespace/newlines then a closing
# `}` or `]` - i.e. a trailing comma, which is invalid JSON and is the
# usual cause of an "Expecting value" error right at the closing bracket.
_TRAILING_COMMA_RE = re.compile(r",(\s*[\]}])")


def _try_repair_json(text: str):
    """Best-effort fix for the most common ways Gemini's JSON-mode output
    fails strict parsing (stray unescaped quotes, raw control characters
    inside strings, trailing commas). Returns the parsed object on success,
    or None if repair didn't help.
    """
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if match:
        cleaned = match.group(1).strip()

    cleaned = _sanitize_json_like(cleaned)
    cleaned = _TRAILING_COMMA_RE.sub(r"\1", cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


QUESTION_EXTRACTION_SYSTEM_PROMPT = """You are an expert exam-paper reader.
You will be shown page images of a question paper, in order.
Extract every question (and every labelled sub-part) as a flat JSON array, in the
EXACT order they are printed - top to bottom, page 1 first, then page 2, etc.

Respond with ONLY a JSON array, no prose, no markdown fences. Each element:
{
  "id": "q1",               // unique slug: "q" + number, sub-parts get a letter suffix like "q11a"
  "number": "1",            // the question's display number as printed, digits only, e.g. "1", "11"
  "sub_part": null,         // the sub-part letter only (e.g. "a"), else null
  "text": "...",            // the full question text for just this part, cleaned up
  "max_marks": 2            // marks allotted if printed on the paper, else null
}

Sub-part rule (IMPORTANT):
A question printed with labelled parts like "11 (a) ..." and "11 (b) ..." must become
TWO SEPARATE entries in the array, not one combined entry:
  {"id": "q11a", "number": "11", "sub_part": "a", "text": "<text of part a only>", "max_marks": ...}
  {"id": "q11b", "number": "11", "sub_part": "b", "text": "<text of part b only>", "max_marks": ...}
This applies to any labelling style: "11(a)", "11 (a)", "11.a", "11 a)", etc. - always split
into one entry per sub-part, each carrying the same "number" and its own "sub_part".

Other rules:
- Preserve the exact printed order. Do not group, sort, or reorder questions by topic or number.
- If marks aren't printed anywhere, set "max_marks" to null. Do not guess.
- Every entry's "id" must be unique across the whole array.
"""


def _split_number_and_subpart(raw_number: str) -> tuple[str, str | None]:
    """
    Safety net: if the model left a sub-part label inside "number" instead of
    splitting it out (e.g. number="11(a)" or number="11 a"), pull it apart here.
    """
    if not raw_number:
        return "", None
    match = re.match(r"^\s*(\d+)\s*[\.\)]?\s*[\(]?\s*([a-zA-Z])\s*[\)]?\s*$", raw_number)
    if match:
        return match.group(1), match.group(2).lower()
    return raw_number.strip(), None


def _normalize_questions(raw: list[dict]) -> list[dict]:
    """
    Defensive pass over the model's output. We deliberately do NOT sort or
    regroup anything here - the array order from the model (which we prompt to
    be the printed order) is preserved exactly as-is. This only:
      - fills in any missing/malformed fields so downstream code never crashes
      - splits a sub-part label out of "number" if the model embedded it there
        instead of using the separate "sub_part" field
      - guarantees every "id" is unique (appending a counter on collision)
    """
    normalized: list[dict] = []
    seen_ids: set[str] = set()

    for i, item in enumerate(raw):
        if not isinstance(item, dict) or not item.get("text"):
            continue  # skip malformed/empty entries rather than crash the pipeline

        number = str(item.get("number") or "").strip()
        sub_part = item.get("sub_part")
        sub_part = str(sub_part).strip().lower() if sub_part else None

        if not sub_part:
            # Model may have left "11(a)" style labelling inside "number" itself.
            split_number, split_sub = _split_number_and_subpart(number)
            number, sub_part = split_number, split_sub

        raw_id = str(item.get("id") or "").strip() or f"q{number}{sub_part or ''}" or f"q{i + 1}"
        question_id = raw_id
        suffix = 1
        while question_id in seen_ids:
            suffix += 1
            question_id = f"{raw_id}-{suffix}"
        seen_ids.add(question_id)

        max_marks = item.get("max_marks")
        try:
            max_marks = float(max_marks) if max_marks is not None else None
        except (TypeError, ValueError):
            max_marks = None

        normalized.append(
            {
                "id": question_id,
                "number": number,
                "sub_part": sub_part,
                "text": str(item["text"]).strip(),
                "max_marks": max_marks,
            }
        )

    return normalized


def extract_questions(pages: list[RenderedPage]) -> list[dict]:
    client = _get_client()
    contents: list = ["Question paper pages, in order:"]
    for page in pages:
        contents.append(f"Page {page.page_number}:")
        contents.append(_image_part(page))
    contents.append("Extract all questions now, as the JSON array described.")

    parsed = _generate_json(
        client,
        model=settings.gemini_model,
        contents=contents,
        system_instruction=QUESTION_EXTRACTION_SYSTEM_PROMPT,
        max_output_tokens=8000,
        label="extracting questions",
        response_schema=list[_QuestionItem],
    )
    if not isinstance(parsed, list):
        raise ValueError("Expected a JSON array of questions from the model.")
    normalized = _normalize_questions(parsed)
    if not normalized:
        raise ValueError("No valid questions could be extracted from the question paper.")
    return normalized

ANSWER_MAPPING_SYSTEM_PROMPT = """You are an expert at reading handwritten exam answer sheets.
You will be shown page images of a student's answer sheet, in order, followed by
the list of questions from the question paper (as JSON).

Respond with ONLY a single JSON object, no prose, no markdown fences, shaped exactly like:
{
  "mappings": [
    {
      "question_id": "q1",         // must match the "id" from the given questions list
      "matched": true,              // false if no answer for this question could be found anywhere
      "regions": [                  // one entry per page the answer touches - see multi-page rule below
        {
          "page_number": 1,         // 1-indexed page in the answer sheet
          "bbox": {                 // tight box around just this answer's content on this page
            "x": 0.08,               // left edge, normalized 0-1 relative to page width
            "y": 0.12,               // top edge, normalized 0-1 relative to page height
            "width": 0.85,           // normalized 0-1 relative to page width
            "height": 0.18           // normalized 0-1 relative to page height
          }
        }
      ],
      "extracted_text": "...",      // your best transcription of the FULL answer across all its regions
      "confidence": 0.9             // your confidence in this match, 0-1
    }
  ],
  "unmatched_answers": [
    {
      "page_number": 2,             // page this content is on
      "bbox": {"x":0.1,"y":0.6,"width":0.8,"height":0.15},
      "extracted_text": "...",      // best transcription of this content
      "note": "..."                 // brief reason it doesn't map to a question, e.g. "labelled Q9, not on the question paper" or "illegible label" or "rough work / crossed out"
    }
  ]
}

Multi-page answer rule (IMPORTANT):
If a single answer's handwriting continues from one page onto the next (e.g. the
student runs out of space and keeps writing on the following page under the same
or no new label), that ONE answer must still be ONE entry in "mappings", but with
MULTIPLE items in its "regions" array - one region per page it appears on, each
with its own tight bbox for the content on that specific page. Do not split a
continued answer into two separate mapping entries, and do not merge two
different questions' answers into one entry just because they're on the same page.

Bbox precision rule (IMPORTANT):
- Anchor the bbox tightly to the actual ink/text pixels of THAT SPECIFIC answer's
  line(s) only - never include surrounding blank space, and never let it overlap
  into a neighbouring answer's line above or below it.
- "y" must be the top edge of the FIRST character's ink for this answer - not the
  vertical center of the line, and not the top of the whitespace gap before it.
- "height" must stop exactly where this answer's content ends - do not extend
  into the gap before the next line/answer starts.
- When answers are stacked closely together (e.g. one answer per line, many
  lines on a page), be extra careful that each bbox stays within its own line's
  ink and does not drift up or down onto an adjacent line.
- Double check the y-position against the visible text baseline before finalizing
  each bbox - a bbox that is shifted even slightly up or down from its answer's
  actual text is considered wrong.

Other rules:
- Look for question numbers/labels the student wrote (e.g. "Q1", "1.", "1)") to anchor matches.
  Do NOT assume answers appear in the same order as the question paper, or that every question's
  answer appears somewhere on the page you'd expect - students often answer out of order, skip
  around between pages, or leave gaps. Identify each answer purely by the number/label the student
  wrote next to it, wherever it physically appears in the document.
- Each bbox must tightly wrap only that content, not the whole page.
- If you cannot find an answer for a question anywhere in the document, set "matched": false and
  "regions": [] - do not guess or attach it to the wrong question.
- Any handwritten content on the answer sheet that is NOT part of a matched answer above - e.g. it's
  labelled with a number/letter that doesn't appear on the question paper, the label is illegible or
  missing, or it's clearly rough work/scratch work - must be reported in "unmatched_answers" instead
  of being silently ignored or force-matched to the nearest question.
- Return exactly one "mappings" element per input question, in the same order as the input list
  (this is just for matching them back up - it says nothing about where the answers physically are).
"""

def _clamp01(value, default=None) -> float | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, v))


def _normalize_bbox(raw_bbox) -> dict | None:
    if not isinstance(raw_bbox, dict):
        return None
    x = _clamp01(raw_bbox.get("x"))
    y = _clamp01(raw_bbox.get("y"))
    w = _clamp01(raw_bbox.get("width"))
    h = _clamp01(raw_bbox.get("height"))
    if None in (x, y, w, h):
        return None
    # Keep the box within the page instead of letting it spill over the edge.
    w = min(w, 1.0 - x)
    h = min(h, 1.0 - y)
    return {"x": x, "y": y, "width": max(w, 0.01), "height": max(h, 0.01)}


def _normalize_regions(raw_regions, num_answer_pages: int) -> list[dict]:
    """Validates each {page_number, bbox} region, dropping any that reference a
    nonexistent page or have unusable coordinates, so a partially-bad response
    from the model degrades gracefully instead of poisoning the whole answer."""
    if not isinstance(raw_regions, list):
        return []
    regions: list[dict] = []
    for r in raw_regions:
        if not isinstance(r, dict):
            continue
        try:
            page_number = int(r.get("page_number"))
        except (TypeError, ValueError):
            continue
        if not (1 <= page_number <= max(num_answer_pages, 1)):
            continue
        bbox = _normalize_bbox(r.get("bbox"))
        if bbox is None:
            continue
        regions.append({"page_number": page_number, "bbox": bbox})
    return regions


def _normalize_mappings(raw_mappings: list, questions: list[dict], num_answer_pages: int) -> list[dict]:
    """
    Defensive pass over the model's per-question mapping output. Guarantees:
      - EVERY input question gets exactly one output entry, in the same order as
        `questions` - "unanswered" is a first-class, always-present state.
      - entries for question_ids the model hallucinated (not in the input list)
        are dropped.
      - each region's page_number/bbox is validated (see _normalize_regions);
        a mapping left with zero valid regions is downgraded to unmatched.
      - confidence is clamped to [0, 1].
    This does not reorder anything - "questions answered out of order" is a
    property of where each match's regions physically land, not of array order.
    """
    by_id: dict[str, dict] = {}
    if isinstance(raw_mappings, list):
        for item in raw_mappings:
            if isinstance(item, dict) and item.get("question_id"):
                by_id[str(item["question_id"])] = item

    normalized: list[dict] = []
    for q in questions:
        qid = q["id"]
        item = by_id.get(qid)
        regions = _normalize_regions(item.get("regions"), num_answer_pages) if item else []

        if not item or not item.get("matched") or not regions:
            normalized.append(
                {
                    "question_id": qid,
                    "matched": False,
                    "regions": [],
                    "extracted_text": None,
                    "confidence": None,
                }
            )
            continue

        normalized.append(
            {
                "question_id": qid,
                "matched": True,
                "regions": regions,
                "extracted_text": (str(item["extracted_text"]).strip() if item.get("extracted_text") else None),
                "confidence": _clamp01(item.get("confidence"), default=0.5),
            }
        )

    return normalized


def _normalize_unmatched_answers(raw: list, num_answer_pages: int) -> list[dict]:
    """Validates the model's list of answer content that didn't map to any
    question, dropping entries with unusable page/bbox data and assigning a
    stable id to each of the rest."""
    if not isinstance(raw, list):
        return []
    normalized: list[dict] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        try:
            page_number = int(item.get("page_number"))
        except (TypeError, ValueError):
            continue
        if not (1 <= page_number <= max(num_answer_pages, 1)):
            continue
        bbox = _normalize_bbox(item.get("bbox"))
        if bbox is None:
            continue
        normalized.append(
            {
                "id": f"unmatched{i + 1}",
                "page_number": page_number,
                "bbox": bbox,
                "extracted_text": (str(item["extracted_text"]).strip() if item.get("extracted_text") else None),
                "note": (str(item["note"]).strip() if item.get("note") else None),
            }
        )
    return normalized


def extract_answer_mapping(pages: list[RenderedPage], questions: list[dict]) -> dict:
    """Returns {"mappings": [...], "unmatched_answers": [...]} - see the
    normalization helpers above for the exact shape of each."""
    client = _get_client()
    contents: list = ["Answer sheet pages, in order:"]
    for page in pages:
        contents.append(f"Page {page.page_number} (image size: {page.width}x{page.height}px):")
        contents.append(_image_part(page))

    slim_questions = [
        {
            "id": q["id"],
            "number": q.get("number"),
            "sub_part": q.get("sub_part"),
            "text": q["text"],
        }
        for q in questions
    ]
    contents.append(
        "Questions to locate on the answer sheet:\n"
        + json.dumps(slim_questions, ensure_ascii=False)
    )
    contents.append("Return the JSON object described now.")

    parsed = _generate_json(
        client,
        model=settings.gemini_model,
        contents=contents,
        system_instruction=ANSWER_MAPPING_SYSTEM_PROMPT,
        # Each mapped answer carries a bbox per region plus a full text
        # transcription (up to ~50+ words for subjective answers), so a
        # 20-question paper can easily need several thousand tokens more
        # than the old 6000 budget - that's what was truncating the JSON
        # and causing "Unterminated string" parse errors.
        max_output_tokens=16000,
        label="mapping answers to questions",
        response_schema=_AnswerMappingResponse,
    )
    if not isinstance(parsed, dict):
        raise ValueError("Expected a JSON object with 'mappings' from the model.")

    num_answer_pages = len(pages)
    return {
        "mappings": _normalize_mappings(parsed.get("mappings", []), questions, num_answer_pages),
        "unmatched_answers": _normalize_unmatched_answers(parsed.get("unmatched_answers", []), num_answer_pages),
    }