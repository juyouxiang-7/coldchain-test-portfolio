import uuid

from pages.backend import RegisterPage

from utils import queries as Q
from utils.seed import cleanup_sys_user

def test_register_page_frontend_validation(anon_page):
    username = "pwreg" + uuid.uuid4().hex[:8]
    rp = RegisterPage(anon_page).open()

    msg = rp.try_register_invalid(username, "PW注册", "abc123", "abc123")
    assert msg == "密码需至少8位，且包含大小写字母、数字和特殊字符(@$!%*?&)", \
        f"弱密码提示不符: {msg}"

    msg2 = rp.try_register_invalid(username, "PW注册", "PwTest@1234", "PwTest@9999")
    assert msg2 == "两次输入的密码不一致", f"确认密码不一致提示不符: {msg2}"

    msg3 = rp.try_register_invalid("", "PW注册", "PwTest@1234", "PwTest@1234")
    assert msg3 == "请填写所有必填信息", f"必填提示不符: {msg3}"

    assert Q.user_id_by_username(username) is None, \
        "前端拦截失败仍写入了用户"

def test_register_page_success_creates_viewer(anon_page):
    username = "pwreg" + uuid.uuid4().hex[:8]
    try:
        rp = RegisterPage(anon_page).open()
        msgs = rp.register(username, "PW注册用户", "PwTest@1234", "PwTest@1234")
        assert "注册成功" in msgs[-1], f"注册成功提示不符: {msgs}"
        rp.expect_url_contains("/login.html")

        row = Q.user_by_username(username)
        assert row and row["real_name"] == "PW注册用户", f"注册用户未落库: {row}"
        assert row["role_id"] == 3 and row["status"] == 1, \
            f"自助注册应默认只读查看员且启用: {row}"
    finally:
        cleanup_sys_user(username)
