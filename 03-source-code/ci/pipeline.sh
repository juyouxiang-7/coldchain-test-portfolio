#!/usr/bin/env bash
# =============================================================================
# 本地 CI 流水线（阶段一）
# -----------------------------------------------------------------------------
# 目的：一条命令跑完全部检查，全程无人值守，任何一步失败即整体失败（退出码非 0）。
#
# 铁律：绝不触碰开发库与开发实例
#   · 端口默认 8085（开发实例占 8084）
#   · 库名默认 transport_ci（开发库是 transport_db）
#   · SQL 资产只读，库名通过 sed 生成临时副本替换，原始脚本一字不改
#
# 用法：
#   bash ci/pipeline.sh                # 全流程（默认 --fresh：用 db/ 资产从零建库，含 Playwright UI 冒烟）
#   bash ci/pipeline.sh --skip-ui      # 跳过 UI，约 5 分钟
#   bash ci/pipeline.sh --ui-all       # UI 跑全量 162 条（约 3.5 分钟，夜间回归用）
#   bash ci/pipeline.sh --clone        # 例外：从开发库 mysqldump 克隆基线，仅排查数据/比对开发库时用
#   PORT=8090 DB_NAME=ci_test bash ci/pipeline.sh
#
# 产物：ci/out/{mvn-test.log, app.log, surefire 汇总, jacoco 报告路径}
# =============================================================================
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"   # 03-source-code
COLL="$(cd "$ROOT/.." && pwd)"                            # coldchain集合
OUT="$ROOT/ci/out"
mkdir -p "$OUT"

# ---- 可覆盖参数 -------------------------------------------------------------
PORT="${PORT:-8085}"
DB_NAME="${DB_NAME:-transport_ci}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-3306}"
DB_USER="${DB_USER:-root}"

# 工具链：本机（Git Bash）用固定路径，Linux/macOS（含 GitHub Actions）走 PATH。
# 云端与本地跑的是同一份脚本，差别只在下面这几行默认值。
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    MVN_HOME="${MVN_HOME:-D:\\tools\\maven\\apache-maven-3.9.16}"
    MVN="$MVN_HOME/bin/mvn"
    JAVA_BIN="${JAVA_BIN:-C:\\Program Files\\Java\\jdk1.8.0_261\\bin\\java.exe}"
    PY="${PY:-D:\\python\\python.exe}"
    MYSQL="${MYSQL:-C:\\Program Files\\MySQL\\MySQL Server 8.0\\bin\\mysql.exe}"
    DUMP="${DUMP:-C:\\Program Files\\MySQL\\MySQL Server 8.0\\bin\\mysqldump.exe}"
    DEF_JAVA_HOME="C:\\Program Files\\Java\\jdk1.8.0_261"
    ;;
  *)
    MVN="${MVN:-mvn}"
    JAVA_BIN="${JAVA_BIN:-java}"
    PY="${PY:-python3}"
    MYSQL="${MYSQL:-mysql}"
    DUMP="${DUMP:-mysqldump}"
    DEF_JAVA_HOME=""
    ;;
esac
# fresh=只用 db/ 资产从零建库（默认，脚本即可重建，CI 也走这条）
# clone=从开发库现场复制基线（--clone 显式触发，仅排查用：会把开发库的手工改动带进来）
DB_INIT="${DB_INIT:-fresh}"

WITH_UI=1
UI_SCOPE=smoke
UI_CASE=""
for a in "$@"; do
  case "$a" in
    --skip-ui) WITH_UI=0 ;;
    --ui-all)  UI_SCOPE=all ;;
    # 定点复跑：只跑名称匹配的用例（pytest -k），用于「云端只红 1~2 条」时
    # 手动触发验证修复，不必等全量。例：--ui-case=test_backend_login_success
    --ui-case=*) UI_SCOPE=case; UI_CASE="${a#--ui-case=}" ;;
    --fresh)   DB_INIT=fresh ;;
    --clone)   DB_INIT=clone ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "未知参数: $a"; exit 2 ;;
  esac
done

# ---- 输出helper -------------------------------------------------------------
CY=$'\033[36m'; GR=$'\033[32m'; RD=$'\033[31m'; YL=$'\033[33m'; NC=$'\033[0m'
STEP_NO=0
FAILED=0
declare -a RESULT

step(){ STEP_NO=$((STEP_NO+1)); printf "\n${CY}[%d/7] %s${NC}\n" "$STEP_NO" "$*"; }
ok(){   printf "  ${GR}OK${NC}   %s\n" "$*"; }
warn(){ printf "  ${YL}WARN${NC} %s\n" "$*"; }
die(){  printf "  ${RD}FAIL${NC} %s\n" "$*"; RESULT+=("FAIL 第${STEP_NO}步: $*"); FAILED=1; exit 1; }
note(){ printf "         %s\n" "$*"; }

