"use client";

import { useRouter } from "next/navigation";
import {
  FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { Mark } from "@/components/auth-form";
import { api, streamChat } from "@/lib/api";
import { clearToken, getToken } from "@/lib/auth";
import type {
  ConversationSummary,
  DocumentItem,
  UiMessage,
  User,
} from "@/lib/types";

const PROVIDER_LABELS: Record<string, string> = {
  anthropic: "Claude",
  openai: "OpenAI",
  groq: "Groq",
};

export function Workspace() {
  const router = useRouter();
  const [bootstrapping, setBootstrapping] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const selected = useMemo(
    () => documents.find((d) => d.id === selectedId) ?? null,
    [documents, selectedId],
  );

  const refreshDocuments = useCallback(async () => {
    const data = await api.listDocuments();
    setDocuments(data.documents);
    return data.documents;
  }, []);

  useEffect(() => {
    if (!getToken()) {
      router.replace("/login");
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        const [me, docs] = await Promise.all([api.me(), api.listDocuments()]);
        if (cancelled) return;
        setUser(me);
        setDocuments(docs.documents);
        setSelectedId((current) => current ?? docs.documents[0]?.id ?? null);
      } catch (err) {
        if (cancelled) return;
        if (!getToken()) {
          router.replace("/login");
          return;
        }
        setLoadError(err instanceof Error ? err.message : "Failed to load.");
      } finally {
        if (!cancelled) setBootstrapping(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [router]);

  useEffect(() => {
    const busy = documents.some(
      (d) => d.status === "pending" || d.status === "processing",
    );
    if (!busy) return;

    const timer = window.setInterval(async () => {
      try {
        const next = await refreshDocuments();
        setDocuments(next);
      } catch {
        // keep previous list
      }
    }, 2000);

    return () => window.clearInterval(timer);
  }, [documents, refreshDocuments]);

  async function onUpload(file: File) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      throw new Error("Only PDF files are allowed.");
    }
    const created = await api.uploadDocument(file);
    setDocuments((prev) => [created, ...prev]);
    setSelectedId(created.id);
    setSidebarOpen(false);
  }

  async function onDelete(id: string) {
    await api.deleteDocument(id);
    setDocuments((prev) => prev.filter((d) => d.id !== id));
    setSelectedId((current) => {
      if (current !== id) return current;
      const remaining = documents.filter((d) => d.id !== id);
      return remaining[0]?.id ?? null;
    });
  }

  function logout() {
    clearToken();
    router.replace("/login");
  }

  if (bootstrapping) {
    return (
      <div className="grid min-h-full place-items-center text-sm text-[var(--ink-soft)]">
        Opening your library…
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="grid min-h-full place-items-center px-4">
        <div className="max-w-md rounded-2xl border border-[var(--line)] bg-[var(--paper-raised)] p-6 text-center">
          <p className="font-medium">Couldn’t reach the Glossor API</p>
          <p className="mt-2 text-sm text-[var(--ink-soft)]">{loadError}</p>
          <p className="mt-3 text-sm text-[var(--ink-soft)]">
            Make sure Postgres, Qdrant, and the FastAPI server are running.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-dvh min-h-0 overflow-hidden bg-[var(--paper)]">
      {sidebarOpen ? (
        <button
          type="button"
          aria-label="Close sidebar"
          className="fixed inset-0 z-20 bg-black/40 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}

      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-[280px] flex-col bg-[var(--sidebar)] text-[var(--sidebar-text)] transition-transform md:static md:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center gap-3 px-4 py-4">
          <Mark inverted />
          <div className="min-w-0">
            <p className="font-semibold tracking-tight">Glossor</p>
            <p className="truncate text-xs text-[var(--sidebar-muted)]">
              {user?.email}
            </p>
          </div>
        </div>

        <div className="px-3 pb-3">
          <UploadControl onUpload={onUpload} />
        </div>

        <div className="sidebar-scroll min-h-0 flex-1 overflow-y-auto px-2 pb-3">
          {documents.length === 0 ? (
            <p className="px-3 py-6 text-sm text-[var(--sidebar-muted)]">
              No documents yet. Upload a PDF to begin.
            </p>
          ) : (
            <ul className="space-y-1">
              {documents.map((doc) => (
                <li key={doc.id}>
                  <button
                    type="button"
                    onClick={() => {
                      setSelectedId(doc.id);
                      setSidebarOpen(false);
                    }}
                    className={`flex w-full items-start gap-2 rounded-xl px-3 py-2.5 text-left transition ${
                      doc.id === selectedId
                        ? "bg-[var(--sidebar-raised)]"
                        : "hover:bg-[var(--sidebar-raised)]/60"
                    }`}
                  >
                    <span className="mt-0.5 text-[var(--sidebar-muted)]">
                      <FileGlyph />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">
                        {doc.filename}
                      </span>
                      <StatusBadge status={doc.status} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="border-t border-[var(--sidebar-line)] p-3">
          <button
            type="button"
            onClick={logout}
            className="w-full rounded-xl px-3 py-2 text-left text-sm text-[var(--sidebar-muted)] hover:bg-[var(--sidebar-raised)] hover:text-[var(--sidebar-text)]"
          >
            Sign out
          </button>
        </div>
      </aside>

      <main className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-[var(--line)] px-4 py-3 md:px-6">
          <button
            type="button"
            className="rounded-lg border border-[var(--line)] px-2.5 py-1.5 text-sm md:hidden"
            onClick={() => setSidebarOpen(true)}
          >
            Documents
          </button>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-semibold">
              {selected?.filename ?? "Your library"}
            </h1>
            <p className="text-xs text-[var(--ink-soft)]">
              {selected
                ? "Grounded in this document"
                : "Upload a PDF, then ask a question"}
            </p>
          </div>
        </header>

        {selected ? (
          <ChatPane key={selected.id} document={selected} onDelete={onDelete} />
        ) : (
          <EmptyLibrary onUpload={onUpload} />
        )}
      </main>
    </div>
  );
}

function UploadControl({ onUpload }: { onUpload: (file: File) => Promise<void> }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleFile(file: File | undefined) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Only PDF files are allowed.");
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      setError("File must be 20MB or smaller.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await onUpload(file);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div>
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        className="hidden"
        onChange={(e) => handleFile(e.target.files?.[0])}
      />
      <button
        type="button"
        disabled={busy}
        onClick={() => inputRef.current?.click()}
        className="w-full rounded-xl bg-[var(--accent)] px-3 py-2.5 text-sm font-medium text-white transition hover:bg-[var(--accent-hover)] disabled:opacity-60"
      >
        {busy ? "Uploading…" : "Upload PDF"}
      </button>
      {error ? (
        <p className="mt-2 text-xs text-[#f0b4aa]">{error}</p>
      ) : null}
    </div>
  );
}

function EmptyLibrary({ onUpload }: { onUpload: (file: File) => Promise<void> }) {
  const [dragging, setDragging] = useState(false);

  return (
    <div className="flex flex-1 items-center justify-center p-6">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          const file = e.dataTransfer.files[0];
          if (file) void onUpload(file).catch(() => undefined);
        }}
        className={`w-full max-w-lg rounded-3xl border-2 border-dashed p-10 text-center transition ${
          dragging
            ? "border-[var(--accent)] bg-[var(--accent-soft)]"
            : "border-[var(--line)] bg-[var(--paper-raised)]"
        }`}
      >
        <p className="text-lg font-semibold">Drop a PDF onto the desk</p>
        <p className="mt-2 text-sm text-[var(--ink-soft)]">
          Glossor reads the file, chunks it, and lets you ask questions with
          answers grounded in the text.
        </p>
        <div className="mx-auto mt-6 max-w-[220px]">
          <UploadControl onUpload={onUpload} />
        </div>
      </div>
    </div>
  );
}

function ChatPane({
  document,
  onDelete,
}: {
  document: DocumentItem;
  onDelete: (id: string) => Promise<void>;
}) {
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [provider, setProvider] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const ready = document.status === "completed";

  const loadConversations = useCallback(async () => {
    try {
      const data = await api.listConversations(document.id);
      setConversations(data.conversations);
    } catch {
      setConversations([]);
    }
  }, [document.id]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function openConversation(id: string) {
    const history = await api.getHistory(document.id, id);
    setConversationId(id);
    setMessages(
      history.messages
        .filter((m) => m.content)
        .map((m) => ({
          id: m.id,
          role: m.role,
          content: m.content ?? "",
        })),
    );
    setShowHistory(false);
  }

  function startNewChat() {
    abortRef.current?.abort();
    setConversationId(null);
    setMessages([]);
    setError(null);
    setShowHistory(false);
    setProvider(null);
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || streaming || !ready) return;

    setQuestion("");
    setError(null);
    const userMsg: UiMessage = {
      id: crypto.randomUUID(),
      role: "user",
      content: text,
    };
    const assistantId = crypto.randomUUID();
    setMessages((prev) => [
      ...prev,
      userMsg,
      {
        id: assistantId,
        role: "assistant",
        content: "",
        streaming: true,
      },
    ]);
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChat(
        document.id,
        text,
        conversationId,
        (event) => {
          if (event.type === "start") {
            setConversationId(event.conversation_id);
          } else if (event.type === "provider") {
            setProvider(event.name);
          } else if (event.type === "token") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? { ...m, content: m.content + event.content, toolName: undefined }
                  : m,
              ),
            );
          } else if (event.type === "tool_call") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      toolName:
                        event.name === "search_document"
                          ? "Searching the document…"
                          : "Looking up document info…",
                    }
                  : m,
              ),
            );
          } else if (event.type === "done") {
            setConversationId(event.conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      streaming: false,
                      toolName: undefined,
                      sources: event.sources,
                      content:
                        m.content ||
                        (event.error
                          ? event.error
                          : "I didn't return a text answer."),
                    }
                  : m,
              ),
            );
            void loadConversations();
          } else if (event.type === "error") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      streaming: false,
                      toolName: undefined,
                      content: event.message,
                    }
                  : m,
              ),
            );
          }
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as { name?: string }).name === "AbortError") return;
      const message = err instanceof Error ? err.message : "Chat failed.";
      setError(message);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? { ...m, streaming: false, content: m.content || message }
            : m,
        ),
      );
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  }

  async function handleDelete() {
    if (!window.confirm(`Delete “${document.filename}”? This cannot be undone.`)) {
      return;
    }
    setDeleting(true);
    try {
      await onDelete(document.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete.");
      setDeleting(false);
    }
  }

  if (document.status === "pending" || document.status === "processing") {
    return (
      <CenteredNote
        title="Reading your document"
        body="Extracting text, splitting it into chunks, and embedding them. This usually takes a few seconds."
      />
    );
  }

  if (document.status === "failed") {
    return (
      <CenteredNote
        title="This file couldn’t be processed"
        body={document.error_message || "An unknown error occurred."}
        actionLabel={deleting ? "Deleting…" : "Delete file"}
        onAction={handleDelete}
      />
    );
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between gap-3 border-b border-[var(--line)] px-4 py-2 md:px-6">
        <div className="relative">
          <button
            type="button"
            onClick={() => {
              setShowHistory((v) => !v);
              void loadConversations();
            }}
            className="rounded-lg px-2 py-1 text-sm text-[var(--ink-soft)] hover:bg-black/5"
          >
            History
            {conversations.length ? ` (${conversations.length})` : ""}
          </button>
          {provider ? (
            <span className="ml-2 text-[11px] uppercase tracking-wide text-[var(--ink-soft)]">
              via {PROVIDER_LABELS[provider] ?? provider}
            </span>
          ) : null}
          {showHistory ? (
            <div className="absolute left-0 z-10 mt-1 w-72 overflow-hidden rounded-xl border border-[var(--line)] bg-[var(--paper-raised)] shadow-lg">
              {conversations.length === 0 ? (
                <p className="px-3 py-3 text-sm text-[var(--ink-soft)]">
                  No previous threads on this file.
                </p>
              ) : (
                <ul className="max-h-64 overflow-y-auto scrollbar-thin">
                  {conversations.map((c) => (
                    <li key={c.conversation_id}>
                      <button
                        type="button"
                        onClick={() => void openConversation(c.conversation_id)}
                        className={`block w-full px-3 py-2 text-left text-sm hover:bg-black/5 ${
                          c.conversation_id === conversationId ? "bg-black/5" : ""
                        }`}
                      >
                        <span className="line-clamp-2">
                          {c.preview || "Conversation"}
                        </span>
                        <span className="mt-0.5 block text-[11px] text-[var(--ink-soft)]">
                          {new Date(c.last_message_at).toLocaleString()}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={startNewChat}
            className="rounded-lg px-2 py-1 text-sm text-[var(--ink-soft)] hover:bg-black/5"
          >
            New chat
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={() => void handleDelete()}
            className="rounded-lg px-2 py-1 text-sm text-[var(--bad)] hover:bg-[var(--bad-soft)]"
          >
            Delete
          </button>
        </div>
      </div>

      <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto px-4 py-6 md:px-8">
        <div className="mx-auto flex max-w-3xl flex-col gap-4">
          {messages.length === 0 ? (
            <div className="rounded-2xl border border-[var(--line)] bg-[var(--paper-raised)] p-6">
              <p className="font-medium">Ask this document anything</p>
              <p className="mt-1 text-sm text-[var(--ink-soft)]">
                Glossor searches the file before answering, so it can cite the
                passages it used.
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                {[
                  "Summarize this document",
                  "What are the key dates and amounts?",
                  "What is this file about?",
                ].map((hint) => (
                  <button
                    key={hint}
                    type="button"
                    onClick={() => setQuestion(hint)}
                    className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs hover:border-[var(--ink)]"
                  >
                    {hint}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message) => (
              <MessageBubble key={message.id} message={message} />
            ))
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <form
        onSubmit={onSubmit}
        className="border-t border-[var(--line)] bg-[var(--paper)] px-4 py-3 md:px-8"
      >
        <div className="mx-auto max-w-3xl">
          {error ? (
            <p className="mb-2 text-sm text-[var(--bad)]">{error}</p>
          ) : null}
          <div className="flex items-end gap-2 rounded-2xl border border-[var(--line)] bg-white p-2 shadow-sm focus-within:border-[var(--ink)]">
            <textarea
              rows={1}
              value={question}
              disabled={streaming}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="Ask a question…"
              className="max-h-36 min-h-[44px] flex-1 bg-transparent px-2 py-2 text-sm outline-none"
            />
            <button
              type="submit"
              disabled={streaming || !question.trim()}
              className="rounded-xl bg-[var(--ink)] px-4 py-2 text-sm font-medium text-[var(--paper)] disabled:opacity-40"
            >
              {streaming ? "…" : "Send"}
            </button>
          </div>
          <p className="mt-1.5 text-[11px] text-[var(--ink-soft)]">
            Enter to send · Shift+Enter for a new line
          </p>
        </div>
      </form>
    </div>
  );
}

function MessageBubble({ message }: { message: UiMessage }) {
  const isUser = message.role === "user";
  const [showSources, setShowSources] = useState(false);

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-6 ${
          isUser
            ? "bg-[var(--ink)] text-[var(--paper)]"
            : "border border-[var(--line)] bg-[var(--paper-raised)]"
        }`}
      >
        {message.toolName && !message.content ? (
          <p className="animate-pulse text-[var(--ink-soft)]">{message.toolName}</p>
        ) : (
          <p className="whitespace-pre-wrap">{message.content}</p>
        )}
        {message.streaming && message.content ? (
          <span className="ml-0.5 inline-block h-3 w-1.5 animate-pulse bg-current align-middle" />
        ) : null}
        {message.sources && message.sources.length > 0 ? (
          <div className="mt-3 border-t border-[var(--line)] pt-2">
            <button
              type="button"
              onClick={() => setShowSources((v) => !v)}
              className="text-xs font-medium text-[var(--ink-soft)] hover:text-[var(--ink)]"
            >
              {showSources ? "Hide sources" : `Sources (${message.sources.length})`}
            </button>
            {showSources ? (
              <div className="mt-2 space-y-2">
                {message.sources.map((source, index) => (
                  <pre
                    key={index}
                    className="max-h-40 overflow-y-auto whitespace-pre-wrap rounded-lg bg-black/5 p-2 font-sans text-[11px] leading-5 text-[var(--ink-soft)]"
                  >
                    {source}
                  </pre>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function CenteredNote({
  title,
  body,
  actionLabel,
  onAction,
}: {
  title: string;
  body: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="flex flex-1 items-center justify-center p-6">
      <div className="max-w-md rounded-2xl border border-[var(--line)] bg-[var(--paper-raised)] p-6 text-center">
        <p className="font-medium">{title}</p>
        <p className="mt-2 text-sm text-[var(--ink-soft)]">{body}</p>
        {actionLabel && onAction ? (
          <button
            type="button"
            onClick={onAction}
            className="mt-4 rounded-xl bg-[var(--ink)] px-4 py-2 text-sm text-[var(--paper)]"
          >
            {actionLabel}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: DocumentItem["status"] }) {
  const label =
    status === "completed"
      ? "Ready"
      : status === "failed"
        ? "Failed"
        : status === "processing"
          ? "Processing"
          : "Queued";
  const color =
    status === "completed"
      ? "text-[#9fd4b3]"
      : status === "failed"
        ? "text-[#f0b4aa]"
        : "text-[#e6d08a]";
  return <span className={`text-[11px] ${color}`}>{label}</span>;
}

function FileGlyph() {
  return (
    <svg width="14" height="14" viewBox="0 0 14 14" fill="none" aria-hidden>
      <path
        d="M4 1.5h4.2L11.5 5v7.5H4A1.5 1.5 0 0 1 2.5 11V3A1.5 1.5 0 0 1 4 1.5Z"
        stroke="currentColor"
        strokeWidth="1.2"
      />
      <path d="M8.2 1.5V5H11.5" stroke="currentColor" strokeWidth="1.2" />
    </svg>
  );
}
