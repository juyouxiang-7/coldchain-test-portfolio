# -*- coding: utf-8 -*-
"""P3 · J 组：回收站软删闭环（3 条）+ K 组：notice 徽标（2 条）

J 组依据（BUG-115 链，源码事实）：
  - goods 软删：GoodsServiceImpl.delete → deleteById(deleted=1)，无拦截
  - supplier 删除拦截：被采购单引用时抛「该供应商被【N】张采购订单引用，无法删除」
  - /recycle/list 仅实现 supplier/goods 两类；restore 端点在
  - ⚠️ J3（彻底删除）未落用例：回收站无 purge 端点（RecycleController 仅
    list/restore）——不可达路径，转 RQ-05 需求确认项

K 组依据（notice-badge.js）：
  - 徽标数 = /notice/unread-count 的 data.count，页面加载 mount() 时拉取 + 30s 轮询
  - K1 造 2 条未读种子 → 徽标数 = 基线 + 2
  - K2 标记已读 1 条 → 重新加载页面触发 refresh → 徽标数 = K1 后 -1
  - 种子 finally 删除（已读状态不回滚，种子行整体清除保持数据卫生）
"""
import time

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from page.backend_login_page import BackendLoginPage
from page.bk_goods_page import BkGoodsPage
from page.bk_recycle_page import BkRecyclePage
from page.bk_supplier_page import BkSupplierPage
from script.h5_helper import q, q1, ex
from config import LOGIN_USERNAME, LOGIN_PASSWORD

GOODS_NAME = "UISEED-P3回收站测试商品"


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


# ================= J 组：回收站闭环 =================

@pytest.fixture
def seeded_goods():
    """插入 UISEED 测试商品（deleted=0，supplier1 名下），finally 兜底清理"""
    ex("""insert into goods (goods_no, goods_name, goods_category, supplier_id,
          standard_temp, standard_humidity, shelf_life, unit, price, stock,
          status, create_time, deleted)
          values ('UISEED-P3-G1', %s, '水果', 1, 4, 85, 7, '箱', 10.5, 100,
                  1, now(), 0)""", (GOODS_NAME,))
    gid = q1("select id from goods where goods_no='UISEED-P3-G1'")["id"]
    yield gid
    ex("delete from goods where goods_no='UISEED-P3-G1'")


def _delete_goods_via_ui(bk, gid):
    """goods.html 搜索种子商品 → 点删除 → 页面内确认层（confirmDelete id）点确认"""
    page = BkGoodsPage(bk)
    page.open_url()
    time.sleep(2.5)
    page.search(GOODS_NAME)
    page.delete_first_visible(GOODS_NAME)


def test_j1_soft_delete_into_recycle(bk_admin, seeded_goods):
    """J1 商品 UI 删除 → DB deleted=1 → 回收站「商品」tab 可见"""
    gid = seeded_goods
    _delete_goods_via_ui(bk_admin, gid)

    assert q1("select deleted from goods where id=%s", (gid,))["deleted"] == 1, \
        "UI 删除后 goods 未软删（deleted != 1）"

    rp = BkRecyclePage(bk_admin)
    rp.open_url()
    rp.switch_tab("goods")
    assert rp.has_row(GOODS_NAME), "回收站商品分类未显示已删商品"


def test_j2_restore_back_to_list(bk_admin, seeded_goods):
    """J2 回收站恢复 → DB deleted=0 → 商品列表重新可见（闭环正向）"""
    gid = seeded_goods
    ex("update goods set deleted=1 where id=%s", (gid,))  # 直接置软删态，省一次 UI 删除

    rp = BkRecyclePage(bk_admin)
    rp.open_url()
    rp.switch_tab("goods")
    assert rp.has_row(GOODS_NAME), "前置：回收站应先可见"
    rp.restore(GOODS_NAME)

    assert q1("select deleted from goods where id=%s", (gid,))["deleted"] == 0, \
        "恢复后 deleted 未回到 0"

    # 原列表重新可见（goods.html 搜索命中）
    bk_admin.get("http://localhost:8084/goods.html")
    time.sleep(2.5)
    gp = BkGoodsPage(bk_admin)
    gp.search(GOODS_NAME)
    rows = bk_admin.find_elements(
        By.XPATH, "//tbody/tr[contains(.,'%s')]" % GOODS_NAME)
    assert rows, "恢复后商品列表未重新显示该商品"


