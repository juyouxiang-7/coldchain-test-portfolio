# -*- coding: utf-8 -*-
"""H5 供应商工作台 PO（m/supplier.html：商品改价/补货 + 订单汇总）"""
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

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
        """打开改价/补货弹层。

        2026-12-12 第三轮修复（ui-nightly-31 e1 定论）：原实现把 JS click 兜底放在
        except 里，而云端是「原生 click 不抛异常也不生效」（faildom 里没有编辑弹层
        的任何节点，说明 @click 没被触发），兜底永不执行 → 报错落在下游等价格输入框。
        改成点完必须验到弹层真的渲染出来。
        """
        btn = (By.XPATH,
               "//div[@class='card'][.//button[contains(.,'改价/补货')]"
               " and .//span[contains(@style,'font-weight') and normalize-space(.)='%s']]"
               "//button[contains(.,'改价/补货')]" % goods_name)
        self.click_until(btn,
                         EC.visibility_of_element_located(self.EDIT_PRICE), "打开改价/补货弹层")

    def save_edit(self, price=None, stock=None):
        if price is not None:
            self.input(self.EDIT_PRICE, price)
        if stock is not None:
            self.input(self.EDIT_STOCK, stock)
        # 保存同理：点完必须验到 toast，否则「改价未落库」会被误报成产品 bug
        self.click_until(self.EDIT_SAVE,
                         EC.visibility_of_element_located(self.TOAST), "保存改价")
        return self.get_toast()

    def get_toast(self):
        return self.findElement(self.TOAST).text
