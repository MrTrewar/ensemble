# Ensemble

LLM Ensemble for Information Extraction — runs multiple LLMs in parallel on a text, compares their outputs via majority vote, and provides a web UI for manual review and export.

## Features

- Parallel extraction with Anthropic (Claude) and Google (Gemini) models
- Majority vote aggregation with confidence scoring
- LangExtract integration for source text highlighting
- Flask web UI for field-by-field review and decision
- Excel export (.xlsx)

## Setup

```bash
pip install -r requirements.txt
```

Set API keys (e.g. in `keys.env`):
```
ANTHROPIC_API_KEY=...
GOOGLE_API_KEY=...
```

## Usage

```bash
cd src
python review.py --input ../Input/document.txt --schema ../Schema/your_schema.json
```

## Schema format

See `Schema/sample_schema.json` for a minimal example. Fields support types `string`, `date`, `number`, and optional `description` and `examples` for LangExtract.

## Project structure

```
src/          Python source and tests
Schema/       Extraction schemas (JSON)
examples/     Sample runs
docs/         Design docs and implementation plans
```
