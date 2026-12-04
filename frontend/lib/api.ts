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

/** Messages for problems the API itself can't describe. */
export const MESSAGES = {
  offline:
    "Can't reach Glossor right now. Check your internet connection and try again.",
  server: "Something went wrong on our side. Please try again in a moment.",
  generic: "Something went wrong. Please try again.",
  session: "Your session has ended. Please log in again.",
  dropped:
    "The connection dropped before the answer finished. Please try again.",
} as const;

/** An error whose message is written for the person using the app. */
export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * The message to show for any error: an ApiError's own (always written for
 * people), otherwise the fallback. Raw JavaScript errors ("Failed to fetch",
 * "Cannot read properties of undefined") are never shown.
 */
export function friendlyMessage(err: unknown, fallback: string = MESSAGES.generic): string {
  return err instanceof ApiError && err.message ? err.message : fallback;
}

export function isAbort(err: unknown): boolean {
  return (err as { name?: string } | null)?.name === "AbortError";
}

function messageForStatus(status: number): string {
  if (status === 401) return MESSAGES.session;
  if (status === 404) return "We couldn't find that. It may have been deleted.";
  if (status === 413) return "That file is too large. Please upload a PDF of 20 MB or less.";
  if (status === 429) return "Too many requests at once. Please wait a moment and try again.";
  if (status >= 500) return MESSAGES.server;
  return MESSAGES.generic;
}

async function readError(res: Response): Promise<string> {
  // The API sends {"detail": "<a sentence for the user>"}. Anything else
  // (a proxy's HTML error page, an empty body) gets a sentence by status.
  try {
    const data = (await res.json()) as { detail?: unknown };
    if (typeof data.detail === "string" && data.detail.trim()) return data.detail;
  } catch {
    // not JSON
  }
  return messageForStatus(res.status);
}

/** fetch, with a network failure turned into a plain message. */
async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, init);
  } catch (err) {
    if (isAbort(err)) throw err;
    throw new ApiError(MESSAGES.offline, 0);
  }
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

  const res = await send(`${API_URL}${path}`, { ...rest, headers: h });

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
  try {
    return (await res.json()) as T;
  } catch {
    throw new ApiError(MESSAGES.server, res.status);
  }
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

  deleteConversation(documentId: string, conversationId: string) {
    return request<void>(`/chat/${documentId}/conversations/${conversationId}`, {
      method: "DELETE",
    });
  },
};

export type StreamEvent =
  | { type: "start"; conversation_id: string; user_message_id: string }
  | { type: "status"; message: string }
  | { type: "token"; content: string }
  | {
      type: "done";
      conversation_id: string;
      assistant_message_id: string | null;
      sources: string[];
      error?: string;
    }
  | { type: "error"; message: string };

export type ChatAsk = {
  question: string;
  conversationId: string | null;
  /** Replace this earlier question (and everything after it). */
  editMessageId?: string;
  /** The earlier question or answer this question is about. */
  replyToMessageId?: string;
};

export async function streamChat(
  documentId: string,
  ask: ChatAsk,
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken();
  const res = await send(`${API_URL}/chat/${documentId}/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      question: ask.question,
      conversation_id: ask.conversationId,
      edit_message_id: ask.editMessageId ?? null,
      reply_to_message_id: ask.replyToMessageId ?? null,
    }),
    signal,
  });

  if (res.status === 401) {
    clearToken();
    window.location.href = "/login";
    throw new ApiError(MESSAGES.session, 401);
  }

  if (!res.ok) {
    throw new ApiError(await readError(res), res.status);
  }

  if (!res.body) {
    throw new ApiError(MESSAGES.server, 500);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    let chunk: ReadableStreamReadResult<Uint8Array>;
    try {
      chunk = await reader.read();
    } catch (err) {
      if (isAbort(err)) throw err;
      throw new ApiError(MESSAGES.dropped, 0);
    }
    const { done, value } = chunk;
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
