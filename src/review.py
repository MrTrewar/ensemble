from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from models import EnsembleResult
from review_models import DocumentReview, FieldDecision, ReviewSession


def load_files(paths: list[str]) -> list[DocumentReview]:
    """Resolve paths (files or directories), load EnsembleResult JSON files."""
    resolved: list[Path] = []
    for p in paths:
        path = Path(p)
        if path.is_dir():
            resolved.extend(sorted(path.glob("*.json")))
        else:
            resolved.append(path)

    if not resolved:
        print("Error: No JSON files found.", file=sys.stderr)
        sys.exit(1)

    reviews: list[DocumentReview] = []
    for path in resolved:
        try:
            data = json.loads(path.read_text())
            result = EnsembleResult.model_validate(data)
        except Exception as e:
            print(f"Error loading {path}: {e}", file=sys.stderr)
            sys.exit(1)
        reviews.append(DocumentReview(label=path.stem, result=result))

    return reviews


def apply_ensemble_defaults(reviews: list[DocumentReview]) -> None:
    """Pre-fill all decisions with ensemble consensus values (for --mode excel)."""
    for doc in reviews:
        for field_name, field_result in doc.result.result.items():
            doc.decisions[field_name] = FieldDecision(
                value=field_result.value,
                source="ensemble",
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Review LLM Ensemble results")
    parser.add_argument(
        "--mode",
        required=True,
        choices=["web", "terminal", "excel"],
        help="UI mode",
    )
    parser.add_argument("files", nargs="+", help="JSON result files or directory")
    parser.add_argument("--output", help="Output path for Excel file")
    parser.add_argument(
        "--orientation",
        choices=["rows", "columns"],
        default="rows",
        help="Excel orientation: rows (default) or columns",
    )

    args = parser.parse_args()

    if args.mode == "excel" and not args.output:
        parser.error("--output is required for --mode excel")

    reviews = load_files(args.files)

    if args.mode == "excel":
        apply_ensemble_defaults(reviews)
        from excel_export import export_to_file
        export_to_file(reviews, args.output, orientation=args.orientation)
        print(f"Exported to {args.output}")

    elif args.mode == "web":
        session = ReviewSession(reviews)
        output = args.output or "export.xlsx"
        from web_ui import run as run_web
        run_web(session, output_path=output, orientation=args.orientation)

    elif args.mode == "terminal":
        session = ReviewSession(reviews)
        output = args.output or "export.xlsx"
        from terminal_ui import run as run_terminal
        run_terminal(session, output_path=output)


if __name__ == "__main__":
    main()
