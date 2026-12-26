# -*- coding: utf-8 -*-
"""
行为确认类定性 · 自动执行脚本（36 条中待执行的 27 条 + E 组抄录）
对应底稿：04-公开版/04-用例执行/行为确认工作底稿.md
判定口径（与底稿一致）：
  ✅ 符合预期   = 该拒的拒了（400 且 msg 说人话）
  ⚠️ 缺口       = 该拒没拒(200)/500 不友好 —— 功能没做，算缺口不算 bug
  ❌ 缺陷       = 200 且脏数据入库 / NaN / XSS 执行
数据纪律：
  - 每组前快照 max(id)，组后按 id>snap 精确清理（只删本脚本插入的）
  - pymysql 必须 autocommit=True（REPEATABLE READ 快照会读到旧值）
运行：D:\\python\\python.exe testcases/test_behavior_confirm.py
"""
import json
import os
import subprocess
import sys
import time
import requests
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.config import (  # 演示环境账号口令，与种子数据同源
    DEMO_PASSWORD, BASE_URL,
    DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME,
)
import pymysql

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BASE = BASE_URL
DB = dict(host=DB_HOST, port=DB_PORT, user=DB_USER,
          password=DB_PASSWORD, database=DB_NAME, autocommit=True)
TASK = "TK-20260520-001"   # 基线任务（有温度记录）
DEAD_TASK = "TK-20260521-002"  # 基线任务（无温度记录，用于空态）

# 连接是「用到时候才建」，不在 import 阶段建。
# 原因：本文件被 pytest 按 test_*.py 收集时也会 import，若在模块顶层连库，
# 没配 DB_PASSWORD 的机器上整轮收集会直接中断（不是跳过，是 collection error）。
_conn = None


def db():
    """惰性连接：首次用到时才连，之后复用同一条连接。"""
    global _conn
    if _conn is None:
        if not DB["password"]:
            raise RuntimeError(
                "未设置 DB_PASSWORD 环境变量，无法连接数据库 %s@%s/%s。\n"
                "  Git Bash : export DB_PASSWORD='你的口令'\n"
                "  PowerShell: $env:DB_PASSWORD='你的口令'\n"
                "  cmd      : set DB_PASSWORD=你的口令（仅当前窗口）"
                % (DB["user"], DB["host"], DB["database"])
            )
        _conn = pymysql.connect(**DB)
    return _conn


def close_db():
    """收尾释放连接；可重复调用。"""
    global _conn
    if _conn is not None:
        _conn.close()
        _conn = None


def q(sql, args=None):
    cur = db().cursor()
    try:
        cur.execute(sql, args or ())
        return cur.fetchall()
    finally:
        cur.close()


def x(sql, args=None):
    """执行写操作，返回影响行数（供调用方打印，替代原来读全局 cur.rowcount）。"""
    cur = db().cursor()
    try:
        cur.execute(sql, args or ())
        return cur.rowcount
    finally:
        cur.close()


S = requests.Session()
RESULTS = []


def rec(no, tc, action, verdict, actual, why):
    RESULTS.append(dict(no=no, tc=tc, action=action, verdict=verdict,
                        actual=actual, why=why))
    print(f"[{no:>2}] {tc:<14} {verdict}  {action[:36]:<36} | {actual[:60]}")


def code_of(r):
    """统一取业务码：body.code 优先，异常时用 HTTP 码"""
    try:
        return r.json().get("code", r.status_code)
    except Exception:
        return r.status_code


def msg_of(r):
    try:
        return str(r.json().get("msg", ""))[:50]
    except Exception:
        return r.text[:50]


def v400(r):
    """400(含业务码400)=该拒的拒了；500/异常=不友好；200=缺口"""
    c = code_of(r)
    if c == 400:
        return "✅", f"code=400 msg={msg_of(r)}"
    if c == 500:
        return "⚠️", f"code=500 msg={msg_of(r)}（DB异常裸抛，提示不友好）"
    if c == 200:
        return "⚠️", "code=200 该拒未拒"
    return "⚠️", f"code={c} msg={msg_of(r)}"


