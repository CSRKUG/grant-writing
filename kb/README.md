# KI-Fragemaschine für die MSCA-Dokumente

Diese Wissensdatenbank macht die im Repository abgelegten Dokumente (MSCA
Postdoctoral Fellowships, Universität Graz) per Frage-Antwort durchsuchbar:
Eine Forscherin / ein Forscher stellt eine Frage in natürlicher Sprache und
erhält eine Antwort **mit genauer Fundstelle (Datei + Seite)**, um sie als
Infogrundlage für den Antrag zu verwenden.

## Einmalige Einrichtung

Python 3.10+ und zwei Pakete:

```bash
pip install pypdf python-docx
```

Dann die Wissensdatenbank aus allen PDF-, DOCX- und RTF-Dateien im
Repository-Ordner erzeugen:

```bash
python3 kb/build_kb.py
```

Das erstellt `kb/kb_chunks.jsonl` (ca. 400 Dokumentseiten als durchsuchbare
Abschnitte). Hinweis: `Green Charter MSCA 2023.pdf` ist gescannt (ohne
Textebene) und wird übersprungen - die aktuelle Fassung 2025 ist enthalten.

## Fragen stellen

```bash
python3 kb/ask.py "Welche Kosten sind in Graz erstattungsfähig?"
python3 kb/ask.py "Was gehört in den Data Management Plan?"
python3 kb/ask.py "Wie fülle ich das Ethics Self-Assessment aus?" --k 12
```

Zwei Betriebsmodi:

1. **Mit Sprachmodell (empfohlen):** Umgebungsvariable `MISTRAL_API_KEY`
   setzen. Die relevantesten Textstellen werden dann zu einer zusammen-
   hängenden Antwort mit Quellenverweisen `[1]`, `[2]`, ... verdichtet.
2. **Ohne API-Key:** Reine Volltextrecherche - das Skript listet die
   passenden Originaltextstellen mit Datei- und Seitenangabe.

`--list` zeigt nur die Fundstellen ohne Antworttext.

## Quelle kontrollieren

Jede Fundstelle nennt Datei und Seite, z. B.
`radiance_handbook_postdoctoral_fellowships_2026.pdf, S. 23`. Die
Original-PDFs liegen im Repository-Ordner und können direkt daneben
geöffnet werden. Für den Antrag gelten immer die offiziellen Ausschreibungs-
und Richtlinientexte der EU-Kommission; die hier gesammelten Dokumente sind
Informationsgrundlage, kein Ersatz für diese.

## Datenbestand aktualisieren

Neue PDFs einfach im Repository-Ordner ablegen und `python3 kb/build_kb.py`
erneut ausführen - die Datenbank wird vollständig neu aufgebaut.
