import React, { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ChevronLeft,
  Clipboard,
  HelpCircle,
  Bell,
  Sparkles,
  ChevronDown,
  ChevronUp,
  Minus,
  Plus,
  LayoutGrid,
  PenSquare,
  FileText,
  ClipboardList,
  BookOpen,
  School,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  CircleDashed,
  MinusCircle,
  Sigma,
} from "lucide-react";
import { getSessionResult, resolveImageUrl } from "../api.js";

const NAV_ITEMS = [
  { icon: LayoutGrid, label: "Home" },
  { icon: PenSquare, label: "My Classroom" },
  { icon: FileText, label: "Assignments" },
  { icon: ClipboardList, label: "Exams", active: true },
  { icon: BookOpen, label: "My Library" },
];

function matchColor(mapping) {
  if (!mapping || !mapping.matched) return { text: "text-rose-600", dot: "bg-rose-500" };
  const confidence = mapping.confidence ?? 1;
  if (confidence >= 0.8) return { text: "text-emerald-600", dot: "bg-emerald-500" };
  if (confidence >= 0.5) return { text: "text-amber-600", dot: "bg-amber-500" };
  return { text: "text-rose-600", dot: "bg-rose-500" };
}

function verdictStyle(verdict) {
  switch (verdict) {
    case "correct":
      return { icon: CheckCircle2, text: "text-emerald-600", bg: "bg-emerald-50", label: "Correct" };
    case "partial":
      return { icon: AlertTriangle, text: "text-amber-600", bg: "bg-amber-50", label: "Partial" };
    case "incorrect":
      return { icon: XCircle, text: "text-rose-600", bg: "bg-rose-50", label: "Incorrect" };
    case "unanswered":
      // Deliberately distinct from "incorrect" (neutral slate, not red) -
      // this means the student didn't attempt the question at all, which
      // is a different signal for the teacher than a wrong answer.
      return { icon: MinusCircle, text: "text-slate-500", bg: "bg-slate-100", label: "Unanswered" };
    default:
      return { icon: CircleDashed, text: "text-gray-400", bg: "bg-gray-50", label: "Ungraded" };
  }
}

function methodLabel(method) {
  switch (method) {
    case "rule_based":
      return "Matched against answer key";
    case "ai_objective":
      return "AI graded (no answer key)";
    case "ai_subjective":
      return "AI graded";
    default:
      return null;
  }
}

function GradingSummaryBar({ gradingType, hasAnswerKey, summary }) {
  if (!summary) return null;
  const pct = summary.percentage;
  return (
    <div className="border-b border-gray-100 px-3 py-3 sm:px-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-orange-100 text-[#FF5A29]">
            <Sigma size={15} />
          </div>
          <div className="min-w-0">
            <p className="text-[13px] font-bold text-gray-900">
              {summary.total_marks_awarded} / {summary.total_max_marks || "?"}
              {typeof pct === "number" && (
                <span className="ml-1.5 font-normal text-gray-400">({pct}%)</span>
              )}
            </p>
            <p className="truncate text-[11px] text-gray-400">
              {gradingType === "objective"
                ? hasAnswerKey
                  ? "Objective · graded against answer key"
                  : "Objective · AI graded (no answer key)"
                : "Subjective · AI graded with feedback"}
            </p>
          </div>
        </div>
        <span className="shrink-0 text-[11px] font-medium text-gray-400">
          {summary.graded_count}/{summary.total_count} graded
        </span>
      </div>
    </div>
  );
}

