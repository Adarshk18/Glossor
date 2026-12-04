"use client";

import { useRouter } from "next/navigation";
import {
  FormEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { Mark } from "@/components/auth-form";
import {
  ApiError,
  MESSAGES,
  api,
  friendlyMessage,
  isAbort,
  streamChat,
} from "@/lib/api";
import { clearToken, getToken } from "@/lib/auth";
import type {
  ConversationSummary,
  DocumentItem,
  UiMessage,
  User,
} from "@/lib/types";

const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

/** Why this file can't be uploaded, in plain words, or null if it can. */
function uploadProblem(file: File): string | null {
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    return "Only PDF files can be uploaded.";
  }
  if (file.size === 0) return "That file is empty. Please choose another PDF.";
  if (file.size > MAX_UPLOAD_BYTES) {
    return "That file is larger than 20 MB. Please choose a smaller PDF.";
  }
  return null;
}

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
        setLoadError(
          friendlyMessage(err, "We couldn't load your documents. Please try again."),
        );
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
    const problem = uploadProblem(file);
    if (problem) throw new ApiError(problem, 0);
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
          <p className="font-medium">Couldn’t open your library</p>
          <p className="mt-2 text-sm text-[var(--ink-soft)]">{loadError}</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 rounded-xl bg-[var(--ink)] px-4 py-2 text-sm text-[var(--paper)]"
          >
            Try again
          </button>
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
                ? selected.page_count
                  ? `${selected.page_count} ${selected.page_count === 1 ? "page" : "pages"} · answers cite their pages`
                  : "Answers cite the pages they use"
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
    const problem = uploadProblem(file);
    if (problem) {
      setError(problem);
      if (inputRef.current) inputRef.current.value = "";
      return;
    }
    setError(null);
    setBusy(true);
    try {
      await onUpload(file);
    } catch (err) {
      setError(friendlyMessage(err, "The upload didn't work. Please try again."));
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
  const [dropError, setDropError] = useState<string | null>(null);

  async function dropFile(file: File) {
    const problem = uploadProblem(file);
    if (problem) {
      setDropError(problem);
      return;
    }
    setDropError(null);
    try {
      await onUpload(file);
    } catch (err) {
      setDropError(friendlyMessage(err, "The upload didn't work. Please try again."));
    }
  }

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
          if (file) void dropFile(file);
        }}
        className={`w-full max-w-lg rounded-3xl border-2 border-dashed p-10 text-center transition ${
          dragging
            ? "border-[var(--accent)] bg-[var(--accent-soft)]"
            : "border-[var(--line)] bg-[var(--paper-raised)]"
        }`}
      >
        <p className="text-lg font-semibold">Drop a PDF onto the desk</p>
        <p className="mt-2 text-sm text-[var(--ink-soft)]">
          Claude reads the whole file, pages and pictures included, and
          answers your questions with the pages it used.
        </p>
        {dropError ? (
          <p className="mt-4 text-sm text-[var(--bad)]">{dropError}</p>
        ) : null}
        <div className="mx-auto mt-6 max-w-[220px]">
          <UploadControl onUpload={onUpload} />
        </div>
      </div>
    </div>
  );
}

type TagTarget = {
  serverId: string;
  role: UiMessage["role"];
  content: string;
};

type Ask = {
  text: string;
  /** Edit and resend: this question and everything after it are replaced. */
  replaceFrom?: UiMessage;
  replyToId?: string;
};

function snippet(text: string, max = 120) {
  const flat = text.replace(/\s+/g, " ").trim();
  return flat.length > max ? `${flat.slice(0, max - 1)}…` : flat;
}

