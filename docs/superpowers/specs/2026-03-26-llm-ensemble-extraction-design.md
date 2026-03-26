# LLM-Ensemble zur Informationsextraktion — Phase 1: Extraction Engine

## Zusammenfassung

Ein Python-Script, das 5 LLMs parallel aufruft, um strukturierte Informationen aus unstrukturierten Texten zu extrahieren. Die Ergebnisse werden per Majority-Voting verglichen und mit Konfidenz-Scores versehen. Basiert auf dem eLLM-Framework (Kamen & Kamen, 2025).

## Ziele

- Zuverlässigere Extraktion durch Ensemble-Ansatz (5 Modelle, 2 Hersteller)
- Konfidenz-Bewertung pro Feld durch Mehrheitsentscheidung
- Nachvollziehbarkeit durch Quellzitate pro Modell und Feld
- Nutzbar als CLI-Tool und als importierbares Python-Modul

## Phasen

- **Phase 1** (diese Spec): Extraction Engine — Ensemble-Extraktion mit Voting
- **Phase 2** (separat): Review Interface — Web-UI, Terminal-UI, Excel-Export zur manuellen Überprüfung und Korrektur

## Architektur

### Datenfluss

```
CLI / import
     |
     v
ensemble.py  --> lädt Schema + Text, startet asyncio-Event-Loop
     |
     |--- llm_clients.py  --> 5 parallele API-Calls (asyncio.gather)
     |         |                  |-- AnthropicClient  (claude-sonnet-4-6)
     |         |                  |-- GeminiClient     (gemini-2.5-pro)
     |         |                  |-- GeminiClient     (gemini-2.5-flash)
     |         |                  |-- GeminiClient     (gemini-2.0-flash)
     |         |                  +-- GeminiClient     (gemini-1.5-pro)
     |         |
     |         +-- Retry (exponential backoff) pro Modell
     |               +-- bei Totalausfall: raise EnsembleError
     |
     |--- comparator.py  --> Feld-für-Feld-Vergleich + Majority-Voting
     |
     +--- models.py  --> Pydantic-Output mit confidence + votes + meta
```

### Dateistruktur

```
ensemble/
├── ensemble.py          # Orchestrator + CLI
├── models.py            # Pydantic-Modelle
├── llm_clients.py       # API-Wrapper (Anthropic + Gemini)
├── comparator.py        # Feld-Vergleich + Fuzzy-Matching + Voting
├── config.py            # Modell-Konfiguration + Preise
└── requirements.txt
```

## Module

### config.py — Modell-Konfiguration

Statische Liste aller Modelle mit An/Aus-Schalter und Token-Preisen (pro 1M Tokens):

```python
MODELS = [
    {"name": "claude-sonnet-4-6", "provider": "anthropic", "model_id": "claude-sonnet-4-6", "enabled": True, "cost_input": 3.00, "cost_output": 15.00},
    {"name": "gemini-2.5-pro", "provider": "google", "model_id": "gemini-2.5-pro", "enabled": True, "cost_input": 1.25, "cost_output": 10.00},
    {"name": "gemini-2.5-flash", "provider": "google", "model_id": "gemini-2.5-flash", "enabled": True, "cost_input": 0.15, "cost_output": 0.60},
    {"name": "gemini-2.0-flash", "provider": "google", "model_id": "gemini-2.0-flash", "enabled": True, "cost_input": 0.10, "cost_output": 0.40},
    {"name": "gemini-1.5-pro", "provider": "google", "model_id": "gemini-1.5-pro", "enabled": True, "cost_input": 1.25, "cost_output": 5.00},
]

RETRY_ATTEMPTS = 3
RETRY_BACKOFF_BASE = 1  # Sekunden, verdoppelt sich pro Versuch
```

CLI-Override: `--disable-model gemini-1.5-pro`

### models.py — Pydantic-Modelle

**Input:**

- `FieldDefinition` — name: str, type: Literal["string", "number", "date", "array"], description: str
- `ExtractionSchema` — fields: list[FieldDefinition]

**Interne Modelle:**

- `ModelFieldResult` — value: Any, quote: str | None
- `ModelResponse` — model_name: str, fields: dict[str, ModelFieldResult], time_ms: int, tokens_in: int, tokens_out: int, cost_usd: float

**Output:**

- `Vote` — value: Any, quote: str | None
- `FieldResult` — value: Any, confidence: Literal["high", "medium", "low"], agreement: str, votes: dict[str, Vote]
- `ModelStats` — time_ms: int, cost_usd: float, tokens_in: int, tokens_out: int
- `Meta` — models_used: list[str], total_time_ms: int, total_cost_usd: float, per_model_stats: dict[str, ModelStats]
- `EnsembleResult` — result: dict[str, FieldResult], meta: Meta, raw_responses: dict[str, Any]

