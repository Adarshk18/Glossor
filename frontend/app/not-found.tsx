import Link from "next/link";

export default function NotFound() {
  return (
    <div className="grid min-h-full place-items-center px-4">
      <div className="max-w-md rounded-2xl border border-[var(--line)] bg-[var(--paper-raised)] p-6 text-center">
        <p className="font-medium">This page doesn’t exist</p>
        <p className="mt-2 text-sm text-[var(--ink-soft)]">
          The link may be old or mistyped.
        </p>
        <Link
          href="/"
          className="mt-4 inline-block rounded-xl bg-[var(--ink)] px-4 py-2 text-sm text-[var(--paper)]"
        >
          Go to your library
        </Link>
      </div>
    </div>
  );
}
