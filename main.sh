#!/bin/bash
set -euo pipefail

# Orchestrates a 2-phase domain availability workflow using check_domains.py
# 1) Run without WHOIS, keep only domains with no DNS AND no HTTP response -> 2_no_dns_domain.txt
# 2) After manual pruning of that file, run WHOIS on the remaining domains -> 3_available_domains.txt

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
INPUT_FILE="$ROOT_DIR/1_candidate_domains.txt"
NO_DNS_FILE="$ROOT_DIR/2_no_dns_domain.txt"
AVAILABLE_FILE="$ROOT_DIR/3_available_domains.txt"
TMP_CSV="$ROOT_DIR/.tmp_results.csv"

# Ensure venv
if [[ ! -d "$ROOT_DIR/.venv" ]]; then
  echo "Creating virtual environment..."
  python3 -m venv "$ROOT_DIR/.venv"
fi
source "$ROOT_DIR/.venv/bin/activate"
python -m pip -q install --upgrade pip >/dev/null
python -m pip -q install dnspython requests python-whois pandas >/dev/null

phase_one() {
  echo "Phase 1: Running without WHOIS and streaming likely-available domains..."
  : > "$NO_DNS_FILE"
  echo "Streaming candidates into $NO_DNS_FILE (strict: dns=False AND http_status=None). You can edit/delete lines while it runs."
  python "$ROOT_DIR/check_domains.py" --input "$INPUT_FILE" --output "$TMP_CSV" --skip-whois --append-candidates "$NO_DNS_FILE" | sed -u 's/^/  /'
  # Deduplicate after run (in case of duplicates)
  sort -u "$NO_DNS_FILE" -o "$NO_DNS_FILE"
  echo "Phase 1 complete. Current candidates in $NO_DNS_FILE: $(wc -l < "$NO_DNS_FILE")"
}

phase_two() {
  echo "Phase 2: Running WHOIS on manually curated list -> $AVAILABLE_FILE"
  if [[ ! -s "$NO_DNS_FILE" ]]; then
    echo "Error: $NO_DNS_FILE is empty or missing. Edit it to include the domains you want to check, one per line."
    exit 1
  fi

  # Create a temporary CSV from the curated list
  CURATED_INPUT="$ROOT_DIR/.tmp_curated.txt"
  cp "$NO_DNS_FILE" "$CURATED_INPUT"
  python "$ROOT_DIR/check_domains.py" --input "$CURATED_INPUT" --output "$TMP_CSV"

  # Keep only those with whois_status == maybe_available (our heuristic)
  awk -F',' 'NR>1 { if ($5=="maybe_available") print $1 }' "$TMP_CSV" | sort -u > "$AVAILABLE_FILE"
  echo "Wrote $(wc -l < "$AVAILABLE_FILE") domains to $AVAILABLE_FILE"
}

if [[ "${1:-}" == "--phase2" ]]; then
  phase_two
  exit 0
fi

phase_one
echo
echo "Review and edit $NO_DNS_FILE to remove domains you do not want. You can also edit during Phase 1."
read -rp "When ready to run WHOIS on the remaining domains, press 'y' to continue (anything else to quit): " answer
if [[ "$answer" == "y" || "$answer" == "Y" ]]; then
  phase_two
else
  echo "Aborted before WHOIS. You can rerun Phase 2 later:"
  echo "  bash main.sh --phase2"
fi


