# -*- coding: utf-8 -*-
"""S4 测试执行准入自检（每轮执行前跑一遍，只认证据）

覆盖 9 类准入项：
  1. 数据库身份（3306 是否真库，schema 是否完整）
  2. 应用存活（8084 + 首页 200）
  3. 冒烟检查点（核心 8 项）
  4. 数据基线卫生（巡检）
  5. 账号矩阵（B 端 3 / H5 4 角色 / C 端）
  6. 用例库就绪（条数、执行记录列、执行状态）
  7. 缺陷台账起编号
  8. 版本可追溯（git 干净、tag、jar 时间）
  9. 自动化资产可收集（UI pytest collect）

用法：python 08-脚本/04-用例执行/precheck_execution.py
退出码：0 = 可以开始执行；1 = 有阻塞项（见输出 BLOCK）
"""
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

import openpyxl
import pymysql

BASE = 'http://localhost:8084'
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = sys.executable
UI_PY = r'<UI自动化仓>/.venv/Scripts/python.exe'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
REAL_DATADIR = _os.environ.get('MYSQL_DATADIR', '')  # 不配则不比对 datadir
REQUIRED_TABLES = ['customer', 'driver_message', 'purchase_order', 'transport_task', 'sys_audit_log']

ROWS = []


def item(name, ok, detail='', blocking=True):
    ROWS.append((name, ok, detail, blocking))
    tag = 'PASS' if ok else ('BLOCK' if blocking else 'WARN')
    print('[%s] %-34s %s' % (tag, name, detail))


def http(method, path, body=None, cookie=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header('Content-Type', 'application/json')
    if cookie:
        req.add_header('Cookie', cookie)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            ck = r.headers.get('Set-Cookie')
            return r.status, json.loads(r.read().decode() or '{}'), ck.split(';')[0] if ck else None
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or '{}'), None
        except Exception:
            return e.code, {}, None
    except Exception as e:
        return -1, {'error': str(e)}, None


def login(path, body):
    st, r, _ = http('POST', path, body)
    return r.get('code'), r.get('msg') or ''


# ---------------------------------------------------------------- 1 数据库
def check_db():
    try:
        conn = pymysql.connect(**DB)
    except Exception as e:
        item('数据库可连接', False, str(e)[:60])
        return
    with conn.cursor(pymysql.cursors.DictCursor) as cur:
        cur.execute('select version() v, @@datadir d')
        row = cur.fetchone()
        cur.execute("select table_name t from information_schema.tables where table_schema='transport_db'")
        tables = {x['t'] for x in cur.fetchall()}
    conn.close()
    same = (not REAL_DATADIR) or str(row['d']).rstrip('\\').lower() == REAL_DATADIR.lower()
    missing = [t for t in REQUIRED_TABLES if t not in tables]
    item('数据库是 MySQL8 真库', same, 'datadir=%s' % row['d'])
    item('关键表齐全（%d 张）' % len(tables), not missing,
         '缺: %s' % ','.join(missing) if missing else 'version=%s' % row['v'])


# ---------------------------------------------------------------- 2 应用
def check_app():
    st = -1
    try:
        with urllib.request.urlopen(BASE + '/index.html', timeout=15) as r:
            st = r.status
            r.read(1)
    except Exception as e:
        st = getattr(e, 'code', -1)
    item('应用 8084 首页可达', st == 200, 'http=%s' % st)
    st, r, _ = http('GET', '/driver/list')
    item('未登录接口返回 401 JSON', r.get('code') == 401, 'code=%s' % r.get('code'))


# ---------------------------------------------------------------- 3/4 冒烟+巡检
SCRIPT_DIRS = {
    'smoke_test.py': os.path.join('08-脚本', '04-用例执行'),
    'data_hygiene_check.py': os.path.join('08-脚本', '05-回归复验'),
}


def run_script(name, script, ok_pattern):
    path = os.path.join(ROOT, SCRIPT_DIRS.get(script, '08-脚本'), script)
    p = subprocess.run([PY, path], capture_output=True,
                       text=True, encoding='utf-8', errors='ignore', cwd=ROOT, timeout=300)
    out = (p.stdout or '') + (p.stderr or '')
    hit = re.search(ok_pattern, out)
    item(name, bool(hit) and p.returncode == 0, hit.group(0) if hit else '未匹配到通过标记')


# ---------------------------------------------------------------- 5 账号
def check_accounts():
    cases = [
        ('B端 admin', '/api/login', {'username': 'admin', 'password': _ADMIN}, 200),
        ('B端 dispatcher1', '/api/login', {'username': 'dispatcher1', 'password': _ADMIN}, 200),
        ('B端 viewer1', '/api/login', {'username': 'viewer1', 'password': _ADMIN}, 200),
        ('H5 driver1', '/m/auth/login',
         {'roleType': 'driver', 'username': 'driver1', 'password': 'driver123'}, 200),
        ('H5 supplier1', '/m/auth/login',
         {'roleType': 'supplier', 'username': 'supplier1', 'password': 'supplier123'}, 200),
        ('H5 customs(admin)', '/m/auth/login',
         {'roleType': 'customs', 'username': 'admin', 'password': _ADMIN}, 200),
        ('H5 customer(cuser)', '/m/auth/login',
         {'roleType': 'customer', 'username': 'cuser', 'password': _ADMIN}, 200),
        ('C端 cuser', '/c/login', {'username': 'cuser', 'password': _ADMIN}, 200),
    ]
    for name, path, body, want in cases:
        c, m = login(path, body)
        item('账号可用: %s' % name, c == want, 'code=%s %s' % (c, m[:20]))
    # 权限码抽样：admin 全量、dispatcher 有 biz:write、viewer 无
    st, r, ck = http('POST', '/api/login', {'username': 'admin', 'password': _ADMIN})
    st, me, _ = http('GET', '/api/me', cookie=ck)
    perms = (me.get('data') or {}).get('permissions') if isinstance(me.get('data'), dict) else None
    item('admin /api/me 返回权限码', me.get('code') == 200 and perms,
         str(perms)[:50] if perms else 'code=%s' % me.get('code'), blocking=False)