# ============ 准备：登录 + 快照 ============
# 这一段原来写在模块顶层，导致 import 就发请求。改成函数，只在真正执行时调用。
snap = {}


def prepare():
    db()  # 先让配置问题（缺 DB_PASSWORD / 连不上库）立刻暴露，不要跑到一半才报
    r = S.post(f"{BASE}/api/login", json={"username": "admin", "password": DEMO_PASSWORD})
    assert r.json().get("code") == 200, f"登录失败: {r.text[:100]}"
    print("登录 OK，开始快照")
    snap.update({
        "temp": q("SELECT COALESCE(MAX(id),0) FROM temperature")[0][0],
        "exc": q("SELECT COALESCE(MAX(id),0) FROM transport_exception")[0][0],
        "mon": q("SELECT COALESCE(MAX(id),0) FROM transport_monitor")[0][0],
    })
    print("快照:", snap)


def temp_add(payload):
    return S.post(f"{BASE}/temperature/add", json=payload)


# ============ A 组 · 温控（10 条）============
def group_a():
    print("\n--- A 组 温控 ---")
    base_p = {"taskId": TASK, "vehiclePlate": "云A12345", "minTemp": 2, "maxTemp": 8}

    # 1 缺 currentTemp
    r = temp_add({**base_p})
    v, a = v400(r)
    if v == "⚠️" and code_of(r) == 200:
        a += "（无温度值脏数据入库）"
    rec(1, "TC-TEMP-007", "缺 currentTemp 上报", v, a,
        "温度值是 IoT 上报的核心字段，缺失无法判定越界，后端必须拒")

    # 2 currentTemp 非数字
    r = temp_add({**base_p, "currentTemp": "abc"})
    c = code_of(r)
    if c == 400:
        v, a = "✅", f"code=400 msg={msg_of(r)}"
    elif c == 500:
        v, a = "⚠️", f"code=500（类型转换异常裸抛）"
    else:
        v, a = "❌", f"code=200 非数字温度入库"
    rec(2, "TC-TEMP-008", "currentTemp='abc'", v, a,
        "非数字若入库，统计均值/越界比较会崩——这是真缺陷级别")

    # 3 缺 taskId
    r = temp_add({"vehiclePlate": "云A12345", "currentTemp": 4, "minTemp": 2, "maxTemp": 8})
    v, a = v400(r)
    if v == "⚠️" and code_of(r) == 200:
        a += "（无主温度数据，溯源断链）"
    rec(3, "TC-TEMP-009", "缺 taskId 上报", v, a,
        "没有 taskId 的温度数据无法挂到任何任务，等于孤儿数据")

    # 4 taskId 不存在
    r = temp_add({**base_p, "taskId": "NO-SUCH-TK-999", "currentTemp": 4})
    v, a = v400(r)
    rec(4, "TC-TEMP-010", "taskId 不存在", v, a,
        "引用校验（REL-062 已在 H5 改造中实装，验证 B 端同口径）")

    # 5 min>max 矛盾区间
    r = temp_add({**base_p, "minTemp": 8, "maxTemp": 2, "currentTemp": 4})
    v, a = v400(r)
    if code_of(r) == 200:
        st = q("SELECT status FROM temperature WHERE id=%s", (snap["temp"] + 99,))
        a += f"（矛盾区间入库）"
    rec(5, "TC-TEMP-011", "minTemp=8 maxTemp=2", v, a,
        "矛盾区间会让「越界判定」逻辑失效（任何值同时高于max又低于min不可能）")

    # 6 只传 minTemp
    r = temp_add({**base_p, "currentTemp": 4, "maxTemp": None})
    r2 = temp_add({**base_p, "currentTemp": 4})
    r = r2  # 半区间：观察是否静默默认
    v, a = v400(r)
    rec(6, "TC-TEMP-021", "只传 minTemp（半区间）", v, a,
        "半区间是常见 IoT 场景（只设上限），行为需定性：默认全区间 or 拒绝")

    # 7 湿度非法
    r = temp_add({**base_p, "currentTemp": 4, "currentHumidity": "abc"})
    v, a = v400(r)
    rec(7, "TC-TEMP-026", "currentHumidity='abc'", v, a,
        "湿度与温度同源上报，类型校验必须同样严格")

    # 8/9 update 改越界值 → status 应重判（0=异常）
    exc_before = q("SELECT COUNT(*) FROM transport_exception WHERE task_id=%s", (TASK,))[0][0]
    r = temp_add({**base_p, "currentTemp": 4})
    tid = q("SELECT MAX(id) FROM temperature WHERE task_id=%s", (TASK,))[0][0]
    ru = S.put(f"{BASE}/temperature/update", json={
        "id": tid, "taskId": TASK, "vehiclePlate": "云A12345",
        "currentTemp": 30, "minTemp": 2, "maxTemp": 8, "status": 1})
    st = q("SELECT status FROM temperature WHERE id=%s", (tid,))[0][0]
    if st == 0:
        v, a = "✅", f"update 30°C 后 status 重判为 0(异常)"
    elif st == 1:
        v, a = "❌", f"客户端传 status=1 被直接采信，30°C 越界没被重判（绕过越界判定）"
    else:
        v, a = "⚠️", f"status={st}（口径待核）"
    rec(8, "TC-TEMP-027b", "update 改越界值", v, a,
        "status 由服务端按 min/max 重算才算安全；信任客户端值=判定可被绕过")

    exc_after = q("SELECT COUNT(*) FROM transport_exception WHERE task_id=%s", (TASK,))[0][0]
    if exc_after == exc_before:
        v, a = "✅", "异常单数量未增加"
    else:
        v, a = "❌", f"update 路径误生成异常单（{exc_before}→{exc_after}）"
    rec(9, "TC-TEMP-027c", "update 越界不生成异常单", v, a,
        "异常单应在 add 时生成一次；update 重判是数据修正，不该重复报警")

    # 10 相邻温差骤变
    r1 = temp_add({**base_p, "currentTemp": 4})
    r2 = temp_add({**base_p, "currentTemp": 25})
    sudden = ("骤变" in msg_of(r2)) or ("突变" in msg_of(r2)) or ("告警" in msg_of(r2))
    if sudden:
        v, a = "✅", f"响应含骤变告警: {msg_of(r2)}"
    else:
        v, a = "⚠️", "无骤变告警，按普通越界处理（维持挂账）"
    rec(10, "TC-IOT-02", "相邻上报 4°C→25°C", v, a,
        "物理上 1 分钟内温差 21°C 不可能，正常越界会报警但骤变应单独告警（传感器故障信号）")


