# -*- coding: utf-8 -*-
"""手工走查 §2.3 审计页（RQ-06①）——6 条

用法：.venv/Scripts/python.exe script/manual_rq_audit.py
产出：逐条 PASS/FAIL + 截图 img/manual-2026-11-22/audit_*.png
口径：页面行数与 DB 对账（audit 表按 create_time 半开区间），不靠肉眼数
"""
import os
import subprocess
import sys
import time
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as _Service
from selenium.webdriver.common.by import By

from config import BASE_URL
from tools import Tools

MYSQL = os.getenv("MYSQL_BIN", r"D:/mysql8.0/mysql-8.0.23-winx64/mysql-8.0.23-winx64/bin/mysql.exe")
SHOT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "img", "manual-2026-11-22")
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (("  | " + detail) if detail else ""))


def sql1(q):
    out = subprocess.run([MYSQL, "-uroot", f"-p{os.getenv('DB_PASSWORD', '')}", "-D", "transport_db", "-N", "-B", "-e", q],
                         capture_output=True, text=True)
    return out.stdout.strip().splitlines()[0]


def build_driver():
    opt = webdriver.ChromeOptions()
    opt.add_argument("--window-size=1440,900")
    opt.add_experimental_option("excludeSwitches", ["enable-logging"])
    import glob
    cached = sorted(glob.glob(os.path.expanduser(
        "~/.cache/selenium/chromedriver/win64/*/chromedriver.exe")), key=os.path.getmtime, reverse=True)
    for cd in cached:
        try:
            return webdriver.Chrome(service=_Service(cd), options=opt)
        except Exception:
            continue
    return webdriver.Chrome(options=opt)


def main():
    os.makedirs(SHOT_DIR, exist_ok=True)
    d = build_driver()
    d.implicitly_wait(0)
    try:
        # --- 登录 ---
        d.get(BASE_URL + "login.html")
        time.sleep(1)
        d.find_element(By.ID, "username").send_keys("admin")
        d.find_element(By.ID, "password").send_keys(LOGIN_PASSWORD)
        d.find_element(By.XPATH, "//button[contains(.,'登录')]").click()
        time.sleep(2.5)

        d.get(BASE_URL + "audit.html")
        time.sleep(2.5)

        def val(el_id):
            return d.execute_script("return document.getElementById(arguments[0]).value", el_id)

        def rows():
            return d.execute_script(
                "var t=document.querySelectorAll('#auditBody tr');"
                "if(!t.length) return 0;"
                "return document.querySelector('#auditBody td[colspan]')?0:t.length;")

        def shot(name):
            d.save_screenshot(os.path.join(SHOT_DIR, name))

        today = date.today()
        d7 = today - timedelta(days=6)

        # A1 默认近 7 天
        check("A1 首次进入默认近7天（今天 ~ 6天前）",
              val("fStart") == str(d7) and val("fEnd") == str(today),
              "fStart=%s fEnd=%s" % (val("fStart"), val("fEnd")))
        shot("audit_01_default.png")

        # A2 重置回默认
        set_js = ("var el=document.getElementById(arguments[0]);el.value=arguments[1];"
                  "el.dispatchEvent(new Event('change',{bubbles:true}));")
        d.execute_script(set_js, "fStart", "2026-01-01")
        d.execute_script(set_js, "fEnd", "2026-01-02")
        d.find_element(By.XPATH, "//button[contains(.,'重置')]").click()
        time.sleep(2.5)
        check("A2 重置后回到默认近7天（不残留上次条件）",
              val("fStart") == str(d7) and val("fEnd") == str(today),
              "fStart=%s fEnd=%s" % (val("fStart"), val("fEnd")))

        # A3 今天~今天 与 DB 对账
        d.execute_script(set_js, "fStart", str(today))
        d.execute_script(set_js, "fEnd", str(today))
        d.find_element(By.XPATH, "//button[contains(.,'查询')]").click()
        time.sleep(3)
        page_n = rows()
        db_n = int(sql1("select count(*) from sys_audit_log where create_time >= '%s' "
                        "and create_time < date_add('%s', interval 1 day)" % (today, today)))
        check("A3 今天~今天：页面行数 = DB 条数", page_n == db_n, "页面=%d DB=%d" % (page_n, db_n))
        shot("audit_03_today.png")

        # A4 昨天~昨天（边界：含头含尾）
        y = today - timedelta(days=1)
        d.execute_script(set_js, "fStart", str(y))
        d.execute_script(set_js, "fEnd", str(y))
        d.find_element(By.XPATH, "//button[contains(.,'查询')]").click()
        time.sleep(3)
        page_n = rows()
        db_n = int(sql1("select count(*) from sys_audit_log where create_time >= '%s' "
                        "and create_time < date_add('%s', interval 1 day)" % (y, y)))
        check("A4 昨天~昨天：页面行数 = DB 条数（含头含尾）", page_n == db_n,
              "页面=%d DB=%d" % (page_n, db_n))
        shot("audit_04_yesterday.png")

        # A5 非法日期：date 控件拦截（值不落库，不会发出脏查询）
        got = d.execute_script(
            "var el=document.getElementById('fStart');el.value='2026/11/22';return el.value")
        check("A5 非法日期被 date 控件拦下（不接受 2026/11/22）", got == "",
              "赋值后控件值='%s'（空=已拦截）" % got)

        # A6 操作人 + 时间叠加
        d.execute_script(set_js, "fStart", str(today))
        d.execute_script(set_js, "fEnd", str(today))
        op = d.find_element(By.ID, "fOperator")
        op.clear()
        op.send_keys("admin")
        d.find_element(By.XPATH, "//button[contains(.,'查询')]").click()
        time.sleep(3)
        ops = d.execute_script(
            "return Array.from(document.querySelectorAll('#auditBody tr'))"
            ".slice(0,50).map(tr=>tr.children[1]?tr.children[1].innerText.trim():'')")
        check("A6 操作人与时间范围叠加生效（50 行全为 admin）",
              len(ops) > 0 and all(o == "admin" for o in ops),
              "样本=%d 行，首行=%s" % (len(ops), ops[0] if ops else "-"))
        shot("audit_06_and.png")
    finally:
        d.quit()
        ok = sum(1 for _, p, _ in RESULTS if p)
        print("\n结果：%d/%d 通过" % (ok, len(RESULTS)))
        sys.exit(0 if ok == len(RESULTS) and RESULTS else 1)


if __name__ == "__main__":
    main()
