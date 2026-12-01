# -*- coding: utf-8 -*-
"""全链路截图版 E2E（2026-11-22 用户指令：每步截图供人工判定）

场景① 不通关：H5 详情无收货按钮 + 后台任务仍在途（门禁拦截后的页面表现）
场景③ 通关放行：链路走通到 H5「确认收货」→ 已签收 → 溯源
附加：notice.html 告警通知页观感（BUG-141 三测）

产物：img/chain-20261122/S*.png + order_no.txt（供精确清理）
用法：python script/chain_shot_20261122.py
"""
import glob
import json
import os
import sys
import time
import urllib.request
import urllib.error
import http.cookiejar

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from config import LOGIN_USERNAME, LOGIN_PASSWORD

BASE = 'http://localhost:8084'
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'img', 'chain-20261122')
os.makedirs(OUT, exist_ok=True)

TAG = 'MNSHOT'


def api_session():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def call(opener, method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={'Content-Type': 'application/json'})
    try:
        return json.loads(opener.open(req, timeout=20).read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {'code': e.code, 'msg': 'HTTP %s' % e.code}


def make_driver(w, h):
    opt = Options()
    opt.add_argument('--headless=new')
    opt.add_argument('--disable-gpu')
    opt.add_argument('--window-size=%d,%d' % (w, h))
    opt.add_argument('--no-proxy-server')
    opt.add_experimental_option('excludeSwitches', ['enable-logging'])
    cached = sorted(glob.glob(os.path.expanduser('~/.cache/selenium/chromedriver/win64/*/chromedriver.exe')),
                    key=os.path.getmtime, reverse=True)
    for cd in cached:
        try:
            return webdriver.Chrome(service=Service(cd), options=opt)
        except Exception:
            continue
    return webdriver.Chrome(options=opt)


def shot(driver, name):
    time.sleep(1.2)  # 等渲染稳定
    driver.save_screenshot(os.path.join(OUT, name + '.png'))
    print('  [截图] %s.png' % name)


def wait_text(driver, text, timeout=10):
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located((By.XPATH, '//*[contains(text(),"%s")]' % text)))
        return True
    except Exception:
        return False


