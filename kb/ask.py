#!/usr/bin/env python3
"""KI-Fragemaschine für die MSCA-Dokumente.

Beantwortet Fragen in natürlicher Sprache auf Basis der Wissensdatenbank
(kb/kb_chunks.jsonl, erzeugt mit kb/build_kb.py) und nennt die Fundstellen
(Datei + Seite).

Zwei Betriebsmodi:
  1. Mit Umgebungsvariable MISTRAL_API_KEY: Die relevantesten Textstellen
     werden per Sprachmodell zu einer Antwort mit Quellenangaben
     zusammengefasst (empfohlen).
  2. Ohne API-Key: Reines Retrieval - die passenden Originaltextstellen
     werden direkt ausgegeben.

Ausführen:  python3 kb/ask.py "Welche Kosten sind in Graz erstattungsfähig?"
Optionen:   --k N        Anzahl berücksichtigter Textstellen (Standard: 8)
            --list       nur Quellenliste anzeigen
"""

import argparse
import json
import math
import os
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

KB_FILE = Path(__file__).resolve().parent / "kb_chunks.jsonl"

STOPWORDS = set(
    """der die das des dem den und oder aber ein eine einer eines einem einen
    für mit von zu im in am an auf aus bei nach über unter vor ist sind war
    waren wird werden wurde wurden kann können muss müssen soll sollen darf
    dürfen hat haben hatte hatten sei sein ihre seiner ihren seinem ihre
    auch als wie nur noch schon sehr dann wenn weil dass um so nicht mehr
    less the and for with from that this are was were will have has had can
    could should would must may been being its their our your they them
    there here what which who whom when where why how into onto about above
    below between during after before while per via etc""".split()
)

TOKEN_RE = re.compile(r"[a-zäöüß0-9]+")

UMLAUTS = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "ss"})

# Übliche deutsche Fachbegriffe aus Fragen werden auf die im
# Dokumentenbestand üblichen englischen Fachbegriffe abgebildet.
DE_EN_TERMS = {
    "mobilitat": "mobility allowance",
    "familie": "family allowance",
    "gehalt": "living allowance salary",
    "kosten": "costs budget unit",
    "erstattung": "reimbursement",
    "forderung": "funding contribution",
    "antrag": "application proposal",
    "unterlagen": "documents required",
    "frist": "deadline",
    "ethik": "ethics",
    "forschungsdaten": "research data",
    "datenmanagement": "data management",
    "nachhaltigkeit": "green charter sustainability environmental",
    "reisen": "travel",
    "ausland": "secondment outgoing abroad",
    "gastgeber": "host institution",
    "betreuer": "supervisor",
    "laufzeit": "duration months",
    "einreichung": "submission",
    "versicherung": "social security insurance",
    "urlaub": "leave absence",
    "visum": "visa residence permit",
}


def _norm(token: str) -> str:
    return token.translate(UMLAUTS)


def tokenize(text: str):
    tokens = []
    for raw in TOKEN_RE.findall(text.lower()):
        token = _norm(raw)
        if token in STOPWORDS or len(token) <= 1:
            continue
        if len(token) > 4 and token.endswith("s"):
            token = token[:-1]
        tokens.append(token)
    return tokens


def expand_query(query: str) -> str:
    extra = []
    for raw in TOKEN_RE.findall(query.lower()):
        token = _norm(raw)
        if token in DE_EN_TERMS:
            extra.append(DE_EN_TERMS[token])
            continue
        for key, value in DE_EN_TERMS.items():
            if len(token) >= 6 and (token.startswith(key) or token.startswith(key[:-1])):
                extra.append(value)
                break
    return query + " " + " ".join(extra)


def load_chunks():
    if not KB_FILE.exists():
        sys.exit(
            "Wissensdatenbank fehlt. Bitte zuerst ausführen:\n"
            "  python3 kb/build_kb.py"
        )
    chunks = []
    with KB_FILE.open(encoding="utf-8") as fh:
        for line in fh:
            chunks.append(json.loads(line))
    return chunks