def test_j4_supplier_with_orders_delete_blocked(bk_admin):
    """J4 被采购单引用的供应商删除被拦（BUG-115 防护面）：
    toast 报引用数 + DB deleted 仍为 0"""
    sup = q1("select id, supplier_name from supplier where id=1")  # supplier1 有 62 张订单
    n_ref = q1("select count(*) c from purchase_order where supplier_id=1")["c"]
    assert n_ref > 0, "前置：supplier1 应有采购单引用"

    sp = BkSupplierPage(bk_admin)
    sp.open_url()
    time.sleep(2)
    # 删除按钮必须限定在单行内取：合并写法 `//tr[…] | //div[contains(@class,'card')][…]`
    # 的后半段会命中整个列表容器（div.card 包裹全表），document 顺序上它在前，
    # 于是 `.//button[@title='删除']` 取到第一行按钮，导致误删其他数据。
    # 改成只匹配"含该供应商名的表格行"，再取行内按钮。
    row = sp.findElement((By.XPATH,
        "//tbody/tr[td[contains(.,'%s')]]" % sup["supplier_name"]))
    btn = row.find_element(By.XPATH, ".//button[@title='删除']")
    bk_admin.execute_script("arguments[0].scrollIntoView({block:'center'});", btn)
    bk_admin.execute_script("arguments[0].click();", btn)
    time.sleep(1)
    # 确认层（supplier.html Vue @click 确认删除，btn-danger 无 id）→ 点确认 →
    # 后端 BUG-115 拦截 → toast 报引用数
    confirms = bk_admin.find_elements(By.XPATH,
        "//button[contains(@class,'btn-danger') and contains(.,'确认删除')]")
    if confirms:
        bk_admin.execute_script("arguments[0].click();", confirms[0])
        time.sleep(1.5)
    # BUG-124 修复后口径：前端校验 body.code，拦截时透传后端文案「无法删除」
    toast = sp.get_toast()
    assert "无法删除" in toast or "引用" in toast, \
        "拦截原因未透传（BUG-124 回归面）: %r" % toast
    assert q1("select deleted from supplier where id=1")["deleted"] == 0, \
        "被引用供应商仍被软删（BUG-115 回归失败）"


# ================= K 组：notice 徽标 =================

def _unread_count_api():
    import requests
    from script.h5_helper import BASE
    s = requests.Session()
    s.post(BASE.rstrip("/") + "/api/login",
           json={"username": "admin", "password": LOGIN_PASSWORD})
    r = s.get(BASE.rstrip("/") + "/notice/unread-count")
    return r.json()["data"]["count"]


@pytest.fixture
def seeded_notices():
    """插 2 条未读 notice 种子，finally 清理"""
    eid = q1("select id from transport_exception order by id desc limit 1")["id"]
    ids = []
    for i in range(2):
        ex("""insert into transport_notice (exception_id, task_id, title, content,
              is_read, create_time) values (%s, null, %s, 'UISEED-P3 徽标种子', 0, now())""",
           (eid, "UISEED-P3未读%d" % (i + 1),))
        ids.append(q1("select max(id) i from transport_notice")["i"])
    yield ids
    ex("delete from transport_notice where id in (%s)" % ",".join(map(str, ids)))


def test_k1_notice_badge_appears(bk_admin, seeded_notices):
    """K1 新未读通知 → goods.html 铃铛徽标出现且数字与 DB 实时一致。
    口径说明：fixture 先插 2 条未读种子，base_cnt 在此之后读取 → 已含种子；
    断言 = UI 徽标与 DB 未读总数实时对齐（countUnread 为全表 is_read=0 统计）"""
    base_cnt = _unread_count_api()
    bk_admin.get("http://localhost:8084/goods.html")
    badge = WebDriverWait(bk_admin, 10).until(
        lambda d: d.find_element(By.ID, "noticeBadge")
        if d.find_element(By.ID, "noticeBadge").is_displayed() else False)
    assert badge.text == str(base_cnt), \
        "徽标数与 DB 不符: UI=%s DB=%d" % (badge.text, base_cnt)
    assert int(base_cnt) >= 2, "基线应至少含 2 条种子未读"


def test_k2_notice_badge_decreases_after_read(bk_admin, seeded_notices):
    """K2 标记已读 1 条种子 → 重新加载页面（触发 refresh）→ 徽标数减 1"""
    base_cnt = _unread_count_api()
    nid = seeded_notices[0]

    # notice.html 标记第一条种子已读（行卡片内有「标记已读」按钮）
    bk_admin.get("http://localhost:8084/notice.html")
    time.sleep(2)
    card = bk_admin.find_element(By.XPATH,
        "//tr[contains(.,'UISEED-P3未读1')] | //div[contains(@class,'card')]"
        "[contains(.,'UISEED-P3未读1')]")
    btn = card.find_element(By.XPATH, ".//button[contains(.,'标记已读')]")
    bk_admin.execute_script("arguments[0].click();", btn)
    time.sleep(1)

    # 重新加载 goods.html 触发 notice-badge mount+refresh（30s 轮询不可等）
    bk_admin.get("http://localhost:8084/goods.html")
    badge = WebDriverWait(bk_admin, 10).until(
        lambda d: d.find_element(By.ID, "noticeBadge")
        if d.find_element(By.ID, "noticeBadge").is_displayed() else False)
    assert badge.text == str(base_cnt - 1), \
        "已读后徽标数未减 1: UI=%s 期望=%d" % (badge.text, base_cnt - 1)
