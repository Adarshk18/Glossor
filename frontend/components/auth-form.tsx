"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { api } from "@/lib/api";
import { setToken } from "@/lib/auth";

type Mode = "login" | "signup";

export function AuthForm({ mode }: { mode: Mode }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const isSignup = mode === "signup";

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setPending(true);
    try {
      const token = isSignup
        ? await api.signup(email, password)
        : await api.login(email, password);
      setToken(token.access_token);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="grain relative flex min-h-full items-center justify-center px-4 py-12">
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "radial-gradient(900px 420px at 15% -10%, #e8c9ae 0%, transparent 55%), radial-gradient(700px 380px at 110% 110%, #d7c4a3 0%, transparent 50%)",
        }}
      />
      <div className="relative w-full max-w-[420px]">
        <div className="mb-8 flex items-center gap-3">
          <Mark />
          <div>
            <p className="text-lg font-semibold tracking-tight">Glossor</p>
            <p className="text-sm text-[var(--ink-soft)]">
              Ask anything about your PDFs
            </p>
          </div>
        </div>

        <div className="rounded-2xl border border-[var(--line)] bg-[var(--paper-raised)] p-7 shadow-[0_20px_50px_-28px_rgba(28,24,20,0.45)]">
          <h1 className="text-2xl font-semibold tracking-tight">
            {isSignup ? "Create an account" : "Welcome back"}
          </h1>
          <p className="mt-1.5 text-sm text-[var(--ink-soft)]">
            {isSignup
              ? "Sign up to upload documents and start a conversation."
              : "Sign in to continue chatting with your documents."}
          </p>

          <form className="mt-6 space-y-4" onSubmit={onSubmit}>
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium">Email</span>
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-[var(--line)] bg-white px-3.5 py-2.5 text-sm outline-none ring-[var(--accent)] transition focus:ring-2"
                placeholder="you@company.com"
              />
            </label>
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium">Password</span>
              <input
                type="password"
                required
                minLength={isSignup ? 8 : undefined}
                autoComplete={isSignup ? "new-password" : "current-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-[var(--line)] bg-white px-3.5 py-2.5 text-sm outline-none ring-[var(--accent)] transition focus:ring-2"
                placeholder={isSignup ? "At least 8 characters" : "Your password"}
              />
            </label>

            {error ? (
              <p className="rounded-lg bg-[var(--bad-soft)] px-3 py-2 text-sm text-[var(--bad)]">
                {error}
              </p>
            ) : null}

            <button
              type="submit"
              disabled={pending}
              className="w-full rounded-xl bg-[var(--ink)] px-4 py-2.5 text-sm font-medium text-[var(--paper)] transition hover:bg-black disabled:cursor-not-allowed disabled:opacity-60"
            >
              {pending
                ? isSignup
                  ? "Creating account…"
                  : "Signing in…"
                : isSignup
                  ? "Create account"
                  : "Sign in"}
            </button>
          </form>

          <p className="mt-5 text-center text-sm text-[var(--ink-soft)]">
            {isSignup ? "Already have an account?" : "Need an account?"}{" "}
            <Link
              href={isSignup ? "/login" : "/signup"}
              className="font-medium text-[var(--accent)] hover:underline"
            >
              {isSignup ? "Sign in" : "Sign up"}
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}

export function Mark({ inverted = false }: { inverted?: boolean }) {
  return (
    <span
      aria-hidden
      className={`grid h-10 w-10 place-items-center rounded-xl ${
        inverted
          ? "bg-[var(--paper)] text-[var(--ink)]"
          : "bg-[var(--ink)] text-[var(--paper)]"
      }`}
    >
      <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
        <path
          d="M3 4.5h9.5A2.5 2.5 0 0 1 15 7v7.5H6.5A2.5 2.5 0 0 1 4 12V3"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
        <path
          d="M4 12h9.5"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
        />
      </svg>
    </span>
  );
}
