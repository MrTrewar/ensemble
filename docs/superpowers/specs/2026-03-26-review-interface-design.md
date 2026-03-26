# LLM-Ensemble Review Interface — Phase 2

## Zusammenfassung

Ein Review-Interface für die Ergebnisse aus Phase 1 (Extraction Engine). Der Nutzer kann geladene `EnsembleResult`-JSON-Dateien reviewen, pro Feld die korrekte Antwort auswählen oder eigenen Text eingeben, und die bestätigten Ergebnisse exportieren. Drei wählbare Modi: Web-UI (Flask), Terminal-UI (Textual), Excel-Export (direkt).

## Ziele

- Manuelle Überprüfung und Korrektur von Ensemble-Extraktionsergebnissen
- Drei gleichwertige, wählbare UI-Modi (`--mode` ist Pflichtparameter, kein Standard)
- Unterstützung für einzelne Dokumente und Batch-Review
- Excel-Export in zwei konfigurierbaren Orientierungen
- Nachvollziehbarkeit: Export enthält Quelle jeder Entscheidung (Modell-Name, `"custom"` oder `"ensemble"`)

## Abgrenzung

- **Phase 1** (abgeschlossen): Extraction Engine — erzeugt die `EnsembleResult`-JSON-Dateien
- **Phase 2** (diese Spec): Review Interface
- **Phase 3** (optional, nicht in Scope): Session-Persistenz — automatisches Speichern des Review-Fortschritts beim Schließen, Wiederaufnahme unterbrochener Reviews

## Architektur

### Dateistruktur

```
ensemble/
├── review.py              # CLI-Einstieg
├── review_models.py       # Datenklassen für Review-Zustand (kein Pydantic)
├── web_ui.py              # Flask-basiertes Web-Interface
├── terminal_ui.py         # Textual-basiertes Terminal-Interface
├── excel_export.py        # openpyxl Export-Logik
└── templates/
    └── review.html        # Jinja2-Template für Web-UI
```

### Datenfluss

```
CLI (review.py)
     |
     v
ReviewSession  <-- lädt EnsembleResult-JSON(s)
     |
     |--- web_ui.py      --> Flask-App auf localhost:5000
     |--- terminal_ui.py --> Textual-App
     +--- excel_export.py --> direkt exportieren, kein interaktives UI
```

## Module

### review_models.py — Datenklassen

`ReviewSession` und zugehörige Klassen sind reguläre Python-Dataclasses (kein Pydantic `BaseModel` für den Review-Zustand selbst), da sie veränderlichen Zustand und Properties enthalten. `DocumentReview.result` ist ein `EnsembleResult` (Pydantic-Objekt aus Phase 1), das normal als Dataclass-Feld referenziert wird.

```python
@dataclass
class FieldDecision:
    value: Any    # Gewählter oder eingetippter Wert
    source: str   # Erlaubte Werte: Modell-Name aus FieldResult.votes,
                  # "custom" (manuell eingegeben), "ensemble" (Direktexport ohne Review)

@dataclass
class DocumentReview:
    label: str                              # basename des Dateipfads ohne ".json"
    result: EnsembleResult                  # Original-Ergebnis aus Phase 1
    decisions: dict[str, FieldDecision]     # Feld → Entscheidung (initial leer)
    # Reviewbare Felder: result.result.keys() (Keys aus EnsembleResult.result)

class ReviewSession:
    def __init__(self, documents: list[DocumentReview]):
        self.documents = documents
        self.current_index = 0

    @property
    def current(self) -> DocumentReview:
        return self.documents[self.current_index]

    @property
    def is_complete(self) -> bool:
        # True wenn alle Felder aller Dokumente eine Entscheidung haben
        for doc in self.documents:
            if set(doc.decisions.keys()) != set(doc.result.result.keys()):
                return False
        return True
```

**`FieldDecision.source`** — erlaubte Werte:
- Modell-Name (Key aus `FieldResult.votes`, z.B. `"claude-sonnet-4-6"`)
- `"custom"` — Nutzer hat eigenen Text eingegeben
- `"ensemble"` — nur im `--mode excel` Direktexport, kein manueller Review

**`raw_responses`** aus `EnsembleResult` werden im Review-UI nicht angezeigt und nicht exportiert — zu verbose für den Review-Workflow.

**`Vote.quote`** kann `None` sein. In der UI: kein Tooltip wenn `quote is None`, sonst Tooltip mit Quote-Text.

### review.py — CLI

**CLI-Syntax:**
```bash
# Einzelnes Dokument — interaktiv
python review.py --mode web result.json
python review.py --mode terminal result.json

# Mehrere Dokumente — interaktiv
python review.py --mode web result1.json result2.json
python review.py --mode web results/

# Excel-Export — kein interaktives UI
python review.py --mode excel result.json --output export.xlsx
python review.py --mode excel results/ --output export.xlsx --orientation columns
```

