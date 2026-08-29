// Thin client around the VedaAI backend's 4 endpoints.
//
// Base URL resolution:
// - In dev, Vite proxies "/api" straight to the backend (see vite.config.js),
//   so the default (empty string -> relative URLs) just works with `npm run dev`.
// - Set VITE_API_BASE_URL (e.g. in a .env file) to point at a different host,
//   such as a deployed backend, and requests will go there instead.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseErrorDetail(response) {
  try {
    const data = await response.json();
    if (data && typeof data.detail === "string") return data.detail;
  } catch {
    // response wasn't JSON (e.g. network/proxy error page) - fall through
  }
  return `Request failed with status ${response.status}`;
}

/**
 * Upload a question paper + answer sheet, and kick off background processing.
 * @param {File} questionPaperFile
 * @param {File} answerSheetFile
 * @param {"objective"|"subjective"} gradingType
 * @param {File|null} answerKeyFile - optional, only used when gradingType === "objective"
 * @returns {Promise<{session_id: string, status: string}>}
 */
export async function uploadDocuments(
  questionPaperFile,
  answerSheetFile,
  gradingType = "subjective",
  answerKeyFile = null
) {
  const formData = new FormData();
  formData.append("question_paper", questionPaperFile);
  formData.append("answer_sheet", answerSheetFile);
  formData.append("grading_type", gradingType);
  if (gradingType === "objective" && answerKeyFile) {
    formData.append("answer_key", answerKeyFile);
  }

  const response = await fetch(`${API_BASE_URL}/api/upload`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/**
 * Poll processing status for a session.
 * @returns {Promise<{session_id: string, status: "processing"|"completed"|"failed", stage: string|null, error: string|null}>}
 */
export async function getSessionStatus(sessionId) {
  const response = await fetch(`${API_BASE_URL}/api/sessions/${sessionId}/status`);
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/**
 * Fetch the full result once processing has completed: extracted questions,
 * rendered page metadata, and the question -> answer-region mappings.
 */
export async function getSessionResult(sessionId) {
  const response = await fetch(`${API_BASE_URL}/api/sessions/${sessionId}/result`);
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/** Delete a session and its uploaded files/renders. */
export async function deleteSession(sessionId) {
  const response = await fetch(`${API_BASE_URL}/api/sessions/${sessionId}`, {
    method: "DELETE",
  });
  if (!response.ok) {
    throw new ApiError(await parseErrorDetail(response), response.status);
  }
  return response.json();
}

/**
 * Build an absolute-enough URL for a rendered page image. `image_url` in API
 * responses is already the path (e.g. "/api/sessions/.../images/..."), so
 * this just prefixes it with the configured API base URL.
 */
export function resolveImageUrl(imageUrl) {
  if (!imageUrl) return imageUrl;
  return `${API_BASE_URL}${imageUrl}`;
}