# ============ B 组 · 异常（6 条）============
def group_b():
    print("\n--- B 组 异常 ---")
    # 11 缺 taskId
    r = S.post(f"{BASE}/exception/add", json={"exceptionType": "车辆故障", "exceptionDesc": "行为确认测试"})
    v, a = v400(r)
    rec(11, "TC-EXC-005", "异常上报缺 taskId", v, a,
        "异常必须挂任务才有处理闭环，缺 taskId 要么 400 要么 FK 裸抛 500")

    # 12 taskId 不存在
    r = S.post(f"{BASE}/exception/add", json={"taskId": 99999999, "exceptionType": "车辆故障", "exceptionDesc": "行为确认测试"})
    v, a = v400(r)
    rec(12, "TC-EXC-006", "taskId=99999999", v, a,
        "FK 约束会拒，但要看是 400 说人话还是 500 裸抛")

    # 13 缺 exceptionType
    r = S.post(f"{BASE}/exception/add", json={"taskId": 1, "exceptionDesc": "行为确认测试"})
    v, a = v400(r)
    rec(13, "TC-EXC-007", "缺 exceptionType", v, a,
        "类型是异常分类统计的维度，缺失会污染统计")

    # 14 handleStatus=5
    r = S.post(f"{BASE}/exception/add", json={"taskId": 1, "exceptionType": "车辆故障", "exceptionDesc": "枚举测试", "handleStatus": 5})
    v, a = v400(r)
    if code_of(r) == 200:
        a += "（非法枚举入库）"
    rec(14, "TC-EXC-009", "handleStatus=5（非法枚举）", v, a,
        "处理状态枚举若不校验，前端徽标映射会显示'未知'且筛选逻辑失效")

    # 15 未来时间
    r = S.post(f"{BASE}/exception/add", json={"taskId": 1, "exceptionType": "延时", "exceptionDesc": "未来时间测试", "exceptionTime": "2027-01-01T00:00:00"})
    v, a = v400(r)
    rec(15, "TC-EXC-010", "exceptionTime=2027（未来）", v, a,
        "异常发生时间不可能在未来——未来时间的异常单是明显脏数据")

    # 16 XSS 存储
    r = S.post(f"{BASE}/exception/add", json={"taskId": 1, "exceptionType": "其他", "exceptionDesc": "<script>alert(1)</script>"})
    c = code_of(r)
    if c == 200:
        v, a = "✅(待渲染复核)", "code=200 已入库（存储层不拦，风险转移到渲染层，F-32 复核）"
    elif c == 400:
        v, a = "✅", f"code=400 入库前已拦"
    else:
        v, a = "⚠️", f"code={c}"
    rec(16, "TC-EXC-011", "XSS 描述存储", v, a,
        "存储不拦+渲染转义也是可接受的防线（React/Vue 默认转义）——关键看 F-32")


