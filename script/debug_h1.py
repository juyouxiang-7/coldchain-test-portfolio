# -*- coding: utf-8 -*-
"""H1 删除链路诊断（跑完即删）"""
import sys
import time

sys.path.insert(0, ".")
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from page.backend_login_page import BackendLoginPage
from selenium.webdriver.common.by import By

opt = Options()
opt.add_argument("--headless=new")
opt.add_argument("--no-proxy-server")
opt.add_argument("--window-size=430,930")
d = webdriver.Chrome(options=opt)
lp = BackendLoginPage(d)
lp.open_url()
lp.login("admin", "123456")
d.get("http://localhost:8084/user.html")
time.sleep(2)

rows = d.find_elements(By.XPATH, "//tr[contains(.,'admin')]")
print("admin rows:", len(rows))
if rows:
    row = rows[0]
    print("row0 text:", row.text[:80].replace("\n", " | "))
    btns = row.find_elements(By.XPATH, ".//button[contains(@onclick,'deleteUser') or contains(.,'删除')]")
    print("delete btns in row0:", len(btns))
    if btns:
        d.execute_script("arguments[0].scrollIntoView({block:'center'});", btns[0])
        d.execute_script("arguments[0].click();", btns[0])
        time.sleep(0.8)
        cd = d.find_elements(By.ID, "confirmDelete")
        print("confirmDelete present:", len(cd))
        overlays = d.find_elements(By.XPATH, "//div[contains(@style,'inset:0') or contains(@style,'inset')]")
        print("overlay divs:", len(overlays))
        if overlays:
            print("overlay html head:", overlays[0].get_attribute("innerHTML")[:150].replace("\n", " "))
d.quit()