function fitHeight(el: HTMLTextAreaElement) {
  el.style.height = "auto";
  el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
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
  const [replyTo, setReplyTo] = useState<TagTarget | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [highlightId, setHighlightId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  // Bumped whenever the chat on screen changes (New chat, opening a saved
  // thread). Replies that arrive later for the previous chat are dropped,
  // so they can't refill a chat the user has just cleared.
  const viewRef = useRef(0);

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
    let cancelled = false;
    api
      .listConversations(document.id)
      .then((data) => {
        if (!cancelled) setConversations(data.conversations);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [document.id]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const title = useMemo(() => {
    const first = messages.find((m) => m.role === "user")?.content;
    if (first) return snippet(first, 60);
    if (conversationId) return "Opening conversation…";
    return "New chat";
  }, [messages, conversationId]);

  function patch(id: string, change: (m: UiMessage) => UiMessage) {
    setMessages((prev) => prev.map((m) => (m.id === id ? change(m) : m)));
  }

  function resetView() {
    viewRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    setStreaming(false);
    setError(null);
    setReplyTo(null);
    setEditingId(null);
    setShowHistory(false);
  }

  function startNewChat() {
    resetView();
    setConversationId(null);
    setMessages([]);
    setQuestion("");
    if (inputRef.current) inputRef.current.style.height = "";
    inputRef.current?.focus();
  }

  async function openConversation(id: string) {
    resetView();
    const view = viewRef.current;
    setConversationId(id);
    setMessages([]);
    try {
      const history = await api.getHistory(document.id, id);
      if (viewRef.current !== view) return;
      setMessages(
        history.messages
          .filter((m) => m.content)
          .map((m) => ({
            id: m.id,
            serverId: m.id,
            role: m.role,
            content: m.content ?? "",
            replyToId: m.reply_to_id ?? undefined,
            sources: m.sources ?? undefined,
          })),
      );
    } catch (err) {
      if (viewRef.current !== view) return;
      setError(friendlyMessage(err, "We couldn't open that conversation. Please try again."));
    }
  }

  async function removeConversation(id: string) {
    if (!window.confirm("Delete this conversation? This cannot be undone.")) return;
    try {
      await api.deleteConversation(document.id, id);
      setConversations((prev) => prev.filter((c) => c.conversation_id !== id));
      if (id === conversationId) startNewChat();
    } catch (err) {
      setError(friendlyMessage(err, "We couldn't delete that conversation. Please try again."));
    }
  }

  async function ask({ text, replaceFrom, replyToId }: Ask) {
    if (!text.trim() || streaming || !ready) return;

    const view = viewRef.current;
    setError(null);
    setEditingId(null);
    const userId = crypto.randomUUID();
    const assistantId = crypto.randomUUID();
    setMessages((prev) => {
      const cut = replaceFrom ? prev.findIndex((m) => m.id === replaceFrom.id) : -1;
      const kept = cut >= 0 ? prev.slice(0, cut) : prev;
      return [
        ...kept,
        { id: userId, role: "user", content: text, replyToId },
        { id: assistantId, role: "assistant", content: "", streaming: true },
      ];
    });
    setStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;
    // Set once the server says the answer is over (done or error).
    let finished = false;

    try {
      await streamChat(
        document.id,
        {
          question: text,
          conversationId,
          editMessageId: replaceFrom?.serverId,
          replyToMessageId: replyToId,
        },
        (event) => {
          if (viewRef.current !== view) return;
          if (event.type === "start") {
            setConversationId(event.conversation_id);
            patch(userId, (m) => ({ ...m, serverId: event.user_message_id }));
          } else if (event.type === "status") {
            patch(assistantId, (m) => ({ ...m, status: event.message }));
          } else if (event.type === "token") {
            patch(assistantId, (m) => ({
              ...m,
              content: m.content + event.content,
              status: undefined,
            }));
          } else if (event.type === "done") {
            finished = true;
            setConversationId(event.conversation_id);
            patch(assistantId, (m) => ({
              ...m,
              serverId: event.assistant_message_id ?? undefined,
              streaming: false,
              status: undefined,
              sources: event.sources,
              content:
                m.content ||
                event.error ||
                "Claude didn't write an answer this time. Please try again.",
            }));
            void loadConversations();
          } else if (event.type === "error") {
            finished = true;
            patch(assistantId, (m) => ({
              ...m,
              streaming: false,
              status: undefined,
              content: event.message,
            }));
          }
        },
        controller.signal,
      );
      if (!finished && viewRef.current === view) {
        // The stream closed without saying the answer was over.
        patch(assistantId, (m) => ({
          ...m,
          streaming: false,
          status: undefined,
          stopped: Boolean(m.content),
          content: m.content || MESSAGES.dropped,
        }));
      }
    } catch (err) {
      if (viewRef.current !== view) return;
      if (isAbort(err)) {
        patch(assistantId, (m) => ({
          ...m,
          streaming: false,
          status: undefined,
          stopped: true,
        }));
        return;
      }
      const message = friendlyMessage(err);
      patch(assistantId, (m) => ({
        ...m,
        streaming: false,
        status: undefined,
        content: m.content || message,
      }));
    } finally {
      // Only the request still on screen may end the busy state.
      if (abortRef.current === controller) {
        abortRef.current = null;
        setStreaming(false);
      }
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || streaming || !ready) return;
    setQuestion("");
    if (inputRef.current) inputRef.current.style.height = "";
    const tag = replyTo;
    setReplyTo(null);
    void ask({ text, replyToId: tag?.serverId });
  }

  function stop() {
    abortRef.current?.abort();
  }

  function tag(message: UiMessage) {
    if (!message.serverId) return;
    setReplyTo({
      serverId: message.serverId,
      role: message.role,
      content: message.content,
    });
    inputRef.current?.focus();
  }

  function retry(answer: UiMessage) {
    const index = messages.findIndex((m) => m.id === answer.id);
    const asked = messages[index - 1];
    if (asked?.role !== "user" || !asked.serverId) return;
    void ask({ text: asked.content, replaceFrom: asked, replyToId: asked.replyToId });
  }

  function jumpTo(serverId: string) {
    const target = messages.find((m) => m.serverId === serverId);
    if (!target) return;
    window.document
      .getElementById(`msg-${target.id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
    setHighlightId(target.id);
    window.setTimeout(() => {
      setHighlightId((current) => (current === target.id ? null : current));
    }, 1600);
  }

  async function handleDelete() {
    if (!window.confirm(`Delete “${document.filename}”? This cannot be undone.`)) {
      return;
    }
    setDeleting(true);
    try {
      await onDelete(document.id);
    } catch (err) {
      setError(friendlyMessage(err, "We couldn't delete this document. Please try again."));
      setDeleting(false);
    }
  }

  if (document.status === "pending" || document.status === "processing") {
    return (
      <CenteredNote
        title="Reading your document"
        body="Checking the PDF and handing it to Claude. This usually takes a few seconds."
      />
    );
  }

  if (document.status === "failed") {
    return (
      <CenteredNote
        title="This file couldn’t be processed"
        body={
          document.error_message ||
          "Something went wrong while reading this PDF. Please delete it and upload it again."
        }
        actionLabel={deleting ? "Deleting…" : "Delete file"}
        onAction={handleDelete}
      />
    );
  }

  const lastIndex = messages.length - 1;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between gap-3 border-b border-[var(--line)] px-4 py-2 md:px-6">
        <div className="relative flex min-w-0 items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setShowHistory((v) => !v);
              void loadConversations();
            }}
            className="shrink-0 rounded-lg px-2 py-1 text-sm text-[var(--ink-soft)] hover:bg-black/5"
          >
            History
            {conversations.length ? ` (${conversations.length})` : ""}
          </button>
          <span className="truncate text-sm font-medium" title={title}>
            {title}
          </span>
          {showHistory ? (
            <div className="absolute left-0 top-full z-10 mt-1 w-80 overflow-hidden rounded-xl border border-[var(--line)] bg-[var(--paper-raised)] shadow-lg">
              {conversations.length === 0 ? (
                <p className="px-3 py-3 text-sm text-[var(--ink-soft)]">
                  No previous threads on this file.
                </p>
              ) : (
                <ul className="max-h-72 overflow-y-auto scrollbar-thin">
                  {conversations.map((c) => (
                    <li
                      key={c.conversation_id}
                      className={`flex items-start gap-1 hover:bg-black/5 ${
                        c.conversation_id === conversationId ? "bg-black/5" : ""
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => void openConversation(c.conversation_id)}
                        className="block min-w-0 flex-1 px-3 py-2 text-left text-sm"
                      >
                        <span className="line-clamp-2">
                          {c.preview || "Conversation"}
                        </span>
                        <span className="mt-0.5 block text-[11px] text-[var(--ink-soft)]">
                          {new Date(c.last_message_at).toLocaleString()}
                        </span>
                      </button>
                      <button
                        type="button"
                        aria-label="Delete conversation"
                        title="Delete conversation"
                        onClick={() => void removeConversation(c.conversation_id)}
                        className="m-1.5 rounded-md px-1.5 text-base leading-6 text-[var(--ink-soft)] hover:bg-[var(--bad-soft)] hover:text-[var(--bad)]"
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button
            type="button"
            onClick={startNewChat}
            className="rounded-lg border border-[var(--line)] px-2.5 py-1 text-sm hover:bg-black/5"
          >
            + New chat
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
                Claude reads the whole file for every answer and cites the
                pages it used. Hover over a message to edit, tag, copy or
                retry it.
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
                    disabled={streaming}
                    onClick={() => void ask({ text: hint })}
                    className="rounded-full border border-[var(--line)] bg-white px-3 py-1.5 text-xs hover:border-[var(--ink)]"
                  >
                    {hint}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message, index) => (
              <MessageBubble
                key={message.id}
                message={message}
                tagged={
                  message.replyToId
                    ? messages.find((m) => m.serverId === message.replyToId)
                    : undefined
                }
                busy={streaming}
                editing={editingId === message.id}
                highlighted={highlightId === message.id}
                canRetry={
                  message.role === "assistant" &&
                  index === lastIndex &&
                  Boolean(messages[index - 1]?.serverId)
                }
                onEdit={() => setEditingId(message.id)}
                onCancelEdit={() => setEditingId(null)}
                onSubmitEdit={(text) =>
                  void ask({ text, replaceFrom: message, replyToId: message.replyToId })
                }
                onTag={() => tag(message)}
                onRetry={() => retry(message)}
                onJump={jumpTo}
              />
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
          {replyTo ? (
            <div className="mb-2 flex items-center gap-2 rounded-xl border border-[var(--accent)] bg-[var(--accent-soft)] px-3 py-2 text-xs">
              <span className="shrink-0 font-semibold">
                {replyTo.role === "assistant" ? "Tagged Claude’s answer" : "Tagged your question"}
              </span>
              <span className="min-w-0 flex-1 truncate text-[var(--ink-soft)]">
                “{snippet(replyTo.content, 140)}”
              </span>
              <button
                type="button"
                aria-label="Remove tag"
                onClick={() => setReplyTo(null)}
                className="rounded-md px-1.5 text-base leading-5 hover:bg-black/10"
              >
                ×
              </button>
            </div>
          ) : null}
          <div className="flex items-end gap-2 rounded-2xl border border-[var(--line)] bg-white p-2 shadow-sm focus-within:border-[var(--ink)]">
            <textarea
              ref={inputRef}
              rows={1}
              value={question}
              onChange={(e) => {
                setQuestion(e.target.value);
                fitHeight(e.currentTarget);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                } else if (e.key === "Escape") {
                  setReplyTo(null);
                }
              }}
              placeholder={
                replyTo ? "Ask about the tagged message…" : "Ask a question…"
              }
              className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none"
            />
            {streaming ? (
              <button
                type="button"
                onClick={stop}
                className="rounded-xl border border-[var(--ink)] px-4 py-2 text-sm font-medium"
              >
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!question.trim()}
                className="rounded-xl bg-[var(--ink)] px-4 py-2 text-sm font-medium text-[var(--paper)] disabled:opacity-40"
              >
                Send
              </button>
            )}
          </div>
          <p className="mt-1.5 text-[11px] text-[var(--ink-soft)]">
            Enter to send · Shift+Enter for a new line · Esc removes a tag
          </p>
        </div>
      </form>
    </div>
  );
}

function ActionButton({
  children,
  onClick,
  disabled,
}: {
  children: ReactNode;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="rounded-md px-1.5 py-0.5 hover:bg-black/5 hover:text-[var(--ink)] disabled:pointer-events-none disabled:opacity-40"
    >
      {children}
    </button>
  );
}

function EditBox({
  initial,
  onCancel,
  onSubmit,
}: {
  initial: string;
  onCancel: () => void;
  onSubmit: (text: string) => void;
}) {
  const [text, setText] = useState(initial);
  const boxRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    el.focus();
    el.setSelectionRange(el.value.length, el.value.length);
  }, []);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (text.trim()) onSubmit(text.trim());
      }}
      className="space-y-2"
    >
      <textarea
        ref={boxRef}
        value={text}
        rows={3}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") onCancel();
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            e.currentTarget.form?.requestSubmit();
          }
        }}
        className="w-full min-w-[260px] resize-y rounded-lg bg-white/10 p-2 text-sm outline-none ring-1 ring-white/30 focus:ring-white/70"
      />
      <div className="flex items-center justify-end gap-2 text-xs">
        <span className="mr-auto opacity-70">Replaces this question and everything after it</span>
        <button type="button" onClick={onCancel} className="rounded-md px-2 py-1 hover:bg-white/10">
          Cancel
        </button>
        <button
          type="submit"
          disabled={!text.trim()}
          className="rounded-md bg-[var(--paper)] px-2.5 py-1 font-medium text-[var(--ink)] disabled:opacity-50"
        >
          Save &amp; send
        </button>
      </div>
    </form>
  );
}

