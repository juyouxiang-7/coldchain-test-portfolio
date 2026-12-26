#!/usr/bin/env bash
# retest.sh — coldchain 压测复测一条命令（Git Bash / Windows）
#
# 用法:
#   bash 06-performance/retest.sh [选项]
# 选项:
#   --tag TAG          产物前缀（默认 retest_<HHMMSS>）
#   --threads 50,100   线程档列表（默认 50,100）
#   --duration 300     每档时长秒（默认 300；长稳用 3600）
#   --think 0          思考时间 ms（默认 0；长稳用 300）
#   --ramp 30          ramp-up 秒（默认 30）
#   --warmup 120       读数预热秒（默认 120）
#   --rows 10000       造数行数：10000（seed_perf.sql）或 100000（seed_perf_100k.sql，10 万放大档）
#   --max-page 500     分页随机上限 page=1..maxPage（默认 500 = 方案A 深度上限：size=20 即前 10000 条）
#                      方案A 落地（2026-12-20）后 page>maxPage 被接口 400 拒绝（不查库），>500 仅用于验证拒绝、非容量档
#   --build            先停服务并 mvn -o package（默认不打包）
#   --keep-service     跑完保留 8086 实例（默认停止）
#   --no-monitor       不启 jstat / mysql 监控
#   --safepoint        应用 JVM 加 -XX:+PrintGCApplicationStoppedTime（只作用于应用，不导出全局）
#   --dry-run          只打印计划，不执行
#
# 做的事（同机 transport_perf，不动 transport_ci）:
#   停旧 8086/jstat -> (可选)打包 -> 清空 digest -> seed 重灌（10k 校验 10008 / 100k 校验 100008）-> 起 8086
#   -> 登录+分页冒烟 -> 起 jstat(-gcutil/-gc)/mysql 监控 -> 逐档 JMeter(S2_mixed.jmx)
#   -> 停监控 -> digest tee evidence/digest_<tag>.txt -> summarize.py 汇总
#
# 产物: out/<tag>_<t>.jtl + out/<tag>_<t>/index.html, out/summary_<tag>.txt,
#       out/jstat_<tag>.log, out/jstat_gc_<tag>.log, out/mysql_<tag>.log,
#       out/service_<tag>.log, out/jmeter_<tag>_<t>.out, evidence/digest_<tag>.txt

set -u

PERF="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$PERF/.." && pwd)"
SRC="$ROOT/03-source-code"
OUT="$PERF/out"
EVI="$PERF/evidence"

JAVA="C:/Program Files/Java/jdk1.8.0_261/bin/java.exe"
JPS="C:/Program Files/Java/jdk1.8.0_261/bin/jps.exe"
JSTAT="C:/Program Files/Java/jdk1.8.0_261/bin/jstat.exe"
MVN="D:/tools/maven/apache-maven-3.9.16/bin/mvn"
JMETER="D:/tools/apache-jmeter-5.6.3/bin/jmeter.bat"
MYSQL="C:/Program Files/MySQL/MySQL Server 8.0/bin/mysql.exe"
PY="D:/python/python.exe"

TAG="retest_$(date +%H%M%S)"
THREADS="50,100"
DUR=300
THINK=0
RAMP=30
WARMUP=120
BUILD=0
KEEP=0
MONITOR=1
SAFEPOINT=0
ROWS=10000
MAXPAGE=500
DRY=0

while [ $# -gt 0 ]; do
  case "$1" in
    --tag) TAG="$2"; shift 2 ;;
    --threads) THREADS="$2"; shift 2 ;;
    --duration) DUR="$2"; shift 2 ;;
    --think) THINK="$2"; shift 2 ;;
    --ramp) RAMP="$2"; shift 2 ;;
    --warmup) WARMUP="$2"; shift 2 ;;
    --build) BUILD=1; shift ;;
    --keep-service) KEEP=1; shift ;;
    --no-monitor) MONITOR=0; shift ;;
    --safepoint) SAFEPOINT=1; shift ;;
    --rows) ROWS="$2"; shift 2 ;;
    --max-page) MAXPAGE="$2"; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) sed -n '2,25p' "$0"; exit 0 ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done