**Parameter:**
- `--mode` (Pflicht): `web`, `terminal`, oder `excel`
- `--output`: Pfad zur Ausgabe-Excel-Datei (Pflicht für `--mode excel`; optional für `web`/`terminal` — Standard: `export.xlsx` im CWD)
- `--orientation`: `rows` (Standard) oder `columns`; für `--mode excel` direkt verwendet; für `web`/`terminal` ignoriert (Orientierung wird im UI gewählt)

**`--mode` fehlt:** Argparse-Fehler mit Usage-Hinweis, Exit-Code 2.

**Ladelogik:**
- Einzelne Dateien: direkt als `EnsembleResult` geladen, `label` = Dateiname ohne `.json`
- Verzeichnisse: alle `*.json`-Dateien im Verzeichnis geladen
- Ungültige oder nicht parsbare Dateien → Fehler mit Dateiname, gesamter Start abgebrochen (kein Teilladen)

**`--mode excel` ohne interaktives Review:**
Kein Review-Schritt. `FieldResult.value` (Ensemble-Konsensus) wird direkt als `FieldDecision(value=..., source="ensemble")` übernommen. Nützlich für automatisierten Export.

### web_ui.py — Flask-Interface

- Startet auf `localhost:5000`, öffnet automatisch den Browser
- Eine Seite pro Dokument
- Pro Feld:
  - Radio-Button für jede Modell-Antwort (Wert sichtbar; Tooltip mit Zitat wenn `Vote.quote` nicht `None`)
  - Radio-Button "Eigener Wert" mit Textfeld
  - Felder mit `confidence: "low"` visuell hervorgehoben (gelb)
- Fortschrittsanzeige: "Dokument 2/5 — 3/6 Felder entschieden"
- Navigation: Zurück/Weiter-Buttons
- "Exportieren"-Button: immer aktiv; unentschiedene Felder werden als `null` exportiert (mit Warnung im UI)
- Export: HTTP-Response mit `Content-Disposition: attachment; filename=export.xlsx`
- Export-Orientierung: Dropdown (`rows` / `columns`) neben dem Exportieren-Button

### terminal_ui.py — Textual-Interface

- Textual-App mit gleicher Logik wie Web-UI
- Tastaturnavigation:
  - Tab / Shift+Tab: zwischen Feldern wechseln
  - Pfeiltasten (↑↓): zwischen Modell-Antworten navigieren
  - Enter: ausgewählte Modell-Antwort bestätigen
  - `e`: Inline-Texteingabe für "Eigener Wert" öffnen (Textual `Input`-Widget), Escape bricht ab, Enter bestätigt
  - ← →: zwischen Dokumenten navigieren
  - `x`: Export auslösen (Orientierung vorher per Dialog wählbar)
- Export-Ausgabe: Pfad = `--output` wenn angegeben, sonst `export.xlsx` im CWD; Pfad wird nach Export im Terminal ausgegeben
- Fortschrittsanzeige und Hervorhebung von Low-Confidence-Feldern identisch zur Web-UI
- Export-Button (bzw. `x`-Taste): immer aktiv; unentschiedene Felder als `null` mit Warnung

### excel_export.py — Export-Logik

Eingabe: `list[DocumentReview]` + Orientierung.

**Orientierung `rows`** (Standard — Felder als Spalten, Dokumente als Zeilen):
- Kopfzeile: Feldname, Feldname_source, Feldname_confidence (je Feld drei Spalten)
- Eine Zeile pro Dokument

**Orientierung `columns`** (Felder als Zeilen, Dokumente als Spalten):
- Zeile 1: Leer | Dokument-Label 1 | Dokument-Label 2 | ...
- Je Feld drei Zeilen: `feldname_value` | Wert1 | Wert2 | ..., `feldname_source` | Source1 | ..., `feldname_confidence` | Conf1 | ...

Unentschiedene Felder → `null` im Wert-Feld.

## Fehlerbehandlung

- **`--mode` fehlt:** argparse-Fehler mit Usage-Hinweis, Exit-Code 2
- **`--output` fehlt bei `--mode excel`:** argparse-Fehler, Exit-Code 2
- **Ungültige JSON-Dateien:** Fehler mit Dateiname beim Laden, gesamter Start abgebrochen (kein Teilladen)
- **Keine Dokumente geladen (leeres Verzeichnis, alle Dateien ungültig):** Fehler "Keine gültigen Dokumente gefunden", Exit-Code 1
- **Unvollständige Reviews beim Export:** Warnung im UI/Terminal, unentschiedene Felder als `null` exportieren (kein Abbruch)

## Technische Anforderungen

- Python 3.11+
- Dependencies: `flask`, `textual`, `openpyxl`
- Nutzt `EnsembleResult` aus Phase 1 (`models.py`) direkt
- Keine zusätzlichen API-Calls, keine async-Logik nötig

## Nicht in Phase 2

- Session-Persistenz (Phase 3, optional)
- Authentifizierung oder Multi-User-Unterstützung
- Anpassung des Extraction-Schemas im Review
