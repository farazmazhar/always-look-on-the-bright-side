#!/usr/bin/env bash
# Check every page over HTTP. Exits non-zero if any check fails.
set -uo pipefail
blob='http://127.0.0.1:10000/devstoreaccount1/$web'
fail=0

check() { # name url expected-text [expected-server-header]
  local out
  out=$(curl -sS -i --retry 15 --retry-delay 1 --retry-all-errors --fail "$2" 2>&1)
  if grep -qF -- "$3" <<<"$out" && grep -qi "^server: ${4:-}" <<<"$out"; then
    echo "ok    $1  $2"
  else
    echo "FAIL  $1  $2"; fail=1
  fi
}

check "R Markdown     " "$blob/rmarkdown.html"     "Rendered by R version"      "Azurite-Blob"
check "Quarto (R)     " "$blob/quarto-r.html"      "Rendered by R version"      "Azurite-Blob"
check "Quarto (Python)" "$blob/quarto-python.html" "Rendered by Python"         "Azurite-Blob"
check "Shiny (Python) " "http://127.0.0.1:8000/"   "Shiny for Python"           "uvicorn"

# Shiny for R sends no Server header, so only its content is checked.
if curl -sS --retry 15 --retry-delay 1 --retry-all-errors --fail http://127.0.0.1:3838/ | grep -qF "Shiny for R"; then
  echo "ok    Shiny (R)        http://127.0.0.1:3838/"
else
  echo "FAIL  Shiny (R)        http://127.0.0.1:3838/"; fail=1
fi
exit $fail