case "$ROWS" in
  10000)  SEED="seed_perf.sql" ;;
  100000) SEED="seed_perf_100k.sql" ;;
  *) echo "unsupported --rows $ROWS (10000 | 100000)"; exit 2 ;;
esac
EXPECT=$((ROWS + 8))
case "$MAXPAGE" in
  ''|*[!0-9]*) echo "unsupported --max-page $MAXPAGE (positive integer)"; exit 2 ;;
esac
[ "$MAXPAGE" -ge 1 ] || { echo "unsupported --max-page $MAXPAGE (must be >= 1)"; exit 2; }

mkdir -p "$OUT" "$EVI"
CK="$OUT/_ck_${TAG}.txt"
MON_PIDS=""
SERVICE_STARTED=0

log() { echo "[retest $(date +%H:%M:%S)] $*"; }
die() { echo "[retest ERROR] $*" >&2; exit 1; }

# 方案A（2026-12-20）：分页深度上限 = 前 10000 条（size=20 即 500 页），page>500 返回业务 400 且不查库
if [ "$MAXPAGE" -gt 500 ]; then
  echo "[retest WARN] --max-page $MAXPAGE > 500：方案A 限页后 page>500 已被接口 400 拒绝，本轮 TPS/延迟不代表有效容量"
fi

find_jar_pids() {
  "$JPS" -l 2>/dev/null | awk '/coldchain-0\.0\.1-SNAPSHOT\.jar/{print $1}'
}

stop_service() {
  local p
  for p in $(find_jar_pids); do
    taskkill //PID "$p" //F >/dev/null 2>&1 || true
  done
  taskkill //IM jstat.exe //F >/dev/null 2>&1 || true
}

cleanup() {
  for _p in $MON_PIDS; do kill "$_p" 2>/dev/null || true; done
  taskkill //IM jstat.exe //F >/dev/null 2>&1 || true
  rm -f "$CK" 2>/dev/null || true
  if [ "$SERVICE_STARTED" = 1 ] && [ "$KEEP" != 1 ]; then
    stop_service
    log "8086 已停止"
  fi
}
trap cleanup EXIT

# ---------- dry-run ----------
if [ "$DRY" = 1 ]; then
  echo "[dry-run] tag=$TAG threads=$THREADS duration=${DUR}s think=${THINK}ms ramp=$RAMP warmup=$WARMUP build=$BUILD keep=$KEEP monitor=$MONITOR safepoint=$SAFEPOINT rows=$ROWS seed=$SEED maxPage=$MAXPAGE"
  echo "[dry-run] 0) truncate performance_schema.events_statements_summary_by_digest（只留本轮 SQL 统计）"
  echo "[dry-run] 1) 停旧 8086 / jstat"
  [ "$BUILD" = 1 ] && echo "[dry-run] 2) mvn -q -o -DskipTests package (in $SRC, JAVA_HOME=jdk1.8.0_261)"
  echo "[dry-run] 3) mysql < $SEED ; 校验 purchase_order=$EXPECT"
  echo "[dry-run] 4) 起 8086 (DB_NAME=transport_perf, mapper=info, safepoint=$SAFEPOINT, log -> $OUT/service_$TAG.log)"
  echo "[dry-run] 5) 冒烟: POST /api/login ; GET /purchase/page total=$EXPECT"
  [ "$MONITOR" = 1 ] && echo "[dry-run] 6) 监控: jstat -gcutil 5s, jstat -gc 30s, mysql(sha) loop 5s, JMeter jstat -gcutil 5s"
  for t in $(echo "$THREADS" | tr ',' ' '); do
    echo "[dry-run] 7) jmeter -n -t plan/S2_mixed.jmx -l out/${TAG}_${t}.jtl -e -o out/${TAG}_${t} -Jthreads=$t -Jramp=$RAMP -Jduration=$DUR -Jthink=$THINK -JmaxPage=$MAXPAGE"
  done
  echo "[dry-run] 8) digest -> $EVI/digest_${TAG}.txt ; summarize.py --tag $TAG --threads $THREADS --warmup $WARMUP"
  echo "[dry-run] 9) cleanup (stop monitors; stop 8086=$([ "$KEEP" = 1 ] && echo no || echo yes))"
  exit 0
