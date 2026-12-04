"use client"; // Error boundaries must be Client Components

import { useEffect } from "react";

export default function ErrorPage({
  error,
  unstable_retry,
}: {
  error: Error & { digest?: string };
  unstable_retry: () => void;
}) {
  useEffect(() => {
    // For developers only; the page shows a plain message.
    console.error(error);
  }, [error]);

  return (
    <div className="grid min-h-full place-items-center px-4">
      <div className="max-w-md rounded-2xl border border-[var(--line)] bg-[var(--paper-raised)] p-6 text-center">
        <p className="font-medium">Something went wrong</p>
        <p className="mt-2 text-sm text-[var(--ink-soft)]">
          This page hit a problem. Your documents and chats are safe. Please
          try again.
        </p>
        <button
          type="button"
          onClick={() => unstable_retry()}
          className="mt-4 rounded-xl bg-[var(--ink)] px-4 py-2 text-sm text-[var(--paper)]"
        >
          Try again
        </button>
      </div>
    </div>
  );
}
