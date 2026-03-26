#!/bin/bash
cd "$(dirname "$0")"

# API Keys laden
if [ ! -f keys.env ]; then
  echo "FEHLER: keys.env nicht gefunden."
  read -p "Drücke Enter zum Beenden..."
  exit 1
fi
export $(grep -v '^#' keys.env | xargs)

# Dependencies installieren (nur beim ersten Mal spürbar)
echo "Prüfe Dependencies..."
pip install -r requirements.txt --break-system-packages -q

# Extraktion — überspringen wenn result.json schon existiert
if [ -f result.json ]; then
  echo ""
  echo "result.json gefunden. Neu extrahieren oder vorhandenes Ergebnis verwenden?"
  echo "  1) Neu extrahieren"
  echo "  2) Vorhandenes Ergebnis verwenden"
  echo ""
  read -p "Auswahl (1/2): " reuse
  if [ "$reuse" != "1" ]; then
    echo "Verwende vorhandenes result.json."
    # direkt zur Modus-Auswahl springen
  else
    echo ""
    echo "Starte Extraktion..."
    python src/__init__.py --input examples/sample_text.txt --schema examples/sample_schema.json --output result.json
    if [ $? -ne 0 ]; then
      echo ""
      echo "FEHLER bei der Extraktion. API Keys korrekt in keys.env eingetragen?"
      read -p "Drücke Enter zum Beenden..."
      exit 1
    fi
  fi
else
  echo ""
  echo "Starte Extraktion..."
  python src/__init__.py --input examples/sample_text.txt --schema examples/sample_schema.json --output result.json
  if [ $? -ne 0 ]; then
    echo ""
    echo "FEHLER bei der Extraktion. API Keys korrekt in keys.env eingetragen?"
    read -p "Drücke Enter zum Beenden..."
    exit 1
  fi
fi

# Modus wählen
echo ""
echo "Wie möchtest du das Ergebnis reviewen?"
echo "  1) Web-UI (Browser)"
echo "  2) Terminal-UI"
echo "  3) Direkt als Excel exportieren"
echo ""
read -p "Auswahl (1/2/3): " auswahl

case $auswahl in
  1)
    python src/review.py --mode web result.json
    ;;
  2)
    python src/review.py --mode terminal result.json
    ;;
  3)
    python src/review.py --mode excel result.json --output ergebnis.xlsx
    echo ""
    echo "Exportiert als ergebnis.xlsx im Projektordner."
    read -p "Drücke Enter zum Beenden..."
    ;;
  *)
    echo "Ungültige Auswahl — starte Web-UI."
    python src/review.py --mode web result.json
    ;;
esac
