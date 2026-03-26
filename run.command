#!/bin/bash
cd "$(dirname "$0")"

# API Keys laden
if [ ! -f keys.env ]; then
  echo "FEHLER: keys.env nicht gefunden."
  read -p "Drücke Enter zum Beenden..."
  exit 1
fi
export $(grep -v '^#' keys.env | xargs)

# Dependencies installieren
echo "Prüfe Dependencies..."
pip install -r requirements.txt --break-system-packages -q

# ── Startmodus wählen ───────────────────────────────────────────────────────
echo ""
echo "── Was möchtest du tun? ─────────────────────────────"
echo "  1) Neuen Vorgang starten (Extraktion)"
echo "  2) Vorhandenes Result verarbeiten"
echo ""
read -p "Auswahl (1/2): " modus

if [ "$modus" = "2" ]; then
  # ── Vorhandenes Result auswählen ──────────────────────────────────────────
  result_files=( $(ls Results/*.json 2>/dev/null | xargs -I{} basename {}) )

  if [ ${#result_files[@]} -eq 0 ]; then
    echo ""
    echo "FEHLER: Keine JSON-Dateien im Ordner 'Results/' gefunden."
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi

  echo ""
  echo "── Result auswählen ─────────────────────────────────"
  for i in "${!result_files[@]}"; do
    echo "  $((i+1))) ${result_files[$i]}"
  done
  echo ""
  read -p "Auswahl (1-${#result_files[@]}): " result_choice

  if ! [[ "$result_choice" =~ ^[0-9]+$ ]] || [ "$result_choice" -lt 1 ] || [ "$result_choice" -gt ${#result_files[@]} ]; then
    echo "Ungültige Auswahl."
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi

  output_file="Results/${result_files[$((result_choice-1))]}"
  basename="${result_files[$((result_choice-1))]}"
  basename="${basename%_result.json}"
  echo "Result: $output_file"

else
  # ── Textdatei auswählen ───────────────────────────────────────────────────
  echo ""
  input_files=( $(ls Input/ 2>/dev/null) )

  if [ ${#input_files[@]} -eq 0 ]; then
    echo "FEHLER: Keine Dateien im Ordner 'Input/' gefunden."
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi

  echo "── Textdatei auswählen ──────────────────────────────"
  for i in "${!input_files[@]}"; do
    echo "  $((i+1))) ${input_files[$i]}"
  done
  echo ""
  read -p "Auswahl (1-${#input_files[@]}): " input_choice

  if ! [[ "$input_choice" =~ ^[0-9]+$ ]] || [ "$input_choice" -lt 1 ] || [ "$input_choice" -gt ${#input_files[@]} ]; then
    echo "Ungültige Auswahl."
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi

  input_file="Input/${input_files[$((input_choice-1))]}"
  echo "Text: $input_file"

  # ── Schema auswählen ──────────────────────────────────────────────────────
  echo ""
  schema_files=( $(ls Schema/ 2>/dev/null) )

  if [ ${#schema_files[@]} -eq 0 ]; then
    echo "FEHLER: Keine Dateien im Ordner 'Schema/' gefunden."
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi

  echo "── Schema auswählen ─────────────────────────────────"
  for i in "${!schema_files[@]}"; do
    echo "  $((i+1))) ${schema_files[$i]}"
  done
  echo ""
  read -p "Auswahl (1-${#schema_files[@]}): " schema_choice

  if ! [[ "$schema_choice" =~ ^[0-9]+$ ]] || [ "$schema_choice" -lt 1 ] || [ "$schema_choice" -gt ${#schema_files[@]} ]; then
    echo "Ungültige Auswahl."
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi

  schema_file="Schema/${schema_files[$((schema_choice-1))]}"
  echo "Schema: $schema_file"

  # ── Ausgabepfad ───────────────────────────────────────────────────────────
  basename=$(basename "$input_file")
  basename="${basename%.*}"
  mkdir -p Results
  output_file="Results/${basename}_result.json"

  # ── Extraktion ────────────────────────────────────────────────────────────
  echo ""
  echo "Starte Extraktion..."
  python src/__init__.py --input "$input_file" --schema "$schema_file" --output "$output_file"

  if [ $? -ne 0 ]; then
    echo ""
    echo "FEHLER bei der Extraktion."
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi

  echo ""
  echo "Ergebnis gespeichert als: $output_file"
fi

# ── Review-Modus wählen ─────────────────────────────────────────────────────
echo ""
echo "── Wie möchtest du das Ergebnis reviewen? ───────────"
echo "  1) Web-UI (Browser)"
echo "  2) Terminal-UI"
echo "  3) Direkt als Excel exportieren"
echo ""
read -p "Auswahl (1/2/3): " auswahl

excel_file="Results/${basename}_export.xlsx"

case $auswahl in
  1)
    python src/review.py --mode web "$output_file"
    ;;
  2)
    python src/review.py --mode terminal "$output_file"
    ;;
  3)
    python src/review.py --mode excel "$output_file" --output "$excel_file"
    echo ""
    echo "Exportiert als $excel_file"
    read -p "Drücke Enter zum Beenden..."
    ;;
  *)
    echo "Ungültige Auswahl — starte Web-UI."
    python src/review.py --mode web "$output_file"
    ;;
esac