def main():
    stamp = str(int(time.time()))[-6:]
    b = make_driver(1500, 900)          # B 端桌面
    c = make_driver(430, 900)           # C 端移动视口
    b_admin = api_session()
    r = call(b_admin, 'POST', '/api/login', {'username': 'admin', 'password': LOGIN_PASSWORD})
    assert r.get('code') == 200, 'b_admin API 登录失败: %s' % r
    c_cust = api_session()
    order_no_holder = {'v': None}

    try:
        # ===== B 端登录 =====
        b.get(BASE + '/login.html')
        WebDriverWait(b, 10).until(EC.presence_of_element_located((By.ID, 'username')))
        b.find_element(By.ID, 'username').send_keys('admin')
        b.find_element(By.ID, 'password').send_keys(LOGIN_PASSWORD)
        b.find_element(By.CLASS_NAME, 'login-btn').click()
        wait_text(b, '退出登录')
        print('B 端登录成功')

        # ===== C 端注册+登录 =====
        cuser = '%s-cc-%s' % (TAG, stamp)
        c.get(BASE + '/m/login.html')
        WebDriverWait(c, 10).until(EC.presence_of_element_located((By.XPATH, '//*[contains(text(),"注册")]')))
        c.find_element(By.XPATH, '//*[contains(text(),"注册")]').click()
        time.sleep(0.8)
        inputs = c.find_elements(By.TAG_NAME, 'input')
        inputs[0].send_keys(cuser)
        inputs[1].send_keys('Shot#2026')
        inputs[2].send_keys('截图链路')
        inputs[3].send_keys('138%s0' % stamp)
        c.find_element(By.XPATH, '//button[contains(@class,"btn")]').click()
        time.sleep(1.5)
        # 切回登录并登录
        c.get(BASE + '/m/login.html')
        WebDriverWait(c, 10).until(EC.presence_of_element_located((By.TAG_NAME, 'input')))
        ins = c.find_elements(By.TAG_NAME, 'input')
        ins[0].send_keys(cuser)
        ins[1].send_keys('Shot#2026')
        c.find_element(By.XPATH, '//button[contains(@class,"btn")]').click()
        time.sleep(2)
        print('C 端登录成功: %s' % cuser)

        # ===== S01 H5 首页（已登录） =====
        c.get(BASE + '/m/index.html')
        wait_text(c, '立即下单')
        shot(c, 'S01_H5首页_商品列表')

        # ===== S02 下单弹层 =====
        c.find_elements(By.XPATH, '//button[text()="立即下单"]')[0].click()
        time.sleep(1.2)
        shot(c, 'S02_H5下单弹层')
        # 选仓库（默认第一个）+ 提交
        btn = [x for x in c.find_elements(By.TAG_NAME, 'button') if '确认下单' in x.text]
        if btn:
            btn[0].click()
        time.sleep(2)
        r = call(c_cust, 'GET', '/c/customer/info')
        # 抓单号（按客户最近一单）
        import pymysql
        conn = pymysql.connect(host='127.0.0.1', user='root', password=os.getenv("DB_PASSWORD", ""),
                               database='transport_db', charset='utf8mb4')
        cur = conn.cursor()
        cur.execute("select order_no from purchase_order where customer_id=(select id from customer where username=%s) "
                    "order by id desc limit 1", (cuser,))
        row = cur.fetchone()
        conn.close()
        order_no = row[0] if row else None
        order_no_holder['v'] = order_no
        with open(os.path.join(OUT, 'order_no.txt'), 'w') as f:
            f.write(order_no or '')
        print('订单号: %s' % order_no)

        # ===== S03 H5 订单列表（待确认） =====
        c.get(BASE + '/m/orders.html')
        wait_text(c, '待确认')
        shot(c, 'S03_H5订单列表_待确认')

        # ===== S04 H5 详情页支付 =====
        # 订单 id 直接取后台采购单（C 端 /c/* 与 B 端共用同一 purchase_order 表）
        po_rows = call(b_admin, 'GET', '/purchase/list').get('data') or []
        oid = None
        po_id = None
        for o in po_rows:
            if o.get('orderNo') == order_no:
                oid = o.get('id')
                po_id = o.get('id')
                break
        c.get(BASE + '/m/order-detail.html?id=%s' % oid)
        wait_text(c, '支付')
        shot(c, 'S04_H5详情页_待支付')
        paybtn = [x for x in c.find_elements(By.TAG_NAME, 'button') if '立即支付' in x.text or x.text.strip() == '支付']
        if paybtn:
            try:
                paybtn[0].click()
                time.sleep(1.5)
                try:
                    c.switch_to.alert.accept()
                except Exception:
                    pass
            except Exception:
                pass
        # 支付以 API 为准（UI 点击仅作展示尝试），确保链路可继续
        pr = call(c_cust, 'POST', '/c/order/%d/pay' % oid)
        print('  支付(API): code=%s' % pr.get('code'))
        c.get(BASE + '/m/order-detail.html?id=%s' % oid)
        time.sleep(1.5)

        # ===== 后台：确认订单（API 驱动）→ 截采购列表 =====
        cr = call(b_admin, 'PUT', '/purchase/update', {'id': po_id, 'orderStatus': 1})
        print('  确认订单(API): code=%s msg=%s' % (cr.get('code'), str(cr.get('msg'))[:40]))
        time.sleep(1)
        b.get(BASE + '/purchase.html')
        wait_text(b, order_no)
        shot(b, 'S05_后台采购单_已确认已派车')

        # ===== 任务出发（API）→ 截任务列表 =====
        task = None
        for _ in range(5):
            rows = call(b_admin, 'GET', '/task/list').get('data') or []
            for t in rows:
                if t.get('orderNo') == order_no and t.get('deleted') == 0:
                    task = t
                    break
            if task:
                break
            time.sleep(1)
        assert task, '任务未派生（确认失败?）'
        tid = task['id']
        call(b_admin, 'PUT', '/task/update',
             {'id': tid, 'routeId': task.get('routeId'), 'vehicleId': task.get('vehicleId'),
              'driverId': task.get('driverId'), 'taskStatus': 1})
        b.get(BASE + '/task.html')
        wait_text(b, order_no)
        shot(b, 'S06_后台任务_运输中')

        # ===== 温控记录（API×2 错峰）→ 截 H5 详情时间线 =====
        plate = task.get('vehiclePlateNo') or ''
        for i, temp in enumerate([5.0, 4.5]):
            rt = time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(time.time() - (2 - i) * 65))
            call(b_admin, 'POST', '/temperature/add',
                 {'taskId': task.get('taskNo'), 'vehiclePlate': plate, 'currentTemp': temp, 'recordTime': rt})
        c.get(BASE + '/m/order-detail.html?id=%s' % oid)
        wait_text(c, '冷链温度轨迹')
        shot(c, 'S07_H5温度轨迹_在途')

        # ===== 场景①：不通关 → 页面表现 =====
        c.get(BASE + '/m/order-detail.html?id=%s' % oid)
        time.sleep(1.5)
        has_btn = bool([x for x in c.find_elements(By.TAG_NAME, 'button') if '确认收货' in x.text])
        shot(c, 'S08_场景①_H5详情_未通关无收货按钮(应无按钮:%s)' % ('通过' if not has_btn else '异常!'))
        b.get(BASE + '/task.html')
        wait_text(b, order_no)
        shot(b, 'S09_场景①_后台任务_未放行仍运输中')

        # ===== 场景③：通关放行（API 0→1→2）→ 截通关页 =====
        r = call(b_admin, 'GET', '/customs/list').get('data') or []
        decl = None
        for d in r:
            if d.get('orderNo') == order_no:
                decl = d
                break
        call(b_admin, 'PUT', '/customs/update', {'id': decl['id'], 'customsStatus': 1})
        call(b_admin, 'PUT', '/customs/update', {'id': decl['id'], 'customsStatus': 2})
        b.get(BASE + '/customs.html')
        wait_text(b, order_no)
        shot(b, 'S10_场景③_后台通关_已放行')

        # ===== 任务完成 → 截任务列表 =====
        call(b_admin, 'PUT', '/task/update',
             {'id': tid, 'routeId': task.get('routeId'), 'vehicleId': task.get('vehicleId'),
              'driverId': task.get('driverId'), 'taskStatus': 2})
        b.get(BASE + '/task.html')
        shot(b, 'S11_场景③_后台任务_已完成')

        # ===== H5 订单卡出现确认收货按钮 =====
        c.get(BASE + '/m/orders.html')
        wait_text(c, '确认收货')
        shot(c, 'S12_场景③_H5订单卡_确认收货按钮')

        # ===== H5 点击确认收货（confirm 弹窗→接受） =====
        btn = [x for x in c.find_elements(By.TAG_NAME, 'button') if '确认收货' in x.text]
        ui_clicked = False
        if btn:
            try:
                btn[0].click()
                ui_clicked = True
            except Exception:
                ui_clicked = False
        if ui_clicked:
            time.sleep(1)
            try:
                c.switch_to.alert.accept()
            except Exception:
                pass
            time.sleep(1.5)
            try:
                c.switch_to.alert.accept()
            except Exception:
                pass
        else:
            rr = call(c_cust, 'POST', '/c/order/%d/receive' % oid)
            print('  确认收货(UI未命中, API兜底): code=%s msg=%s' % (rr.get('code'), str(rr.get('msg'))[:40]))
        time.sleep(1)
        shot(c, 'S13_场景③_H5点击收货后')

        c.get(BASE + '/m/orders.html')
        wait_text(c, '已签收')
        shot(c, 'S14_场景③_H5订单_已签收')

        # ===== H5 溯源链 =====
        c.get(BASE + '/m/trace.html?taskNo=%s' % task.get('taskNo'))
        wait_text(c, '溯源链')
        shot(c, 'S15_场景③_H5溯源链')

        # ===== 后台溯源 + 告警通知页观感 =====
        b.get(BASE + '/trace.html?taskNo=%s' % task.get('taskNo'))
        time.sleep(1.5)
        shot(b, 'S16_后台溯源页')
        b.get(BASE + '/notice.html')
        wait_text(b, '告警通知')
        shot(b, 'S17_告警通知页观感(BUG-141三测)')

        print('\n完成：截图目录 %s（order_no.txt=%s）' % (OUT, order_no))
        return 0
    finally:
        try:
            b.quit()
        except Exception:
            pass
        try:
            c.quit()
        except Exception:
            pass


if __name__ == '__main__':
    sys.exit(main())