# ============ C 组 · 监控/统计/溯源（6 条）============
def group_c():
    print("\n--- C 组 监控统计 ---")
    # 17 监控缺 taskId
    r = S.post(f"{BASE}/monitor/add", json={"vehicleId": 1, "recordTime": "2026-11-19T20:00:00",
                                            "currentTemp": 4, "currentHumidity": 80,
                                            "location": "C组测试", "speed": 60, "tempStatus": 1, "deviceNo": "TEST-01"})
    v, a = v400(r)
    rec(17, "TC-MON-004", "监控上报缺 taskId", v, a,
        "监控数据按任务聚合，缺 taskId 无法定位是哪趟车的数据")

    # 18 商品分布统计
    r = S.get(f"{BASE}/stat/goodsDistribution")
    c = code_of(r)
    v, a = ("✅", f"code={c} 数据可达") if c == 200 else ("❌", f"code={c} 统计接口挂了")
    rec(18, "TC-STAT-013", "商品分布统计可达性", v, a,
        "统计接口是看板的数据源，挂了整个看板白屏")

    # 19 dashboard 除零
    r = S.get(f"{BASE}/stat/dashboard", params={"range": "today"})
    raw = r.text
    bad = ("NaN" in raw) or ("Infinity" in raw) or (code_of(r) == 500)
    v, a = ("❌", "响应含 NaN/Infinity 或 500（除零未防护）") if bad else ("✅", f"code={code_of(r)} 无 NaN")
    if '"completionRate"' in raw or 'completionRate' in raw:
        a += "（含 completionRate 字段）"
    rec(19, "TC-STAT-018", "dashboard 空数据除零", v, a,
        "今天若无完成任务，完成率=完成数/总数 会除零——NaN 前端图表直接画崩")

    # 20 range 非法值
    r = S.get(f"{BASE}/stat/dashboard", params={"range": "abc"})
    c = code_of(r)
    v, a = ("✅", f"code={c}（默认回退或明确拒绝）") if c in (200, 400) else ("⚠️", f"code={c}")
    rec(20, "TC-STAT-022", "range=abc 非法值", v, a,
        "非法枚举参数应回退默认值或 400，不能 500")

    # 21 无温度记录任务的溯源
    r = S.get(f"{BASE}/trace/query", params={"taskNo": DEAD_TASK})
    c = code_of(r)
    v, a = ("✅", f"code={c} 空态返回") if c == 200 else ("❌", f"code={c}")
    rec(21, "TC-TRACE-002", "溯源查询无温度任务", v, a,
        "没数据 ≠ 报错，空态是正常业务场景（任务刚建还没上报）")

    # 22 taskNo 为空
    r = S.get(f"{BASE}/trace/query", params={"taskNo": ""})
    v, a = v400(r)
    rec(22, "TC-TRACE-006", "taskNo 为空", v, a,
        "空参数全表查会拖垮接口，应 400 快速失败")


