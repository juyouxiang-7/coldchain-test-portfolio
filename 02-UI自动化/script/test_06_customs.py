# -*- coding: utf-8 -*-
"""跨境通关管理页面 UI 自动化测试（pytest + PO + allure）

运行：在工程根目录（D:\\py_all_project\\coldchain）执行
    pytest script/test_06_customs.py -v --alluredir report

关键认知（源码事实）：
  1. 通关单号由后端自动生成（CN-时间戳），前端不填
  2. 报关状态机（BUG-38 修复）：0 待申报 -> 1 已申报 -> 2 查验中 -> 3 已放行，
     只允许原地修改或前进一步，跳变/回退被后端 400 拒绝
  3. customs.html 已按响应 code 判断成败（全站仅 3 个页面之一），错误 toast 显示后端 msg
  4. 搜索/状态筛选走后端接口（必须点"查询"）；列表按 create_time desc 排序，
     断言全部按订单号定位行
  5. 保存失败分支弹窗不自动关闭，负向用例清理前需先取消

前置：应用已启动（http://localhost:8084），登录 admin/admin123；
     种子采购单 PO-20260515-001 常驻（通关下拉订单号数据源），通关记录用完即删不残留。
"""
import os
import time

import allure
import pytest

from page.backend_login_page import BackendLoginPage
from page.bk_customs_page import BackendCustoms
from config import LOGIN_USERNAME, LOGIN_PASSWORD

# 种子采购单（通关下拉的数据源，只引用不修改）
SEED_ORDER_NO = "PO-20260515-001"


@pytest.fixture(autouse=True)
def _clean_shared_order_decls():
    """共享单号自清：本文件所有用例前后删除 SEED_ORDER_NO 名下报关单。
    该单号被 test_04 链路用例共用，其失败残留会让「搜索应返回 1 行」与
    同号定位撞行——文件内自清是隔离的最小实现（test_01~05 不建该号报关单，
    test_07+ 在本文件之后）。"""
    from script.h5_helper import ex
    ex("delete from customs_declaration where order_no=%s", (SEED_ORDER_NO,))
    yield
    ex("delete from customs_declaration where order_no=%s", (SEED_ORDER_NO,))

def _my_decl_no(remark):
    """DB 勾稽：取本用例自建报关单的 declaration_no（remark 隔离同号多单）"""
    from script.h5_helper import q1
    row = q1("select declaration_no n from customs_declaration where order_no=%s "
             "and remark=%s order by id desc limit 1", (SEED_ORDER_NO, remark))
    assert row, "自建报关单不存在（remark=%s）" % remark
    return row["n"]


def _db_status_of(decl_no):
    """DB 勾稽：报关单当前状态值"""
    from script.h5_helper import q1
    return q1("select customs_status s from customs_declaration where declaration_no=%s",
              (decl_no,))["s"]


def _assert_deleted_by_api(order_no):
    """API 验证通关记录已删除。清理断言不依赖 toast：
    删除按钮点击 -> toast 弹出存在渲染时序竞态（偶发读空，purchase 页存在同样问题），
    而「行数变化 + API 复查」才是删除成功的可靠证据。"""
    import http.cookiejar as _cj
    import json as _json
    import urllib.request as _req
    cj = _cj.CookieJar()
    op = _req.build_opener(_req.HTTPCookieProcessor(cj))
    r = _req.Request("http://localhost:8084/api/login",
                     data=_json.dumps({"username": "admin", "password": LOGIN_PASSWORD}).encode(),
                     method="POST", headers={"Content-Type": "application/json"})
    op.open(r, timeout=8)
    r2 = _req.Request("http://localhost:8084/customs/list")
    rows = _json.loads(op.open(r2, timeout=8).read().decode()).get("data") or []
    assert all(x.get("orderNo") != order_no for x in rows), \
        f"通关记录 {order_no} 删除后仍存在于列表"



@pytest.fixture
def login(get_driver):
    """登录后台"""
    page = BackendLoginPage(get_driver)
    page.open_url()
    page.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return page


@pytest.fixture
def customs_page(get_driver, login):
    """打开通关管理页面"""
    page = BackendCustoms(get_driver)
    page.open_url()
    time.sleep(1)  # 下拉/列表初始化需 fetch 多个接口
    return page


def _cleanup_decl(cp, order_no):
    """按订单号清理通关记录（容错：不存在则跳过）"""
    try:
        cp.delete_by_order_no(order_no)
        return True
    except Exception:
        return False


