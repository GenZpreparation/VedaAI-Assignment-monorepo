import React, { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { uploadDocuments, ApiError } from "../api.js";
import {
  ChevronLeft,
  Clipboard,
  HelpCircle,
  Bell,
  Sparkles,
  ChevronDown,
  LayoutGrid,
  PenSquare,
  FileText,
  ClipboardList,
  BookOpen,
  Settings,
  Upload as UploadIcon,
  ArrowRight,
  Check,
  X,
  School,
  ListChecks,
  NotebookText,
  KeyRound,
  Menu,
} from "lucide-react";

const NAV_ITEMS = [
  { icon: LayoutGrid, label: "Home" },
  { icon: PenSquare, label: "My Classroom" },
  { icon: FileText, label: "Assignments" },
  { icon: ClipboardList, label: "Exams", active: true },
  { icon: BookOpen, label: "My Library" },
];

function UploadCard({ title, highlight, hint, file, onFile, onClear }) {
  const inputRef = useRef(null);

  return (
    <div
      onClick={() => !file && inputRef.current?.click()}
      className={`relative flex min-h-[140px] sm:min-h-[190px] flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed bg-white px-4 py-6 sm:px-6 sm:py-10 text-center transition-colors ${
        file
          ? "border-[#FF5A29]/40"
          : "border-gray-200 cursor-pointer hover:border-[#FF5A29]/50 hover:bg-orange-50/30"
      }`}
    >
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,image/*"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) onFile(f);
          e.target.value = "";
        }}
      />

      {file && (
        <button
          onClick={(e) => {
            e.stopPropagation();
            onClear();
          }}
          className="absolute right-3 top-3 rounded-full p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
          aria-label="Remove file"
        >
          <X size={16} />
        </button>
      )}

      <div
        className={`flex h-10 w-10 shrink-0 sm:h-11 sm:w-11 items-center justify-center rounded-xl ${
          file ? "bg-green-100" : "bg-gray-100"
        }`}
      >
        {file ? (
          <Check size={20} className="text-green-600" strokeWidth={2.5} />
        ) : (
          <UploadIcon size={18} className="text-gray-700" />
        )}
      </div>

      <div className="w-full min-w-0 px-2 sm:px-3">
        <p className="text-sm sm:text-[15px] font-semibold text-gray-900 break-words">
          {file ? (
            <span className="block truncate" title={file.name}>
              {file.name}
            </span>
          ) : (
            <>
              {title} <span className="text-[#FF5A29]">{highlight}</span>
            </>
          )}
        </p>
        <p className="mt-1 text-xs text-gray-400">
          {file ? `${(file.size / 1024 / 1024).toFixed(2)} MB` : hint}
        </p>
      </div>
    </div>
  );
}

export default function UploadPage() {
  const navigate = useNavigate();
  const [questionPaper, setQuestionPaper] = useState(null);
  const [answerSheet, setAnswerSheet] = useState(null);
  const [answerKey, setAnswerKey] = useState(null);
  const [gradingType, setGradingType] = useState("subjective"); // "subjective" | "objective"
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const bothUploaded = questionPaper && answerSheet;

  const handleStartMapping = async () => {
    if (!bothUploaded || isUploading) return;
    setUploadError(null);
    setIsUploading(true);
    try {
      const { session_id } = await uploadDocuments(
        questionPaper,
        answerSheet,
        gradingType,
        gradingType === "objective" ? answerKey : null
      );
      navigate("/loading", {
        state: {
          sessionId: session_id,
          questionPaperName: questionPaper.name,
          answerSheetName: answerSheet.name,
        },
      });
    } catch (err) {
      setUploadError(
        err instanceof ApiError
          ? err.message
          : "Couldn't reach the server. Is the backend running?"
      );
      setIsUploading(false);
    }
  };

  const SidebarContent = (
    <>
      <div className="mb-6 flex items-center justify-between px-1">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-black">
            <span className="text-sm font-bold text-white">V</span>
          </div>
          <span className="text-[17px] font-bold tracking-tight">VedaAI</span>
        </div>
        {/* Close button, mobile drawer only */}
        <button
          onClick={() => setSidebarOpen(false)}
          className="rounded-md p-1.5 text-gray-400 hover:bg-gray-50 lg:hidden"
          aria-label="Close menu"
        >
          <X size={18} />
        </button>
        <button className="hidden rounded-md p-1.5 text-gray-400 hover:bg-gray-50 lg:block">
          <LayoutGrid size={16} />
        </button>
      </div>

      <button className="mb-6 flex items-center justify-center gap-2 rounded-full bg-black py-2.5 text-[13px] font-semibold text-white shadow-sm">
        <Sparkles size={14} className="text-orange-300" />
        AI Teacher's Toolkit
      </button>

      <nav className="flex flex-col gap-1">
        {NAV_ITEMS.map(({ icon: Icon, label, active }) => (
          <button
            key={label}
            className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-left text-[14px] font-medium transition-colors ${
              active
                ? "bg-orange-50 text-gray-900"
                : "text-gray-500 hover:bg-gray-50"
            }`}
          >
            <Icon
              size={17}
              strokeWidth={active ? 2.4 : 2}
              className={active ? "text-gray-900" : "text-gray-400"}
            />
            {label}
          </button>
        ))}
      </nav>

      <div className="mt-auto flex flex-col gap-3">
        <button className="flex items-center gap-3 rounded-lg px-3 py-2.5 text-left text-[14px] font-medium text-gray-500 hover:bg-gray-50">
          <Settings size={17} className="text-gray-400" />
          Settings
        </button>
        <div className="flex items-center gap-3 rounded-xl bg-gray-50 px-3 py-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-green-100">
            <School size={16} className="text-green-700" />
          </div>
          <div className="min-w-0 leading-tight">
            <p className="truncate text-[13px] font-semibold text-gray-900">Delhi Public School</p>
            <p className="truncate text-[11px] text-gray-400">Bokaro Steel City</p>
          </div>
        </div>
      </div>
    </>
  );

  return (
    <div
      className="flex h-screen w-full overflow-hidden bg-white text-gray-900"
      style={{ fontFamily: "Inter, ui-sans-serif, system-ui" }}
    >
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-30 bg-black/30 lg:hidden"
        />
      )}

      {/* Sidebar: static on desktop, slide-in drawer on mobile */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 max-w-[80vw] shrink-0 flex-col overflow-y-auto border-r border-gray-100 bg-white px-4 py-5 transition-transform duration-200 ease-out
        lg:static lg:z-auto lg:max-w-none lg:translate-x-0
        ${sidebarOpen ? "translate-x-0" : "-translate-x-full"}`}
      >
        {SidebarContent}
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Top bar */}
        <header className="flex shrink-0 items-center justify-between gap-2 border-b border-gray-100 px-4 py-3 sm:px-6 sm:py-4">
          <div className="flex min-w-0 items-center gap-2 sm:gap-3 text-[15px] font-medium text-gray-600">
            <button
              onClick={() => setSidebarOpen(true)}
              className="shrink-0 rounded-md p-1 text-gray-500 hover:bg-gray-50 lg:hidden"
              aria-label="Open menu"
            >
              <Menu size={20} />
            </button>
            <ChevronLeft size={18} className="hidden shrink-0 text-gray-500 sm:block" />
            <Clipboard size={16} className="hidden shrink-0 text-gray-400 sm:block" />
            <span className="truncate">Exams</span>
          </div>
          <div className="flex shrink-0 items-center gap-3 sm:gap-4">
            <HelpCircle size={18} className="hidden text-gray-400 sm:block" />
            <div className="relative">
              <Bell size={18} className="text-gray-400" />
              <span className="absolute -right-0.5 -top-0.5 h-1.5 w-1.5 rounded-full bg-red-500" />
            </div>
            <Sparkles size={18} className="hidden text-gray-400 sm:block" />
            <div className="flex items-center gap-2 pl-0 sm:pl-2">
              <div className="h-7 w-7 shrink-0 overflow-hidden rounded-full bg-gray-200" />
              <span className="hidden max-w-[140px] truncate text-[14px] font-medium text-gray-700 md:inline">
                Madhur Rastogi
              </span>
              <ChevronDown size={14} className="hidden text-gray-400 md:inline" />
            </div>
          </div>
        </header>

        {/* Content — top-aligned + scrollable, no flex-centering clip */}
        <main
          className="flex-1 overflow-y-auto px-4 py-8 sm:px-6 sm:py-12"
          style={{
            background:
              "radial-gradient(circle at 50% 0%, #f3f1ef 0%, #e5e3e0 60%, #dedcda 100%)",
          }}
        >
          <div className="mx-auto w-full max-w-2xl text-center">
            <h1 className="text-2xl font-bold leading-snug text-gray-900 sm:text-4xl sm:leading-tight">
              Upload{" "}
              <span className="inline-block rounded-lg bg-orange-100 px-2 text-[#FF5A29]">
                Question Paper &amp; Answer Sheets
              </span>
            </h1>
            <p className="mt-3 text-sm text-gray-500 sm:text-[15px]">
              Upload both files to get started
            </p>

            {/* Grading type selector */}
            <div className="mt-6 flex flex-col items-center gap-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">
                How should this be graded?
              </p>
              <div className="inline-flex flex-wrap justify-center rounded-full border border-gray-200 bg-white p-1 shadow-sm">
                <button
                  type="button"
                  onClick={() => setGradingType("objective")}
                  className={`flex items-center gap-1.5 whitespace-nowrap rounded-full px-3 py-2 text-[12px] sm:px-4 sm:text-[13px] font-semibold transition-colors ${
                    gradingType === "objective"
                      ? "bg-[#FF5A29] text-white shadow-sm"
                      : "text-gray-500 hover:text-gray-800"
                  }`}
                >
                  <ListChecks size={14} />
                  Objective
                </button>
                <button
                  type="button"
                  onClick={() => setGradingType("subjective")}
                  className={`flex items-center gap-1.5 whitespace-nowrap rounded-full px-3 py-2 text-[12px] sm:px-4 sm:text-[13px] font-semibold transition-colors ${
                    gradingType === "subjective"
                      ? "bg-[#FF5A29] text-white shadow-sm"
                      : "text-gray-500 hover:text-gray-800"
                  }`}
                >
                  <NotebookText size={14} />
                  Subjective
                </button>
              </div>
              <p className="max-w-md px-2 text-[12px] leading-snug text-gray-400">
                {gradingType === "objective"
                  ? "Short/one-word answers - matched against an answer key you upload, with marks + correct/incorrect."
                  : "Long-form answers - graded by AI with marks and per-question feedback."}
              </p>
            </div>

            {/* Illustration */}
            <div className="my-6 flex justify-center sm:my-8">
              <div className="relative flex h-24 w-24 items-center justify-center rounded-full bg-orange-100/70 ring-4 ring-orange-50 sm:h-32 sm:w-32 sm:ring-8">
                <div className="flex h-16 w-16 items-center justify-center rounded-full bg-orange-200/60 text-3xl sm:h-20 sm:w-20 sm:text-4xl">
                  🧑‍🏫
                </div>
                <span className="absolute -left-1 top-2 h-2.5 w-2.5 rounded-full bg-[#FF5A29] sm:h-3 sm:w-3" />
                <span className="absolute -right-1 top-4 h-2.5 w-2.5 rounded-full bg-[#FF5A29] sm:h-3 sm:w-3" />
                <span className="absolute bottom-1 left-1 h-2.5 w-2.5 rounded-full bg-[#FF5A29] sm:h-3 sm:w-3" />
                <span className="absolute bottom-3 right-0 h-2.5 w-2.5 rounded-full bg-[#FF5A29] sm:h-3 sm:w-3" />
              </div>
            </div>

            <div
              className={`grid grid-cols-1 gap-4 sm:gap-5 ${
                gradingType === "objective" ? "sm:grid-cols-2 md:grid-cols-3" : "sm:grid-cols-2"
              }`}
            >
              <UploadCard
                title="Upload"
                highlight="Question Paper"
                hint="Max 10MB"
                file={questionPaper}
                onFile={setQuestionPaper}
                onClear={() => setQuestionPaper(null)}
              />
              <UploadCard
                title="Upload"
                highlight="Answer Sheet"
                hint="Max 10MB"
                file={answerSheet}
                onFile={setAnswerSheet}
                onClear={() => setAnswerSheet(null)}
              />
              {gradingType === "objective" && (
                <UploadCard
                  title="Upload"
                  highlight="Answer Key"
                  hint="Optional · Max 10MB"
                  file={answerKey}
                  onFile={setAnswerKey}
                  onClear={() => setAnswerKey(null)}
                />
              )}
            </div>
            {gradingType === "objective" && !answerKey && (
              <p className="mt-3 flex items-center justify-center gap-1.5 px-2 text-center text-xs text-amber-600">
                <KeyRound size={12} className="shrink-0" />
                No answer key uploaded - questions will be graded by AI instead of exact matching.
              </p>
            )}

            <button
              onClick={handleStartMapping}
              disabled={!bothUploaded || isUploading}
              className={`mt-8 inline-flex w-full items-center justify-center gap-2 rounded-full px-6 py-2.5 text-[14px] font-semibold transition-colors sm:w-auto ${
                bothUploaded && !isUploading
                  ? "bg-[#FF5A29] text-white shadow-md hover:bg-[#E84E20]"
                  : "cursor-not-allowed bg-gray-300 text-gray-100"
              }`}
            >
              {isUploading ? "Uploading..." : "Start Mapping"}
              {!isUploading && <ArrowRight size={15} />}
            </button>
            {uploadError ? (
              <p className="mt-3 text-xs font-medium text-rose-500">{uploadError}</p>
            ) : (
              <p className="mt-3 px-2 text-xs text-gray-400">
                Once both files are uploaded, you'll be able to map answers with questions
              </p>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}