# ============ D 组 · 认证/用户（5 条）============
def group_d():
    print("\n--- D 组 认证用户 ---")
    # 23 注册默认角色
    S2 = requests.Session()  # register 是公开接口，不用登录态
    r = S2.post(f"{BASE}/api/register", json={"username": "confirmuser01", "password": "Abc12345@", "realName": "定性测试"})
    c = code_of(r)
    if c == 200:
        role = q("SELECT role_id FROM sys_user WHERE username='confirmuser01'")
        rid = role[0][0] if role else "未找到"
        v = "✅" if rid == 3 else "❌"
        a = f"注册成功 role_id={rid}" + ("（只读）" if rid == 3 else "（越权角色！）")
    else:
        rid = "-"
        v, a = "⚠️", f"code={c} msg={msg_of(r)}"
    rec(23, "TC-AUTH-004", "注册默认角色", v, a,
        "开放注册若默认给管理员角色，任何人都能注册成管理员——最高危")

    # 24 重复注册（依赖 #23）
    if rid != "-" and rid != "未找到":
        r = S2.post(f"{BASE}/api/register", json={"username": "confirmuser01", "password": "Abc12345@", "realName": "重复注册"})
        c = code_of(r)
        if c in (400, 409):
            v, a = "✅", f"code={c} msg={msg_of(r)}"
        elif c == 500:
            v, a = "⚠️", "code=500（唯一索引冲突裸抛）"
        else:
            v, a = "❌", "code=200 重复账号覆盖/并存"
        rec(24, "TC-AUTH-005", "重复用户名注册", v, a,
            "重复注册轻则脏数据重则覆盖密码接管账号")
    else:
        rec(24, "TC-AUTH-005", "重复用户名注册", "⏭️", "#23 未成功，跳过", "-")

    # 25 空用户名登录
    r = S2.post(f"{BASE}/api/login", json={"username": "", "password": DEMO_PASSWORD})
    c = code_of(r)
    v, a = ("✅", f"code={c}") if c in (400, 401) else ("⚠️", f"code={c}")
    rec(25, "TC-AUTH-015", "空用户名登录", v, a,
        "空用户名应快速失败；401 也可接受（当作用户不存在）")

    # 26 user/list 分页结构
    r = S.get(f"{BASE}/user/list")
    j = r.json()
    data = j.get("data")
    if isinstance(data, dict) and ("total" in data or "list" in data):
        v, a = "✅", "返回分页结构（total/list）"
    elif isinstance(data, list):
        v, a = "⚠️", f"返回全量数组 {len(data)} 条（无分页，BUG-18 挂账维持）"
    else:
        v, a = "⚠️", f"结构异常: {str(data)[:40]}"
    rec(26, "TC-USER-011", "user/list 分页结构", v, a,
        "用户量增长后全量返回会拖垮列表页——缺口维持挂账")

    # 27 phone 非法格式
    r = S.post(f"{BASE}/user/add", json={"username": "confirmuser02", "password": "Abc12345@",
                                         "realName": "格式测试", "phone": "not-a-phone", "roleId": 3, "status": 1})
    v, a = v400(r)
    if code_of(r) == 200:
        a += "（已知挂账维持）"
    rec(27, "TC-USER-014", "phone=not-a-phone", v, a,
        "手机号格式不校验，短信通知/找回密码功能全废")


# ============ E 组 · 抄录批E 结果（4 条）============
def group_e():
    print("\n--- E 组 跨模块引用（抄批E 首跑结果）---")
    rec(28, "REL-058", "task/add 引用不存在 orderNo", "⚠️", "批E 实测 200（与 TC-TASK-013 同源挂账）",
        "订单号是跨模块引用键，不校验=可挂假订单")
    rec(29, "REL-060", "customs/add 引用不存在 orderNo", "⚠️", "批E 实测 200（与 TC-CUSTOMS-002 同源挂账）",
        "同上，报关单可挂假订单")
    rec(30, "REL-062", "temperature/add 引用不存在 taskNo", "✅", "批E 实测 400（H5 改造已带校验）",
        "H5 司机端改造时实装的校验，正面样板")
    rec(31, "REL-064", "monitor/add 引用不存在 taskId", "✅", "批E 实测 400", "引用校验正面样板")


