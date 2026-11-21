# -*- coding: utf-8 -*-
"""B 端回收站 PO（recycle.html，BUG-115 软删闭环回归面）

页面结构（2026-11-21 实测）：
  - 三个分类 tab 按钮：供应商 / 商品 / 运输任务（点击后 load() 拉取）
  - 表格行：ID / 名称 / 恢复按钮
  - 恢复走原生 confirm() → 必须预覆写 window.confirm（否则 chromedriver
    收到下一条命令时自动 dismiss，恢复静默失败——P2 已踩过的坑）
  - 后端 /recycle/list 仅实现 supplier/goods 两类（task 类型返回空）
"""
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from base.base_page import BasePage
from config import BASE_URL


class BkRecyclePage(BasePage):
    URL = BASE_URL + "recycle.html"

    TAB_SUPPLIER = (By.XPATH, "//button[contains(.,'供应商') and contains(@class,'btn-sm')]")
    TAB_GOODS = (By.XPATH, "//button[contains(.,'商品') and contains(@class,'btn-sm')]")
    ROWS = (By.XPATH, "//table[@class='data-table']//tbody/tr")
    EMPTY_HINT = (By.XPATH, "//div[contains(.,'该分类暂无已删除数据')]")

    def open_url(self):
        self.driver.get(self.URL)

    def switch_tab(self, tab):
        """切换分类（supplier/goods）并等待表格刷新"""
        self.click(self.TAB_GOODS if tab == "goods" else self.TAB_SUPPLIER)
        time.sleep(0.8)

    def row_names(self):
        """名称列 = 每行第 2 个 td（渲染后 id 与 name 同一文本块，split 行不可靠）"""
        out = []
        for r in self.findElements(self.ROWS):
            tds = r.find_elements(By.TAG_NAME, "td")
            if len(tds) >= 2:
                out.append(tds[1].text.strip())
        return out

    def has_row(self, name):
        return any(name in n for n in self.row_names())

    def restore(self, name):
        """恢复指定行：预覆写原生 confirm 后点击，等待行消失"""
        self.driver.execute_script(
            "window.confirm = function(){ return true; }; window.alert = function(){};")
        row = self.findElement((By.XPATH,
            "//table[@class='data-table']//tbody/tr[td[2][contains(.,'%s')]]" % name))
        row.find_element(By.XPATH, ".//button[contains(.,'恢复')]").click()
        WebDriverWait(self.driver, 10).until(
            lambda d: not d.find_elements(
                By.XPATH,
                "//table[@class='data-table']//tbody/tr[td[2][contains(.,'%s')]]" % name))
