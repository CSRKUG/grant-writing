#!/usr/bin/env python3
"""Baut die Wissensdatenbank aus allen PDF-, DOCX- und RTF-Dateien im Repo-Ordner.

Erzeugt kb/kb_chunks.jsonl: eine Zeile je Textabschnitt (PDF-Seite bzw.
Dokumentabschnitt) mit Quellenangabe (Datei, Seite).

Ausführen:  python3 kb/build_kb.py
"""

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_FILE = Path(__file__).resolve().parent / "kb_chunks.jsonl"

MIN_CHUNK_CHARS = 40


def pdf_chunks(path: Path):
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = re.sub(r"[ \t]+", " ", text).strip()
        if len(text) >= MIN_CHUNK_CHARS:
            yield {"source": path.name, "page": i, "text": text}


def docx_chunks(path: Path):
    from docx import Document

    doc = Document(str(path))
    buf, start = [], 1
    size = 0
    for para in doc.paragraphs:
        buf.append(para.text)
        size += len(para.text) + 1
        if size > 1500:
            text = re.sub(r"\s+", " ", " ".join(buf)).strip()
            if len(text) >= MIN_CHUNK_CHARS:
                yield {"source": path.name, "page": None, "text": text}
            buf, size = [], 0
    if buf:
        text = re.sub(r"\s+", " ", " ".join(buf)).strip()
        if len(text) >= MIN_CHUNK_CHARS:
            yield {"source": path.name, "page": None, "text": text}


def rtf_chunks(path: Path):
    raw = path.read_bytes().decode("latin-1", errors="replace")
    raw = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), raw)
    raw = re.sub(
        r"\\([a-zA-Z]+)(-?\d+)? ?",
        lambda m: "\n" if m.group(1) in ("par", "line", "sect") else "",
        raw,
    )
    raw = raw.replace("{", "").replace("}", "")
    text = re.sub(r"\s+", " ", raw).strip()
    if len(text) >= MIN_CHUNK_CHARS:
        yield {"source": path.name, "page": None, "text": text}


def main() -> int:
    files = sorted(
        p
        for p in REPO_ROOT.iterdir()
        if p.is_file() and p.suffix.lower() in (".pdf", ".docx", ".rtf")
    )
    if not files:
        print("Keine Dokumente gefunden.", file=sys.stderr)
        return 1

    total = 0
    with OUT_FILE.open("w", encoding="utf-8") as out:
        for path in files:
            try:
                if path.suffix.lower() == ".pdf":
                    chunks = list(pdf_chunks(path))
                elif path.suffix.lower() == ".docx":
                    chunks = list(docx_chunks(path))
                else:
                    chunks = list(rtf_chunks(path))
            except Exception as exc:
                print(f"ÜBERSPRUNGEN {path.name}: {exc}", file=sys.stderr)
                continue
            if not chunks:
                print(f"OHNE TEXT  {path.name} (vermutlich gescannt)", file=sys.stderr)
                continue
            for chunk in chunks:
                out.write(json.dumps(chunk, ensure_ascii=False) + "\n")
            total += len(chunks)
            pages = f", {max(c['page'] for c in chunks if c['page'] or 0)} S." if chunks[0]["page"] else ""
            print(f"OK          {path.name}: {len(chunks)} Abschnitte{pages}")

    print(f"\n{total} Abschnitte -> {OUT_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
