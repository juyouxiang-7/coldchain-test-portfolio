# -*- coding: utf-8 -*-
"""专项核查：温度矩阵在时间筛选下的任务块数 / 空块（T3 补验）

用真实 DOM 结构（.task-section）统计，而不是猜 class。
"""
import os
import subprocess
import sys
import time
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as _Service
from selenium.webdriver.common.by import By

from config import BASE_URL

MYSQL = os.getenv("MYSQL_BIN", r"D:/mysql8.0/mysql-8.0.23-winx64/mysql-8.0.23-winx64/bin/mysql.exe")


def sql1(q):
    out = subprocess.run([MYSQL, "-uroot", f"-p{os.getenv('DB_PASSWORD', '')}", "-D", "transport_db", "-N", "-B", "-e", q],
                         capture_output=True, text=True)
    return out.stdout.strip()


opt = webdriver.ChromeOptions()
opt.add_argument("--window-size=1440,900")
import glob
cds = sorted(glob.glob(os.path.expanduser("~/.cache/selenium/chromedriver/win64/*/chromedriver.exe")),
             key=os.path.getmtime, reverse=True)
d = None
for c in cds:
    try:
        d = webdriver.Chrome(service=_Service(c), options=opt)
        break
    except Exception:
        continue
d = d or webdriver.Chrome(options=opt)
d.implicitly_wait(0)

try:
    d.get(BASE_URL + "login.html")
    time.sleep(1)
    d.find_element(By.ID, "username").send_keys("admin")
    d.find_element(By.ID, "password").send_keys(LOGIN_PASSWORD)
    d.find_element(By.XPATH, "//button[contains(.,'登录')]").click()
    time.sleep(2.5)
    d.get(BASE_URL + "temperature.html")
    time.sleep(3)

    for v, label, days in (("1", "今日", 0), ("7", "近7天", 6), ("30", "近30天", 29), ("", "全部", None)):
        d.execute_script("var el=document.getElementById('statRange');el.value=arguments[0];"
                         "el.dispatchEvent(new Event('change',{bubbles:true}));", v)
        time.sleep(2)
        secs = d.execute_script(
            "return Array.from(document.querySelectorAll('.task-section')).map(s=>({"
            "title:(s.querySelector('.task-section-header')||s).innerText.split('\\n')[0].trim().slice(0,40),"
            "dash:Array.from(s.querySelectorAll('td')).filter(td=>td.innerText.trim()==='—').length,"
            "cells:Array.from(s.querySelectorAll('td')).length}))")
        empty = [x['title'] for x in secs if x['cells'] > 0 and x['dash'] >= x['cells'] * 0.5]
        if days is None:
            db_tasks = int(sql1("select count(distinct task_id) from temperature"))
        else:
            db_tasks = int(sql1("select count(distinct task_id) from temperature "
                                "where date(record_time) >= date_sub(curdate(), interval %d day)" % days))
        print("%-6s 页面任务块=%d  空块(过半单元格为—)=%d %s | DB 有记录任务=%d"
              % (label, len(secs), len(empty), empty[:2], db_tasks))
finally:
    d.quit()
