#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p logs

echo "$(date '+%Y-%m-%d %H:%M:%S') início da atualização" >> logs/agendamento.log
docker compose up -d db
docker compose run --rm etl >> logs/agendamento.log 2>&1
echo "$(date '+%Y-%m-%d %H:%M:%S') fim da atualização" >> logs/agendamento.log
