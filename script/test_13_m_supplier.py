# -*- coding: utf-8 -*-
"""套件 E：H5 供应商工作台（2 条，评审清单 E1~E2，暂列）"""
import pytest

from page.m_login_page import MLoginPage
from page.m_supplier_page import MSupplierPage
from script.h5_helper import SUPPLIER1, q1, ex

pytestmark = []


@pytest.fixture
def spage(m_driver):
    lp = MLoginPage(m_driver)
    lp.open_url()
    lp.login_staff("供应商", SUPPLIER1[0], SUPPLIER1[1], "m/supplier.html")
    return MSupplierPage(m_driver)


def test_e1_goods_edit_price(spage):
    """E1 商品编辑保存 → DB goods.price 勾稽（用后恢复原价）"""
    goods = q1("select id, goods_name, price from goods where supplier_id="
               "(select id from supplier where username='supplier1') and deleted=0 "
               "and status=1 order by id limit 1")
    assert goods, "supplier1 无可编辑商品"
    old_price = float(goods["price"])
    new_price = round(old_price + 0.5, 2)
    try:
        spage.open_url()
        spage.open_edit(goods["goods_name"])
        spage.save_edit(price=new_price)
        row = q1("select price from goods where id=%s", (goods["id"],))
        assert float(row["price"]) == new_price, "改价未落库: %s != %s" % (row["price"], new_price)
    finally:
        ex("update goods set price=%s where id=%s", (old_price, goods["id"]))


def test_e2_supplier_summary_display(spage):
    """E2 订单汇总页展示：已收/待收金额与 DB 勾稽"""
    spage.open_url()
    spage.waitForElementVisible(spage.SUMMARY_CARD)
    # 页面结构：金额在「¥fmt(amount)」div，下方 label 是「已收 N 单」——不能按「已收」抓金额
    card = spage.findElement(spage.SUMMARY_CARD)
    amounts = [el.text for el in card.find_elements(
        __import__("selenium.webdriver.common.by", fromlist=["By"]).By.XPATH,
        ".//div[contains(@style,'font-weight') and contains(.,'¥')]")]
    from script.h5_helper import login_supplier, BASE
    s = login_supplier()
    api = s.get(BASE + "/m/supplier/summary").json()["data"]
    def _num(s_):
        return float(s_.replace("¥", "").replace(",", "").strip())
    assert len(amounts) >= 3, "汇总卡未展示三栏金额: %s" % amounts
    assert abs(_num(amounts[0]) - float(api["paidAmount"])) < 0.01, \
        "已收金额不符: UI=%s API=%s" % (amounts[0], api["paidAmount"])
    assert abs(_num(amounts[1]) - float(api["unpaidAmount"])) < 0.01, \
        "待收金额不符: UI=%s API=%s" % (amounts[1], api["unpaidAmount"])
