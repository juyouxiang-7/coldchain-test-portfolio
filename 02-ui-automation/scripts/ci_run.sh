#!/usr/bin/env bash
# CI / 本地一键执行：环境自检 → 全量 pytest → 数据残留巡检。
# 用法：
#   DB_PASSWORD=... bash scripts/ci_run.sh                # 全量（顺序）
#   DB_PASSWORD=... bash scripts/ci_run.sh -m smoke       # 只跑冒烟标记
#   DB_PASSWORD=... bash scripts/ci_run.sh tests/test_login.py
# 环境变量：PYTHON_BIN（默认优先 .venv，其次 python3 / python）
set -uo pipefail
cd "$(dirname "$0")/.."

if [ -z "${PYTHON_BIN:-}" ]; then
  if [ -x ".venv/Scripts/python.exe" ]; then
    PYTHON_BIN=".venv/Scripts/python.exe"
  elif [ -x ".venv/bin/python" ]; then
    PYTHON_BIN=".venv/bin/python"
  else
    PYTHON_BIN="$(command -v python3 || command -v python)"
  fi
fi

mkdir -p reports
LOG="reports/run.log"
: > "$LOG"

run() {
  echo ">>> $*" | tee -a "$LOG"
  "$@" 2>&1 | tee -a "$LOG"
  return "${PIPESTATUS[0]}"
}

run "$PYTHON_BIN" scripts/preflight.py || { echo "PREFLIGHT FAILED" | tee -a "$LOG"; exit 1; }

if [ "$#" -gt 0 ]; then
  run "$PYTHON_BIN" -m pytest "$@"
else
  run "$PYTHON_BIN" -m pytest tests
fi
TEST_RC=${PIPESTATUS[0]:-$?}

run "$PYTHON_BIN" scripts/check_residue.py
RESIDUE_RC=$?

if [ "$TEST_RC" -ne 0 ]; then
  echo "TESTS FAILED (exit=$TEST_RC)" | tee -a "$LOG"
  exit "$TEST_RC"
fi
if [ "$RESIDUE_RC" -ne 0 ]; then
  echo "RESIDUE FOUND" | tee -a "$LOG"
  exit "$RESIDUE_RC"
fi
echo "ALL GREEN" | tee -a "$LOG"