# mysql 统一入口：必须显式指定 utf8mb4。
# Windows 中文环境下客户端默认按 GBK 解析，UTF-8 的中文 INSERT 会被判超长
# （报 Data too long for column 'role_name'），实测踩过。
mysql_run(){ "$MYSQL" --default-character-set=utf8mb4 -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" "$@"; }

APP_PID=""
stop_app(){
  if [ -n "$APP_PID" ] && kill -0 "$APP_PID" 2>/dev/null; then
    kill "$APP_PID" 2>/dev/null
    for _ in $(seq 1 10); do kill -0 "$APP_PID" 2>/dev/null || break; sleep 1; done
    kill -9 "$APP_PID" 2>/dev/null
  fi
}
trap stop_app EXIT

# ---- 参数规范化：--ui-case 是给人手填的，必须容错 + 立刻报错 -----------------
# 2026-12-12 实战：workflow_dispatch 表单的字段名就叫 ui_case，很容易照抄成
# 「ui_case: test_c1_task_filter」，整串进了 pytest -k，报
#   wrong expression passed to '-k': at column 8: unexpected character ':'
# 结果是 0 条用例执行、整轮 CI 白跑，日志却只写「UI 执行失败」。
# 原则：能确定意图就直接纠正（去 key 前缀、去首尾空白）；纠不了就 fail fast
# 并打印正确示例，绝不让非法值走到 pytest 才暴露。
if [ "$UI_SCOPE" = "case" ]; then
  UI_CASE_RAW="$UI_CASE"
  UI_CASE="${UI_CASE#ui_case:}"; UI_CASE="${UI_CASE#ui_case=}"
  UI_CASE="$(printf '%s' "$UI_CASE" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
  if [ -z "$UI_CASE" ]; then
    die "--ui-case 为空。只填用例名，例：--ui-case=test_backend_login_success"
  fi
  # -k 表达式合法字符：用例名（字母数字下划线点）、空格、括号
  UI_CASE_BAD="$(printf '%s' "$UI_CASE" | tr -d 'A-Za-z0-9_. ()')"
  if [ -n "$UI_CASE_BAD" ]; then
    die "--ui-case 非法：收到 '${UI_CASE_RAW}'，其中 '${UI_CASE_BAD}' 不是 -k 允许的字符。
           只填用例名，例：test_backend_login_success 或 'test_backend_login_success or test_a1_task_flow'"
  fi
  if [ "$UI_CASE" != "$UI_CASE_RAW" ]; then
    warn "已自动纠正 --ui-case：'${UI_CASE_RAW}' → '${UI_CASE}'"
  fi
  ok "UI 定点复跑范围：-k ${UI_CASE}"
fi

# =============================================================================
step "环境自检"
# =============================================================================
have(){ [ -x "$1" ] || command -v "$1" >/dev/null 2>&1; }

have "$MVN"          || die "Maven 不存在: $MVN（用 MVN_HOME 覆盖）"
have "$PY"           || die "Python 不存在: $PY"
have "$MYSQL"        || die "mysql 客户端不存在: $MYSQL"
ok "Maven / Python / MySQL 客户端就位"
# 工具链版本随日志落盘（run 77 排查时 artifact 里查不到 CI 到底用的哪个 JDK）
ok "java: $("$JAVA_BIN" -version 2>&1 | sed -n '1p')"
ok "mvn:  $("$MVN" -v 2>/dev/null | sed -n '1p')"

# 口令：优先环境变量，其次本地覆盖文件（绝不写死在脚本里）
CONF="$ROOT/config/application.properties"
FILE_PW=""
if [ -f "$CONF" ]; then
  FILE_PW="$(grep -m1 '^spring.datasource.password=' "$CONF" | cut -d= -f2- | tr -d '\r')"
fi
ENV_PW="${DB_PASSWORD:-}"
# 两个来源同时有值却不一致时不猜：否则会出现「脚本用 mysql 连得上、应用却
# Access denied」的自相矛盾现场（2026-12-01 实际踩过一次，154 条用例全红）。
if [ -n "$ENV_PW" ] && [ -n "$FILE_PW" ] && [ "$ENV_PW" != "$FILE_PW" ]; then
  die "口令有两个来源且不一致：环境变量 DB_PASSWORD 与 $CONF 里的值不同。
         请只保留一个（推荐：清掉环境变量，只维护本地文件）"
fi
DB_PASSWORD="${ENV_PW:-$FILE_PW}"
[ -n "$DB_PASSWORD" ] || die "库口令为空：在 $CONF 的 spring.datasource.password= 后面填入口令，或 export DB_PASSWORD"
# DB_PASSWORD 必须 export：01/02 的测试脚本统一用 os.getenv("DB_PASSWORD") 读，
# 不 export 就只有本 shell 可见，子进程拿到空串 → 连库失败。
export DB_PASSWORD
export MYSQL_PWD="$DB_PASSWORD"
ok "库口令已加载（来源：${DB_PASSWORD:+本地配置/环境变量}，不回显）"

mysql_run -e "SELECT 1" >/dev/null 2>&1 \
  || die "MySQL 连不上（$DB_HOST:$DB_PORT / $DB_USER）"
ok "MySQL 连通 $DB_HOST:$DB_PORT"

if command -v curl >/dev/null 2>&1; then CURL=curl; else die "缺少 curl"; fi

# ---- Maven 调用：网络类失败自动重试 -----------------------------------------
# 2026-12-12 云端 pipeline 红：spring-boot-maven-plugin:2.7.18 从 Maven Central
# 下载返回 429 Too Many Requests（共享 runner 出口 IP 被限流，属外部抖动，
# 与代码无关）。CI 用 actions/cache 缓存 ~/.m2/repository，命中时不回源，只有未命中才触发。
# 处理原则：只对「网络类」错误重试（429/5xx/连接超时/传输失败），
#          编译错误、单测失败一律不重试——那些重跑还是红，重试只会拖时间。
# 不换镜像源的理由见 .github/workflows/ci.yml 顶部注释。
# 2026-12-25：原先的宽模式 "429|50[0234] " 会把正常下载进度里的 "（429 kB at 1.2 MB/s）"
# 当成限流（run 77 首条命中就是这个），把编译失败误判成网络抖动白等 20s + 多跑一轮。
# 改为只认错误语义片段，且 429 必须带 status code/Too Many Requests 上下文。
MVN_NET_OPTS="-Dmaven.wagon.http.retryHandler.count=5 -Dmaven.wagon.httpconnectionManager.ttlSeconds=120"
MVN_NET_RE='Too Many Requests|status code: 429|Response code: 429|Could not transfer artifact|Could not resolve dependencies|Connection (timed out|reset)|Read timed out|UnknownHost|Temporary failure in name resolution|Failed to read artifact descriptor'

mvn_run() {   # 用法：mvn_run <日志文件> <mvn 参数...>
  local log="$1"; shift
  local attempt=1 max=3 rc=0
  while [ "$attempt" -le "$max" ]; do
    "$MVN" -B $MVN_NET_OPTS "$@" > "$log" 2>&1
    rc=$?
    [ "$rc" -eq 0 ] && return 0
    if ! grep -qE "$MVN_NET_RE" "$log"; then
      return "$rc"          # 非网络问题：直接交回调用方处理
    fi
    attempt=$((attempt + 1))
    [ "$attempt" -le "$max" ] || return "$rc"
    # 重试会覆盖 $log，先把这次失败的完整日志另存（mvn-test.log → mvn-test.attempt1.log）
    cp "$log" "${log%.log}.attempt$((attempt - 1)).log"
    warn "mvn 第 $((attempt - 1)) 次因网络/限流失败，$((attempt * 10))s 后重试（$log）"
    # 用与上面同一套错误语义匹配打印首条命中行
    grep -m1 -E "$MVN_NET_RE" "$log" | sed 's/^/         /' || true
    sleep $((attempt * 10))
    # 重试前清掉半成品 target/：避免上一次中途失败留下不完整的输出目录
    # （注意：run 75/77 的 lombok 报错不是增量编译脏 .class 导致，清 target 不解决该问题；
    #   真正根因见 pom.xml 的 annotationProcessorPaths 注释）
    if [ -d "$ROOT/target" ]; then rm -rf "$ROOT/target"; fi
  done
  return "$rc"
}

# =============================================================================
step "构建 + 单测 + 覆盖率"
# =============================================================================
cd "$ROOT" || die "进不了 $ROOT"
if [ -n "$DEF_JAVA_HOME" ]; then
  export JAVA_HOME="${JAVA_HOME:-$DEF_JAVA_HOME}"
fi
# 工程路径含中文：Maven 主进程若不跑 UTF-8，jacoco 的 destfile 会被写成乱码路径
# （日志里表现为 coldchain????\03-????），覆盖率文件直接落不下来
export MAVEN_OPTS="${MAVEN_OPTS:--Dfile.encoding=UTF-8 -Dsun.jnu.encoding=UTF-8}"

mvn_run "$OUT/mvn-test.log" test
MVN_RC=$?
if [ $MVN_RC -ne 0 ]; then
  note "最近 25 行日志："
  tail -25 "$OUT/mvn-test.log" | sed 's/^/         /'
  die "mvn test 失败（完整日志 ci/out/mvn-test.log）"
fi

# 汇总各测试类：Tests run / Failures / Errors / Skipped
read -r TOTAL RUN_SKIP FAILS ERRS SKIPS <<<"$(awk -F'[:,]' '
  /^Tests run:/ {
    for (i=1;i<=NF;i++){
      gsub(/[^0-9]/,"",$i)
      if (i==2) t+=$i; if (i==4) f+=$i; if (i==6) e+=$i; if (i==8) s+=$i
    }
  }
  END { print t+0, t-s+0, f+0, e+0, s+0 }
' target/surefire-reports/*.txt)"
PASS=$((TOTAL - FAILS - ERRS - SKIPS))
ok "单测：统计 ${TOTAL} 个，执行通过 ${PASS} 个，失败 ${FAILS}，错误 ${ERRS}，跳过 ${SKIPS}"
if [ -f target/site/jacoco/index.html ]; then
  COV="$("$PY" -c "
import re
h = open(r'target/site/jacoco/index.html', encoding='utf-8').read()
m = re.search(r'<tfoot>(.*?)</tfoot>', h, re.S)
c = re.findall(r'class=\"ctr2\"[^>]*>([^<]*)<', m.group(1)) if m else []
print(c[0] if c else '?')
" 2>/dev/null)"
  ok "覆盖率报告：target/site/jacoco/index.html（指令覆盖 ${COV:-见报告}）"
else
  warn "未生成 jacoco 报告"
fi

# =============================================================================
step "重建隔离测试库 $DB_NAME"
# =============================================================================
mysql_run -e "DROP DATABASE IF EXISTS \`$DB_NAME\`; CREATE DATABASE \`$DB_NAME\` CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;" \
  || die "建库失败 $DB_NAME"
ok "已建空库 $DB_NAME"

if [ "$DB_INIT" = "fresh" ]; then
  # ---- 从零建库：01-建表 = 纯结构基线（27 张表）；02-迁移 = 基线之后的增量 ----
  # 2026-12-29 重构：历史 V2~V20 已归档到 db/02-迁移/历史/（效果已固化进基线）。
  # 以后新增结构变更写 V21+，这里严格按序执行，失败即停，不再容忍"预期内失败"。
  sed "s/^USE transport_db;/USE \`$DB_NAME\`;/" db/01-建表/transport_db.sql \
    | mysql_run "$DB_NAME" \
    || die "建表脚本执行失败"
  ok "建表完成（db/01-建表/transport_db.sql，27 表结构基线）"

  MIG_OK=0
  for f in $(ls db/02-迁移/*.sql 2>/dev/null | sort -V); do
    if sed "s/USE transport_db;/USE \`$DB_NAME\`;/g" "$f" \
         | mysql_run "$DB_NAME" 2>>"$OUT/migrate.log"; then
      MIG_OK=$((MIG_OK+1))
    else
      tail -8 "$OUT/migrate.log" | sed 's/^/         /'
      die "迁移失败: $(basename "$f")（完整日志 ci/out/migrate.log）"
    fi
  done
  ok "增量迁移 ${MIG_OK} 个（全部成功；0 个也正常）"

  # 种子数据：没有它连 admin 账号都不存在，服务起得来也登不进去。
  # 严格 INSERT：重复行 / 违反唯一约束直接建库失败，不再用 INSERT IGNORE 掩盖。
  # （2026-12-29 已清掉 seed 里 7 组重复温度行：按 V17 规则每组保留 status=0 优先、其次最小 id）
  SEED="db/03-基线数据/seed_baseline.sql"
  [ -f "$SEED" ] || die "缺少种子数据 $SEED"
  mysql_run "$DB_NAME" < "$SEED" || die "导入种子数据失败（检查 seed 是否有重复行或违反唯一约束）"
  ok "种子数据导入（$(mysql_run -N -B "$DB_NAME" -e "SELECT COUNT(*) FROM sys_user" 2>/dev/null) 个账号）"

  # H5 司机/供应商登录查 driver / supplier 表自己的 username/password，
  # 而 seed_baseline.sql 定版早于 V5 加列，基线里没有这两个账号。
  # 本地开发库是历史手工注册的，从零建库的环境（CI / 新机器）必须补这一步，
  # 否则 UI 用例里所有 H5 司机/供应商相关的都会在 setup 阶段失败。
  TEST_ACC="db/03-基线数据/seed_test_accounts.sql"
  if [ -f "$TEST_ACC" ]; then
    mysql_run "$DB_NAME" < "$TEST_ACC" || die "导入测试账号失败"
    ok "测试账号导入（driver1 / supplier1）"
  else
    warn "缺少 $TEST_ACC —— H5 司机/供应商用例会在 CI 上整批失败"
  fi
else
  # ---- 基线复制（--clone 显式触发）：拿开发库现场 dump 当基线 ----
  # 注意：会连开发库的手工改动一起带进来，结果只代表「这台机器当前的数据」，
  # 不代表仓库脚本能重建；提交前验证一律用默认 fresh。
  warn "DB_INIT=clone：基线来自开发库 transport_db，仅用于排查，结果不代表脚本可重建"
  [ -f "$DUMP" ] || die "mysqldump 不存在: $DUMP"
  "$DUMP" --default-character-set=utf8mb4 --single-transaction --no-tablespaces \
          --set-gtid-purged=OFF -h"$DB_HOST" -P"$DB_PORT" -u"$DB_USER" transport_db \
          > "$OUT/baseline.sql" 2>"$OUT/dump.err" \
    || { tail -5 "$OUT/dump.err" | sed 's/^/         /'; die "dump 开发库失败"; }
  mysql_run "$DB_NAME" < "$OUT/baseline.sql" || die "导入基线数据失败"
  ok "基线导入：$(du -h "$OUT/baseline.sql" | cut -f1)（源 transport_db，仅落 ci/out/，不入库不出机）"

  mysql_run "$DB_NAME" -e "DELETE FROM sys_user WHERE username LIKE 'batchuser%'" 2>/dev/null \
    && ok "已清理跑批残留账号（batchuser*）"
fi

TBL=$(mysql_run -N -B \
      -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$DB_NAME'" 2>/dev/null)
EXPECT_TBL="${EXPECT_TBL:-27}"
if [ "${TBL:-0}" -lt "$EXPECT_TBL" ]; then
  die "库内仅 ${TBL:-0} 张表，少于预期 ${EXPECT_TBL}，结构不完整"
fi
ok "库内表数：${TBL}（预期 >=${EXPECT_TBL}）"

# 结构探针：光看表数不够，抽查后续用例依赖的列
export P_DB_HOST="$DB_HOST" P_DB_PORT="$DB_PORT" P_DB_USER="$DB_USER" P_DB_NAME="$DB_NAME"
"$PY" - <<'PYPROBE' || die "结构探针失败"
import pymysql, os, sys
c = pymysql.connect(host=os.environ["P_DB_HOST"], port=int(os.environ["P_DB_PORT"]),
                    user=os.environ["P_DB_USER"], password=os.environ["MYSQL_PWD"],
                    database=os.environ["P_DB_NAME"], charset="utf8mb4")
cur = c.cursor()
need = {"sys_user": ["username", "password", "role_id"],
        "sys_role": ["role_name", "role_code"],
        "transport_task": ["task_no", "order_no", "task_status"],
        "purchase_order": ["order_no", "supplier_id"]}
bad = []
for t, cols in need.items():
    cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=%s AND table_name=%s",
                (os.environ["P_DB_NAME"], t))
    if cur.fetchone()[0] == 0:
        bad.append(t + " table missing"); continue
    for col in cols:
        cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=%s AND table_name=%s AND column_name=%s",
                    (os.environ["P_DB_NAME"], t, col))
        if cur.fetchone()[0] == 0:
            bad.append(t + "." + col + " missing")
cnt = {}
for t in ("sys_user", "sys_role", "transport_task", "purchase_order", "customer"):
    cur.execute("SELECT COUNT(*) FROM " + t)
    cnt[t] = cur.fetchone()[0]
# 唯一索引探针（2026-12-28 事故：fresh 库缺名称唯一索引，并发同名能落多行）
idx_need = {"warehouse": "uk_warehouse_name",
            "supplier": "uk_supplier_name",
            "logistics_node": "uk_node_code",
            "transport_route": "uk_route_name",
            "temperature": "uq_temp_report"}
for t, idx in idx_need.items():
    cur.execute("SELECT COUNT(*) FROM information_schema.statistics "
                "WHERE table_schema=%s AND table_name=%s AND index_name=%s AND non_unique=0",
                (os.environ["P_DB_NAME"], t, idx))
    if cur.fetchone()[0] == 0:
        bad.append(t + "." + idx + " missing")
# 种子基线探针：关键值与数量（SEA-001 归属 supplier1；仓库 6 / 路线 4；名称不得重复）
cur.execute("SELECT COUNT(*) FROM goods WHERE goods_no='SEA-001' AND supplier_id=1")
if cur.fetchone()[0] != 1:
    bad.append("seed: goods SEA-001 应归属 supplier_id=1")
cur.execute("SELECT COUNT(*) FROM warehouse")
wh = cur.fetchone()[0]
if wh != 6:
    bad.append("seed: warehouse 应 6 条，实际 %d" % wh)
cur.execute("SELECT COUNT(*) FROM transport_route")
rt = cur.fetchone()[0]
if rt != 4:
    bad.append("seed: transport_route 应 4 条，实际 %d" % rt)
for t, col in (("warehouse", "warehouse_name"), ("supplier", "supplier_name"),
               ("logistics_node", "node_code"), ("transport_route", "route_name")):
    cur.execute("SELECT COUNT(*) FROM (SELECT %s FROM %s GROUP BY %s HAVING COUNT(*)>1) d" % (col, t, col))
    dup = cur.fetchone()[0]
    if dup:
        bad.append("seed: %s.%s 重复 %d 组" % (t, col, dup))
c.close()
if bad:
    print("  issue: " + ", ".join(bad)); sys.exit(1)
print("         cols/唯一索引/种子 ok; " + ", ".join(k + "=" + str(v) for k, v in cnt.items()))
PYPROBE
ok "结构探针通过"

# 结构指纹：探针只点名了 5 个唯一索引和几张表，这里拿「27 张表全部列 + 全部索引」
# 与仓库快照 db/schema.snapshot.json 逐项比对；多一列少一列、丢一个索引都在建库阶段报出来，
# 不必等用例跑到才挂。有意改结构时跑 ci/schema_fingerprint.py --update 重写快照，随迁移一起提交。
DB_HOST="$P_DB_HOST" DB_PORT="$P_DB_PORT" DB_USER="$P_DB_USER" DB_NAME="$P_DB_NAME" \
  "$PY" "$ROOT/ci/schema_fingerprint.py" --check "$ROOT/db/schema.snapshot.json" \
  || die "结构指纹不一致（有意改结构：先 --update 快照，与迁移一起提交）"
ok "结构指纹通过（列/索引与 db/schema.snapshot.json 一致）"

# 种子行数指纹：探针只点名了 SEA-001 / 仓库 6 / 路线 4 这几项，种子里被误删一行、
# 多插一行、整张表被清空，建库阶段发现不了，要等某条用例跑到才挂。
# 这里把 27 张表逐表 count(*) 与仓库快照比对；只记行数不做 checksum（跨版本易误报）。
# 仅 fresh 路径校验：--clone 的开发库本来就有数据漂移，比了只会全是噪音。
# 有意改种子时跑 ci/seed_snapshot.py --update db/seed.snapshot.json，随 seed 一起提交。
if [ "$DB_INIT" = "fresh" ]; then
  DB_HOST="$P_DB_HOST" DB_PORT="$P_DB_PORT" DB_USER="$P_DB_USER" DB_NAME="$P_DB_NAME" \
    "$PY" "$ROOT/ci/seed_snapshot.py" --check "$ROOT/db/seed.snapshot.json" \
    || die "种子行数指纹不一致（有意改种子：先 --update 快照，与 seed 一起提交）"
  ok "种子行数指纹通过（27 张表行数与 db/seed.snapshot.json 一致）"
fi

# =============================================================================
step "打包可执行 jar"
# =============================================================================
mvn_run "$OUT/mvn-package.log" -DskipTests package \
  || { tail -20 "$OUT/mvn-package.log" | sed 's/^/         /'; die "mvn package 失败"; }
JAR="$(ls target/*.jar 2>/dev/null | grep -v original | head -1)"
[ -n "$JAR" ] || die "未找到 jar"
ok "产物：$(basename "$JAR")（$(du -h "$JAR" | cut -f1)）"

# =============================================================================
step "启动服务（端口 $PORT / 库 $DB_NAME）"
# =============================================================================
if "$CURL" -s -o /dev/null --max-time 2 "http://localhost:$PORT/login.html"; then
  die "端口 $PORT 已被占用，请换 PORT=xxxx 或先停掉占用进程"
fi

JDBC="jdbc:mysql://$DB_HOST:$DB_PORT/$DB_NAME?createDatabaseIfNotExist=true&allowPublicKeyRetrieval=true&useSSL=false"
# 口令不走命令行参数，改由环境变量注入（应用侧 application.properties 用
# ${DB_PASSWORD} 占位符取值）。两个原因：
#   1) Git Bash(MSYS) 会把形如 /xxx 的参数改写成 X:/xxx —— 口令里若含这类字符
#      会被静默改坏，表现为 mysql 连得上、应用却 Access denied；
#   2) 命令行参数在进程列表（ps/tasklist）里是明文可见的。
# MSYS2_ARG_CONV_EXCL 再兜一层，防止 url 里的路径片段被改写。
MSYS2_ARG_CONV_EXCL='*' "$JAVA_BIN" -Dfile.encoding=UTF-8 -jar "$JAR" \
  --server.port="$PORT" \
  --spring.datasource.url="$JDBC" \
  --spring.datasource.username="$DB_USER" \
  > "$OUT/app.log" 2>&1 &
APP_PID=$!

READY=0
for i in $(seq 1 90); do
  if [ "$("$CURL" -s -o /dev/null -w '%{http_code}' --max-time 2 "http://localhost:$PORT/login.html")" = "200" ]; then
    READY=$i; break
  fi
  kill -0 "$APP_PID" 2>/dev/null || break
  sleep 1
done
[ "$READY" -gt 0 ] || { tail -30 "$OUT/app.log" | sed 's/^/         /'; die "服务 90s 内未就绪"; }
ok "服务就绪（${READY}s），PID $APP_PID"

# 探针：确认连的是隔离库而不是开发库
PROBE=$(mysql_run -N -B "$DB_NAME" -e "SELECT COUNT(*) FROM sys_user" 2>/dev/null)
ok "隔离库 sys_user ${PROBE:-?} 条（开发库不受影响）"

# 探针：Tomcat 起来 ≠ 应用能用。这里先做一次真实登录，把「库口令不对 / 库名不对」
# 在 1 秒内暴露出来。不加这一条，一次口令错会让全量用例全部红，
# 报错信息还长得像"用例失败"，排查方向直接被带偏（2026-12-01 踩过）。
LOGIN_RESP="$("$CURL" -s --max-time 8 -X POST "http://localhost:$PORT/api/login" \
  -H 'Content-Type: application/json' \
  -d "{\"username\":\"admin\",\"password\":\"${DEMO_PASSWORD:-admin123}\"}")"
case "$LOGIN_RESP" in
  *'"code":200'*|*'"code": 200'*)
    ok "登录探测通过（admin）" ;;
  *)
    if grep -q "Access denied" "$OUT/app.log"; then
      die "应用连不上数据库（Access denied）：库口令与应用拿到的不一致。
         排查顺序：
           1) 核对 $CONF 里的 spring.datasource.password 与 MySQL 实际口令是否相同
              自检：MYSQL_PWD=你的口令 mysql -uroot -h127.0.0.1 -e 'SELECT 1'
           2) 命令行能连、应用连不上时，查 MySQL 是不是有多条 root 记录：
              SELECT user,host,plugin FROM mysql.user WHERE user='root';
              改口令必须逐条改（root@localhost 与 root@127.0.0.1 是两条独立账号），
              JDBC 走 IPv4，撞的是 127.0.0.1 那条。"
    fi
    die "登录探测失败（admin）：${LOGIN_RESP:-无响应}，详见 $OUT/app.log"
    ;;
esac

# =============================================================================
step "接口自动化（全部批次，204 条）"
# =============================================================================
cd "$COLL/01-api-automation" || die "进不了接口工程"
# DB_NAME 必须指向隔离库：否则用例的数据库断言会打到开发库 transport_db
BASE_URL="http://localhost:$PORT" \
DB_HOST="$DB_HOST" DB_PORT="$DB_PORT" DB_USER="$DB_USER" DB_NAME="$DB_NAME" \
  "$PY" run.py --sheet all > "$OUT/api.log" 2>&1
API_RC=$?

read -r API_TOTAL API_PASS API_FAIL <<<"$(awk '/^合计/{print $2, $3, $4}' "$OUT/api.log" | tail -1)"
API_LINE="通过 ${API_PASS:-?} / 失败 ${API_FAIL:-?} / 共 ${API_TOTAL:-?}"

if [ $API_RC -eq 0 ]; then
  ok "接口测试：${API_LINE} 全过"
else
  # 失败用例与「已知失败基线」比对：白名单内放行，白名单外才中断
  # 注意：用例 id 大小写混合（TC-ESCENE-006b），正则必须含 a-z，
  # 否则这类 id 会被整条漏抓 → 白名单比对为空 → 新回归被静默放行。
  FAIL_IDS=$(grep -oE "FAILED .*test_api\[[A-Za-z0-9_-]+\]" "$OUT/api.log" \
             | grep -oE "\[[A-Za-z0-9_-]+\]" | tr -d '[]' | sort -u)
  # 没有任何 FAILED 行 = 根本没跑到 pytest 用例（体检/用例表预检不通过、收集失败、run.py 异常）。
  # 不拦的话下面 NEW_FAIL 为空会掉进「均为已知问题」的分支，把阻断当放行。
  if [ -z "$FAIL_IDS" ]; then
    tail -30 "$OUT/api.log" | sed 's/^/         /'
    die "接口测试未产出失败用例清单（体检/用例表预检/收集阶段失败或 run.py 异常退出），看 ci/out/api.log"
  fi
  KNOWN="$ROOT/ci/known-issues.txt"
  NEW_FAIL=""; KNOWN_FAIL=""
  for id in $FAIL_IDS; do
    if [ -f "$KNOWN" ] && grep -qE "^${id}\|" "$KNOWN"; then
      KNOWN_FAIL="$KNOWN_FAIL $id"
    else
      NEW_FAIL="$NEW_FAIL $id"
    fi
  done

  if [ -n "$NEW_FAIL" ]; then
    tail -30 "$OUT/api.log" | sed 's/^/         /'
    note "白名单外失败：${NEW_FAIL}"
    die "接口测试出现新失败（${API_LINE}），需排查 ci/out/api.log"
  fi

  warn "接口测试：${API_LINE}；其中失败均为已知问题，不阻断"
  note "已知失败：${KNOWN_FAIL}"
  note "根因见 ci/known-issues.txt（时序幂等 / 变量链 / 数据依赖三类，属测试资产缺陷）"
fi

# =============================================================================
step "UI 回归（Playwright）"
# =============================================================================
if [ "$WITH_UI" -eq 0 ]; then
  warn "已跳过（--skip-ui）"
else
  cd "$COLL/02-ui-automation" || die "进不了 UI 工程"
  # Playwright 用例：162 条 / 52 文件（2026-12-26 替换原 Selenium 118 条工程）。
  # 默认 -m smoke（登录 + 主链）：服务起得来、页面渲染得出来的最小证据；
  # --ui-all 全量（约 3.5 分钟）；--ui-case 走 pytest -k 定点复跑。
  # 解释器：本地优先工程内 .venv（playwright 装在那里）；CI 由 setup-python 全局安装，回退 $PY。
  if [ -x ".venv/Scripts/python.exe" ]; then
    UI_PY=".venv/Scripts/python.exe"
  elif [ -x ".venv/bin/python" ]; then
    UI_PY=".venv/bin/python"
  else
    UI_PY="$PY"
  fi
  # DB_* 必须显式传入：工程读 os.getenv("DB_NAME", "transport_db")，
  # 本地恰好有 transport_db，不传也能连；云端建的是隔离库，
  # 不传就会连到一个不存在的库，所有 DB 勾稽类用例整片阵亡。
  mkdir -p reports
  if [ "$UI_SCOPE" = "all" ]; then
    env BASE_URL="http://localhost:$PORT" \
      DB_HOST="$DB_HOST" DB_PORT="$DB_PORT" DB_USER="$DB_USER" DB_NAME="$DB_NAME" \
      "$UI_PY" -m pytest tests \
      > "$OUT/ui.log" 2>&1
  elif [ "$UI_SCOPE" = "case" ]; then
    # 定点复跑：范围收窄到 -k 匹配的用例
    env BASE_URL="http://localhost:$PORT" \
      DB_HOST="$DB_HOST" DB_PORT="$DB_PORT" DB_USER="$DB_USER" DB_NAME="$DB_NAME" \
      "$UI_PY" -m pytest tests -k "$UI_CASE" \
      > "$OUT/ui.log" 2>&1
  else
    env BASE_URL="http://localhost:$PORT" \
      DB_HOST="$DB_HOST" DB_PORT="$DB_PORT" DB_USER="$DB_USER" DB_NAME="$DB_NAME" \
      "$UI_PY" -m pytest tests -m smoke \
      > "$OUT/ui.log" 2>&1
  fi
  UI_RC=$?
  UI_LINE=$(grep -E "passed|failed" "$OUT/ui.log" | tail -1)
  # 0 条用例 = 什么都没验证，必须当失败处理。
  # pytest 对「-k 匹配不到用例」返回 5、对表达式语法错误返回 4，都会被下面的
  # RC 判断拦下，但原文（"no tests ran in 0.04s" / "wrong expression"）很容易
  # 被误读成「用例本身挂了」。这里单独给人话，并把日志尾巴打出来。
  if grep -qE "no tests ran|collected 0 items" "$OUT/ui.log"; then
    tail -10 "$OUT/ui.log" | sed 's/^/         /'
    die "UI 没有执行任何用例（--ui-case '${UI_CASE:-全量}' 未匹配到用例）：检查用例名拼写或 -k 表达式"
  fi
  if [ $UI_RC -ne 0 ]; then
    tail -25 "$OUT/ui.log" | sed 's/^/         /'
    die "UI 执行失败：${UI_LINE:-见日志}"
  fi
  # 跑完巡检 PW 前缀残留（只读）：有残留说明清理逻辑漏了，必须拦下
  if ! env DB_HOST="$DB_HOST" DB_PORT="$DB_PORT" DB_USER="$DB_USER" DB_NAME="$DB_NAME" \
       "$UI_PY" scripts/check_residue.py >> "$OUT/ui.log" 2>&1; then
    tail -15 "$OUT/ui.log" | sed 's/^/         /'
    die "UI 跑完存在 PW 前缀残留数据（详见 ci/out/ui.log）"
  fi
  ok "UI：${UI_LINE:-通过}"
fi

# =============================================================================
printf "\n${CY}======== 汇总 ========${NC}\n"
# =============================================================================
stop_app
cat <<EOF

  单测      ${PASS} 通过 / ${SKIPS} 跳过 / ${FAILS} 失败 / ${ERRS} 错误
  隔离库    ${DB_NAME}（${TBL:-?} 表，端口 ${DB_PORT}）
  服务      :${PORT}（已停止）
  接口      ${API_LINE}${KNOWN_FAIL:+（已知失败:${KNOWN_FAIL}）}
  UI        $([ "$WITH_UI" -eq 0 ] && echo "已跳过" || echo "${UI_LINE:-通过}")
  日志      ci/out/

  ${GR}流水线通过${NC}
EOF
exit 0
