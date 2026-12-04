r"""End-to-end smoke test for a running Glossor backend.

Usage (from backend/, with the API running):
    venv\Scripts\python scripts\smoke_test.py [base_url]

Creates a throwaway user, uploads a generated one-page invoice PDF, waits
until it has reached Claude (Anthropic's Files API), asks questions
(streaming, follow-up, non-streaming), checks the cited pages and the history
endpoints, then deletes the document. Also checks that a password-protected
PDF is turned away. Uses real Claude calls.
"""

import json
import secrets
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx
from pypdf import PdfWriter

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
OUT = Path(tempfile.gettempdir()) / "glossor_smoke_test.pdf"
LOCKED = Path(tempfile.gettempdir()) / "glossor_smoke_test_locked.pdf"

FACTS = [
    "Northwind Supply Invoice INV-20931",
    "Invoice date: 14 March 2026",
    "Billed to: Harbor Lane Bakery",
    "Item: 40 bags of rye flour at 12.50 USD each",
    "Delivery fee: 35.00 USD",
    "Total due: 535.00 USD",
    "Payment terms: net 30 days, late fee 2 percent per month",
]


def make_pdf(lines: list[str], path: Path) -> None:
    text_ops = ["BT", "/F1 12 Tf", "72 720 Td", "16 TL"]
    for line in lines:
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        text_ops.append(f"({safe}) Tj T*")
    text_ops.append("ET")
    stream = "\n".join(text_ops).encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(bytes(out))


def make_locked_copy(source: Path, path: Path) -> None:
    writer = PdfWriter(clone_from=str(source))
    writer.encrypt(user_password=secrets.token_hex(4), algorithm="RC4-128")
    with open(path, "wb") as f:
        writer.write(f)


def wait_for(client, doc_id):
    status = None
    for _ in range(90):
        status = client.get(f"/documents/{doc_id}").json()
        if status["status"] in ("completed", "failed"):
            break
        time.sleep(1)
    return status


def stream_chat(client, doc_id, question, conversation_id=None, **extra):
    events = []
    with client.stream(
        "POST",
        f"/chat/{doc_id}/stream",
        json={"question": question, "conversation_id": conversation_id, **extra},
        timeout=300,
    ) as r:
        assert r.status_code == 200, r.read()
        buffer = ""
        for chunk in r.iter_text():
            buffer += chunk
            while "\n\n" in buffer:
                part, buffer = buffer.split("\n\n", 1)
                if part.startswith("data:"):
                    events.append(json.loads(part[5:].strip()))
    answer = "".join(e["content"] for e in events if e["type"] == "token")
    return events, answer


