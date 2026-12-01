# -*- coding: utf-8 -*-
"""B 端商品页 PO（goods.html，P3 回收站闭环用）

页面形态（2026-11-21 实测）：
  - 原生 JS 渲染（非 Vue），删除走页面内确认层（id=confirmDelete）
  - 搜索框 input + 查询按钮触发列表过滤
  - 删除按钮 onclick="deleteGoods(id)"，行卡片含商品名
"""
import time

from selenium.webdriver.common.by import By

from base.base_page import BasePage
from config import BASE_URL


class BkGoodsPage(BasePage):
    URL = BASE_URL + "goods.html"

    SEARCH_INPUT = (By.XPATH, "//input[@placeholder='搜索商品名称或编号']"
                              " | //input[contains(@placeholder,'搜索')]")
    QUERY_BTN = (By.XPATH, "//button[contains(.,'查询') or contains(.,'搜索')]")
    CONFIRM_DELETE = (By.ID, "confirmDelete")
    TOAST = (By.XPATH, "//div[contains(translate(@style,' ',''),'position:fixed')]")

    def open_url(self):
        self.driver.get(self.URL)

    def search(self, keyword):
        self.input(self.SEARCH_INPUT, keyword)
        try:
            self.click(self.QUERY_BTN)
        except Exception:
            pass  # 部分搜索框回车即过滤
        time.sleep(1.2)

    def delete_first_visible(self, name):
        """删除名称含 name 的可见行（行内删除按钮 onclick 含 deleteGoods）"""
        row = self.findElement((By.XPATH, "//tbody/tr[contains(.,'%s')]" % name))
        btn = row.find_element(By.XPATH, ".//button[contains(@onclick,'deleteGoods')]")
        self.driver.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
        self.driver.execute_script("arguments[0].click();", btn)
        time.sleep(0.8)
        cd = self.findElement(self.CONFIRM_DELETE)
        self.driver.execute_script("arguments[0].click();", cd)
        time.sleep(1.2)

    def visible_rows(self):
        return [r.text for r in self.findElements((By.XPATH, "//tbody/tr[td]"))]
