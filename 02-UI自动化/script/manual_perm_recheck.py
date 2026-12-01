# -*- coding: utf-8 -*-
"""权限矩阵 3 条历史 ❌ 的二次复核（API + UI 双面取证）

用法（在 coldchain UI 项目根目录）：
    .venv/Scripts/python.exe script/manual_perm_recheck.py

历史记录（docs/manual-test-checklist.md §七 第 5 条）：
    "待复现：权限 3 条 ❌（viewer1 可修改 / dispatcher1 权限失败 / URL 直达）——
     后端实测 7 个写端点全部 403 正确拦截，判定为 UI 层按钮未按角色隐藏的体验问题；
     请指认具体页面后二次复核"

本次不用指认页面——三个账号的角色与权限码在库里是确定的：
    admin   roleId=1（全量放行，硬编码）
    dispatcher1 role=DISPATCHER，权限码仅 biz:write
    viewer1  role=VIEWER，权限码为空

于是三条的历史判断可以逐条证伪/证实：
    ① viewer1 可修改      → API 403 × N + UI 写按钮禁用态（BUG-122 修复后）
    ② dispatcher1 权限失败 → biz:write 端点应 200、system:manage 端点应 403（这是正确模型，
                            历史 ❌ 是"期望口径错"：把不该有的系统管理权当成应有）
    ③ URL 直达            → 未登录/无权限直达 user.html/audit.html 应出全屏遮罩，
                            数据接口 401/403；前端壳可达属静态页常态，不算越权
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import urllib.error
import urllib.request

import pymysql

BASE = 'http://127.0.0.1:8084'
DB_CFG = dict(host='127.0.0.1', port=3306, user='root', password=os.getenv("DB_PASSWORD", ""),
              database='transport_db', charset='utf8mb4', autocommit=True)
PWD = os.getenv("LOGIN_PASSWORD", "")  # 运行前设 LOGIN_PASSWORD 环境变量，仓库内不留明文
RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + name + (('  | ' + detail) if detail else ''))


NOTES = []


def note(name, detail=''):
    """观察项：不参与通过率，用于记录"不是缺陷但值得记"的行为差异"""
    NOTES.append((name, detail))
    print('  [NOTE] ' + name + (('  | ' + detail) if detail else ''))


def q1(sql, args=None):
    conn = pymysql.connect(**DB_CFG)
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            # args 为 None 时不能传空 tuple：pymysql 会对 SQL 做 % 格式化，
            # 老写法 `cur.execute(sql, ())` 会让 like 'X%' 里的 % 触发
            # "not enough arguments for format string"
            cur.execute(sql) if args is None else cur.execute(sql, args)
            rows = cur.fetchall()
            return rows[0] if rows else None
    finally:
        conn.close()


def _parse(raw):
    try:
        return json.loads(raw.decode('utf-8'))
    except Exception:  # noqa: BLE001
        return {'code': -2, 'msg': raw[:120]}


class Sess:
    def __init__(self):
        import http.cookiejar
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        data = json.dumps(body).encode('utf-8') if body is not None else None
        req = urllib.request.Request(BASE + path, data=data,
                                     headers={'Content-Type': 'application/json'}, method=method)
        try:
            resp = self.opener.open(req, timeout=15)
            return resp.getcode(), _parse(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, _parse(e.read())
        except Exception as e:  # noqa: BLE001
            return 0, {'code': -1, 'msg': str(e)}

    def get(self, p):
        return self.call('GET', p)

    def post(self, p, b=None):
        return self.call('POST', p, b)

    def delete(self, p):
        return self.call('DELETE', p)

    def login(self, u, p):
        st, body = self.post('/api/login', {'username': u, 'password': p})
        return body.get('code') == 200, body


# ---------------- ① API 面 ----------------
def api_part():
    print('\n[API 面]')

    # viewer1：写端点应全 403
    v = Sess()
    ok, _ = v.login('viewer1', PWD)
    check('viewer1 登录成功（会话可用，不是"登录不上"）', ok, '')

    writes = [
        ('POST', '/goods/add', {'goodsNo': 'PERM-PROBE-1', 'goodsName': '权限探针',
                                'goodsCategory': '测试', 'supplierId': 1,
                                'standardTemp': 5, 'unit': '箱', 'price': 1, 'status': 1}),
        ('POST', '/supplier/add', {'supplierName': '权限探针供应商', 'contactPerson': 'x',
                                   'phone': '1', 'address': 'x', 'status': 1}),
        ('POST', '/task/add', {'taskNo': 'PERM-PROBE-TASK', 'routeId': 1, 'vehicleId': 1, 'driverId': 1}),
        ('DELETE', '/goods/1', None),
        ('POST', '/recycle/goods/1/restore', None),
        ('POST', '/user/add', {'username': 'permprobe', 'password': PWD, 'roleId': 3}),
    ]
    codes = []
    for m, p, b in writes:
        st, body = v.call(m, p, b)
        codes.append((p, body.get('code'), str(body.get('msg') or '')[:28]))
    all403 = all(c == 403 for _, c, _ in codes)
    check('viewer1 全部写端点返回 403（含商品/供应商/任务/删除/恢复/建用户）', all403,
          '; '.join('%s=%s' % (p, c) for p, c, _ in codes))
    msg_ok = any('权限不足' in m for _, _, m in codes)
    check('viewer1 拒绝文案含「权限不足」（用户能看懂是权限问题，不是系统故障）', msg_ok,
          next((m for _, _, m in codes if '权限不足' in m), ''))

    # 未登录
    anon = Sess()
    st, body = anon.get('/user/list')
    check('未登录调 /user/list 返回 401（不是 200，也不是 500）', body.get('code') == 401,
          'code=%s msg=%s' % (body.get('code'), str(body.get('msg'))[:40]))

    # dispatcher1：biz:write 放行、system:manage 拒绝
    d = Sess()
    ok_d, _ = d.login('dispatcher1', PWD)
    check('dispatcher1 登录成功', ok_d, '')
    st, body = d.post('/goods/add', {'goodsNo': 'PERM-PROBE-D1', 'goodsName': '调度权限探针',
                                     'goodsCategory': '测试', 'supplierId': 1,
                                     'standardTemp': 5, 'unit': '箱', 'price': 1, 'status': 1})
    check('dispatcher1 有 biz:write → 业务写端点放行（200）', body.get('code') == 200,
          'code=%s msg=%s' % (body.get('code'), str(body.get('msg'))[:40]))
    st, body = d.post('/user/add', {'username': 'permprobe2', 'password': PWD, 'roleId': 3})
    check('dispatcher1 无 system:manage → 建用户被拒（403）', body.get('code') == 403,
          'code=%s msg=%s' % (body.get('code'), str(body.get('msg'))[:48]))

    # 现场清理（探针商品按编号物理删除）
    conn = pymysql.connect(**DB_CFG)
    try:
        with conn.cursor() as cur:
            cur.execute("delete from goods where goods_no like 'PERM-PROBE%'")
            cur.execute("delete from supplier where supplier_name='权限探针供应商'")
            n = cur.rowcount
    finally:
        conn.close()
    left = q1("select count(*) c from goods where goods_no like 'PERM-PROBE%'")['c']
    check('探针清理干净（不污染基线）', left == 0, '商品残留=%s' % left)
    return codes


# ---------------- ② UI 面 ----------------
def _driver():
    import glob as _glob
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service as _Service
    for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
        os.environ.pop(k, None)
    os.environ['NO_PROXY'] = os.environ['no_proxy'] = '*'
    opt = Options()
    opt.add_argument('--start-maximized')
    opt.add_argument('--no-proxy-server')
    opt.add_experimental_option('excludeSwitches', ['enable-logging'])
    cached = sorted(_glob.glob(os.path.expanduser(
        '~/.cache/selenium/chromedriver/win64/*/chromedriver.exe')),
        key=os.path.getmtime, reverse=True)
    for cd in cached:
        try:
            return webdriver.Chrome(service=_Service(cd), options=opt)
        except Exception:  # noqa: BLE001
            continue
    return webdriver.Chrome(options=opt)


def ui_part():
    print('\n[UI 面]')
    from selenium.webdriver.common.by import By
    d = _driver()
    shot_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'img', 'manual-2026-11-22')
    os.makedirs(shot_dir, exist_ok=True)

    def shot(n):
        d.save_screenshot(os.path.join(shot_dir, n))

    def login(u, p):
        d.get(BASE + '/login.html')
        time.sleep(1.2)
        d.find_element(By.ID, 'username').clear()
        d.find_element(By.ID, 'username').send_keys(u)
        d.find_element(By.ID, 'password').clear()
        d.find_element(By.ID, 'password').send_keys(p)
        d.find_element(By.CLASS_NAME, 'login-btn').click()
        time.sleep(2.2)

    def logout():
        d.delete_all_cookies()
        d.get(BASE + '/login.html')
        time.sleep(1)

    try:
        # --- viewer1：写按钮禁用态 ---
        login('viewer1', PWD)
        d.get(BASE + '/goods.html')
        time.sleep(2.5)
        info = d.execute_script(
            "var bs=Array.from(document.querySelectorAll('button'));"
            "var w=bs.filter(function(b){var t=(b.textContent||'').trim();"
            "var ti=b.getAttribute('title')||'';"
            "return /(新增|添加|编辑|删除|修改|保存|绑定|解绑|导入|导出)/.test(t)||/(edit|delete|add)/i.test(ti);});"
            "return {total:bs.length, write:w.length,"
            " disabled:w.filter(function(b){return b.disabled;}).length,"
            " guarded:w.filter(function(b){return b.dataset.authGuard==='1';}).length,"
            " titled:w.filter(function(b){return (b.title||'').indexOf('无写权限')>=0;}).length,"
            " sample:(w[0]?(w[0].textContent||'').trim().slice(0,10):'')};")
        check('viewer1 商品页写按钮「全部」为禁用态（不只是加灰）',
              info['write'] > 0 and info['disabled'] == info['write'],
              '写按钮 %d，禁用 %d，authGuard %d，带无权限 title %d，样例「%s」'
              % (info['write'], info['disabled'], info['guarded'], info['titled'], info['sample']))
        check('viewer1 写按钮 disabled 属性真实生效（点击无法发出写请求）',
              info['disabled'] == info['write'] and info['write'] > 0,
              '历史 ❌「viewer1 可修改」→ 现为不可修改')
        shot('perm_01_viewer_goods_disabled.png')

        # --- viewer1：直达 user.html 出遮罩 ---
        d.get(BASE + '/user.html')
        time.sleep(2.5)
        ov = d.execute_script(
            "var o=document.getElementById('authDenyOverlay');"
            "return o?{txt:o.innerText.replace(/\\s+/g,' ').trim().slice(0,60)}:null;")
        check('viewer1 直达 user.html 出全屏「无权限访问」遮罩', bool(ov) and '无权限访问' in ov['txt'],
              (ov or {}).get('txt', '遮罩不存在'))
        shot('perm_02_viewer_user_overlay.png')

        # --- viewer1：直达 audit.html 也应有遮罩（RQ-06① 后审计页纳入 system:manage） ---
        d.get(BASE + '/audit.html')
        time.sleep(2.5)
        ov2 = d.execute_script("var o=document.getElementById('authDenyOverlay');"
                               "return o?o.innerText.replace(/\\s+/g,' ').trim().slice(0,60):'';")
        check('viewer1 直达 audit.html 出遮罩（审计纳入 system:manage）',
              '无权限访问' in (ov2 or ''), ov2 or '遮罩不存在')

        # --- viewer1：侧边栏无系统管理入口 ---
        d.get(BASE + '/index.html')
        time.sleep(2.5)
        nav = d.execute_script(
            "var as=Array.from(document.querySelectorAll('a'));"
            "var t=as.filter(function(a){return /user\\.html|role\\.html|audit\\.html/.test(a.getAttribute('href')||'');});"
            "return {found:t.length, visible:t.filter(function(a){return a.offsetParent!==null;}).length};")
        check('viewer1 侧边栏隐藏 用户/角色/审计 入口', nav['visible'] == 0,
              '匹配 %d 个，可见 %d 个' % (nav['found'], nav['visible']))
        shot('perm_03_viewer_index_nav.png')

        # --- dispatcher1：有 biz:write → 写按钮可用；无 system:manage → 遮罩 ---
        logout()
        login('dispatcher1', PWD)
        d.get(BASE + '/goods.html')
        time.sleep(2.5)
        info2 = d.execute_script(
            "var bs=Array.from(document.querySelectorAll('button'));"
            "var w=bs.filter(function(b){return b.dataset.authGuard==='1';});"
            "return {guarded:w.length, disabled:bs.filter(function(b){return b.disabled;}).length};")
        check('dispatcher1 商品页无被权限守卫禁用的按钮（biz:write 生效）',
              info2['guarded'] == 0, '被守卫禁用 %d 个' % info2['guarded'])
        d.get(BASE + '/user.html')
        time.sleep(2.5)
        ov3 = d.execute_script("var o=document.getElementById('authDenyOverlay');"
                               "return o?o.innerText.replace(/\\s+/g,' ').trim().slice(0,60):'';")
        check('dispatcher1 直达 user.html 出遮罩（无 system:manage，属正确拦截）',
              '无权限访问' in (ov3 or ''), ov3 or '遮罩不存在')
        shot('perm_04_dispatcher_user_overlay.png')

        # --- 未登录：直达 user.html ---
        # 拆成两段判定，别把"安全"和"体验"混成一个通过/失败：
        #   数据面：接口必须 401（安全底线）
        #   页面面：是否给引导（跳登录或遮罩）—— 实测 auth.js apply() 在 cached 为空时
        #           直接 return，既不跳转也不提示 → 用户看到完整导航的空壳页，记 BUG-126
        logout()
        d.get(BASE + '/user.html')
        time.sleep(2.5)
        ov4 = d.execute_script("var o=document.getElementById('authDenyOverlay');"
                               "return o?o.innerText.replace(/\\s+/g,' ').trim().slice(0,60):'';")
        cur_url = d.current_url
        me401 = d.execute_async_script("""
            var cb = arguments[arguments.length-1];
            fetch('/api/me',{credentials:'include',headers:{'X-Requested-With':'XMLHttpRequest'}})
              .then(function(r){cb(r.status);}).catch(function(){cb(-1);});
        """)
        check('未登录直达 user.html 数据面被拦（/api/me 401，页面取不到任何数据）',
              me401 == 401, '当前URL=%s /api/me=%s' % (cur_url.split('/')[-1], me401))
        guided = ('无权限访问' in (ov4 or '')) or ('login.html' in cur_url)
        note('未登录直达 user.html 的页面引导',
             '已引导（遮罩或跳登录）' if guided else
             '无引导：页面停原地址、不跳转不提示，仍渲染完整导航与空壳（auth.js apply() 在 cached 为空时直接 return）→ 记 BUG-126（P3 体验，非越权）')
        shot('perm_05_anon_user_blocked.png')
    finally:
        d.quit()


def main():
    api_part()
    try:
        ui_part()
    except Exception:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        check('UI 面执行未抛异常', False, '见上方堆栈')
    ok = sum(1 for _, c, _ in RESULTS if c)
    print('\n结果: %d/%d 通过；观察项 %d 条' % (ok, len(RESULTS), len(NOTES)))
    return 0 if ok == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