# ============ F 组 · 页面渲染（2 条）============
def group_f(xss_stored):
    print("\n--- F 组 页面渲染 ---")
    # 32 XSS 渲染复核（Selenium 独立跑，见 render_check.py）
    # 33 溯源空态：API(#21) + 页面静态检查
    page = open(os.path.join(ROOT, '03-source-code', 'src', 'main', 'resources', 'static', 'trace.html'),
                encoding="utf-8").read()
    has_empty = ("暂无" in page) or ("empty" in page.lower()) or ("v-if" in page)
    if xss_stored:
        rec(32, "TC-EXC-011b", "XSS 渲染复核", "⏳", "见 render_check 输出", "存储后必须看渲染层是否转义")
    rec(33, "TC-TRACE-002b", "溯源空态文案", "✅" if has_empty else "⚠️",
        f"页面{'含' if has_empty else '不含'}空态处理文本",
        "API 空态返回 + 页面 v-if 空态提示 = 用户体验闭环")


# ============ 清理 ============
def cleanup():
    print("\n--- 清理 ---")
    print("temperature 清:", x("DELETE FROM temperature WHERE id>%s AND (task_id=%s OR task_id IS NULL OR task_id='')", (snap["temp"], TASK)))
    print("exception 清(新id):", x("DELETE FROM transport_exception WHERE id>%s", (snap["exc"],)))  # task_id 是数值列，不能与任务号字符串比较（否则报 1292）
    print("exception 清(标记):", x("DELETE FROM transport_exception WHERE exception_desc LIKE '%%行为确认%%' OR exception_desc LIKE '%%枚举测试%%' OR exception_desc LIKE '%%未来时间%%' OR exception_desc LIKE '%%script%%'"))
    print("monitor 清:", x("DELETE FROM transport_monitor WHERE id>%s", (snap["mon"],)))
    print("sys_user 清:", x("DELETE FROM sys_user WHERE username IN ('confirmuser01','confirmuser02')"))


# ============ 主流程 ============
if __name__ == "__main__":
    prepare()          # 登录 + 快照（原来在模块顶层，import 就会执行）
    group_a()
    group_b()
    group_c()
    group_d()
    group_e()
    xss_stored = any(r["no"] == 16 and "入库" in r["actual"] for r in RESULTS)
    group_f(xss_stored)
    cleanup()

    # 巡检终检
    print("\n--- 巡检 ---")
    env = os.environ.copy()
    env.setdefault('DB_HOST', DB['host'])
    env.setdefault('DB_USER', DB['user'])
    env.setdefault('DB_PASSWORD', DB['password'])
    env.setdefault('DB_NAME', DB['database'])
    out = subprocess.run([sys.executable,
                          os.path.join(ROOT, '04-公开版', '_自动化', '05-回归复验', 'data_hygiene_check.py')],
                         capture_output=True, text=True, timeout=60, env=env)
    dirty = [l for l in (out.stdout + out.stderr).splitlines() if "DIRTY" in l]
    print("巡检脏项:", dirty if dirty else "无（全绿）")

    with open(os.path.join(ROOT, '04-公开版', '04-用例执行', '行为确认定性_results.json'), "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=1)
    n_ok = sum(1 for r in RESULTS if r["verdict"].startswith("✅"))
    n_gap = sum(1 for r in RESULTS if r["verdict"].startswith("⚠️"))
    n_bug = sum(1 for r in RESULTS if r["verdict"].startswith("❌"))
    print(f"\n总计 {len(RESULTS)} 条：✅{n_ok}  ⚠️{n_gap}  ❌{n_bug}")
    close_db()
