# -*- coding: utf-8 -*-
"""H1 确认层诊断（跑完即删）"""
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
time.sleep(2.5)

print("typeof deleteUser:", d.execute_script("return typeof deleteUser"))
card = d.find_element(By.XPATH, "//div[contains(@class,'user-card')][.//span[contains(.,'@admin ')]]")
btn = card.find_element(By.XPATH, ".//button[contains(@onclick,'deleteUser')]")
print("btn onclick:", btn.get_attribute("onclick"))
d.execute_script("arguments[0].click();", btn)
time.sleep(1)
print("confirmDelete count:", len(d.find_elements(By.ID, "confirmDelete")))
print("overlay count:", d.execute_script(
    "return document.querySelectorAll('div[style*=\"inset\"]').length"))
errs = d.get_log("browser")
print("console errors:", [e["message"][:120] for e in errs if e["level"] == "SEVERE"][-3:])
d.quit()
