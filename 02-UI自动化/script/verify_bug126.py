# -*- coding: utf-8 -*-
"""BUG-126 复验：未登录/会话失效直达后台页必须回登录页，不能渲染空壳

用法（在 coldchain UI 项目根目录，需 8084 应用已启动）：
    .venv/Scripts/python.exe script/verify_bug126.py

背景：
    auth.js 的 apply() 首行 `if (!cached) return;` → 会话不可用时
    hideSystemNav / blockSystemPage / disableWrites 三条守卫全部跳过。
    现象：未登录打开 user.html，地址不变、无遮罩，页面渲染完整导航 +
    可点的「新增用户」，右上角还写着「退出登录」、左下角「管理员」，
    跟已登录几乎一样，只是所有接口 401。

覆盖：
  V1 未登录直达 user.html → 落到 login.html
  V2 未登录直达 goods.html → 落到 login.html
  V3 未登录打开 login.html → 不跳（公开页不能被自己踢走）
  V4 viewer1 登录后直达 user.html → 仍出「无权限访问」遮罩（不能误跳登录页）
  V5 dispatcher1 登录后 goods.html → 写按钮不被守卫禁用（正常账号不能被误伤）
  V6 未登录时 /api/me 返回 401（前端跳转的前提，接口口径不能变）
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import glob
import json
import os
import urllib.error
import urllib.request

BASE = 'http://127.0.0.1:8084'
PWD = os.getenv("LOGIN_PASSWORD", "")  # 运行前设 LOGIN_PASSWORD 环境变量，仓库内不留明文
RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + name + (('  | ' + detail) if detail else ''))


def _driver():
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
    cached = sorted(glob.glob(os.path.expanduser(
        '~/.cache/selenium/chromedriver/win64/*/chromedriver.exe')),
        key=os.path.getmtime, reverse=True)
    for cd in cached:
        try:
            return webdriver.Chrome(service=_Service(cd), options=opt)
        except Exception:  # noqa: BLE001
            continue
    return webdriver.Chrome(options=opt)


def main():
    from selenium.webdriver.common.by import By

    shot_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'img', 'bug126')
    os.makedirs(shot_dir, exist_ok=True)
    d = _driver()

    def shot(n):
        d.save_screenshot(os.path.join(shot_dir, n))

    def login(u, p=PWD):
        d.get(BASE + '/login.html')
        time.sleep(1.2)
        d.find_element(By.ID, 'username').clear()
        d.find_element(By.ID, 'username').send_keys(u)
        d.find_element(By.ID, 'password').clear()
        d.find_element(By.ID, 'password').send_keys(p)
        d.find_element(By.CLASS_NAME, 'login-btn').click()
        time.sleep(2.2)

    def page_name():
        return d.current_url.split('/')[-1].split('?')[0]

    try:
        # V6：先确认接口口径没变（前端跳转的前提）
        d.delete_all_cookies()
        d.get(BASE + '/login.html')
        time.sleep(0.8)
        st = d.execute_async_script("""
            var cb = arguments[arguments.length-1];
            fetch('/api/me',{credentials:'include',headers:{'X-Requested-With':'XMLHttpRequest'}})
              .then(function(r){cb(r.status);}).catch(function(){cb(-1);});
        """)
        check('V6 未登录 /api/me 仍返回 401（接口口径未变，只改前端行为）', st == 401,
              'status=%s' % st)

        # V1：未登录直达 user.html → 登录页
        d.get(BASE + '/user.html')
        time.sleep(2.5)
        check('V1 未登录直达 user.html 被送回 login.html', page_name() == 'login.html',
              '落到 %s' % page_name())
        shot('bug126_01_anon_user_redirect.png')

        # V2：未登录直达 goods.html → 登录页
        d.get(BASE + '/goods.html')
        time.sleep(2.5)
        check('V2 未登录直达 goods.html 被送回 login.html', page_name() == 'login.html',
              '落到 %s' % page_name())

        # V3：公开页不能被自己踢走
        d.get(BASE + '/login.html')
        time.sleep(2.0)
        on_login = page_name() == 'login.html' and d.find_element(By.ID, 'username').is_displayed()
        check('V3 未登录打开 login.html 不跳走（公开页白名单生效）', on_login,
              '落到 %s，账号框可见=%s' % (page_name(), on_login))

        # V4：已登录但无权限 → 仍出遮罩，不能误跳登录页
        login('viewer1')
        d.get(BASE + '/user.html')
        time.sleep(2.5)
        ov = d.execute_script("var o=document.getElementById('authDenyOverlay');"
                              "return o?o.innerText.replace(/\\s+/g,' ').trim().slice(0,40):'';")
        check('V4 viewer1 直达 user.html 仍出遮罩且未被误跳（已登录≠未登录）',
              page_name() == 'user.html' and '无权限访问' in (ov or ''),
              '落到 %s 遮罩=%s' % (page_name(), ov or '无'))
        shot('bug126_02_viewer_overlay_kept.png')

        # V5：有 biz:write 的账号不能被误伤
        d.delete_all_cookies()
        login('dispatcher1')
        d.get(BASE + '/goods.html')
        time.sleep(2.5)
        guarded = d.execute_script(
            "return Array.from(document.querySelectorAll('button'))"
            ".filter(function(b){return b.dataset.authGuard==='1';}).length;")
        check('V5 dispatcher1 商品页仍无被守卫禁用的按钮（正常账号不误伤）',
              page_name() == 'goods.html' and guarded == 0,
              '落到 %s 被禁用 %d 个' % (page_name(), guarded))
    finally:
        d.quit()

    ok = sum(1 for _, c, _ in RESULTS if c)
    print('\n结果: %d/%d 通过' % (ok, len(RESULTS)))
    return 0 if ok == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
