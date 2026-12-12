# -*- coding: utf-8 -*-
"""H5 供应商工作台 PO（m/supplier.html：商品改价/补货 + 订单汇总）"""
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from base.base_page import BasePage
from config import BASE_URL
from tools import Tools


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
        # 输入必须校验真值（2026-12-12 云端 e1 踩坑）：弹层打开时输入框已被预填成
        # 原价（supplier.html:249），所以「键入没落地」不会报任何错——editForm.price
        # 仍是原值，校验全过、保存成功、toast 正常，只有 DB 没变，最终报
        # 「改价未落库: 68.00 != 68.5」，看着像产品 bug。用 input_verified 挡住。
        if price is not None:
            self.input_verified(self.EDIT_PRICE, price, "价格")
        if stock is not None:
            self.input_verified(self.EDIT_STOCK, stock, "库存")
        if price is not None:
            # 提交前再确认一次：弹层若被重渲染会把输入框恢复成原值（值已就位则立即返回）
            ele = self.input_verified(self.EDIT_PRICE, price, "价格(提交前)")
            Tools.log(f"提交前价格框 value={ele.get_attribute('value')!r}（期望 {price}）")
        self.click_until(self.EDIT_SAVE,
                         EC.visibility_of_element_located(self.TOAST), "保存改价")
        # 注意：保存成功后 editTarget 被置空、弹层关闭（supplier.html:265），
        # 所以这里不能再读输入框，否则必然 10s 超时。
        toast = self.get_toast()
        Tools.log(f"保存结果 toast={toast!r}")
        return toast

    def get_toast(self):
        return self.findElement(self.TOAST).text
