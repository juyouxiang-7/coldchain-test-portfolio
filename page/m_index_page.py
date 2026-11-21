# -*- coding: utf-8 -*-
"""H5 客户下单页 PO（m/index.html：商品列表 + 下单弹层）"""
from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class MIndexPage(BasePage):
    URL = BASE_URL + "m/index.html"

    IDENTITY = (By.XPATH, "//div[@class='card'][.//span[contains(.,'👋')]]")
    SEARCH = (By.XPATH, "//input[@placeholder='搜索商品名称']")
    # 商品卡片：含「立即下单」按钮的 card
    GOODS_CARDS = (By.XPATH, "//div[@class='card'][.//button[contains(.,'立即下单')]]")
    TOAST = (By.XPATH, "//div[@class='toast']")
    # 下单弹层
    SHEET_TITLE = (By.XPATH, "//div[contains(text(),'下单：')]")
    SHEET_QTY = (By.XPATH, "//div[contains(text(),'购买数量')]/parent::div/following-sibling::div//input | "
                           "//label[contains(.,'购买数量')]/following-sibling::input")
    SHEET_WAREHOUSE = (By.XPATH, "//label[contains(.,'收货仓库')]/following-sibling::select")
    SHEET_CONFIRM = (By.XPATH, "//button[contains(text(),'确认下单')]")
    SHEET_CANCEL = (By.XPATH, "//div[contains(text(),'下单：')]/ancestor::div[contains(@style,'width:100%')]//button[contains(text(),'取消')]")

    def open_url(self):
        self.driver.get(self.URL)

    def goods_cards(self):
        return self.findElements(self.GOODS_CARDS)

    def goods_names(self):
        out = []
        for c in self.goods_cards():
            # Vue 渲染后 style 被规范化（font-weight: 600 带空格、颜色转 rgb），
            # 不能硬编码 'font-weight:600'；卡片内首个含 font-weight 的 span 即商品名
            out.append(c.find_element(By.XPATH, ".//span[contains(@style,'font-weight')]").text)
        return out

    def search(self, keyword):
        self.input(self.SEARCH, keyword)

    def click_order(self, goods_name):
        """点击指定商品卡片的「立即下单」"""
        card = self.findElement((By.XPATH,
            "//div[@class='card'][.//span[contains(@style,'font-weight') and normalize-space(.)='%s']]"
            % goods_name))
        btn = card.find_element(By.XPATH, ".//button[contains(.,'立即下单')]")
        self.click(btn)

    def submit_order(self, qty, warehouse_text=None):
        """在弹层中填数量（可选选仓库）并确认下单，等待跳转订单列表"""
        self.input(self.SHEET_QTY, qty)
        if warehouse_text:
            sel = self.findElement(self.SHEET_WAREHOUSE)
            opt = sel.find_element(By.XPATH,
                ".//option[contains(normalize-space(.),'%s')]" % warehouse_text)
            self.click(opt)
        self.click(self.SHEET_CONFIRM)
        self.wait_redirect("m/orders.html")

    def get_toast(self):
        return self.findElement(self.TOAST).text

    def wait_redirect(self, path_part, timeout=15):
        WebDriverWait = __import__("selenium.webdriver.support.ui",
                                    fromlist=["WebDriverWait"]).WebDriverWait
        WebDriverWait(self.driver, timeout).until(lambda d: path_part in d.current_url)