### llm_clients.py — API-Wrapper

Gemeinsames Interface:
```python
class BaseLLMClient(ABC):
    async def extract(self, text: str, schema: ExtractionSchema) -> ModelResponse
```

**AnthropicClient:**
- SDK: `anthropic` (AsyncAnthropic)
- JSON-Erzwingung via `response_format: {"type": "json_object"}`
- API Key: `ANTHROPIC_API_KEY`

**GeminiClient:**
- SDK: `google-genai` (async)
- JSON-Erzwingung via `response_schema` / `response_mime_type: "application/json"`
- API Key: `GOOGLE_API_KEY`
- Eine Klasse, verschiedene `model_id` Strings für die 4 Gemini-Varianten

**Prompt-Template (für alle Modelle gleich, dynamisch aus Schema generiert):**

Das Prompt wird zur Laufzeit aus dem `ExtractionSchema` generiert — die Feldliste und das JSON-Format werden dynamisch aufgebaut. Beispiel für das obige Schema:

```
Extrahiere die folgenden Felder aus dem Text.
Gib für jedes Feld den Wert und das exakte Zitat aus dem Quelltext zurück.
Wenn ein Feld nicht gefunden wird, setze value und quote auf null.

Felder:
- firmenname (string): Name des Unternehmens
- datum (date): Vertragsdatum
- betrag (number): Vertragswert in Euro
- laufzeit (string): Vertragslaufzeit

Antworte ausschließlich im folgenden JSON-Format:
{
  "firmenname": {"value": "...", "quote": "..."},
  "datum": {"value": "...", "quote": "..."},
  ...
}
```

**Retry-Logik (pro Modell, unabhängig):**
- 3 Versuche, exponential backoff: 1s → 2s → 4s
- Retry bei: Timeout, Rate-Limit, ungültiger JSON-Output
- Kein Retry bei: Auth-Fehler (falscher API Key) → sofortiger Fehler
- Nach 3 Fehlversuchen: `ModelError` für dieses Modell → `EnsembleError` bricht den gesamten Run ab

### comparator.py — Vergleichslogik

Zustandslose, pure Functions:

**`compare_values(a, b, field_type: str) -> bool`**
- `string`: Levenshtein-Ähnlichkeit ≥ 90% (case-insensitive)
- `number`: Relative Abweichung ≤ 2%
- `date`: Exakter Match auf Tag-Ebene (Format-normalisiert)
- `array`: Set-Intersection-Score ≥ 90% (Elemente per Levenshtein verglichen)

**`majority_vote(votes: dict[str, ModelFieldResult], field_type: str) -> FieldResult`**
1. Null-Werte herausfiltern (Enthaltungen)
2. Verbleibende Werte in Äquivalenzgruppen clustern (via `compare_values`, **Complete-Linkage**: ein Wert wird nur einer Gruppe zugeordnet, wenn er zu *allen* bestehenden Mitgliedern der Gruppe passt. Das vermeidet transitive Fehlgruppierungen bei Fuzzy-Matching.)
3. Größte Gruppe = Mehrheit
4. Konfidenz berechnen:
   - Stimmen der Mehrheit / Gesamtstimmen (ohne Enthaltungen)
   - ≥ 80% → "high" (bei 5 Modellen: 4/5 oder 5/5)
   - ≥ 60% → "medium" (bei 5 Modellen: 3/5)
   - < 60% → "low" (bei 5 Modellen: 2/5 oder weniger)
5. Agreement-String: z.B. "3/4" (3 von 4 abgegebenen Stimmen)

**Null-Behandlung:**
- `null` = Enthaltung, keine Stimme
- Wenn alle Modelle `null` liefern → value: null, confidence: "low", agreement: "0/0"

### ensemble.py — Orchestrator + CLI

**Als Modul:**
```python
from ensemble import extract

result = await extract(
    text="...",
    schema=ExtractionSchema(fields=[...]),
)
# result ist ein EnsembleResult
```

**Als CLI:**
```bash
python ensemble.py --input text.txt --schema schema.json
python ensemble.py --input text.txt --schema schema.json --output result.json
python ensemble.py --input text.txt --schema schema.json --disable-model gemini-1.5-pro --disable-model gemini-2.0-flash
python ensemble.py --input text.txt --schema schema.json --verbose
```

**Logging:**
- `logging`-Modul, kein `print`
- INFO: Welche Modelle laufen, Gesamtzeit, Gesamtkosten
- DEBUG (via `--verbose`): Token-Zahlen pro Modell, Antwortzeiten, raw Responses

## Schema-Format (schema.json)

