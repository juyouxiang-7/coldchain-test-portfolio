#!/usr/bin/env bash
# 质量门禁一键扫描：依赖漏洞 + 硬编码凭证
#
# 用法：
#   bash 05-quality-gate/run-scan.sh                 # 常规：依赖 + 工作区凭证
#   bash 05-quality-gate/run-scan.sh --history       # 加上 git 全历史凭证扫描
#   bash 05-quality-gate/run-scan.sh --skip-deps     # 只扫凭证（没网/没 mvn 时）
#   bash 05-quality-gate/run-scan.sh --insecure      # 本机代理环境，跳过 TLS 校验
#
# 退出码：
#   0 = 全部通过
#   1 = 有阻断项（新增 HIGH 以上漏洞 / HIGH 以上凭证）
#   2 = 环境或执行错误
#
# 产物（05-quality-gate/out/）：
#   SUMMARY.md            汇总：结论 + 各检查项一行
#   deps-report.md        依赖漏洞明细（人看）
#   secrets-worktree.md   工作区凭证明细（人看）
#   secrets-history.md    历史凭证明细（人看，需 --history）
#   *.json                同上，机器用（下次拿它比对基线）
#   *.err                 该检查项的 stderr，只有出错时才有内容

set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/05-quality-gate/out"
SCAN="$ROOT/05-quality-gate"
mkdir -p "$OUT"

WITH_HISTORY=0
SKIP_DEPS=0
INSECURE=""

for arg in "$@"; do
  case "$arg" in
    --history)   WITH_HISTORY=1 ;;
    --skip-deps) SKIP_DEPS=1 ;;
    --insecure)  INSECURE="--insecure" ;;
    -h|--help)   awk 'NR>1 && /^#/ {sub(/^# ?/,""); print; next} NR>1 {exit}' "$0"; exit 0 ;;
    *) echo "[ERR] 未知参数: $arg"; exit 2 ;;
  esac
done