fi

# ---------- preflight ----------
# 全局 JAVA_TOOL_OPTIONS 会污染 jmeter.bat 的 java -version 解析（perf01c 失败根因），统一清掉
if [ -n "${JAVA_TOOL_OPTIONS:-}" ]; then
  log "清除外部 JAVA_TOOL_OPTIONS=${JAVA_TOOL_OPTIONS}（避免干扰 JMeter 启动）"
fi
unset JAVA_TOOL_OPTIONS

[ -x "$JAVA" ] || die "java not found: $JAVA"
[ -x "$JPS" ] || die "jps not found: $JPS"
[ -x "$JSTAT" ] || die "jstat not found: $JSTAT"
[ -x "$MYSQL" ] || die "mysql client not found: $MYSQL"
[ -f "$JMETER" ] || die "jmeter.bat not found: $JMETER"
[ -x "$PY" ] || die "python not found: $PY"
[ -f "$PERF/plan/S2_mixed.jmx" ] || die "missing plan/S2_mixed.jmx"
[ -f "$PERF/$SEED" ] || die "missing $SEED"
[ -f "$ROOT/01-api-automation/config/config.py" ] || die "missing config.py (for DEMO_PASSWORD)"

PW="$(grep -m1 '^spring.datasource.password=' "$SRC/config/application.properties" | cut -d= -f2- | tr -d '\r')"
export MYSQL_PWD="$PW"
"$MYSQL" -h127.0.0.1 -uroot -N -B -e "SELECT 1" >/dev/null 2>&1 \
  || die "MySQL 不可用：请先用管理员 PowerShell 执行 net start MySQL8（或手动起 mysqld）"

# ---------- 1) stop old ----------
# 先清 digest：否则本轮 digest 会叠上一轮累计（deep10x 曾与 scale10x 混在一起）
log "清空 performance_schema digest（本轮 SQL 统计只算本轮）"
"$MYSQL" -h127.0.0.1 -uroot -e "TRUNCATE TABLE performance_schema.events_statements_summary_by_digest" >/dev/null 2>&1 \
  || log "WARN: digest 清空失败（本轮 digest 仍会累计上一轮）"
log "停旧 8086 / jstat"
stop_service
sleep 2

# ---------- 2) optional build ----------
if [ "$BUILD" = 1 ]; then
  log "mvn package（离线）"
  ( cd "$SRC" && JAVA_HOME="C:/Program Files/Java/jdk1.8.0_261" "$MVN" -q -o -DskipTests package ) \
    || die "mvn package 失败（确认 8086 已停、jar 未被占用）"
fi

# ---------- 3) seed ----------
log "灌数 $SEED（rows=$ROWS，期望 $EXPECT）"
if ! "$MYSQL" --default-character-set=utf8mb4 -h127.0.0.1 -uroot transport_perf < "$PERF/$SEED" > "$OUT/seed_${TAG}.txt" 2>&1; then
  tail -5 "$OUT/seed_${TAG}.txt"; die "$SEED 失败"
fi
rows="$("$MYSQL" -N -B -h127.0.0.1 -uroot -e "SELECT COUNT(*) FROM transport_perf.purchase_order" 2>/dev/null)"
[ "$rows" = "$EXPECT" ] || die "seed 后 purchase_order=$rows，期望 $EXPECT"
log "seed OK: purchase_order=$rows"