# ---------------------------------------------------------------- 6 用例库
def check_cases():
    p = os.path.join(ROOT, '03-测试用例', '用例库_654条.xlsx')
    wb = openpyxl.load_workbook(p, data_only=True)
    total = wb['总表'].max_row - 1
    hdr = [c.value for c in wb['总表'][1]]
    need = ['执行结果', '实际结果', '关联缺陷']
    item('用例库总条数 654', total == 654, '实际=%d' % total, blocking=False)
    item('总表含执行记录列', all(n in hdr for n in need), str([h for h in need if h in hdr]))
    h5 = [c.value for c in wb['H5多角色专项'][1]]
    item('H5 专项可记录执行结果', all(n in h5 for n in need), 'H5 行数=%d' % (wb['H5多角色专项'].max_row - 1))
    # 执行状态
    idx = hdr.index('执行结果') + 1
    filled = sum(1 for r in range(2, wb['总表'].max_row + 1)
                 if wb['总表'].cell(r, idx).value not in (None, ''))
    item('执行进度可读', filled <= total, '已执行=%d/%d（未执行 %d）' % (filled, total, total - filled), blocking=False)


# ---------------------------------------------------------------- 7 缺陷台账
def check_defects():
    txt = open(os.path.join(ROOT, '05-BUG闭环', '缺陷台账.md'), encoding='utf-8').read()
    nums = [int(x) for x in re.findall(r'BUG-(\d+)', txt)]
    last = max(nums) if nums else 0
    item('缺陷台账可用，新缺陷起编号', last >= 84, '台账末位 BUG-%d → 本轮从 BUG-%d 起' % (last, last + 1))


# ---------------------------------------------------------------- 8 版本
def check_version():
    def git(*a):
        try:
            return subprocess.run(['git'] + list(a), cwd=ROOT, capture_output=True, text=True,
                                  encoding='utf-8', errors='ignore').stdout.strip()
        except Exception:
            return ''
    is_repo = os.path.isdir(os.path.join(ROOT, '.git'))
    if not is_repo:
        item('代码工作区干净', False, '未纳入 git（首次提交前属正常）', blocking=False)
    else:
        dirty = git('status', '--porcelain')
        item('代码工作区干净', dirty == '', '未提交 %d 个文件' % len(dirty.splitlines()) if dirty else '')
        item('基线 tag 存在', 'baseline-V7' in git('tag'), git('tag').replace('\n', ' ')[:60], blocking=False)
    jar = os.path.join(ROOT, 'target', 'coldchain-0.0.1-SNAPSHOT.jar')
    item('可执行 jar 存在', os.path.exists(jar),
         '%.1f MB' % (os.path.getsize(jar) / 1048576) if os.path.exists(jar) else '缺 jar（用 IDEA 直接跑可忽略）',
         blocking=False)


# ---------------------------------------------------------------- 9 自动化
def check_auto():
    if not os.path.exists(UI_PY):
        item('UI 自动化可收集', False, '解释器缺失', blocking=False)
        return
    p = subprocess.run([UI_PY, '-m', 'pytest', '--collect-only', '-q'],
                       cwd=r'<UI自动化仓>', capture_output=True,
                       text=True, encoding='utf-8', errors='ignore', timeout=180)
    m = re.search(r'(\d+) tests? collected', p.stdout or '')
    item('UI 自动化可收集', bool(m), (m.group(0) if m else '收集失败'), blocking=False)
    cfg = r'<接口自动化仓>/config/config.py'
    if os.path.exists(cfg):
        c = open(cfg, encoding='utf-8').read()
        ws = re.search(r'WORKSHEET\s*=\s*(?:os\.getenv\("WORKSHEET",\s*)?"([^"]+)"', c)
        item('接口自动化配置可读', bool(ws), '当前批次=%s' % (ws.group(1) if ws else '未找到'), blocking=False)


def main():
    print('=' * 66)
    print('S4 执行准入自检  %s' % BASE)
    print('=' * 66)
    for fn in (check_db, check_app, check_version, check_cases, check_defects, check_accounts,
               lambda: run_script('冒烟检查点全通过', 'smoke_test.py', r'全部检查点：\d+/\d+ 通过'),
               lambda: run_script('数据基线卫生', 'data_hygiene_check.py', r'数据卫生全部通过'),
               check_auto):
        try:
            fn()
        except Exception as e:
            item('检查项异常 %s' % getattr(fn, '__name__', 'lambda'), False, str(e)[:70])

    blocks = [r for r in ROWS if not r[1] and r[3]]
    warns = [r for r in ROWS if not r[1] and not r[3]]
    print('-' * 66)
    print('通过 %d / %d，阻塞 %d，提示 %d' % (len(ROWS) - len(blocks) - len(warns), len(ROWS), len(blocks), len(warns)))
    if blocks:
        print('阻塞项：')
        for n, _, d, _ in blocks:
            print('  - %s | %s' % (n, d))
        print('结论：不准入，先处理阻塞项')
        return 1
    print('结论：准入通过，可以开始 S4 用例执行')
    return 0


if __name__ == '__main__':
    sys.exit(main())