class BM25:
    def __init__(self, chunks, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.docs = [tokenize(c["text"]) for c in chunks]
        self.counts = [Counter(d) for d in self.docs]
        self.lengths = [len(d) for d in self.docs]
        self.avg_len = sum(self.lengths) / max(len(self.docs), 1)
        df = Counter()
        for counts in self.counts:
            df.update(counts.keys())
        n = len(self.docs)
        self.idf = {t: math.log((n - d + 0.5) / (d + 0.5) + 1) for t, d in df.items()}

    def search(self, query, k):
        q_tokens = tokenize(expand_query(query))
        scores = []
        for idx, counts in enumerate(self.counts):
            score, norm = 0.0, self.k1 * (1 - self.b + self.b * self.lengths[idx] / self.avg_len)
            for t in q_tokens:
                if t not in counts:
                    continue
                tf = counts[t]
                score += self.idf.get(t, 0.0) * tf * (self.k1 + 1) / (tf + norm)
            scores.append((score, idx))
        scores.sort(reverse=True)
        return [i for s, i in scores[:k] if s > 0]


def source_label(chunk):
    if chunk.get("page"):
        return f"{chunk['source']}, S. {chunk['page']}"
    return chunk["source"]


def llm_answer(question, passages):
    context = "\n\n".join(
        f"[{i + 1}] Quelle: {source_label(c)}\n{c['text'][:2500]}"
        for i, c in enumerate(passages)
    )
    payload = {
        "model": "mistral-small-latest",
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Du bist ein Assistenzsystem für Forschende, die einen "
                    "MSCA-Postdoc-Antrag an der Universität Graz vorbereiten. "
                    "Beantworte die Frage ausschließlich anhand des "
                    "bereitgestellten Kontexts aus den offiziellen "
                    "Informationsdokumenten. Antworte auf Deutsch, präzise und "
                    "sachlich. Zitiere jede Aussage mit [Nummer] der "
                    "zugrunde liegenden Quelle. Wenn der Kontext die Frage "
                    "nicht beantwortet, sage das offen und nenne stattdessen "
                    "die thematisch nächsten Fundstellen."
                ),
            },
            {
                "role": "user",
                "content": f"Kontext aus den Dokumenten:\n\n{context}\n\nFrage: {question}",
            },
        ],
    }
    req = urllib.request.Request(
        "https://api.mistral.ai/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ['MISTRAL_API_KEY']}",
        },
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read())
    return data["choices"][0]["message"]["content"]


def main():
    parser = argparse.ArgumentParser(description="Fragen an die MSCA-Dokumente stellen")
    parser.add_argument("question", nargs="+", help="Frage in natürlicher Sprache")
    parser.add_argument("--k", type=int, default=8, help="Anzahl Textstellen")
    parser.add_argument("--list", action="store_true", help="nur Quellen anzeigen")
    args = parser.parse_args()
    question = " ".join(args.question)

    chunks = load_chunks()
    index = BM25(chunks)
    hits = index.search(question, args.k)
    if not hits:
        print("Keine passenden Textstellen gefunden. Andere Begriffe versuchen.")
        return 1
    passages = [chunks[i] for i in hits]

    print(f"Suche in {len(chunks)} Textabschnitten ... {len(passages)} Treffer\n")
    if not args.list and "MISTRAL_API_KEY" in os.environ:
        print("ANTWORT")
        print("-------")
        try:
            print(llm_answer(question, passages))
        except Exception as exc:
            print(f"(Sprachmodell nicht erreichbar: {exc} - nur Fundstellen unten)\n")

    print("\nQUELLEN (Fundstellen in den Dokumenten)")
    print("--------------------------------------")
    for i, c in enumerate(passages, start=1):
        excerpt = re.sub(r"\s+", " ", c["text"])
        excerpt = excerpt[:400] + ("..." if len(excerpt) > 400 else "")
        print(f"[{i}] {source_label(c)}\n    {excerpt}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