# ---------- 4) start 8086 ----------
log "起 8086（transport_perf，mapper=info，safepoint=$SAFEPOINT）"
SAFE_OPTS=""
[ "$SAFEPOINT" = 1 ] && SAFE_OPTS="-XX:+PrintGCApplicationStoppedTime -XX:+PrintGCDateStamps"
( cd "$SRC" && DB_NAME=transport_perf "$JAVA" -Dfile.encoding=UTF-8 $SAFE_OPTS \
    -jar target/coldchain-0.0.1-SNAPSHOT.jar --server.port=8086 \
    --logging.level.com.example.coldchain.mapper=info > "$OUT/service_${TAG}.log" 2>&1 & )
SERVICE_STARTED=1
ok=0
for i in $(seq 1 90); do
  code="$(curl -s -m 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8086/index.html 2>/dev/null || true)"
  if [ "$code" = "200" ]; then ok=1; break; fi
  sleep 2
done
if [ "$ok" != "1" ]; then
  tail -20 "$OUT/service_${TAG}.log"
  die "8086 未在 180s 内就绪"
fi
JAR_PID="$(find_jar_pids | head -1)"
[ -n "$JAR_PID" ] || die "找不到 8086 jar 进程 PID"
log "8086 ready (PID=$JAR_PID)"