function MessageBubble({
  message,
  tagged,
  busy,
  editing,
  highlighted,
  canRetry,
  onEdit,
  onCancelEdit,
  onSubmitEdit,
  onTag,
  onRetry,
  onJump,
}: {
  message: UiMessage;
  tagged?: UiMessage;
  busy: boolean;
  editing: boolean;
  highlighted: boolean;
  canRetry: boolean;
  onEdit: () => void;
  onCancelEdit: () => void;
  onSubmitEdit: (text: string) => void;
  onTag: () => void;
  onRetry: () => void;
  onJump: (serverId: string) => void;
}) {
  const isUser = message.role === "user";
  const [showSources, setShowSources] = useState(false);
  const [copied, setCopied] = useState(false);
  const idle = !busy && !message.streaming;

  async function copy() {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // clipboard blocked: nothing to do
    }
  }

  return (
    <div
      id={`msg-${message.id}`}
      className={`group flex flex-col ${isUser ? "items-end" : "items-start"}`}
    >
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-6 transition-shadow ${
          isUser
            ? "bg-[var(--ink)] text-[var(--paper)]"
            : "border border-[var(--line)] bg-[var(--paper-raised)]"
        } ${highlighted ? "ring-2 ring-[var(--accent)] ring-offset-2" : ""}`}
      >
        {tagged?.serverId ? (
          <button
            type="button"
            onClick={() => onJump(tagged.serverId as string)}
            className="mb-2 block w-full border-l-2 border-white/40 pl-2 text-left text-xs opacity-75 hover:opacity-100"
            title="Show the tagged message"
          >
            <span className="font-semibold">
              {tagged.role === "assistant" ? "Claude’s answer" : "Your question"}
            </span>{" "}
            “{snippet(tagged.content, 100)}”
          </button>
        ) : null}

        {editing ? (
          <EditBox initial={message.content} onCancel={onCancelEdit} onSubmit={onSubmitEdit} />
        ) : message.status && !message.content ? (
          <p className="animate-pulse text-[var(--ink-soft)]">{message.status}</p>
        ) : (
          <p className="whitespace-pre-wrap">{message.content}</p>
        )}
        {message.streaming && message.content ? (
          <span className="ml-0.5 inline-block h-3 w-1.5 animate-pulse bg-current align-middle" />
        ) : null}
        {message.stopped ? (
          <p className="mt-1 text-xs text-[var(--ink-soft)]">Stopped</p>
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
                {message.sources.map((source, index) => {
                  const split = source.indexOf(": ");
                  const label = split > 0 ? source.slice(0, split) : source;
                  const passage = split > 0 ? source.slice(split + 2) : "";
                  return (
                    <div
                      key={index}
                      className="rounded-lg bg-black/5 p-2 text-[11px] leading-5 text-[var(--ink-soft)]"
                    >
                      <p className="font-semibold text-[var(--ink)]">{label}</p>
                      {passage ? (
                        <p className="mt-0.5 max-h-32 overflow-y-auto whitespace-pre-wrap">
                          {passage}
                        </p>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>

      {!editing && !message.streaming && message.content ? (
        <div className="mt-1 flex gap-0.5 px-1 text-[11px] text-[var(--ink-soft)] transition-opacity md:opacity-0 md:group-hover:opacity-100 md:focus-within:opacity-100">
          {isUser ? (
            <ActionButton disabled={!idle || !message.serverId} onClick={onEdit}>
              Edit
            </ActionButton>
          ) : null}
          <ActionButton disabled={!idle || !message.serverId} onClick={onTag}>
            Tag
          </ActionButton>
          <ActionButton onClick={() => void copy()}>{copied ? "Copied" : "Copy"}</ActionButton>
          {canRetry ? (
            <ActionButton disabled={!idle} onClick={onRetry}>
              Retry
            </ActionButton>
          ) : null}
        </div>
      ) : null}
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
