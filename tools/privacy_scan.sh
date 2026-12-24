#!/usr/bin/env bash
# Look for secrets and personal details in every file and every commit.
#
# Usage: tools/privacy_scan.sh
#
# Private words (names, places) are never written in this repo. The scan reads
# them, one per line, from the TORCH_PRIVATE_TERMS variable or from a local
# file named .scrub-terms, which git ignores. With no list the scan fails.
#
# The output names the rule and the place, never the text that was found,
# because the output can be public.
#
# Exit code: 0 clean, 1 something was found, 2 the scan could not run.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)" || exit 2
export LC_ALL=C.UTF-8

work=$(mktemp -d) || exit 2
trap 'rm -rf "$work"' EXIT
found=0

# is_text FILE: true for empty files and valid UTF-8 text.
is_text() { iconv -f UTF-8 -t UTF-8 "$1" > /dev/null 2>&1 && ! grep -qaP '\x00' "$1"; }

# reviewed_image FILE: true if a person checked this exact picture and its
# SHA-256 is listed. One changed byte makes the picture unknown again.
reviewed_image() {
  local sum
  sum=$(sha256sum < "$1" | cut -d' ' -f1)
  [ -f tools/reviewed_images.txt ] && grep -q "^$sum " tools/reviewed_images.txt
}

report() { echo "FOUND: $1: $2"; found=1; }

# --- Private words -----------------------------------------------------------
if [ -n "${TORCH_PRIVATE_TERMS:-}" ]; then
  printf '%s\n' "$TORCH_PRIVATE_TERMS" > "$work/terms"
elif [ -f .scrub-terms ]; then
  cp .scrub-terms "$work/terms"
else
  echo "ERROR: no private word list. Set TORCH_PRIVATE_TERMS or add .scrub-terms." >&2
  exit 2
fi
# Drop blank lines: an empty pattern would match everything.
sed -i -e 's/\r$//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e '/^$/d' "$work/terms"
if [ ! -s "$work/terms" ]; then
  echo "ERROR: the private word list is empty." >&2
  exit 2
fi

command -v gitleaks > /dev/null || { echo "ERROR: gitleaks is not installed." >&2; exit 2; }
if [ "$(git rev-parse --is-shallow-repository)" = true ]; then
  echo "ERROR: this is a shallow clone. The scan needs every commit." >&2
  exit 2
fi

# --- Rules -------------------------------------------------------------------
# Each pattern is written so that it does not match its own line.
octet='(25[0-5]|2[0-4][0-9]|1?[0-9]?[0-9])'
names=(
  "email address"
  "phone number"
  "IP address"
  "network hardware address"
  "home folder path"
  "local computer name"
  "Google Drive link"
  "Google Drive id"
)
patterns=(
  '[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com\b|anthropic\.com\b|(?<=noreply@)github\.com\b)[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}'
  '(?<![\w./-])(\+?1[ .-]?)?(\([2-9]\d{2}\) ?|[2-9]\d{2}[ .-])[2-9]\d{2}[ .-]\d{4}(?![\w/-])'
  "(?<![\\w.])($octet\\.){3}$octet(?![\\w.]*\\d)"
  '(?<![0-9A-Fa-f:])([0-9A-Fa-f]{2}[:]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])'
  '(/[U]sers/|/[h]ome/|/[r]oot/|[A-Za-z]:\\+[U]sers\\)[A-Za-z0-9._-]+'
  '(?<![\w.-])[A-Za-z0-9-]+\.([l]ocal|[l]an|[i]nternal)(?![\w-])'
  '(drive|docs|drive\.usercontent)\.google\.com'
  '(?<![A-Za-z0-9_/=-])1(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*[a-z])[A-Za-z0-9_-]{24,}'
)

# scan_text LABEL FILE: check one text file against every rule.
scan_text() {
  local label=$1 file=$2 i line
  for i in "${!names[@]}"; do
    while IFS= read -r line; do
      report "${names[$i]}" "$label line $line"
    done < <(grep -nP -- "${patterns[$i]}" "$file" | cut -d: -f1)
  done
  while IFS= read -r line; do
    report "private word" "$label line $line"
  done < <(grep -niF -f "$work/terms" -- "$file" | cut -d: -f1)
}

# --- Every version of every file, in every commit ----------------------------
# Working files first, so that a problem is caught before it is committed.
files=0
while IFS= read -r -d '' path; do
  [ -f "$path" ] || continue
  files=$((files + 1))
  if ! is_text "$path"; then
    reviewed_image "$path" || report "file that is not text" "$path"
    continue
  fi
  scan_text "$path" "$path"
done < <(git ls-files -z --cached --others --exclude-standard)

commits=0
while IFS= read -r commit; do
  commits=$((commits + 1))
  short=${commit:0:10}
  git show -s --format='%an <%ae>%n%cn <%ce>%n%B' "$commit" > "$work/message"
  scan_text "commit $short message" "$work/message"
  while IFS= read -r email; do
    case "$email" in
      *@users.noreply.github.com | noreply@github.com) ;;
      *) report "commit email is not a GitHub noreply address" "commit $short" ;;
    esac
  done < <(git show -s --format='%ae%n%ce' "$commit")
done < <(git rev-list --all)

blobs=0
while read -r type id path; do
  [ "$type" = blob ] || continue
  blobs=$((blobs + 1))
  git cat-file blob "$id" > "$work/blob"
  if ! is_text "$work/blob"; then
    reviewed_image "$work/blob" || report "file that is not text" "history of $path"
    continue
  fi
  scan_text "history of $path (${id:0:10})" "$work/blob"
done < <(git rev-list --all --objects | git cat-file --batch-check='%(objecttype) %(objectname) %(rest)')

# --- File names, now and in the past -----------------------------------------
{ git ls-files --cached --others --exclude-standard
  git log --all --format= --name-only; } | sort -u | sed '/^$/d' > "$work/paths"
scan_text "file name" "$work/paths"
while IFS= read -r path; do
  report "file that must never be here" "$path"
done < <(grep -iE '(^|/)(\.env|\.scrub-terms|id_rsa|[^/]*(credential|token|registry)[^/]*\.json)|\.(pem|key|p12|log)$' "$work/paths")

# --- Secrets -----------------------------------------------------------------
gitleaks git --redact --no-banner --log-level error --log-opts=--all . || report "secret (gitleaks)" "commit history"
gitleaks dir --redact --no-banner --log-level error . || report "secret (gitleaks)" "files"

echo "Checked $files files, $commits commits and $blobs past file versions."
if [ "$found" -ne 0 ]; then
  echo "Privacy scan FAILED."
  exit 1
fi
echo "Privacy scan passed."