@allure.feature("跨境通关管理模块")
class TestBkCustoms:

    @allure.story("页面打开")
    @allure.title("通关管理页面能正常打开")
    def test_customs_page_open(self, get_driver, login):
        """通关管理页面能正常打开（新增通关按钮存在）"""
        page = BackendCustoms(get_driver)
        page.open_url()
        assert page.isElementExist(page.NEW_DECL_BTN), "通关页未加载，新增通关按钮不存在"

    @allure.story("新增通关弹窗")
    @allure.title("点击新增通关打开弹窗，取消可关闭")
    def test_new_modal_open_cancel(self, customs_page):
        """弹窗打开 -> 取消 -> 弹窗关闭"""
        customs_page.click_new_decl()
        assert customs_page.is_modal_open(), "新增通关弹窗未打开"
        customs_page.click_cancel()
        time.sleep(0.5)
        assert not customs_page.is_modal_open(), "点击取消后弹窗未关闭"

    @allure.story("新增通关")
    @allure.title("完整新增-搜索-删除闭环（数据自洽不残留）")
    def test_create_search_delete_closed_loop(self, customs_page):
        """基于种子订单新增通关 -> 搜索精确命中 -> 读自动生成的报关单号 -> 删除"""
        customs_page.click_new_decl()
        customs_page.create_declaration(order_no=SEED_ORDER_NO, remark="闭环测试通关")
        assert customs_page.get_toast() == "添加成功", \
            f"新增通关失败: {customs_page.get_toast()}"
        time.sleep(1)

        # 搜索走后端接口，按订单号精确命中
        customs_page.search(SEED_ORDER_NO)
        time.sleep(1)
        assert customs_page.get_customs_row_count() == 1, \
            f"搜索 {SEED_ORDER_NO} 应返回 1 行，实际 {customs_page.get_customs_row_count()} 行"

        # 报关单号后端自动生成（CN- 前缀）
        decl_no = customs_page.get_decl_no_by_order_no(SEED_ORDER_NO)
        assert decl_no.startswith("CN"), f"报关单号应 CN- 开头，实际: {decl_no}"

        customs_page.delete_by_order_no(SEED_ORDER_NO)
        _assert_deleted_by_api(SEED_ORDER_NO)

    @allure.story("新增通关")
    @allure.title("缺必填字段保存被前端拦截")
    def test_missing_required_intercept(self, customs_page):
        """不选订单号/货物直接保存，前端应拦截并提示必填"""
        customs_page.click_new_decl()
        customs_page.input_origin("泰国")
        customs_page.input_port("磨憨口岸")
        customs_page.click_save()
        toast = customs_page.get_toast()
        assert "必填" in toast, f"缺必填字段应被拦截提示，实际提示: {toast}"
        customs_page.click_cancel()

    @allure.story("列表查询")
    @allure.title("搜索不存在的关键字返回 0 行")
    def test_search_no_result(self, customs_page):
        """搜索不存在的报关单号，列表应为 0 行"""
        customs_page.search("CNZZZ-不存在的报关单")
        time.sleep(1)
        assert customs_page.get_customs_row_count() == 0, "搜索不存在的关键字应返回 0 行"

    @allure.story("列表查询")
    @allure.title("按状态筛选已放行，所有行状态一致")
    def test_filter_status_consistent(self, customs_page):
        """状态筛选走后端接口：筛选'已放行'后所有行状态一致。
        放行种子数据用例内自造（DB 直插 status=2 报关单，跑完清理）——
        历轮回归后列表现存记录全为'报关受阻'，不能依赖外部数据状态。"""
        import pymysql
        conn = pymysql.connect(host='127.0.0.1', port=3306, user='root', password=os.getenv("DB_PASSWORD", ""),
                               database=os.getenv("DB_NAME", "transport_db"), charset='utf8mb4', autocommit=True)
        decl_no = 'UI-SEED-%d' % (int(time.time() * 1000) % 100000000)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "insert into customs_declaration(declaration_no, order_no, cargo_name, origin, "
                    "port, customs_status, remark) values(%s, %s, 'UI筛选种子货', '泰国', '友谊关', 2, 'UI回归种子')",
                    (decl_no, SEED_ORDER_NO))
        finally:
            conn.close()
        try:
            customs_page.filter_status("已放行")
            time.sleep(1)
            statuses = customs_page.get_row_status_texts()
            assert statuses, "筛选'已放行'后列表为空（种子记录未生效）"
            assert all(s == "已放行" for s in statuses), f"存在非'已放行'状态行: {statuses}"
        finally:
            c2 = pymysql.connect(host='127.0.0.1', port=3306, user='root', password=os.getenv("DB_PASSWORD", ""),
                                 database=os.getenv("DB_NAME", "transport_db"), charset='utf8mb4', autocommit=True)
            with c2.cursor() as cur:
                cur.execute("delete from customs_declaration where declaration_no=%s", (decl_no,))
            c2.close()

    @allure.story("状态机")
    @allure.title("合法流转：待申报 -> 已申报（前进一步）")
    def test_status_advance_legal(self, customs_page):
        """新建待申报 -> 编辑改已申报 -> 列表读数更新 -> 删除清理"""
        customs_page.click_new_decl()
        customs_page.create_declaration(order_no=SEED_ORDER_NO, remark="状态推进测试")
        assert customs_page.get_toast() == "添加成功"
        time.sleep(1)

        my_decl = _my_decl_no("状态推进测试")  # DB 隔离：同号多单防撞残留行
        customs_page.update_status_by_order_no(SEED_ORDER_NO, "已申报", decl_no=my_decl)
        assert customs_page.get_toast() == "修改成功", \
            f"合法流转被拒: {customs_page.get_toast()}"
        time.sleep(1)
        assert customs_page.get_status_by_order_no(SEED_ORDER_NO) == "已申报", \
            f"状态应为已申报，实际: {customs_page.get_status_by_order_no(SEED_ORDER_NO)}"
        assert _db_status_of(my_decl) == 1, \
            f"DB 勾稽: 该单状态应为 1(已申报)，实际 {_db_status_of(my_decl)}"

        customs_page.delete_by_order_no(SEED_ORDER_NO)
        _assert_deleted_by_api(SEED_ORDER_NO)

    @allure.story("状态机")
    @allure.title("跳变拒绝：待申报 -> 已放行 被后端 400 拒绝")
    def test_status_jump_rejected(self, customs_page):
        """0 -> 3 跳两步违反状态机（BUG-38 修复），应提示非法流转且状态不变"""
        customs_page.click_new_decl()
        customs_page.create_declaration(order_no=SEED_ORDER_NO, remark="跳变测试")
        assert customs_page.get_toast() == "添加成功"
        time.sleep(1)

        customs_page.update_status_by_order_no(SEED_ORDER_NO, "已放行")
        toast = customs_page.get_toast()
        assert "非法流转" in toast, f"跳变应被拒绝并提示非法流转，实际提示: {toast}"
        time.sleep(1)
        assert customs_page.get_status_by_order_no(SEED_ORDER_NO) == "待申报", \
            "被拒后状态应仍为待申报"

        customs_page.click_cancel()  # 失败分支弹窗不自动关闭
        customs_page.delete_by_order_no(SEED_ORDER_NO)
        _assert_deleted_by_api(SEED_ORDER_NO)

    @allure.story("状态机")
    @allure.title("回退拒绝：已申报 -> 待申报 被后端拒绝")
    def test_status_rollback_rejected(self, customs_page):
        """先合法推进 0->1，再尝试回退 1->0，应被拒绝且状态保持已申报"""
        customs_page.click_new_decl()
        customs_page.create_declaration(order_no=SEED_ORDER_NO, remark="回退测试")
        assert customs_page.get_toast() == "添加成功"
        time.sleep(1)

        my_decl = _my_decl_no("回退测试")
        customs_page.update_status_by_order_no(SEED_ORDER_NO, "已申报", decl_no=my_decl)
        assert customs_page.get_toast() == "修改成功"
        time.sleep(1)

        customs_page.update_status_by_order_no(SEED_ORDER_NO, "待申报", decl_no=my_decl)
        toast = customs_page.get_toast()
        assert "非法流转" in toast, f"回退应被拒绝，实际提示: {toast}"
        time.sleep(1)
        assert customs_page.get_status_by_order_no(SEED_ORDER_NO) == "已申报", \
            "回退被拒后状态应保持已申报"

        customs_page.click_cancel()
        customs_page.delete_by_order_no(SEED_ORDER_NO)
        _assert_deleted_by_api(SEED_ORDER_NO)