function QuestionRow({ q, mapping, grading, isSelected, onSelect, onJumpToPage }) {
  const c = matchColor(mapping);
  const label = q.sub_part ? `${q.number}${q.sub_part}` : q.number;
  const pages = (mapping?.regions || []).map((r) => r.page_number);
  const spansMultiplePages = pages.length > 1;
  const v = verdictStyle(grading?.verdict);
  const VerdictIcon = v.icon;
  const method = methodLabel(grading?.method);

  return (
    <div
      onClick={() => onSelect(q.id)}
      className={`cursor-pointer rounded-xl border px-3 py-3 transition-colors ${
        isSelected
          ? "border-[#FF5A29] bg-orange-50/60"
          : "border-transparent hover:bg-gray-50"
      }`}
    >
      <div className="flex items-start gap-3">
        <div
          className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
            isSelected ? "bg-[#FF5A29] text-white" : "bg-gray-100 text-gray-600"
          }`}
        >
          {label || "?"}
        </div>
        <p className="min-w-0 flex-1 text-[13.5px] leading-snug text-gray-800">{q.text}</p>
        <div className="flex shrink-0 flex-wrap items-center justify-end gap-2">
          {grading && grading.verdict && grading.verdict !== "ungraded" ? (
            <span className={`flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${v.bg} ${v.text}`}>
              <VerdictIcon size={11} />
              {grading.verdict === "unanswered"
                ? "Unanswered"
                : `${grading.marks_awarded}${typeof q.max_marks === "number" ? `/${q.max_marks}` : ""}`}
            </span>
          ) : (
            typeof q.max_marks === "number" && (
              <span className="text-[12px] font-medium text-gray-400">{q.max_marks} pts</span>
            )
          )}
          <span
            className={`h-2 w-2 rounded-full ${c.dot}`}
            title={mapping?.matched ? "Answer found" : "No answer found"}
          />
          {isSelected ? (
            <ChevronUp size={15} className="text-gray-400" />
          ) : (
            <ChevronDown size={15} className="text-gray-400" />
          )}
        </div>
      </div>

      {isSelected && (
        <div className="ml-0 mt-2 space-y-2 sm:ml-9">
          <div className="rounded-lg border border-orange-200 bg-white px-3 py-2">
            {mapping?.matched ? (
              <>
                <p className="mb-1 flex flex-wrap items-center gap-2 text-[11px] font-bold uppercase tracking-wide text-[#FF5A29]">
                  Transcribed answer
                  {typeof mapping.confidence === "number" && (
                    <span className="rounded-full bg-orange-100 px-1.5 py-0.5 text-[10px] font-semibold text-[#FF5A29]">
                      {Math.round(mapping.confidence * 100)}% confidence
                    </span>
                  )}
                </p>
                <p className="text-[12.5px] leading-snug text-gray-600">
                  {mapping.extracted_text || "(no transcription available)"}
                </p>
                <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px] text-gray-400">
                  {spansMultiplePages && <span className="font-medium text-[#FF5A29]">Spans multiple pages:</span>}
                  {pages.map((p) => (
                    <button
                      key={p}
                      onClick={(e) => {
                        e.stopPropagation();
                        onJumpToPage(p);
                      }}
                      className="rounded-full border border-gray-200 bg-gray-50 px-2 py-0.5 font-medium text-gray-600 hover:border-[#FF5A29] hover:text-[#FF5A29]"
                    >
                      Page {p}
                    </button>
                  ))}
                </div>
              </>
            ) : (
              <p className="text-[12.5px] leading-snug text-gray-500">
                No matching answer was found on the answer sheet for this question.
              </p>
            )}
          </div>

          {grading && grading.verdict !== "ungraded" && (
            <div className={`rounded-lg border px-3 py-2 ${v.bg} border-transparent`}>
              <p className={`mb-1 flex flex-wrap items-center gap-1.5 text-[11px] font-bold uppercase tracking-wide ${v.text}`}>
                <VerdictIcon size={12} />
                {v.label}
                {method && (
                  <span className="rounded-full bg-white/70 px-1.5 py-0.5 text-[10px] font-semibold text-gray-500">
                    {method}
                  </span>
                )}
              </p>
              {grading.feedback && (
                <p className="text-[12.5px] leading-snug text-gray-700">{grading.feedback}</p>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function UnmatchedAnswerRow({ u, isSelected, onSelect }) {
  return (
    <div
      onClick={() => onSelect(u.id)}
      className={`cursor-pointer rounded-xl border px-3 py-2.5 transition-colors ${
        isSelected ? "border-amber-400 bg-amber-50/70" : "border-transparent hover:bg-gray-50"
      }`}
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle size={14} className="mt-0.5 shrink-0 text-amber-500" />
        <div className="min-w-0 flex-1">
          <p className="text-[12.5px] leading-snug text-gray-700">
            {u.extracted_text || "(illegible content)"}
          </p>
          <p className="mt-0.5 text-[11px] text-gray-400">
            Page {u.page_number}
            {u.note ? ` · ${u.note}` : ""}
          </p>
        </div>
      </div>
    </div>
  );
}

// Bounding boxes returned by the OCR/mapping pipeline are already fairly
// tight around the text. Drawing the highlight at those exact coordinates
// makes the box border cut straight through the glyphs at the very edge, so
// we pad it outward a little so the border sits clearly around the text
// instead of on top of it.
//
// The padding amount is expressed as a fraction of the BOX'S OWN size, not
// the whole page, and capped to a small absolute ceiling. Pages vary hugely
// in how densely packed the lines are - a page listing many short answers
// stacked with only a few pixels of gap between them vs. a page with
// generous spacing around a single long answer. A fixed padding tied to the
// page height (e.g. "1.2% of page height") looks right on a sparse page but
// is easily bigger than the real gap on a dense one, so the highlight ends
// up overlapping the neighbouring line's text instead of framing just the
// intended answer. Scaling to the box's own height/width - and capping it -
// keeps the highlight visually consistent without ever eating into whatever
// sits directly above, below, or beside it.
const BBOX_PAD_X_RATIO = 0.06; // relative to the box's own width
const BBOX_PAD_Y_RATIO = 0.08; // relative to the box's own height
const BBOX_PAD_X_MAX = 0.008; // absolute ceiling, ~0.8% of page width
const BBOX_PAD_Y_MAX = 0.005; // absolute ceiling, ~0.5% of page height

function padBbox(bbox) {
  const padX = Math.min(bbox.width * BBOX_PAD_X_RATIO, BBOX_PAD_X_MAX);
  const padY = Math.min(bbox.height * BBOX_PAD_Y_RATIO, BBOX_PAD_Y_MAX);
  const x = Math.max(0, bbox.x - padX);
  const y = Math.max(0, bbox.y - padY);
  const right = Math.min(1, bbox.x + bbox.width + padX);
  const bottom = Math.min(1, bbox.y + bbox.height + padY);
  return { x, y, width: right - x, height: bottom - y };
}

function AnswerSheetPage({ page, bbox, unmatchedBbox, highlightRef }) {
  if (!page) {
    return (
      <div className="flex h-64 items-center justify-center rounded-md bg-white/5 text-sm text-white/50">
        No page to display
      </div>
    );
  }
  const paddedBbox = bbox ? padBbox(bbox) : null;
  const paddedUnmatchedBbox = unmatchedBbox ? padBbox(unmatchedBbox) : null;
  return (
    <div className="relative mx-auto w-full max-w-[720px] overflow-hidden rounded-md bg-white shadow-sm">
      <img
        src={resolveImageUrl(page.image_url)}
        alt={`Answer sheet page ${page.page_number}`}
        className="block w-full select-none"
        draggable={false}
        onLoad={() => {
          // The highlight's scroll-into-view can fire before the image has
          // finished loading (and therefore before the page has its real
          // rendered height), which would scroll to the wrong spot. Re-run
          // it once the image is actually laid out.
          highlightRef?.current?.scrollIntoView({
            behavior: "smooth",
            block: "center",
            inline: "nearest",
          });
        }}
      />
      {paddedBbox && (
        <div
          ref={highlightRef}
          className="pointer-events-none absolute rounded-sm border-2 border-emerald-500 bg-emerald-400/15 shadow-[0_0_0_9999px_rgba(0,0,0,0.15)]"
          style={{
            left: `${paddedBbox.x * 100}%`,
            top: `${paddedBbox.y * 100}%`,
            width: `${paddedBbox.width * 100}%`,
            height: `${paddedBbox.height * 100}%`,
          }}
        />
      )}
      {paddedUnmatchedBbox && (
        <div
          ref={paddedBbox ? undefined : highlightRef}
          className="pointer-events-none absolute rounded-sm border-2 border-dashed border-amber-500 bg-amber-400/10 shadow-[0_0_0_9999px_rgba(0,0,0,0.15)]"
          style={{
            left: `${paddedUnmatchedBbox.x * 100}%`,
            top: `${paddedUnmatchedBbox.y * 100}%`,
            width: `${paddedUnmatchedBbox.width * 100}%`,
            height: `${paddedUnmatchedBbox.height * 100}%`,
          }}
        />
      )}
    </div>
  );
}

export default function MappingScreen() {
  const navigate = useNavigate();
  const location = useLocation();
  const sessionId = location.state?.sessionId;

  const [result, setResult] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [selectedUnmatchedId, setSelectedUnmatchedId] = useState(null);
  const [zoom, setZoom] = useState(100);
  const [page, setPage] = useState(1);
  // Drives which pane is visible on narrow (mobile) screens, where the
  // desktop's side-by-side layout collapses into a single-column tabbed
  // view - "questions" or "sheet". Ignored at md breakpoint and above,
  // where both panes render side by side regardless of this value.
  const [mobileTab, setMobileTab] = useState("questions");
  const highlightRef = useRef(null);

  useEffect(() => {
    if (!sessionId) {
      navigate("/", { replace: true });
      return;
    }
    let cancelled = false;
    getSessionResult(sessionId)
      .then((data) => {
        if (cancelled) return;
        setResult(data);
        if (data.questions.length > 0) setSelectedId(data.questions[0].id);
      })
      .catch((err) => {
        if (cancelled) return;
        setLoadError(err.message || "Failed to load results.");
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId, navigate]);

  const selectedMapping = useMemo(() => {
    if (!result || !selectedId) return null;
    return result.mappings[selectedId] || null;
  }, [result, selectedId]);

  const selectedUnmatched = useMemo(() => {
    if (!result || !selectedUnmatchedId) return null;
    return result.unmatched_answers.find((u) => u.id === selectedUnmatchedId) || null;
  }, [result, selectedUnmatchedId]);

  const totalPages = result?.answer_sheet.total_pages ?? 0;

  const currentPageInfo = useMemo(() => {
    if (!result) return null;
    return result.answer_sheet.pages.find((p) => p.page_number === page) || null;
  }, [result, page]);

  const handleSelectQuestion = (id) => {
    // Toggle: clicking an already-open question closes it instead of
    // re-selecting it (setSelectedId to the same id was a no-op state
    // change, which is why "close" previously appeared to do nothing).
    if (selectedId === id) {
      setSelectedId(null);
      return;
    }
    setSelectedId(id);
    setSelectedUnmatchedId(null);
    const mapping = result?.mappings[id];
    const firstRegion = mapping?.matched ? mapping.regions[0] : null;
    if (firstRegion) setPage(firstRegion.page_number);
  };

  const handleJumpToPage = (id, p) => {
    setSelectedId(id);
    setSelectedUnmatchedId(null);
    setPage(p);
    // On mobile the answer sheet lives behind its own tab, so an explicit
    // "jump to this page" click should also bring that tab into view -
    // otherwise the tap appears to do nothing.
    setMobileTab("sheet");
  };

  const handleSelectUnmatched = (id) => {
    if (selectedUnmatchedId === id) {
      setSelectedUnmatchedId(null);
      return;
    }
    setSelectedUnmatchedId(id);
    setSelectedId(null);
    const u = result?.unmatched_answers.find((item) => item.id === id);
    if (u) setPage(u.page_number);
  };

  // Auto-scroll the answer sheet viewer so the highlighted answer region is
  // always brought into view when a question (or unmatched answer) is
  // selected, or when jumping to a different page of a multi-page answer -
  // otherwise, for an answer near the bottom of a long page, the highlight
  // renders off-screen and the teacher has to manually scroll to find it.
  useEffect(() => {
    if (highlightRef.current) {
      highlightRef.current.scrollIntoView({
        behavior: "smooth",
        block: "center",
        inline: "nearest",
      });
    }
  }, [selectedId, selectedUnmatchedId, page]);

  if (loadError) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-white text-gray-900">
        <div className="flex max-w-sm flex-col items-center px-4 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-rose-50 text-2xl">⚠️</div>
          <p className="mt-5 text-[17px] font-bold text-gray-900">Couldn't load results</p>
          <p className="mt-1 text-sm text-gray-500">{loadError}</p>
          <button
            onClick={() => navigate("/")}
            className="mt-6 inline-flex items-center gap-2 rounded-full bg-[#FF5A29] px-5 py-2 text-[13px] font-semibold text-white shadow-sm hover:bg-[#E84E20]"
          >
            Back to upload
          </button>
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-white text-gray-900">
        <p className="text-sm text-gray-400">Loading results...</p>
      </div>
    );
  }

  // A matched answer can have a region on the currently viewed page even if
  // it also has other regions on other pages (multi-page answers) - find the
  // one for THIS page specifically.
  const bboxForDisplay =
    (selectedMapping?.matched &&
      selectedMapping.regions.find((r) => r.page_number === page)?.bbox) ||
    null;

  const unmatchedBboxForDisplay =
    (selectedUnmatched && selectedUnmatched.page_number === page && selectedUnmatched.bbox) || null;

  return (
    <div className="flex h-screen w-full bg-white text-gray-900" style={{ fontFamily: "Inter, ui-sans-serif, system-ui" }}>
      {/* Collapsed sidebar - desktop / tablet only. On mobile this nav lives
          in a bottom bar or hamburger menu elsewhere in the app, so it's
          hidden here rather than squeezed into the narrow viewport. */}
      <aside className="hidden w-16 shrink-0 flex-col items-center gap-3 border-r border-gray-100 py-5 md:flex">
        <div className="mb-2 flex h-9 w-9 items-center justify-center rounded-lg bg-black">
          <span className="text-sm font-bold text-white">V</span>
        </div>
        <div className="mb-2 flex h-9 w-9 items-center justify-center rounded-full bg-black ring-2 ring-[#FF5A29]/60">
          <Sparkles size={15} className="text-orange-300" />
        </div>
        <nav className="flex flex-col gap-1">
          {NAV_ITEMS.map(({ icon: Icon, label, active }) => (
            <button
              key={label}
              title={label}
              className={`flex h-9 w-9 items-center justify-center rounded-lg transition-colors ${
                active ? "bg-orange-50 text-gray-900" : "text-gray-400 hover:bg-gray-50"
              }`}
            >
              <Icon size={16} strokeWidth={active ? 2.4 : 2} />
            </button>
          ))}
        </nav>
        <div className="mt-auto flex h-9 w-9 items-center justify-center rounded-full bg-gray-50">
          <School size={15} className="text-green-700" />
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="flex items-center justify-between border-b border-gray-100 px-3 py-3 sm:px-5">
          <div className="flex min-w-0 items-center gap-2 text-[15px] font-medium text-gray-600 sm:gap-3">
            <button onClick={() => navigate("/")} aria-label="Back to upload" className="shrink-0">
              <ChevronLeft size={18} className="text-gray-500" />
            </button>
            <Clipboard size={16} className="hidden shrink-0 text-gray-400 sm:block" />
            <span className="truncate">Exams</span>
          </div>
          <div className="flex shrink-0 items-center gap-2.5 sm:gap-4">
            <HelpCircle size={18} className="hidden text-gray-400 sm:block" />
            <div className="relative">
              <Bell size={18} className="text-gray-400" />
              <span className="absolute -right-0.5 -top-0.5 h-1.5 w-1.5 rounded-full bg-red-500" />
            </div>
            <Sparkles size={18} className="hidden text-gray-400 sm:block" />
            <div className="flex items-center gap-2 sm:pl-2">
              <div className="h-7 w-7 shrink-0 overflow-hidden rounded-full bg-gray-200" />
              <span className="hidden text-[14px] font-medium text-gray-700 md:inline">Madhur Rastogi</span>
              <ChevronDown size={14} className="hidden text-gray-400 md:inline" />
            </div>
          </div>
        </header>

        {/* Mobile-only tab switcher: replaces the desktop's side-by-side
            panes with a single view the person flips between, since both
            panes can't comfortably fit a narrow screen at once. */}
        <div className="border-b border-gray-100 px-3 py-2.5 md:hidden">
          <div className="flex rounded-full bg-gray-100 p-1">
            <button
              onClick={() => setMobileTab("questions")}
              className={`flex-1 rounded-full py-1.5 text-[13px] font-semibold transition-colors ${
                mobileTab === "questions" ? "bg-gray-900 text-white shadow-sm" : "text-gray-500"
              }`}
            >
              Questions
            </button>
            <button
              onClick={() => setMobileTab("sheet")}
              className={`flex-1 rounded-full py-1.5 text-[13px] font-semibold transition-colors ${
                mobileTab === "sheet" ? "bg-gray-900 text-white shadow-sm" : "text-gray-500"
              }`}
            >
              Answer Sheet
            </button>
          </div>
        </div>

        {/* Two-pane content: side by side from md up; on mobile only the
            pane matching mobileTab is rendered, at full width. */}
        <div className="flex flex-1 overflow-hidden">
          {/* Left: extracted questions + unmatched answers */}
          <section
            className={`${
              mobileTab === "questions" ? "flex" : "hidden"
            } w-full shrink-0 flex-col md:flex md:w-[420px] md:border-r md:border-gray-100`}
          >
            <div className="flex items-center justify-between border-b border-gray-100 px-4 py-3">
              <h2 className="text-[14px] font-bold text-gray-900">
                Extracted Questions{" "}
                <span className="font-normal text-gray-400">
                  ({result.questions.length} from question paper)
                </span>
              </h2>
            </div>
            <GradingSummaryBar
              gradingType={result.grading_type}
              hasAnswerKey={result.has_answer_key}
              summary={result.grading_summary}
            />
            <div className="flex-1 space-y-1 overflow-y-auto px-2 py-2">
              {result.questions.map((q) => (
                <QuestionRow
                  key={q.id}
                  q={q}
                  mapping={result.mappings[q.id]}
                  grading={result.grading?.[q.id]}
                  isSelected={selectedId === q.id}
                  onSelect={handleSelectQuestion}
                  onJumpToPage={(p) => handleJumpToPage(q.id, p)}
                />
              ))}

              {result.unmatched_answers.length > 0 && (
                <div className="mt-3 border-t border-gray-100 pt-3">
                  <h3 className="mb-1.5 flex items-center gap-1.5 px-1 text-[12px] font-bold uppercase tracking-wide text-amber-600">
                    <AlertTriangle size={13} />
                    Unmatched answers ({result.unmatched_answers.length})
                  </h3>
                  <p className="mb-2 px-1 text-[11.5px] leading-snug text-gray-400">
                    Handwritten content found on the answer sheet that couldn't be tied to a
                    specific question.
                  </p>
                  <div className="space-y-1">
                    {result.unmatched_answers.map((u) => (
                      <UnmatchedAnswerRow
                        key={u.id}
                        u={u}
                        isSelected={selectedUnmatchedId === u.id}
                        onSelect={handleSelectUnmatched}
                      />
                    ))}
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Right: answer sheet viewer */}
          <section
            className={`${
              mobileTab === "sheet" ? "flex" : "hidden"
            } w-full flex-1 flex-col bg-[#1c1c1e] md:flex`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 sm:px-4">
              <span className="text-[13px] font-semibold text-white">Answer Sheet</span>
              <div className="flex flex-wrap items-center gap-2.5 sm:gap-4">
                <div className="flex items-center gap-2 rounded-full bg-white/10 px-2 py-1">
                  <button
                    onClick={() => setZoom((z) => Math.max(50, z - 10))}
                    className="flex h-5 w-5 items-center justify-center rounded-full text-white hover:bg-white/10"
                  >
                    <Minus size={12} />
                  </button>
                  <span className="w-9 text-center text-[12px] text-white">{zoom}%</span>
                  <button
                    onClick={() => setZoom((z) => Math.min(200, z + 10))}
                    className="flex h-5 w-5 items-center justify-center rounded-full text-white hover:bg-white/10"
                  >
                    <Plus size={12} />
                  </button>
                </div>
                <div className="flex items-center gap-2 text-[12px] text-white/80">
                  <button
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className="disabled:opacity-30"
                  >
                    <ChevronLeft size={14} />
                  </button>
                  <span className="whitespace-nowrap">
                    Page {page} of {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className="disabled:opacity-30"
                  >
                    <ChevronDown size={14} className="-rotate-90" />
                  </button>
                </div>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto bg-[#e9e9ea] px-3 py-4 sm:px-6 sm:py-6">
              <div style={{ transform: `scale(${zoom / 100})`, transformOrigin: "top center" }}>
                <AnswerSheetPage
                  page={currentPageInfo}
                  bbox={bboxForDisplay}
                  unmatchedBbox={unmatchedBboxForDisplay}
                  highlightRef={highlightRef}
                />
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}