```json
{
  "fields": [
    {"name": "firmenname", "type": "string", "description": "Name des Unternehmens"},
    {"name": "datum", "type": "date", "description": "Vertragsdatum"},
    {"name": "betrag", "type": "number", "description": "Vertragswert in Euro"},
    {"name": "laufzeit", "type": "string", "description": "Vertragslaufzeit"},
    {"name": "vertragsparteien", "type": "array", "description": "Liste aller Vertragsparteien"}
  ]
}
```

## Output-Format

```json
{
  "result": {
    "firmenname": {
      "value": "Müller GmbH",
      "confidence": "high",
      "agreement": "5/5",
      "votes": {
        "claude-sonnet-4-6": {"value": "Müller GmbH", "quote": "Die Müller GmbH, vertreten durch..."},
        "gemini-2.5-pro": {"value": "Müller GmbH", "quote": "Auftragnehmer: Müller GmbH"},
        "gemini-2.5-flash": {"value": "Müller GmbH", "quote": "Müller GmbH (nachfolgend Auftragnehmer)"},
        "gemini-2.0-flash": {"value": "Müller GmbH", "quote": "Die Müller GmbH mit Sitz in..."},
        "gemini-1.5-pro": {"value": "Müller GmbH", "quote": "Firma Müller GmbH"}
      }
    },
    "betrag": {
      "value": 50000,
      "confidence": "medium",
      "agreement": "3/4",
      "votes": {
        "claude-sonnet-4-6": {"value": 50000, "quote": "der Vertragswert beläuft sich auf 50.000 Euro"},
        "gemini-2.5-pro": {"value": 50000, "quote": "Gesamtbetrag: EUR 50.000,-"},
        "gemini-2.5-flash": {"value": 50000, "quote": "Auftragssumme 50.000 EUR"},
        "gemini-2.0-flash": {"value": 55000, "quote": "Auftragswert 55.000 EUR"},
        "gemini-1.5-pro": {"value": null, "quote": null}
      }
    }
  },
  "meta": {
    "models_used": ["claude-sonnet-4-6", "gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-pro"],
    "total_time_ms": 3200,
    "total_cost_usd": 0.008,
    "per_model_stats": {
      "claude-sonnet-4-6": {"time_ms": 2100, "cost_usd": 0.004, "tokens_in": 850, "tokens_out": 120},
      "gemini-2.5-pro": {"time_ms": 1800, "cost_usd": 0.002, "tokens_in": 850, "tokens_out": 115},
      "gemini-2.5-flash": {"time_ms": 980, "cost_usd": 0.001, "tokens_in": 850, "tokens_out": 110},
      "gemini-2.0-flash": {"time_ms": 750, "cost_usd": 0.0005, "tokens_in": 850, "tokens_out": 105},
      "gemini-1.5-pro": {"time_ms": 1500, "cost_usd": 0.001, "tokens_in": 850, "tokens_out": 100}
    }
  },
  "raw_responses": {
    "claude-sonnet-4-6": {"firmenname": {"value": "Müller GmbH", "quote": "..."}, "...": "..."},
    "gemini-2.5-pro": {"firmenname": {"value": "Müller GmbH", "quote": "..."}, "...": "..."}
  }
}
```

## Fehlerbehandlung

- **Pro Modell:** 3 Retry-Versuche mit exponential backoff (1s → 2s → 4s)
- **Retry bei:** Timeout, Rate-Limit (429), ungültiger JSON-Output
- **Kein Retry bei:** Auth-Fehler (401/403) → sofortiger Abbruch
- **Fail-fast (bewusste Design-Entscheidung):** Wenn ein Modell nach allen Retries fehlschlägt → `EnsembleError`, kein Teilresultat. Begründung: Der Wert des Ensembles liegt in der vollständigen Abdeckung aller 5 Modelle. Ein Teilresultat mit nur 3 oder 4 Modellen würde die Konfidenz-Schwellenwerte verzerren und die Vergleichbarkeit zwischen Runs untergraben. Falls weniger Modelle benötigt werden, können einzelne Modelle über `config.py` oder `--disable-model` bewusst deaktiviert werden.

## Technische Anforderungen

- Python 3.11+
- API Keys via Environment Variables: `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`
- Dependencies: `anthropic`, `google-genai`, `pydantic`, `python-Levenshtein`
- Async/await mit `asyncio.gather` für parallele Aufrufe
- Typisierung mit Pydantic v2

## Abgrenzung (nicht in Phase 1)

- Kein Review-Interface (Phase 2)
- Kein Web-UI, Terminal-UI oder Excel-Export (Phase 2)
- Keine Batch-Verarbeitung mehrerer Dokumente
- Keine Persistenz / Datenbank
