/**
 * auth.js — B 端统一权限守卫（BUG-73 / 权限体系施工第 3 步）
 *
 * 用法：页面 </body> 前引一行 <script src="js/auth.js"></script>，无需其他改动。
 * 自动行为：
 *   1. fetch /api/me 取当前用户权限码（Session 鉴权）
 *   2. 无 system:manage → 隐藏侧边栏/导航中的 用户管理/角色管理 入口
 *   3. user.html / role.html 无 system:manage → 全屏「无权限访问」遮罩
 *   4. 无 biz:write → 禁用写操作按钮（新增/添加/编辑/删除/修改/保存/绑定/解绑/导入/导出），
 *      MutationObserver 盯动态渲染的行按钮
 *   5. /api/me 返回 401（未登录或会话过期）→ 直接 location.replace 回 login.html，
 *      不渲染空壳（BUG-126；网络异常不触发，避免误踢）
 * 数据口径与后端 PermissionInterceptor 一致（admin roleId=1 全量）。
 */
(function () {
    'use strict';

    var cached = null;          // {user, permissions[]}
    var pending = false;
    var PUBLIC_PAGES = ['login.html', 'register.html', 'm/'];

    function isPublicPage() {
        var p = location.pathname;
        return PUBLIC_PAGES.some(function (x) { return p.indexOf(x) !== -1; });
    }

    function load() {
        if (cached || pending) return Promise.resolve(cached);
        pending = true;
        return fetch('/api/me', {
            credentials: 'include',
            headers: { 'X-Requested-With': 'XMLHttpRequest' }
        })
            .then(function (r) {
                // 保留 HTTP 状态：401 与"网络抖动"必须区分开，
                // 否则一次请求失败就把用户踢回登录页
                var st = r.status;
                return r.json().then(function (j) { return { st: st, j: j }; });
            })
            .then(function (res) {
                var j = res.j;
                cached = (j && j.code === 200 && j.data) ? j.data : null;
                pending = false;
                if (!cached && (res.st === 401 || (j && j.code === 401))) {
                    toLogin();      // BUG-126：未登录/会话失效 → 回登录页，别渲染空壳
                    return null;
                }
                apply();
                return cached;
            })
            .catch(function () {
                pending = false;
                return null;
            });
    }

    /* BUG-126：未登录（或会话过期）直达后台页时回登录页
       —— 之前 apply() 里 `if (!cached) return;` 让三条守卫全部跳过，
          用户看到完整导航 + 可点按钮 + "退出登录"，但所有接口都是 401。 */
    function toLogin() {
        if (isPublicPage()) return;
        location.replace('login.html');
    }

    function has(perm) {
        return !!(cached && cached.permissions && cached.permissions.indexOf(perm) !== -1);
    }

    /* 1. 隐藏系统管理导航入口（无 system:manage） */
    function hideSystemNav() {
        if (has('system:manage')) return;
        document.querySelectorAll('a[href="user.html"], a[href="role.html"], a[href="audit.html"], a[href="./user.html"], a[href="./role.html"], a[href="./audit.html"]')
            .forEach(function (a) { a.style.display = 'none'; });
    }

    /* 2. 系统管理页整页遮罩（无 system:manage） */
    function blockSystemPage() {
        if (has('system:manage')) return;
        var p = location.pathname.split('/').pop();
        if (p !== 'user.html' && p !== 'role.html' && p !== 'audit.html') return;
        if (document.getElementById('authDenyOverlay')) return;
        var ov = document.createElement('div');
        ov.id = 'authDenyOverlay';
        ov.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#f7f8fa;display:flex;align-items:center;justify-content:center';
        ov.innerHTML = '<div style="text-align:center"><div style="font-size:52px">🔒</div>' +
            '<div style="font-size:17px;font-weight:600;margin-top:12px;color:#2d3748">无权限访问</div>' +
            '<div style="font-size:13px;color:#8a94a6;margin-top:8px">当前账号无系统管理权限（需要 system:manage），请联系管理员</div>' +
            '<a href="index.html" style="display:inline-block;margin-top:18px;padding:9px 22px;background:#2f855a;color:#fff;border-radius:8px;text-decoration:none;font-size:14px">返回工作台</a></div>';
        document.body.appendChild(ov);
    }

    /* 3. 禁用写操作按钮（无 biz:write）；MutationObserver 补位动态渲染的行按钮 */
    var WRITE_RE = /(新增|添加|编辑|删除|修改|保存|绑定|解绑|导入|导出|上架|下架|结算|确认出发|确认到达|上报|处理|分配)/;
    var WRITE_TITLE_RE = /(edit|delete|add|bind|export|del)/i;

    function isWriteButton(b) {
        if (b.disabled || b.dataset.authGuard) return false;
        var t = (b.textContent || '').trim();
        var ti = b.getAttribute('title') || '';
        return WRITE_RE.test(t) || WRITE_TITLE_RE.test(ti);
    }

    function disableWrites() {
        if (has('biz:write')) return;
        document.querySelectorAll('button').forEach(function (b) {
            if (isWriteButton(b)) {
                b.disabled = true;
                b.dataset.authGuard = '1';
                b.title = '当前账号无写权限（biz:write）';
                b.style.opacity = '0.45';
                b.style.cursor = 'not-allowed';
            }
        });
    }

    function apply() {
        if (!cached) return;
        hideSystemNav();
        blockSystemPage();
        disableWrites();
    }

    function ready(fn) {
        if (document.readyState !== 'loading') { fn(); }
        else { document.addEventListener('DOMContentLoaded', fn); }
    }

    if (!isPublicPage()) {
        ready(function () {
            load();
            // 动态渲染的表格行按钮：DOM 变化后补位禁用
            var mo = new MutationObserver(function () {
                if (cached) {
                    hideSystemNav();
                    disableWrites();
                }
            });
            mo.observe(document.body, { childList: true, subtree: true });
        });
    }

    /* 暴露给页面用的最小 API（后续页面级细粒度控制可用） */
    window.Auth = {
        load: load,
        has: has,
        user: function () { return cached ? cached.user : null; }
    };
})();
