# -*- coding: utf-8 -*-
"""用户管理 PO（user.html：原生 JS 弹窗 + 动态 fixed toast）——P2 权限/删自己用例用

已知机制（2026-11-21 实测）：
  - 删除走页面内确认弹层（overlay 内含「确认删除」按钮），非原生 confirm
  - showMsg 动态 div：position:fixed top:20px right:20px（CSSOM 后样式仍为内联字符串）
  - BUG-109 防护在服务端：删除当前登录账号返回 400
"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BkUserPage(BasePage):
    URL = BASE_URL + "user.html"

    NEW_BTN = (By.XPATH, "//button[contains(.,'新增')]")
    SEARCH_INPUT = (By.XPATH, "//input[contains(@placeholder,'用户名') or contains(@placeholder,'搜索')]")
    QUERY_BTN = (By.XPATH, "//button[contains(.,'查询')]")
    # showMsg 动态 toast：cssText 会被浏览器规范化（top:20px → top: 20px 带空格），
    # 用 translate() 去空格后匹配，免疫规范化形态
    TOAST = (By.XPATH, "//div[contains(translate(@style,' ',''),'position:fixed')"
                       " and contains(translate(@style,' ',''),'top:20px')"
                       " and contains(translate(@style,' ',''),'right:20px')]")
    CONFIRM_DELETE_OK = (By.ID, "confirmDelete")  # user.html 确认层按钮 id
    CONFIRM_DELETE_CANCEL = (By.XPATH, "//div[contains(@style,'position:fixed') and contains(@style,'inset:0')]//button[contains(.,'取消')]")
    MODAL_USERNAME = (By.ID, "modalUsername")
    MODAL_REAL_NAME = (By.ID, "modalRealName")
    MODAL_PASSWORD = (By.ID, "modalPassword")
    MODAL_SUBMIT = (By.XPATH, "//div[@id='addModal']//button[contains(@class,'btn-primary')] | //div[contains(@class,'modal')]//button[contains(@class,'btn-primary')]")

    def open_url(self):
        self.driver.get(self.URL)

    def get_toast(self):
        self.waitForElementVisible(self.TOAST)
        return self.findElement(self.TOAST).text

    def delete_user(self, username):
        """点击指定用户卡片删除按钮，并在页面内确认弹层点确认。返回 toast 文本。
        user.html 为卡片布局（user-card），username 显示为 @username

        2026-11-22 修正：F-05 之后用户列表是**服务端分页**（pageSize=10），
        新用户一旦不落在第 1 页，卡片根本不渲染，XPath 必然 10s 超时
        （实测 17 个用户时新用户在第 2 页 → H2 失败）。
        所以先用页面搜索框按用户名收窄，再定位卡片，与用户总数无关。
        """
        box = self.findElement((By.ID, "searchKey"))
        box.clear()
        box.send_keys(username)
        self.findElement((By.XPATH, "//button[contains(text(),'查询')]")).click()
        time.sleep(1.5)
        card = self.findElement((By.XPATH,
            "//div[contains(@class,'user-card')][.//span[contains(.,'@%s ')]]" % username))
        btn = card.find_element(By.XPATH, ".//button[contains(@onclick,'deleteUser')]")
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
        self.driver.execute_script("arguments[0].click();", btn)
        time.sleep(1)
        # 确认层由 deleteUser(id) 同步注入（实测即现），若未现重试一次点击
        if not self.driver.find_elements(By.ID, "confirmDelete"):
            print("[delete_user debug] confirm not found, btn onclick=",
                  btn.get_attribute("onclick"),
                  "| card cls=", card.get_attribute("class"))
            self.driver.execute_script("arguments[0].click();", btn)
            time.sleep(1)
        # confirmDelete 动态注入后 EC.clickable 判定偶发不通过，统一 JS 点击
        cd = self.driver.find_element(By.ID, "confirmDelete")
        self.driver.execute_script("arguments[0].click();", cd)
        time.sleep(0.8)
        self.waitForElementVisible(self.TOAST)
        return self.get_toast()

    def submit_modal(self):
        """点新增弹窗的保存按钮：先滚到视口中心再 JS 点击。

        2026-11-23 结项回归实测：弹窗含「角色说明」整块，在 1366×768 一类视口下
        底部按钮落在视口边缘 → Selenium 原生 click 抛 ElementClickInterceptedException
        （元素中心点 (386,768) 恰在视口外）。窗口尺寸依赖 --start-maximized 的实际屏幕，
        不同机器不一致，所以这里不靠调窗口解决，直接滚动后点击。
        """
        el = self.driver.find_element(By.ID, "modalSubmitBtn")
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
        self.driver.execute_script("arguments[0].click();", el)
