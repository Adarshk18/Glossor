r"""End-to-end smoke test for a running Glossor backend.

Usage (from backend/, with the API running):
    venv\Scripts\python scripts\smoke_test.py [base_url]

Creates a throwaway user, uploads a generated one-page invoice PDF, waits for
ingestion, asks questions (streaming, follow-up, non-streaming), checks the
history endpoints, then deletes the document. Uses real model calls.
"""

import json
import secrets
import sys
import tempfile
import time
from pathlib import Path

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
OUT = Path(tempfile.gettempdir()) / "glossor_smoke_test.pdf"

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


def stream_chat(client, doc_id, question, conversation_id=None):
    events = []
    with client.stream(
        "POST",
        f"/chat/{doc_id}/stream",
        json={"question": question, "conversation_id": conversation_id},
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

    status = None
    for _ in range(60):
        status = client.get(f"/documents/{doc_id}").json()
        if status["status"] in ("completed", "failed"):
            break
        time.sleep(1)
    check("ingestion completed", status["status"] == "completed", status.get("error_message"))

    r = client.post("/documents/upload", files={"file": ("notes.txt", b"hello", "text/plain")})
    check("non-PDF rejected", r.status_code == 400, r.status_code)

    t0 = time.time()
    events, answer = stream_chat(client, doc_id, "What is the total due on this invoice, and who is it billed to?")
    types = [e["type"] for e in events]
    provider = next((e["name"] for e in events if e["type"] == "provider"), None)
    conv_id = next((e["conversation_id"] for e in events if e["type"] == "start"), None)
    print(f"  stream 1 via {provider} in {time.time() - t0:.1f}s: {answer[:300]!r}")
    print(f"  events: {sorted(set(types))}")
    check("stream answer has total", "535" in answer)
    check("stream answer has customer", "Harbor Lane" in answer)
    check("stream used search tool", any(e["type"] == "tool_call" and e["name"] == "search_document" for e in events))
    check("stream done event", types[-1] == "done", types[-1])
    check("stream named its provider", provider is not None, provider)

    t0 = time.time()
    events, answer = stream_chat(client, doc_id, "And what are the payment terms?", conv_id)
    print(f"  stream 2 (follow-up) in {time.time() - t0:.1f}s: {answer[:300]!r}")
    check("follow-up answer", "30" in answer and types[-1] == "done", answer[:80])

    r = client.post(f"/chat/{doc_id}", json={"question": "What file is this and when was it uploaded?"}, timeout=300)
    body = r.json()
    print(f"  non-stream via {body.get('provider')}: {body.get('answer', '')[:200]!r}")
    check("non-stream chat", r.status_code == 200 and "invoice" in body["answer"].lower(), r.status_code)

    r = client.get(f"/chat/{doc_id}/conversations")
    convs = r.json()["conversations"]
    check("conversation list", r.status_code == 200 and len(convs) == 2, len(convs))
    r = client.get(f"/chat/{doc_id}/history/{conv_id}")
    msgs = r.json()["messages"]
    check("history has 2 Q + 2 A", [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"], [m["role"] for m in msgs])

    r = client.delete(f"/documents/{doc_id}")
    check("delete document", r.status_code == 204, r.status_code)
    r = client.get(f"/documents/{doc_id}")
    check("deleted document is gone", r.status_code == 404, r.status_code)

    print(f"\n{len(failures)} failure(s)" + (f": {failures}" if failures else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
