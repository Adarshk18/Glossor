import { clearToken, getToken } from "./auth";
import type {
  ConversationSummary,
  DocumentItem,
  DocumentList,
  ChatMessage,
  Token,
  User,
} from "./types";

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/$/, "");

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function readError(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: unknown };
    if (typeof data.detail === "string") return data.detail;
    if (Array.isArray(data.detail)) {
      const first = data.detail[0] as { msg?: string } | undefined;
      if (first?.msg) return first.msg;
    }
  } catch {
    // ignore parse failures
  }
  return res.statusText || "Request failed";
}

type RequestOptions = RequestInit & { auth?: boolean };

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { auth = true, headers, ...rest } = options;
  const h = new Headers(headers);

  if (rest.body && !(rest.body instanceof FormData) && !h.has("Content-Type")) {
    h.set("Content-Type", "application/json");
  }

  if (auth) {
    const token = getToken();
    if (token) h.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_URL}${path}`, { ...rest, headers: h });

  if (res.status === 401 && auth) {
    clearToken();
    if (
      typeof window !== "undefined" &&
      !window.location.pathname.startsWith("/login") &&
      !window.location.pathname.startsWith("/signup")
    ) {
      window.location.href = "/login";
    }
  }

  if (!res.ok) {
    throw new ApiError(await readError(res), res.status);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  signup(email: string, password: string) {
    return request<Token>("/auth/signup", {
      method: "POST",
      auth: false,
      body: JSON.stringify({ email, password }),
    });
  },

  login(email: string, password: string) {
    return request<Token>("/auth/login", {
      method: "POST",
      auth: false,
      body: JSON.stringify({ email, password }),
    });
  },

  me() {
    return request<User>("/auth/me");
  },

  listDocuments() {
    return request<DocumentList>("/documents");
  },

  getDocument(id: string) {
    return request<DocumentItem>(`/documents/${id}`);
  },

  uploadDocument(file: File) {
    const body = new FormData();
    body.append("file", file);
    return request<DocumentItem>("/documents/upload", {
      method: "POST",
      body,
    });
  },

  deleteDocument(id: string) {
    return request<void>(`/documents/${id}`, { method: "DELETE" });
  },

  listConversations(documentId: string) {
    return request<{ conversations: ConversationSummary[] }>(
      `/chat/${documentId}/conversations`,
    );
  },

  getHistory(documentId: string, conversationId: string) {
    return request<{ conversation_id: string; messages: ChatMessage[] }>(
      `/chat/${documentId}/history/${conversationId}`,
    );
  },
};

export type StreamEvent =
  | { type: "start"; conversation_id: string }
  | { type: "provider"; name: "openai" | "groq" | string }
  | { type: "token"; content: string }
  | { type: "tool_call"; name: string }
  | { type: "done"; conversation_id: string; sources: string[]; error?: string }
  | { type: "error"; message: string };

export async function streamChat(
  documentId: string,
  question: string,
  conversationId: string | null,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_URL}/chat/${documentId}/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      question,
      conversation_id: conversationId,
    }),
    signal,
  });

  if (res.status === 401) {
    clearToken();
    window.location.href = "/login";
    throw new ApiError("Unauthorized", 401);
  }

  if (!res.ok) {
    throw new ApiError(await readError(res), res.status);
  }

  if (!res.body) {
    throw new ApiError("No response body from stream", 500);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";

    for (const part of parts) {
      const line = part
        .split("\n")
        .map((l) => l.trimEnd())
        .find((l) => l.startsWith("data:"));
      if (!line) continue;
      const payload = line.replace(/^data:\s?/, "");
      if (!payload) continue;
      try {
        onEvent(JSON.parse(payload) as StreamEvent);
      } catch {
        // skip malformed chunks
      }
    }
  }
}
