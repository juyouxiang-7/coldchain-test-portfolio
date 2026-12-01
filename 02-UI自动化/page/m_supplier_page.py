# -*- coding: utf-8 -*-
"""H5 供应商工作台 PO（m/supplier.html：商品改价/补货 + 订单汇总）"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class MSupplierPage(BasePage):
    URL = BASE_URL + "m/supplier.html"

    GOODS_CARDS = (By.XPATH, "//div[@class='card'][.//button[contains(.,'改价/补货')]]")
    SUMMARY_CARD = (By.XPATH, "//div[@class='card'][.//div[contains(@class,'label') and contains(.,'已收')]]")
    # 编辑弹层
    EDIT_PRICE = (By.XPATH, "//label[contains(.,'价格')]/following-sibling::input")
    EDIT_STOCK = (By.XPATH, "//label[contains(.,'库存')]/following-sibling::input")
    EDIT_SAVE = (By.XPATH, "//button[contains(text(),'保存')]")
    TOAST = (By.XPATH, "//div[@class='toast']")

    def open_url(self):
        self.driver.get(self.URL)

    def goods_card(self, goods_name):
        return self.findElement((By.XPATH,
            "//div[@class='card'][.//button[contains(.,'改价/补货')]"
            " and .//span[contains(@style,'font-weight') and normalize-space(.)='%s']]"
            % goods_name))

    def open_edit(self, goods_name):
        card = self.goods_card(goods_name)
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", card)
        btn = card.find_element(By.XPATH, ".//button[contains(.,'改价/补货')]")
        try:
            btn.click()
        except Exception:
            self.driver.execute_script("arguments[0].click();", btn)
        time.sleep(0.5)

    def save_edit(self, price=None, stock=None):
        if price is not None:
            self.input(self.EDIT_PRICE, price)
        if stock is not None:
            self.input(self.EDIT_STOCK, stock)
        self.click(self.EDIT_SAVE)
        self.waitForElementVisible(self.TOAST)
        return self.get_toast()

    def get_toast(self):
        return self.findElement(self.TOAST).text
