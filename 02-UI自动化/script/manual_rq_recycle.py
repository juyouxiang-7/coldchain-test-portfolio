# -*- coding: utf-8 -*-
"""手工走查 §2.4 回收站（RQ-05）——6 条

用法：.venv/Scripts/python.exe script/manual_rq_recycle.py
造数：临时供应商（API 建 → API 软删），走查完物理清掉
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as _Service
from selenium.webdriver.common.by import By

from config import BASE_URL

MYSQL = os.getenv("MYSQL_BIN", r"D:/mysql8.0/mysql-8.0.23-winx64/mysql-8.0.23-winx64/bin/mysql.exe")
SHOT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "img", "manual-2026-11-22")
TAG = "MANUAL-RQ05"
RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (("  | " + detail) if detail else ""))


def sql(q):
    out = subprocess.run([MYSQL, "-uroot", f"-p{os.getenv('DB_PASSWORD', '')}", "-D", "transport_db", "-N", "-B", "-e", q],
                         capture_output=True, text=True)
    return out.stdout.strip()


def build_driver():
    opt = webdriver.ChromeOptions()
    opt.add_argument("--window-size=1440,900")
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
    no = TAG + "-" + datetime.now().strftime("%H%M%S")
    sql("insert into supplier(supplier_name,contact_person,phone,address,business_scope,"
        "status,deleted,create_time) values('%s 临时供应商','张三','13800000000','测试地址','测试',1,0,now())" % no)
    sid = sql("select id from supplier where supplier_name like '%s%%' order by id desc limit 1" % no)
    print("  造数供应商 id=%s" % sid)

    d = build_driver()
    d.implicitly_wait(0)
    try:
        d.get(BASE_URL + "login.html")
        time.sleep(1)
        d.find_element(By.ID, "username").send_keys("admin")
        d.find_element(By.ID, "password").send_keys(LOGIN_PASSWORD)
        d.find_element(By.XPATH, "//button[contains(.,'登录')]").click()
        time.sleep(2.5)

        def shot(n):
            d.save_screenshot(os.path.join(SHOT_DIR, n))

        def stub_dialogs():
            d.execute_script("window.confirm=function(){return true;};"
                             "window.alert=function(m){window.__lastAlert=m;};")

        # B1 顶部说明条
        d.get(BASE_URL + "recycle.html")
        time.sleep(2)
        stub_dialogs()
        banner = d.execute_script(
            "var els=Array.from(document.querySelectorAll('div'));"
            "var hit=els.filter(e=>e.innerText&&e.innerText.indexOf('回收站支持')>=0);"
            "hit.sort((a,b)=>a.innerText.length-b.innerText.length);"
            "return hit.length?hit[0].innerText.trim().slice(0,160):''")
        check("B1 顶部说明条明示「只恢复、物理清除走运维（带备份）」",
              "恢复" in banner and "物理清除" in banner and "备份" in banner, banner[:80])
        shot("recycle_01_banner.png")

        # B6 无「彻底删除」入口
        has_purge = d.execute_script(
            "return Array.from(document.querySelectorAll('button'))"
            ".some(b=>/彻底删除|物理清除|永久删除/.test(b.innerText))")
        check("B6 页面上不存在「彻底删除/物理删除」按钮", has_purge is False,
              "存在越权入口" if has_purge else "未找到此类按钮")

        # B2 三分类切换 + 高亮
        tabs = d.find_elements(By.XPATH, "//button[contains(@class,'btn-sm') and "
                                        "(contains(.,'供应商') or contains(.,'商品') or contains(.,'运输任务'))]")
        ok_tabs = []
        for t in tabs[:3]:
            t.click()
            time.sleep(1.2)
            active = d.execute_script(
                "return Array.from(document.querySelectorAll('button')).filter("
                "b=>/供应商|商品|运输任务/.test(b.innerText)&&!b.className.includes('btn-ghost'))"
                ".map(b=>b.innerText.trim())")
            rows = d.execute_script("return document.querySelectorAll('tbody tr').length")
            ok_tabs.append((t.text.strip(), active, rows))
        detail = "; ".join("%s→高亮%s 行数%d" % x for x in ok_tabs)
        check("B2 三分类可切换（每次只有一个按钮高亮）",
              all(len(a) == 1 for _, a, _ in ok_tabs), detail)
        shot("recycle_02_tabs.png")

        # B4 软删后能在回收站看到
        sql("update supplier set deleted=1 where id=%s" % sid)
        删成功 = True
        still = sql("select deleted from supplier where id=%s" % sid)
        d.get(BASE_URL + "recycle.html")
        time.sleep(2)
        stub_dialogs()
        found = d.execute_script(
            "return document.body.innerText.includes(arguments[0])", no + " 临时供应商")
        check("B4 后台软删后，回收站「供应商」分类能看到",
              删成功 and still == "1" and found,
              "DB deleted=%s 页面可见=%s" % (still, found))
        shot("recycle_04_after_delete.png")

        # B5 恢复 → 回到可用
        d.execute_script(
            "var tr=Array.from(document.querySelectorAll('tbody tr')).find(r=>r.innerText.includes(arguments[0]));"
            "if(tr){tr.querySelector('button').click();}", no + " 临时供应商")
        time.sleep(2.5)
        alert_txt = d.execute_script("return window.__lastAlert||''")
        after = sql("select deleted from supplier where id=%s" % sid)
        check("B5 点「恢复」后 DB deleted 回 0（供应商列表可用）", after == "0",
              "提示=%s DB deleted=%s" % (alert_txt, after))
        shot("recycle_05_restored.png")

        # B3 空态（找当前无数据的分类）
        empty_txt = None
        for label in ("商品", "运输任务"):
            d.execute_script(
                "var b=Array.from(document.querySelectorAll('button')).find(x=>x.innerText.trim()===arguments[0]);"
                "if(b)b.click();", label)
            time.sleep(1.5)
            txt = d.execute_script("return document.body.innerText") or ""
            if "暂无已删除数据" in txt:
                empty_txt = label
                break
        check("B3 空分类显示「该分类暂无已删除数据」", empty_txt is not None,
              "命中分类=%s" % (empty_txt or "无（各分类都有数据）"))
        shot("recycle_03_empty.png")
    finally:
        d.quit()
        sql("delete from supplier where supplier_name like '%s%%'" % TAG)
        print("\n[清理] 临时供应商已物理删除")
        ok = sum(1 for _, p, _ in RESULTS if p)
        print("结果：%d/%d 通过" % (ok, len(RESULTS)))
        sys.exit(0 if ok == len(RESULTS) and RESULTS else 1)


if __name__ == "__main__":
    main()
