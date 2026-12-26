#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source /Users/tejasbachhao/rcm-pm-system/.venv/bin/activate
export DATABASE_URL="postgresql://postgres:Te%408839446435@127.0.0.1:5432/rcm_pm_test"
export CMS_DATA_DIR="data/synthetic_cms"
exec uvicorn app.main:app --host 127.0.0.1 --port 8001
