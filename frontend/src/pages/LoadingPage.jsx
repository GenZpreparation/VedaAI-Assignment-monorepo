import React, { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { getSessionStatus } from "../api.js";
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
  School,
  Menu,
  X,
} from "lucide-react";

const NAV_ITEMS = [
  { icon: LayoutGrid, label: "Home" },
  { icon: PenSquare, label: "My Classroom" },
  { icon: FileText, label: "Assignments" },
  { icon: ClipboardList, label: "Exams", active: true },
  { icon: BookOpen, label: "My Library" },
];

const POLL_INTERVAL_MS = 1500;

export default function LoadingPage({ message, subtext }) {
  const navigate = useNavigate();
  const location = useLocation();
  const sessionId = location.state?.sessionId;
  const answerSheetName = location.state?.answerSheetName;
  const questionPaperName = location.state?.questionPaperName;

  const [stage, setStage] = useState(null);
  const [progress, setProgress] = useState(5);
  const [error, setError] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const displayMessage =
    message ||
    stage ||
    (questionPaperName && answerSheetName
      ? `Extracting ${questionPaperName} & ${answerSheetName}...`
      : "Extracting...");

  useEffect(() => {
    // If someone lands here directly (e.g. a page refresh) there's no
    // session to poll, so send them back to start a new upload.
    if (!sessionId) {
      navigate("/", { replace: true });
      return;
    }

    let cancelled = false;
    let timer;

    const poll = async () => {
      try {
        const status = await getSessionStatus(sessionId);
        if (cancelled) return;

        if (status.stage) setStage(status.stage);
        if (typeof status.progress === "number") setProgress(status.progress);

        if (status.status === "completed") {
          navigate("/mapping", { replace: true, state: { sessionId } });
          return;
        }
        if (status.status === "failed") {
          setError(status.error || "Processing failed. Please try again.");
          return;
        }
        timer = setTimeout(poll, POLL_INTERVAL_MS);
      } catch (err) {
        if (cancelled) return;
        setError(err.message || "Lost connection to the server.");
      }
    };

    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [sessionId, navigate]);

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

      {/* Sidebar: collapsed icon rail on desktop, full drawer on mobile */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col gap-3 border-r border-gray-100 bg-white px-4 py-5 transition-transform duration-200 ease-out
        lg:static lg:z-auto lg:w-16 lg:translate-x-0 lg:items-center lg:px-0 lg:py-5
        ${sidebarOpen ? "translate-x-0" : "-translate-x-full"}`}
      >
        <div className="mb-2 flex items-center justify-between lg:justify-center">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-black">
            <span className="text-sm font-bold text-white">V</span>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded-md p-1.5 text-gray-400 hover:bg-gray-50 lg:hidden"
            aria-label="Close menu"
          >
            <X size={18} />
          </button>
        </div>

        <div className="mb-2 flex h-9 w-9 items-center justify-center self-start rounded-full bg-black ring-2 ring-[#FF5A29]/60 lg:self-center">
          <Sparkles size={15} className="text-orange-300" />
        </div>

        <nav className="flex flex-col gap-1">
          {NAV_ITEMS.map(({ icon: Icon, label, active }) => (
            <button
              key={label}
              title={label}
              className={`flex h-9 items-center gap-3 rounded-lg px-3 transition-colors lg:w-9 lg:justify-center lg:px-0 ${
                active ? "bg-orange-50 text-gray-900" : "text-gray-400 hover:bg-gray-50"
              }`}
            >
              <Icon size={16} strokeWidth={active ? 2.4 : 2} />
              <span className="text-[13px] font-medium lg:hidden">{label}</span>
            </button>
          ))}
        </nav>

        <div className="mt-auto flex h-9 w-9 items-center justify-center self-start rounded-full bg-gray-50 lg:self-center">
          <School size={15} className="text-green-700" />
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col p-2 sm:p-3">
        {/* Top bar */}
        <header className="flex items-center justify-between gap-2 border-b border-gray-100 px-3 py-3 sm:px-4">
          <div className="flex min-w-0 items-center gap-2 sm:gap-3 text-[15px] font-medium text-gray-600">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-md p-1 text-gray-500 hover:bg-gray-50 lg:hidden"
              aria-label="Open menu"
            >
              <Menu size={20} />
            </button>
            <button onClick={() => navigate("/")} aria-label="Back to upload">
              <ChevronLeft size={18} className="text-gray-500" />
            </button>
            <Clipboard size={16} className="hidden text-gray-400 sm:block" />
            <span className="truncate">Exams</span>
          </div>
          <div className="flex items-center gap-3 sm:gap-4">
            <HelpCircle size={18} className="hidden text-gray-400 sm:block" />
            <div className="relative">
              <Bell size={18} className="text-gray-400" />
              <span className="absolute -right-0.5 -top-0.5 h-1.5 w-1.5 rounded-full bg-red-500" />
            </div>
            <Sparkles size={18} className="hidden text-gray-400 sm:block" />
            <div className="flex items-center gap-2 pl-0 sm:pl-2">
              <div className="h-7 w-7 shrink-0 overflow-hidden rounded-full bg-gray-200" />
              <span className="hidden text-[14px] font-medium text-gray-700 md:inline">
                Madhur Rastogi
              </span>
              <ChevronDown size={14} className="hidden text-gray-400 md:inline" />
            </div>
          </div>
        </header>

        {/* Content */}
        <main className="flex flex-1 items-center justify-center rounded-2xl bg-white px-4">
          {error ? (
            <div className="flex max-w-sm flex-col items-center text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-full bg-rose-50 text-2xl">
                ⚠️
              </div>
              <p className="mt-5 text-[17px] font-bold text-gray-900">Something went wrong</p>
              <p className="mt-1 text-sm text-gray-500">{error}</p>
              <button
                onClick={() => navigate("/")}
                className="mt-6 inline-flex items-center gap-2 rounded-full bg-[#FF5A29] px-5 py-2 text-[13px] font-semibold text-white shadow-sm hover:bg-[#E84E20]"
              >
                Back to upload
              </button>
            </div>
          ) : (
            <div className="flex w-full max-w-xs flex-col items-center">
              <SparkleBurst />
              <p className="mt-5 text-center text-[17px] font-bold text-gray-900">{displayMessage}</p>
              <p className="mt-1 text-sm text-gray-400">{subtext || "This may take a while"}</p>
              <div className="mt-5 h-1.5 w-full overflow-hidden rounded-full bg-gray-100">
                <div
                  className="h-full rounded-full bg-[#FF5A29] transition-all duration-500 ease-out"
                  style={{ width: `${progress}%` }}
                />
              </div>
              <p className="mt-2 text-xs font-medium text-gray-400">{progress}%</p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function SparkleBurst() {
  return (
    <div className="relative flex h-16 w-16 items-center justify-center">
      <style>{`
        @keyframes sparklePulse {
          0%, 100% { transform: scale(0.85); opacity: 0.7; }
          50% { transform: scale(1.05); opacity: 1; }
        }
        @keyframes sparkleSpin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }
        .sparkle-main { animation: sparklePulse 1.4s ease-in-out infinite; }
        .sparkle-orbit { animation: sparkleSpin 3s linear infinite; transform-origin: 32px 32px; }
      `}</style>
      <svg viewBox="0 0 64 64" className="h-16 w-16 sparkle-main">
        <path
          d="M34 8 L38 26 L56 30 L38 34 L34 52 L30 34 L12 30 L30 26 Z"
          fill="#FF5A29"
        />
      </svg>
      <svg viewBox="0 0 64 64" className="absolute h-16 w-16 sparkle-orbit">
        <path d="M14 40 L16 46 L22 48 L16 50 L14 56 L12 50 L6 48 L12 46 Z" fill="#FFB199" />
        <path d="M50 12 L51.5 16 L55.5 17.5 L51.5 19 L50 23 L48.5 19 L44.5 17.5 L48.5 16 Z" fill="#FFB199" />
      </svg>
    </div>
  );
}