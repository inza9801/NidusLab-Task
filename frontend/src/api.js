const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api").replace(
  /\/$/,
  "",
);

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson(path, init) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError(
      "The local API could not be reached. Check that the backend is running.",
      0,
    );
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string" && body.detail.trim()) {
        detail = body.detail;
      }
    } catch {
      detail = response.statusText || detail;
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined;
  }
  return response.json();
}

export async function listConversations() {
  const response = await requestJson("/conversations");
  return response.conversations;
}

export function createConversation() {
  return requestJson("/conversations", { method: "POST" });
}

export function loadConversation(id) {
  return requestJson(`/conversations/${encodeURIComponent(id)}`);
}

export function deleteConversation(id) {
  return requestJson(`/conversations/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

export function askInConversation(id, question) {
  return requestJson(`/conversations/${encodeURIComponent(id)}/ask`, {
    method: "POST",
    body: JSON.stringify({ question }),
  });
}

export function loadSourceDetails(source) {
  const query = new URLSearchParams({
    page: String(source.page),
    type: source.type,
    label: source.label,
  });
  return requestJson(`/source-details?${query.toString()}`);
}

export function documentUrl() {
  return `${API_BASE_URL}/document`;
}

export function sourcePreviewUrl(source) {
  const query = new URLSearchParams({
    page: String(source.page),
    type: source.type,
    label: source.label,
  });
  return `${API_BASE_URL}/source-preview?${query.toString()}`;
}
