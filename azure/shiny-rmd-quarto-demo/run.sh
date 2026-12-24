#!/usr/bin/env bash
# Build everything, render the documents, publish them to Azurite, start Shiny.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p site

docker compose --profile jobs build
docker compose run --rm render
docker compose up -d azurite shiny-r shiny-python
docker compose run --rm publish
./verify.sh
