#!/usr/bin/env bash
# 质量门禁一键扫描：依赖漏洞 + 硬编码凭证
#
# 用法：
#   bash 05-质量门禁/run-scan.sh                 # 常规：依赖 + 工作区凭证
#   bash 05-质量门禁/run-scan.sh --history       # 加上 git 全历史凭证扫描
#   bash 05-质量门禁/run-scan.sh --skip-deps     # 只扫凭证（没网/没 mvn 时）
#   bash 05-质量门禁/run-scan.sh --insecure      # 本机代理环境，跳过 TLS 校验
#
# 退出码：
#   0 = 全部通过
#   1 = 有阻断项（新增 HIGH 以上漏洞 / HIGH 以上凭证）
#   2 = 环境或执行错误

set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/05-质量门禁/out"
SCAN="$ROOT/05-质量门禁"
mkdir -p "$OUT"

WITH_HISTORY=0
SKIP_DEPS=0
INSECURE=""

for arg in "$@"; do
  case "$arg" in
    --history)   WITH_HISTORY=1 ;;
    --skip-deps) SKIP_DEPS=1 ;;
    --insecure)  INSECURE="--insecure" ;;
    -h|--help)   sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "[ERR] 未知参数: $arg"; exit 2 ;;
  esac
done

# Python 解释器：云端是 python3，本机是 D:/python/python.exe
PY="${PY:-}"
if [ -z "$PY" ]; then
  if command -v python3 >/dev/null 2>&1; then PY=python3
  elif command -v python >/dev/null 2>&1; then PY=python
  elif [ -x "D:/python/python.exe" ]; then PY="D:/python/python.exe"
  else echo "[ERR] 找不到 Python 解释器，用 PY=... 指定"; exit 2
  fi
fi

EXITCODE=0
DEP_LINE="未执行"
SECRET_LINE="未执行"
HIST_LINE="未执行"

echo "=============================================="
echo " 质量门禁扫描  $(date '+%Y-%m-%d %H:%M:%S')"
echo " 根目录: $ROOT"
echo "=============================================="

# ---- 1. 依赖漏洞 ----
if [ "$SKIP_DEPS" -eq 0 ]; then
  DEPS_TXT="$ROOT/03-源代码/target/deps.txt"
  if [ ! -f "$DEPS_TXT" ]; then
    echo "[1/3] 依赖清单不存在，尝试用 Maven 导出一份…"
    if [ -d "$ROOT/03-源代码" ] && command -v mvn >/dev/null 2>&1; then
      ( cd "$ROOT/03-源代码" && mvn -q dependency:list -DoutputFile=target/deps.txt \
          -DincludeScope=runtime ) || echo "[WARN] mvn 导出失败"
    else
      echo "[WARN] 没有 mvn，跳过 Java 依赖；Python 依赖仍会扫"
    fi
  fi
  echo
  echo "[1/3] 依赖漏洞扫描"
  "$PY" "$SCAN/scan_deps.py" --root "$ROOT" $INSECURE \
      --report "$OUT/deps-report.md" --json "$OUT/deps.json"
  DEPS_RC=$?
  if [ "$DEPS_RC" -eq 1 ]; then
    EXITCODE=1
    DEP_LINE="有新增高危漏洞（见 deps-report.md）"
  elif [ "$DEPS_RC" -eq 2 ]; then
    EXITCODE=2
    DEP_LINE="执行出错"
  else
    DEP_LINE="通过"
  fi
else
  echo "[1/3] 依赖扫描已跳过（--skip-deps）"
fi

# ---- 2. 工作区凭证 ----
echo
echo "[2/3] 硬编码凭证扫描（工作区）"
"$PY" "$SCAN/scan_secrets.py" --root "$ROOT" --worktree \
    --report "$OUT/secrets-worktree.md" --json "$OUT/secrets-worktree.json"
SEC_RC=$?
if [ "$SEC_RC" -eq 1 ]; then
  EXITCODE=1
  SECRET_LINE="有新命中的高危凭证（见 secrets-worktree.md）"
  CMD_SECRET="不通过"
elif [ "$SEC_RC" -eq 0 ]; then
  SECRET_LINE="通过"
  CMD_SECRET="通过"
else
  EXITCODE=2
  SECRET_LINE="执行出错"
  CMD_SECRET="出错"
fi

# ---- 3. 历史凭证（可选）----
if [ "$WITH_HISTORY" -eq 1 ]; then
  echo
  echo "[3/3] 硬编码凭证扫描（git 全历史）"
  "$PY" "$SCAN/scan_secrets.py" --root "$ROOT" --history \
      --report "$OUT/secrets-history.md" --json "$OUT/secrets-history.json"
  HIST_RC=$?
  if [ "$HIST_RC" -eq 1 ]; then
    EXITCODE=1
    HIST_LINE="历史里有残留凭证（见 secrets-history.md）"
  elif [ "$HIST_RC" -eq 0 ]; then
    HIST_LINE="通过"
  else
    EXITCODE=2
    HIST_LINE="执行出错"
  fi
else
  echo
  echo "[3/3] 历史扫描已跳过（加 --history 开启）"
fi

# ---- 汇总 ----
VERDICT=$([ "$EXITCODE" -eq 0 ] && echo "通过" || echo "不通过")
cat > "$OUT/SUMMARY.md" <<EOF
# 质量门禁扫描汇总

- 时间：$(date '+%Y-%m-%d %H:%M:%S')
- 结论：**${VERDICT}**

| 检查项 | 结果 | 报告 |
|---|---|---|
| 依赖漏洞 | ${DEP_LINE} | [deps-report.md](deps-report.md) |
| 硬编码凭证（工作区） | ${SECRET_LINE} | [secrets-worktree.md](secrets-worktree.md) |
| 硬编码凭证（历史） | ${HIST_LINE} | $([ "$WITH_HISTORY" -eq 1 ] && echo '[secrets-history.md](secrets-history.md)' || echo '未执行') |

> 依赖漏洞只拦"基线之外的新增项"，存量记在 \`rules/dep-baseline.json\`。
> 凭证扫描没有基线概念 —— 高危凭证出现即阻断，白名单要写原因。
EOF

echo
echo "=============================================="
echo " 结论：${VERDICT}   汇总：05-质量门禁/out/SUMMARY.md"
echo "=============================================="
exit "$EXITCODE"
