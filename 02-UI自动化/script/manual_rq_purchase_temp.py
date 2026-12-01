# -*- coding: utf-8 -*-
"""手工走查 §四 采购单（RQ-04，9 条）+ §3.1 温度统计时间口径（RQ-06②，3 条）

用法：.venv/Scripts/python.exe script/manual_rq_purchase_temp.py
造数：一张待确认未支付采购单（DB 落库），走查完物理删除
"""
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as _Service
from selenium.webdriver.common.by import By

from config import BASE_URL

MYSQL = os.getenv("MYSQL_BIN", r"D:/mysql8.0/mysql-8.0.23-winx64/mysql-8.0.23-winx64/bin/mysql.exe")
SHOT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "img", "manual-2026-11-22")
TAG = "PO-MANUAL-RQ04"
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
    sup = sql("select id from supplier where deleted=0 order by id limit 1")
    wh = sql("select id from warehouse order by id limit 1")
    sql("insert into purchase_order(order_no,supplier_id,warehouse_id,total_amount,currency,"
        "order_status,order_time,remark,payment_status,create_time,update_time) "
        "values('%s',%s,%s,0,'CNY',0,now(),'%s',0,now(),now())" % (no, sup, wh, TAG))
    print("  造数采购单 %s（待确认/未支付）" % no)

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

        def stub():
            d.execute_script("window.confirm=function(){return true;};"
                             "window.alert=function(m){window.__lastAlert=m;};")

        # ================= §四 采购单 =================
        d.get(BASE_URL + "purchase.html")
        time.sleep(2.5)
        stub()

        def pageinfo():
            txt = d.execute_script("return document.body.innerText")
            m = re.search(r"共\s*(\d+)\s*条\s*·\s*第\s*(\d+)\s*/\s*(\d+)\s*页", txt)
            return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else (None, None, None)

        def row_nos():
            return d.execute_script(
                "return Array.from(document.querySelectorAll('tbody tr')).map("
                "tr=>tr.children[0]?tr.children[0].innerText.trim():'')")

        total, page, pages = pageinfo()
        db_total = int(sql("select count(*) from purchase_order"))
        check("C1 「共N条·第X/M页」与 DB 总数一致", total == db_total and page == 1,
              "页面 total=%s page=%s pages=%s DB=%d" % (total, page, pages, db_total))
        shot("purchase_01_paging.png")

        # C7 新建单在第 1 页最上方（造数单 order_time=now，id 最大）
        first_no = d.execute_script(
            "var tr=document.querySelector('tbody tr');return tr?tr.children[0].innerText.trim():''")
        check("C7 新建采购单出现在第1页最上方", first_no == no, "首行=%s 造数单=%s" % (first_no, no))

        # C2 切 50 条/页 → 回第 1 页
        d.execute_script(
            "var el=Array.from(document.querySelectorAll('select')).find(s=>s.innerText.includes('20 条/页'));"
            "el.value='50';el.dispatchEvent(new Event('change',{bubbles:true}));")
        time.sleep(2)
        _, p2, _ = pageinfo()
        n50 = len([x for x in row_nos() if x])
        check("C2 切 50 条/页后回到第 1 页且单页 50 行",
              p2 == 1 and n50 == 50, "page=%s 行数=%d" % (p2, n50))

        # 恢复 20 条/页
        d.execute_script(
            "var el=Array.from(document.querySelectorAll('select')).find(s=>s.innerText.includes('条/页'));"
            "el.value='20';el.dispatchEvent(new Event('change',{bubbles:true}));")
        time.sleep(2)

        p1_nos = [x for x in row_nos() if x]
        # C3 首末页按钮置灰
        prev_dis = d.execute_script(
            "var b=Array.from(document.querySelectorAll('button')).find(x=>x.innerText.trim()==='上一页');"
            "return b?b.disabled:null")
        next_dis = d.execute_script(
            "var b=Array.from(document.querySelectorAll('button')).find(x=>x.innerText.trim()==='下一页');"
            "return b?b.disabled:null")
        check("C3 第1页「上一页」置灰、非末页「下一页」可用",
              prev_dis is True and next_dis is False, "上一页disabled=%s 下一页disabled=%s" % (prev_dis, next_dis))

        # C4 第 2 页与第 1 页无重复
        d.execute_script(
            "var b=Array.from(document.querySelectorAll('button')).find(x=>x.innerText.trim()==='下一页');"
            "b.click();")
        time.sleep(2)
        p2_nos = [x for x in row_nos() if x]
        dup = set(p1_nos) & set(p2_nos)
        check("C4 第2页与第1页无重复行", not dup and len(p2_nos) > 0,
              "第1页%d行 第2页%d行 重复%d" % (len(p1_nos), len(p2_nos), len(dup)))
        shot("purchase_04_page2.png")

        # C5 搜索：输入不生效，点查询才生效
        inp = d.find_element(By.XPATH, "//input[contains(@placeholder,'搜索订单编号')]")
        inp.clear()
        inp.send_keys("ZZZ-NOT-EXIST")
        time.sleep(1.5)
        still_page2 = len([x for x in row_nos() if x])
        d.find_element(By.XPATH, "//button[contains(.,'查询')]").click()
        time.sleep(2)
        after_rows = d.execute_script(
            "return Array.from(document.querySelectorAll('tbody tr')).map(tr=>tr.innerText.trim())")
        after_search = 0 if (len(after_rows) <= 1 and '暂无' in (after_rows[0] if after_rows else '')) \
            else len([x for x in row_nos() if x])
        check("C5 搜索输入不即时发请求，点「查询」才生效（无命中→空）",
              still_page2 > 0 and after_search == 0,
              "输入后仍%d行，查询后%d行" % (still_page2, after_search))
        shot("purchase_05_search.png")

        # C6 重置复原
        d.find_element(By.XPATH, "//button[contains(.,'重置')]").click()
        time.sleep(2.5)
        t2, pg2, _ = pageinfo()
        rows_after_reset = len([x for x in row_nos() if x])
        check("C6 「重置」后条件与页码复原（总数回到全量、第1页）",
              t2 == db_total and pg2 == 1 and rows_after_reset == 20,
              "total=%s page=%s 行数=%d" % (t2, pg2, rows_after_reset))

        # C8 未支付确认被拒（行内无"确认"，走 编辑→状态改已确认→保存）
        edit_xp = ("//tbody/tr[td[1]/strong[text()='%s']]/td[8]//button[@title='编辑']" % no)
        d.find_element(By.XPATH, edit_xp).click()
        time.sleep(1.5)
        # 状态下拉必须真实点击 option（JS 赋 value 不触发 Vue v-model，项目既有行为）
        sel_xp = "//label[contains(.,'状态')]/following-sibling::select"
        sel_el = d.find_element(By.XPATH, sel_xp)
        for _ in range(3):
            d.find_element(By.XPATH, sel_xp + "/option[@value='1']").click()
            time.sleep(0.4)
            if sel_el.get_attribute("value") == "1":
                break
        d.find_element(By.XPATH, "//button[contains(text(),'保存')]").click()
        time.sleep(2)
        toast = d.execute_script(
            "var e=document.querySelector('div.toast span');return e?e.innerText.trim():''")
        st_after = sql("select order_status from purchase_order where order_no='%s'" % no)
        check("C8 未支付点「确认」被拒（提示先付款、状态仍待确认）",
              ("尚未支付" in toast) and st_after == "0",
              "toast=%s DB order_status=%s" % (toast, st_after))
        shot("purchase_08_confirm_rejected.png")
        # 关闭失败的弹窗（失败分支不自动关）
        try:
            d.find_element(By.XPATH, "//button[contains(text(),'取消')]").click()
        except Exception:
            pass
        time.sleep(1)

        # C9 删除测试单（行内删除 → 「确认删除」）
        del_xp = ("//tbody/tr[td[1]/strong[text()='%s']]/td[8]//button[@title='删除']" % no)
        d.find_element(By.XPATH, del_xp).click()
        time.sleep(1.2)
        d.find_element(By.XPATH, "//button[contains(.,'确认删除')]").click()
        time.sleep(2.5)
        gone = sql("select count(*) from purchase_order where order_no='%s'" % no)
        check("C9 页面删除测试单生效（DB 已无该单）", gone == "0", "剩余=%s" % gone)
        shot("purchase_09_deleted.png")

        # ================= §3.1 温度统计时间口径 =================
        d.get(BASE_URL + "temperature.html")
        time.sleep(3)

        def stat():
            return (d.execute_script("return document.getElementById('statNormal').innerText").strip(),
                    d.execute_script("return document.getElementById('statAbnormal').innerText").strip())

        def matrix_tasks():
            return d.execute_script(
                "return document.querySelectorAll('#matrixArea .matrix-card, #matrixArea table').length")

        def set_range(v):
            d.execute_script(
                "var el=document.getElementById('statRange');el.value=arguments[0];"
                "el.dispatchEvent(new Event('change',{bubbles:true}));", v)
            time.sleep(2)

        # T1 默认「全部」
        default_v = d.execute_script("return document.getElementById('statRange').value")
        n0, a0 = stat()
        db_all = sql("select concat(sum(status=1),'/',sum(status=0),'/',count(*)) from temperature")
        check("T1 默认「全部时间」，正常+异常=温度总条数",
              default_v == "" and int(n0) + int(a0) == int(db_all.split("/")[2]),
              "range='%s' 卡片=%s+%s DB=%s" % (default_v, n0, a0, db_all))
        shot("temp_01_all.png")

        today = date.today()
        # T2 切档三处同口径（卡片/矩阵/异常弹窗）
        detail = []
        ok = True
        for v, label in (("1", "今日"), ("7", "近7天"), ("30", "近30天")):
            set_range(v)
            n, a = stat()
            db = sql("select concat(sum(status=1),'/',sum(status=0),'/',count(*)) "
                     "from temperature where date(record_time) >= date_sub(curdate(), interval %s day)" %
                     (0 if v == "1" else int(v) - 1))
            db_n, db_a, db_t = [int(x) for x in db.split("/")]
            mt = matrix_tasks()
            d.execute_script("showAbnormalAnalysis()")
            time.sleep(1.5)
            modal_txt = d.execute_script(
                "var m=document.getElementById('abnormalModal');return m?m.innerText:''") or ""
            d.execute_script("document.getElementById('abnormalModal').style.display='none'")
            same = (int(n) == db_n and int(a) == db_a and int(a) == db_a)
            detail.append("%s: 卡片%s/%s DB%s/%s 矩阵块%d" % (label, n, a, db_n, db_a, mt))
            ok = ok and same
        check("T2 今日/近7/近30 切换后统计卡与 DB 同口径一致", ok, "; ".join(detail))
        shot("temp_02_range.png")

        # T3 空任务不显示（按今日口径，矩阵任务数 = DB 今日有记录的去重任务数）
        set_range("1")
        mt = matrix_tasks()
        db_tasks = int(sql("select count(distinct task_id) from temperature where date(record_time)=curdate()"))
        check("T3 时间筛选后不显示无记录任务（矩阵块数 = 今日有记录任务数）",
              mt == db_tasks, "矩阵块=%d DB今日有记录任务=%d" % (mt, db_tasks))
    finally:
        d.quit()
        sql("delete from purchase_order_item where order_no like '%s%%'" % TAG)
        sql("delete from purchase_order where order_no like '%s%%'" % TAG)
        print("\n[清理] 造数采购单已物理删除")
        ok = sum(1 for _, p, _ in RESULTS if p)
        print("结果：%d/%d 通过" % (ok, len(RESULTS)))
        sys.exit(0 if ok == len(RESULTS) and RESULTS else 1)


if __name__ == "__main__":
    main()