def main() -> int:
    failures = []

    def check(name, ok, detail=""):
        print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
        if not ok:
            failures.append(name)

    make_pdf(FACTS, OUT)
    make_locked_copy(OUT, LOCKED)
    client = httpx.Client(base_url=BASE, timeout=60)

    email = f"e2e-{secrets.token_hex(4)}@example.com"
    password = secrets.token_urlsafe(12)
    r = client.post("/auth/signup", json={"email": email, "password": password})
    check("signup", r.status_code == 201, r.status_code)
    r = client.post("/auth/login", json={"email": email, "password": password})
    check("login", r.status_code == 200, r.status_code)
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    r = client.get("/auth/me")
    check("me", r.status_code == 200 and r.json()["email"] == email)

    r = client.post("/documents/upload", files={"file": ("invoice.pdf", OUT.read_bytes(), "application/pdf")})
    check("upload", r.status_code == 201, r.status_code)
    doc_id = r.json()["id"]

    status = wait_for(client, doc_id)
    check("PDF reached Claude", status["status"] == "completed", status.get("error_message"))
    check("page count saved", status.get("page_count") == 1, status.get("page_count"))

    r = client.post("/documents/upload", files={"file": ("locked.pdf", LOCKED.read_bytes(), "application/pdf")})
    locked = wait_for(client, r.json()["id"])
    check(
        "password-protected PDF turned away",
        locked["status"] == "failed" and "password" in (locked.get("error_message") or ""),
        locked.get("error_message"),
    )
    r = client.post(f"/chat/{locked['id']}", json={"question": "Hi"})
    check("chat on a failed PDF refused", r.status_code == 400, r.status_code)
    client.delete(f"/documents/{locked['id']}")

    r = client.post("/documents/upload", files={"file": ("notes.txt", b"hello", "text/plain")})
    check("non-PDF rejected", r.status_code == 400, r.status_code)

    t0 = time.time()
    events, answer = stream_chat(client, doc_id, "What is the total due on this invoice, and who is it billed to?")
    types = [e["type"] for e in events]
    conv_id = next((e["conversation_id"] for e in events if e["type"] == "start"), None)
    sources = events[-1].get("sources", []) if events else []
    print(f"  stream 1 in {time.time() - t0:.1f}s: {answer[:300]!r}")
    print(f"  events: {sorted(set(types))}")
    print(f"  sources: {sources}")
    check("stream answer has total", "535" in answer)
    check("stream answer has customer", "Harbor Lane" in answer)
    check("stream showed reading status", "status" in types)
    check("stream done event", types[-1] == "done", types[-1])
    check("answer cites page 1", any(s.startswith("Page 1:") for s in sources), sources)

    t0 = time.time()
    events, answer = stream_chat(client, doc_id, "And what are the payment terms?", conv_id)
    types = [e["type"] for e in events]
    print(f"  stream 2 (follow-up) in {time.time() - t0:.1f}s: {answer[:300]!r}")
    check("follow-up answer", "30" in answer and types[-1] == "done", answer[:80])

    r = client.post(f"/chat/{doc_id}", json={"question": "What file is this and when was it uploaded?"}, timeout=300)
    body = r.json()
    print(f"  non-stream: {body.get('answer', '')[:200]!r}")
    check("non-stream chat", r.status_code == 200 and "invoice" in body["answer"].lower(), r.status_code)

    r = client.get(f"/chat/{doc_id}/conversations")
    convs = r.json()["conversations"]
    check("conversation list", r.status_code == 200 and len(convs) == 2, len(convs))
    r = client.get(f"/chat/{doc_id}/history/{conv_id}")
    msgs = r.json()["messages"]
    check("history has 2 Q + 2 A", [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"], [m["role"] for m in msgs])
    check("sources saved with the answer", bool(msgs[1].get("sources")), msgs[1].get("sources"))
    first_answer, second_question = msgs[1], msgs[2]

    # Tag Claude's first answer and ask about it.
    t0 = time.time()
    events, answer = stream_chat(
        client, doc_id, "Write the amount from this answer out in words.", conv_id,
        reply_to_message_id=first_answer["id"],
    )
    start = next((e for e in events if e["type"] == "start"), {})
    print(f"  tagged question in {time.time() - t0:.1f}s: {answer[:200]!r}")
    check("tagged answer uses the tagged message", "five hundred" in answer.lower(), answer[:80])
    msgs = client.get(f"/chat/{doc_id}/history/{conv_id}").json()["messages"]
    tagged = next((m for m in msgs if m["id"] == start.get("user_message_id")), {})
    check("tag saved on the question", tagged.get("reply_to_id") == first_answer["id"], tagged.get("reply_to_id"))
    check("done event names the saved answer", bool(events[-1].get("assistant_message_id")))

    r = client.post(
        f"/chat/{doc_id}/stream",
        json={"question": "Q", "conversation_id": conv_id, "reply_to_message_id": str(uuid.uuid4())},
    )
    check("tag outside the conversation refused", r.status_code == 400, r.status_code)

    # Edit the second question: it and everything after it are replaced.
    t0 = time.time()
    events, answer = stream_chat(
        client, doc_id, "What is the invoice number?", conv_id,
        edit_message_id=second_question["id"],
    )
    print(f"  edited question in {time.time() - t0:.1f}s: {answer[:200]!r}")
    check("edited question answered", "INV-20931" in answer, answer[:80])
    msgs = client.get(f"/chat/{doc_id}/history/{conv_id}").json()["messages"]
    check(
        "edit replaced the rest of the conversation",
        [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
        and msgs[2]["content"] == "What is the invoice number?",
        [(m["role"], (m["content"] or "")[:30]) for m in msgs],
    )

    r = client.delete(f"/chat/{doc_id}/conversations/{conv_id}")
    check("delete conversation", r.status_code == 204, r.status_code)
    r = client.get(f"/chat/{doc_id}/conversations")
    check("conversation gone from the list", len(r.json()["conversations"]) == 1, len(r.json()["conversations"]))

    r = client.delete(f"/documents/{doc_id}")
    check("delete document", r.status_code == 204, r.status_code)
    r = client.get(f"/documents/{doc_id}")
    check("deleted document is gone", r.status_code == 404, r.status_code)

    print(f"\n{len(failures)} failure(s)" + (f": {failures}" if failures else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
