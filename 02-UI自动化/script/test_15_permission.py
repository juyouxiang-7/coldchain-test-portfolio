# -*- coding: utf-8 -*-
"""套件 G+H：权限可见性与删自己/错误响应/空态（12 条，评审清单 G1~G6 + H1~H6）

对应 docs/ui-test-case-review.md P2 批 G/H 组。
关键事实：
  - 后台页面【无前端权限裁剪】：viewer1（权限码空数组）能看到全部菜单与按钮
  - 安全底线由后端拦截兜底：写操作 403「权限不足，该操作需要权限：biz:write」
  - G1/G3 按评审预期（前端应裁剪）实测不符 → 以 xfail 标记提 BUG-122 待用户裁决
"""
import time

import pytest
from selenium.webdriver.common.by import By

from page.backend_login_page import BackendLoginPage
from page.bk_user_page import BkUserPage
from page.bk_role_page import BkRolePage
from page.bk_customs_page import BackendCustoms
from script.h5_helper import q, q1, ex, login_admin, SEED_TAG
from config import BASE, LOGIN_USERNAME, LOGIN_PASSWORD

pytestmark = []

VIEWER = ("viewer1", LOGIN_PASSWORD)


@pytest.fixture
def bk(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(*VIEWER)
    return m_driver


@pytest.fixture
def bk_admin(m_driver):
    lp = BackendLoginPage(m_driver)
    lp.open_url()
    lp.login(LOGIN_USERNAME, LOGIN_PASSWORD)
    return m_driver


# ================= G 组：权限（6 条） =================

def test_g1_write_buttons_disabled(bk):
    """G1 无写权限角色登录后台 → 写按钮全部禁用且有明确提示（auth.js 禁用态回归面，
    原「菜单不显示」预期经证实为设计行为——读开放模型仅隐藏 system 入口；BUG-122 已撤销）"""
    bk.get(BASE + "/goods.html")
    time.sleep(2.5)
    btns = bk.find_elements(By.XPATH, "//button[contains(.,'新增')]")
    assert btns, "goods 页应有新增按钮"
    for b in btns:
        assert b.get_attribute("disabled"), "写按钮未禁用: %s" % b.text
        assert "无写权限" in (b.get_attribute("title") or ""), "禁用按钮缺提示文案: %s" % b.text
    # system 页入口对无 system:manage 角色隐藏（auth.js hideSystemNav 置 display:none；
    # ⚠️ find_elements 仍能找到 DOM 节点，必须断言可见性而非存在性）
    sys_nav = [a for a in bk.find_elements(By.XPATH, "//a[contains(@href,'user.html')]")
               if a.is_displayed()]
    assert not sys_nav, "无 system:manage 角色不应见用户管理入口"


def test_g2_direct_url_read_allowed(bk):
    """G2 只读角色直连受控 URL → 数据可读（权限模型：读开放）、写端点仍拒（G6 验证）。
    修正说明：评审预期「无数据渲染」与权限模型不符——只读角色的职责就是读，list 接口无权限注解属设计。"""
    bk.get(BASE + "/goods.html")
    time.sleep(2)
    body = bk.find_element(By.TAG_NAME, "body").text
    assert len(body.strip()) > 50, "页面未正常渲染"
    # 数据区有内容（goods/list 开放读取）即可，写拦截由 G6 断言


def test_g3_no_permission_button_rejected(bk):
    """G3 无权限按钮：禁用态（auth.js）+ 后端 403 兜底，无落库（双保险）"""
    bk.get(BASE + "/goods.html")
    time.sleep(2.5)
    before = q("select count(*) c from goods where deleted=0")[0]["c"]
    btns = bk.find_elements(By.XPATH, "//button[contains(.,'新增')]")
    assert btns and all(b.get_attribute("disabled") for b in btns), \
        "新增按钮应处于禁用态"
    # 兜底验证：绕过禁用态直接发写请求，后端仍 403
    r = bk.execute_script("""
        return fetch('/goods/add', {method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({goodsNo:'UISEED-G3', goodsName:'x', supplierId:1,
                                  standardTemp:4, stock:1, price:1})})
            .then(r2 => r2.json()).then(j => JSON.stringify({code: j.code}));
    """)
    import json as _json
    assert _json.loads(r)["code"] == 403, "后端兜底失效"
    assert q("select count(*) c from goods where deleted=0")[0]["c"] == before


def test_g4_role_permission_change_effective(bk_admin):
    """G4 角色权限变更 → 重新登录后生效（API 改配置 + UI 验证数据可见性变化，用后恢复）

    2026-12-12 修复：原来硬编码 role id=3 / roleCode=VIEWER，云端 viewer1 的 role_id 实际是 4，
    于是「改 role3 的权限 → viewer1（role4）当然不生效」，用例把数据假设错误报成了产品缺陷。
    改为按 viewer1 的真实 role_id 反查角色后操作，并恢复该角色的原有权限集合（不是清空）。
    """
    import requests
    # 按库里的真实关联取角色，不再硬编码
    urow = q1("select id, role_id from sys_user where username=%s", (VIEWER[0],))
    assert urow and urow.get("role_id"), "viewer1 不存在或未绑定角色: %s" % (urow,)
    role_id = urow["role_id"]
    role = q1("select id, role_name, role_code from sys_role where id=%s", (role_id,))
    assert role, "viewer1 绑定的角色不存在: role_id=%s" % role_id
    perm = q1("select id from sys_permission where permission_code='biz:write'")
    assert perm, "biz:write 权限点不存在"
    perm_id = perm["id"]
    old_ids = [r["permission_id"] for r in q(
        "select permission_id from sys_role_permission where role_id=%s", (role_id,))]
    new_ids = old_ids + ([perm_id] if perm_id not in old_ids else [])

    s = login_admin()
    try:
        r = s.put(BASE + "/role/update",
                  json={"id": role_id, "roleName": role["role_name"],
                        "roleCode": role["role_code"], "permissionIds": new_ids}, timeout=10)
        assert r.json().get("code") == 200, "role/update 未成功: %s" % r.text[:300]
        # viewer1 重新登录 → /api/me 权限含 biz:write
        v = requests.Session()
        lr = v.post(BASE + "/api/login",
                    json={"username": VIEWER[0], "password": VIEWER[1]}, timeout=10)
        assert lr.json().get("code") == 200, "viewer1 登录失败: %s" % lr.text[:300]
        me = v.get(BASE + "/api/me", timeout=10).json().get("data") or {}
        perms = me.get("permissions", [])
        assert "biz:write" in perms, \
            ("权限变更未生效: role_id=%s perms=%s me=%s（role/update 返回 %s）"
             % (role_id, perms, me, r.text[:200]))
        # UI 面：viewer1 登录后台 goods 页可见业务数据
        from page.backend_login_page import BackendLoginPage
        bk_admin.delete_all_cookies()  # 需先清 admin 会话再切 viewer1
        lp = BackendLoginPage(bk_admin)
        lp.open_url()
        lp.login(*VIEWER)
        bk_admin.get(BASE + "/goods.html")
        time.sleep(2)
        body = bk_admin.find_element(By.TAG_NAME, "body").text
        assert "金枕头榴莲" in body, "授权后数据应可见"
    finally:
        # 恢复该角色原有权限集合（不是无条件清空——若 viewer1 的真实角色本来就有权限，清空会破坏基线）
        s.put(BASE + "/role/update",
              json={"id": role_id, "roleName": role["role_name"],
                    "roleCode": role["role_code"], "permissionIds": old_ids}, timeout=10)


def test_g5_expired_session_guides_relogin(bk):
    """G5 会话过期后直达受限页 → 接口 401 且页面被送回 login.html（BUG-126 修复后口径）。

    历史说明：BUG-126 修复前 auth.js 的 apply() 在 cached 为空时直接 return，
    三条守卫全不执行，页面停在原地址渲染空壳（导航齐全、按钮可点），
    当时的预期被"对齐"成「接口 401、页面不崩」——那其实是在将就缺陷。
    修复后恢复本用例的原始意图：会话不可用应引导重新登录。
    """
    bk.delete_all_cookies()
    bk.get(BASE + "/goods.html")
    time.sleep(2.5)
    assert bk.current_url.split("/")[-1].split("?")[0] == "login.html", \
        "会话过期直达 goods.html 应被送回 login.html，实际停在 %s" % bk.current_url
    r = bk.execute_script("""
        return fetch('/goods/list', {credentials:'include'}).then(r2 => r2.json())
            .then(j => JSON.stringify({code: j.code, msg: j.msg}));
    """)
    import json as _json
    body = _json.loads(r)
    assert body["code"] == 401, "会话过期数据接口应 401: %s" % body
    assert "系统繁忙" not in (body["msg"] or ""), "不应兜成 500 语义"


def test_g6_forbidden_write_clear_message(bk):
    """G6 越权写操作被拒 → 提示明确含「权限不足」（viewer1 在 goods 页触发写请求）"""
    bk.get(BASE + "/goods.html")
    time.sleep(2)
    # 页面上下文内以登录态发写请求（模拟只读用户越权操作）
    r = bk.execute_script("""
        return fetch('/goods/add', {method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({goodsNo:'UISEED-G6', goodsName:'x', supplierId:1,
                                  standardTemp:4, stock:1, price:1})})
            .then(r2 => r2.json())
            .then(j => JSON.stringify({code: j.code, msg: j.msg}));
    """)
    import json as _json
    body = _json.loads(r)
    assert body["code"] == 403 and "权限不足" in body["msg"], \
        "403 提示应明确: %s" % body


# ================= H 组：删自己/错误响应/空态（6 条） =================

def test_h1_delete_self_blocked(bk_admin):
    """H1 admin 在 user 页删除自己 → 被拦（BUG-109 修复的 UI 面）"""
    page = BkUserPage(bk_admin)
    page.open_url()
    time.sleep(1.5)
    toast = page.delete_user("admin")
    assert "不能删除当前登录账号" in toast, "删自己提示不符: %s" % toast
    assert q("select count(*) c from sys_user where username='admin'")[0]["c"] == 1


def test_h2_delete_other_ok(bk_admin):
    """H2 admin 新建一次性账号并删除 → 成功（正反向成对；DB 勾稽）"""
    page = BkUserPage(bk_admin)
    page.open_url()
    time.sleep(1)
    uname = "uiseedH2" + SEED_TAG[-6:]
    # UI 新增
    page.click(page.NEW_BTN)
    page.input((By.ID, "modalUsername"), uname)
    page.input((By.ID, "modalRealName"), "H2临时")
    page.input((By.ID, "modalPassword"), "Uiseed123@")
    page.submit_modal()
    time.sleep(1)
    assert q("select count(*) c from sys_user where username=%s", (uname,))[0]["c"] == 1, "新建用户未落库"
    # UI 删除
    toast = page.delete_user(uname)
    assert "成功" in toast or "删除" in toast, "删除提示不符: %s" % toast
    # sys_user 为物理删除（无 deleted 列）：删除后行不存在
    assert q("select count(*) c from sys_user where username=%s", (uname,))[0]["c"] == 0, "用户未删除"


def test_h3_role_create_with_permissions(bk_admin):
    """H3 role 页新增角色+权限包 → sys_role/sys_role_permission 勾稽（BUG-110 事务面），用后删"""
    page = BkRolePage(bk_admin)
    page.open_url()
    time.sleep(1)
    rname = "UISEED-H3角色" + SEED_TAG[-6:]
    page.open_new_modal()
    page.fill(name=rname, desc="P2 临时角色")
    page.check_permission("biz:write")
    page.submit()
    time.sleep(1)
    role = q1("select id from sys_role where role_name=%s", (rname,))
    assert role, "角色未落库"
    perm = q1("select count(*) c from sys_role_permission where role_id=%s", (role["id"],))["c"]
    assert perm == 1, "权限包未落库: %s" % perm
    ex("delete from sys_role_permission where role_id=%s", (role["id"],))
    ex("delete from sys_role where id=%s", (role["id"],))


def test_h4_method_mismatch_explicit_response(bk_admin):
    """H4 Method 不匹配 → 显式 405 JSON（BUG-118 修复面），非 500 白页"""
    bk_admin.get(BASE + "/goods.html")
    time.sleep(1.5)
    r = bk_admin.execute_script("""
        return fetch('/goods/list', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'})
            .then(r2 => r2.json()).then(j => JSON.stringify({status: j.code, msg: j.msg}));
    """)
    import json as _json
    body = _json.loads(r)
    assert body["status"] == 405, "Method 不匹配应显式 405: %s" % body
    assert body["msg"], "应带明确 msg"


def test_h5_bad_param_explicit_response(bk_admin):
    """H5 参数非法 → 显式 400 JSON（BUG-118 修复面），非 500 白页"""
    bk_admin.get(BASE + "/goods.html")
    time.sleep(1.5)
    r = bk_admin.execute_script("""
        return fetch('/goods/add', {method:'POST', headers:{'Content-Type':'application/json'},
            body: 'not-json'}).then(r2 => r2.json())
            .then(j => JSON.stringify({status: j.code}));
    """)
    import json as _json
    body = _json.loads(r)
    assert body["status"] == 400, "参数非法应显式 400: %s" % body


def test_h6_list_empty_state(bk_admin):
    """H6 列表搜索无结果 → 友好空态（非报错非白屏）"""
    page = BackendCustoms(bk_admin)
    page.open_url()
    page.search("UISEED-不存在的单号-XYZ")
    time.sleep(0.8)
    rows = page.get_customs_row_count()
    assert rows == 0, "搜索不存在关键字应无结果行"
    body = bk_admin.find_element(By.TAG_NAME, "body").text
    assert any(k in body for k in ("暂无", "无数据", "没有", "空")), "应有空态提示: %s" % body[:200]