# ---- 0. 先清上一轮产物 ----
# 教训：脚本在跑挂之前如果还留着上一轮的报告，看报告的人会把旧的「通过」
# 当成这一轮的结论 —— 陈旧证据比没有证据更危险。所以开跑第一件事是把旧产物
# 删干净：宁可这轮没有报告，也不留过期报告。
# osv-cache.json 是网络缓存，删了要重新联网拉一遍，保留。
rm -f "$OUT/SUMMARY.md" \
      "$OUT/deps-report.md" "$OUT/deps.json" \
      "$OUT/secrets-worktree.md" "$OUT/secrets-worktree.json" \
      "$OUT/secrets-history.md" "$OUT/secrets-history.json" \
      "$OUT"/*.err 2>/dev/null

# Python 解释器：候选按优先级探测，且必须真能跑起来（-V 探活）才算数。
# 教训（2026-12-10）：PATH 里的 python3 可能是 Windows 应用商店的空壳占位符
# （AppData\Local\Microsoft\WindowsApps\python3.exe），一执行就退出、无任何输出，
# 表现为脚本「执行出错（退出码 2）」，且屏幕上找不到任何线索。
# 所以：1) 优先项目自带解释器（本机装了 pytest/selenium；云端没有这条路径，自动跳过）
#       2) 每个候选先 -V 探活，探不通就换下一个，并说明为什么换
PY="${PY:-}"
if [ -z "$PY" ]; then
  for cand in "D:/python/python.exe" python3 python; do
    command -v "$cand" >/dev/null 2>&1 || continue
    if "$cand" -V >/dev/null 2>&1; then
      PY="$cand"
      break
    fi
    echo "[WARN] $cand 无法执行（可能是应用商店占位符），改试下一个"
  done
  [ -n "$PY" ] || { echo "[ERR] 找不到可用的 Python 解释器，用 PY=... 指定"; exit 2; }
fi

EXITCODE=0
DEP_LINE="未执行"
SECRET_LINE="未执行"
HIST_LINE="未执行"

echo "=============================================="
echo " 质量门禁扫描  $(date '+%Y-%m-%d %H:%M:%S')"
echo " 根目录: $ROOT"
echo " Python: $PY"
echo "=============================================="

# ---- 扫描器统一入口 ----
# 用法：invoke_scan <名字> <脚本> <报告md> <报告json> [脚本额外参数...]
#
# 干三件事：
#   1) 跑之前再删一次本项旧报告（二次保险，防止中途崩掉留下半新半旧）
#   2) stderr 落到 out/<名字>.err，不再直接丢在屏幕上
#   3) 退出码非 0 时把 .err 内容打出来；.err 为空要明确说「进程没起来」，
#      而不是让人对着一个退出码 2 猜半天
invoke_scan() {
  local name="$1"; shift
  local script="$1"; shift
  local md="$1"; shift
  local js="$1"; shift
  local err="$OUT/${name}.err"

  rm -f "$md" "$js" "$err"

  "$PY" "$script" --root "$ROOT" "$@" --report "$md" --json "$js" 2>"$err"
  local rc=$?

  # 扫描器约定只用 0/1/2。其他值（127 命令找不到、9009 Windows 找不到程序、
  # 3221225477 崩溃…）一律归为「执行错误 2」——绝不能落到「1 = 有漏洞」上，
  # 否则「解释器坏了」会被误报成「项目有高危漏洞」。
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 1 ] && [ "$rc" -ne 2 ]; then
    echo "[ERR] ${name} 返回异常退出码 ${rc}（非 0/1/2），按执行错误处理"
    rc=2
  fi

  # 反过来也要防：0/1 都意味着「扫描器跑完了」，跑完就必然有报告。
  # 报告不存在说明进程压根没走到写文件那步 —— 这种情况不能算通过，
  # 更不能算「有漏洞」，只能算执行错误。
  if { [ "$rc" -eq 0 ] || [ "$rc" -eq 1 ]; } && [ ! -f "$md" ]; then
    echo "[ERR] ${name} 退出码 ${rc} 但报告没生成 —— 进程没跑完，按执行错误处理"
    rc=2
  fi

  if [ "$rc" -ne 0 ]; then
    echo "[ERR] ${name} 退出码 ${rc}"
    if [ -s "$err" ]; then
      echo "------ stderr 最后 20 行（完整内容：05-quality-gate/out/${name}.err）------"
      tail -n 20 "$err"
      echo "------ stderr 结束 ------"
    elif [ "$rc" -eq 1 ]; then
      # 1 = 扫描正常跑完、只是命中阻断项（报告已生成），stderr 空是预期状态。
      # 2026-12-22 修：之前这里一律打印「Python 进程根本没启动」，用它查 tomcat CVE 时误导成环境故障。
      echo "[INFO] stderr 为空属正常：${name} 已跑完并生成报告，退出码 1 = 命中阻断项（明细见上方）"
    else
      echo "[ERR] stderr 是空的 —— 说明 Python 进程根本没启动，"
      echo "      不是脚本逻辑报错。按顺序查："
      echo "      1. 上面打印的 Python 路径是不是那个应用商店占位符"
      echo "      2. 脚本文件是否存在：$script"
      echo "      3. 用 PY=... 显式指定解释器再跑一次"
    fi
  elif [ -s "$err" ]; then
    # 成功但有 stderr 输出（多半是警告），文件留着，提示一声
    echo "[WARN] ${name} 通过，但 stderr 有输出：05-quality-gate/out/${name}.err"
  else
    # 成功且没有任何 stderr：不留空文件，免得 out/ 里一堆 0 字节 .err 让人误会
    rm -f "$err"
  fi
  return "$rc"
}

# ---- 1. 依赖漏洞 ----
if [ "$SKIP_DEPS" -eq 0 ]; then
  DEPS_TXT="$ROOT/03-source-code/target/deps.txt"
  if [ ! -f "$DEPS_TXT" ]; then
    echo "[1/3] 依赖清单不存在，尝试用 Maven 导出一份…"
    if [ -d "$ROOT/03-source-code" ] && command -v mvn >/dev/null 2>&1; then
      ( cd "$ROOT/03-source-code" && mvn -q -B dependency:list -DoutputFile=target/deps.txt \
          -DincludeScope=runtime ) || echo "[WARN] mvn 导出失败"
    else
      echo "[WARN] 没有 mvn，跳过 Java 依赖；Python 依赖仍会扫"
    fi
  fi
  echo
  echo "[1/3] 依赖漏洞扫描"
  invoke_scan deps "$SCAN/scan_deps.py" "$OUT/deps-report.md" "$OUT/deps.json" ${INSECURE:+$INSECURE}
  DEPS_RC=$?
  if [ "$DEPS_RC" -eq 1 ]; then
    EXITCODE=1
    DEP_LINE="有新增高危漏洞（见 deps-report.md）"
  elif [ "$DEPS_RC" -eq 2 ]; then
    EXITCODE=2
    DEP_LINE="执行出错（见 deps.err）"
  else
    DEP_LINE="通过"
  fi
else
  echo "[1/3] 依赖扫描已跳过（--skip-deps）"
fi

# ---- 2. 工作区凭证 ----
echo
echo "[2/3] 硬编码凭证扫描（工作区）"
invoke_scan secrets-worktree "$SCAN/scan_secrets.py" \
    "$OUT/secrets-worktree.md" "$OUT/secrets-worktree.json" --worktree
SEC_RC=$?
if [ "$SEC_RC" -eq 1 ]; then
  EXITCODE=1
  SECRET_LINE="有新命中的高危凭证（见 secrets-worktree.md）"
elif [ "$SEC_RC" -eq 0 ]; then
  SECRET_LINE="通过"
else
  EXITCODE=2
  SECRET_LINE="执行出错（见 secrets-worktree.err）"
fi

# ---- 3. 历史凭证（可选）----
if [ "$WITH_HISTORY" -eq 1 ]; then
  echo
  echo "[3/3] 硬编码凭证扫描（git 全历史）"
  invoke_scan secrets-history "$SCAN/scan_secrets.py" \
      "$OUT/secrets-history.md" "$OUT/secrets-history.json" --history
  HIST_RC=$?
  if [ "$HIST_RC" -eq 1 ]; then
    EXITCODE=1
    HIST_LINE="历史里有残留凭证（见 secrets-history.md）"
  elif [ "$HIST_RC" -eq 0 ]; then
    HIST_LINE="通过"
  else
    EXITCODE=2
    HIST_LINE="执行出错（见 secrets-history.err）"
  fi
else
  echo
  echo "[3/3] 历史扫描已跳过（加 --history 开启）"
fi

# ---- 汇总 ----
# 报告没生成就别给链接：既避免点进去 404，也避免让人以为「有链接=跑过了」
link_or_na() {
  if [ -f "$OUT/$1" ]; then echo "[$1]($1)"; else echo "未生成"; fi
}

VERDICT=$([ "$EXITCODE" -eq 0 ] && echo "通过" || echo "不通过")
cat > "$OUT/SUMMARY.md" <<EOF
# 质量门禁扫描汇总

- 时间：$(date '+%Y-%m-%d %H:%M:%S')
- 解释器：\`${PY}\`
- 结论：**${VERDICT}**

| 检查项 | 结果 | 报告 |
|---|---|---|
| 依赖漏洞 | ${DEP_LINE} | $(link_or_na deps-report.md) |
| 硬编码凭证（工作区） | ${SECRET_LINE} | $(link_or_na secrets-worktree.md) |
| 硬编码凭证（历史） | ${HIST_LINE} | $(link_or_na secrets-history.md) |

> 依赖漏洞只拦"基线之外的新增项"，存量记在 \`rules/dep-baseline.json\`。
> 凭证扫描没有基线概念 —— 高危凭证出现即阻断，白名单要写原因。
> 每轮开跑前会先删掉上一轮的报告：报告不存在 = 这轮没跑成，不能当通过看。
EOF

if [ "$EXITCODE" -eq 2 ]; then
cat >> "$OUT/SUMMARY.md" <<'EOF'

## 执行出错怎么查

本轮有检查项没跑起来（退出码 2），**不能算通过**。按顺序看：

1. `out/*.err` —— 该检查项的报错原文就在这里
2. `.err` 是空的 → Python 进程根本没启动：核对汇总里「解释器」那行的路径
3. 依赖扫描额外看两件事：能不能联网（OSV 接口）、有没有 mvn
EOF
fi

echo
echo "=============================================="
echo " 结论：${VERDICT}   汇总：05-quality-gate/out/SUMMARY.md"
echo "=============================================="
exit "$EXITCODE"
