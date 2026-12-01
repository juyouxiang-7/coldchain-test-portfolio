# -*- coding: utf-8 -*-
"""BUG-71/72 修复验证：node 删除路径 + role 删除文案"""
import os, time
for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy'):
    os.environ.pop(k, None)
os.environ['NO_PROXY'] = '*'
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from config import LOGIN_USERNAME, LOGIN_PASSWORD

opt = Options()
opt.add_argument('--headless=new')
opt.add_argument('--no-proxy-server')
opt.add_argument('--window-size=1920,1080')
opt.add_experimental_option('excludeSwitches', ['enable-logging'])
d = webdriver.Chrome(options=opt)
try:
    d.get('http://localhost:8084/login.html')
    time.sleep(2)
    d.find_element(By.ID, 'username').send_keys('admin')
    d.find_element(By.ID, 'password').send_keys(LOGIN_PASSWORD)
    d.find_element(By.CLASS_NAME, 'login-btn').click()
    time.sleep(2)

    print('== 验证1 node.html 删除（BUG-71）==')
    d.get('http://localhost:8084/node.html')
    time.sleep(2)
    n0 = len(d.find_elements(By.CSS_SELECTOR, 'tbody tr'))
    btn = d.find_element(By.XPATH, "//tbody//tr[contains(., '批测节点001')][1]//button[3]")
    d.execute_script('arguments[0].click();', btn)
    time.sleep(1)
    d.find_element(By.ID, 'ndOk').click()
    time.sleep(1.5)
    n1 = len(d.find_elements(By.CSS_SELECTOR, 'tbody tr'))
    print('  行数 %d -> %d（应减1）' % (n0, n1))

    print('== 验证2 role.html 删除被引用角色（BUG-72）==')
    d.get('http://localhost:8084/role.html')
    time.sleep(2)
    btn = d.find_element(By.XPATH, "//tbody//tr[contains(., '供货方')]//button[last()]")
    d.execute_script('arguments[0].click();', btn)
    time.sleep(0.5)
    d.switch_to.alert.accept()
    time.sleep(1.2)
    body = d.find_element(By.TAG_NAME, 'body').text
    hit = [l for l in body.splitlines() if ('已被用户使用' in l or '删除失败' in l or '无法删除' in l)]
    print('  后端文案上屏:', hit if hit else '未捕获')
    print('  角色列表行数:', len(d.find_elements(By.CSS_SELECTOR, 'tbody tr')))
finally:
    d.quit()
print('DONE')