# ---------- 5) smoke ----------
log "冒烟（登录 + 分页 total）"
PW2="$(grep -oP 'DEMO_PASSWORD = os\.getenv\("DEMO_PASSWORD", "\K[^"]+' "$ROOT/01-api-automation/config/config.py")"
curl -s -m 5 -c "$CK" -H "Content-Type: application/json" \
  -d "{\"username\":\"admin\",\"password\":\"$PW2\"}" \
  http://127.0.0.1:8086/api/login > "$OUT/_login_${TAG}.txt"
grep -q '"code":200' "$OUT/_login_${TAG}.txt" || { cat "$OUT/_login_${TAG}.txt" | head -c 200; echo; die "登录冒烟失败"; }
PAGE="$(curl -s -m 5 -b "$CK" 'http://127.0.0.1:8086/purchase/page?page=1&size=1')"
echo "$PAGE" | tr -d ' ' | grep -q "\"total\":$EXPECT" || { echo "$PAGE" | head -c 200; echo; die "分页冒烟 total != $EXPECT"; }
rm -f "$OUT/_login_${TAG}.txt"
log "冒烟 OK"

# ---------- 6) monitors ----------
total_dur=0
for t in $(echo "$THREADS" | tr ',' ' '); do total_dur=$((total_dur + DUR + 60)); done
loops=$(( (total_dur + 120) / 5 ))
if [ "$MONITOR" = 1 ]; then
  log "起监控（jstat gcutil 5s / jstat gc 30s / mysql 5s x $loops）"
  "$JSTAT" -gcutil "$JAR_PID" 5000 > "$OUT/jstat_${TAG}.log" 2>&1 &
  MON_PIDS="$MON_PIDS $!"
  "$JSTAT" -gc "$JAR_PID" 30000 > "$OUT/jstat_gc_${TAG}.log" 2>&1 &
  MON_PIDS="$MON_PIDS $!"
  ( for i in $(seq 1 "$loops"); do
      echo "--- $(date +%H:%M:%S)"
      "$MYSQL" -N -B -h127.0.0.1 -uroot -e "SHOW GLOBAL STATUS WHERE Variable_name IN ('Threads_connected','Threads_running','Innodb_row_lock_waits','Slow_queries','Innodb_buffer_pool_reads','Innodb_buffer_pool_read_requests','Questions');"
      sleep 5
    done > "$OUT/mysql_${TAG}.log" 2>&1 ) &
  MON_PIDS="$MON_PIDS $!"
  sleep 7
  for f in "jstat_${TAG}.log" "jstat_gc_${TAG}.log"; do
    n="$(wc -l < "$OUT/$f" 2>/dev/null || echo 0)"
    [ "$n" -ge 2 ] || log "WARN: $f 只有 $n 行（jstat 可能没启动成功）"
  done
fi

# ---------- 7) JMeter ----------
for t in $(echo "$THREADS" | tr ',' ' '); do
  rm -rf "$OUT/${TAG}_${t}" "$OUT/${TAG}_${t}.jtl" 2>/dev/null || true
  rm -f "$OUT/jmeter_gcutil_${TAG}.log"
  if [ "$MONITOR" = 1 ]; then
    # 后台等 JMeter 进程起来后采它自己的 GC（只靠 jps 找 PID，不依赖环境变量）
    (
      jm_pid=""
      for i in $(seq 1 60); do
        jm_pid="$("$JPS" -l 2>/dev/null | awk '/ApacheJMeter|org\.apache\.jmeter/{print $1; exit}')"
        [ -n "$jm_pid" ] && break
        sleep 1
      done
      if [ -z "$jm_pid" ]; then
        echo "JMeter PID not found" > "$OUT/jmeter_gcutil_${TAG}.log"
        exit 0
      fi
      "$JSTAT" -gcutil "$jm_pid" 5000 > "$OUT/jmeter_gcutil_${TAG}.log" 2>&1 &
    ) &
  fi
  log "JMeter threads=$t duration=${DUR}s think=${THINK}ms ramp=${RAMP}s maxPage=${MAXPAGE}"
  ( cd "$PERF" && "$JMETER" -n -t plan/S2_mixed.jmx \
      -l "out/${TAG}_${t}.jtl" -e -o "out/${TAG}_${t}" \
      "-Jthreads=$t" "-Jramp=$RAMP" "-Jduration=$DUR" "-Jthink=$THINK" "-JmaxPage=$MAXPAGE" ) \
      > "$OUT/jmeter_${TAG}_${t}.out" 2>&1
  rc=$?
  echo "  rc=$rc $(grep -a 'summary =' "$OUT/jmeter_${TAG}_${t}.out" | tail -1)"
done

# ---------- 8) monitor check + stop monitors + digest ----------
if [ "$MONITOR" = 1 ]; then
  log "监控文件校验"
  for f in "jstat_${TAG}.log" "jstat_gc_${TAG}.log" "jmeter_gcutil_${TAG}.log"; do
    n="$(wc -l < "$OUT/$f" 2>/dev/null || echo 0)"
    log "  $f: $n 行"
    [ "$n" -ge 2 ] || log "WARN: $f 只有 $n 行（该监控不可用于归因）"
  done
fi
taskkill //IM jstat.exe //F >/dev/null 2>&1 || true
MON_STARTED=0
log "digest -> evidence/digest_${TAG}.txt"
"$MYSQL" --default-character-set=utf8mb4 -h127.0.0.1 -uroot transport_perf -e "
SELECT LEFT(DIGEST_TEXT,105) sql_txt, COUNT_STAR calls, ROUND(AVG_TIMER_WAIT/1e9,2) avg_ms,
       ROUND(SUM_TIMER_WAIT/1e12,1) total_s, SUM_ROWS_EXAMINED rows_examined
FROM performance_schema.events_statements_summary_by_digest
WHERE SCHEMA_NAME='transport_perf' AND DIGEST_TEXT IS NOT NULL
ORDER BY SUM_TIMER_WAIT DESC LIMIT 8;" 2>/dev/null | tee "$EVI/digest_${TAG}.txt"

# ---------- 9) summary ----------
log "汇总"
"$PY" "$PERF/summarize.py" --tag "$TAG" --threads "$THREADS" --warmup "$WARMUP" \
  | tee "$OUT/summary_${TAG}.txt"

log "完成 tag=$TAG（jtl/report 在 out/，汇总 out/summary_${TAG}.txt）"
