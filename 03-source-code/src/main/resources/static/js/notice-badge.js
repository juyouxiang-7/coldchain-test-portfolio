/**
 * F-02：导航铃铛角标（B 端公共脚本，引入即生效）
 * 放在 .topbar-actions 前；未读数来自 /notice/unread-count；点击跳 notice.html
 */
(function () {
  function mount() {
    var actions = document.querySelector('.topbar-actions');
    var topbar = document.querySelector('.topbar');
    if (!actions || !topbar || document.getElementById('noticeBell')) return;
    var bell = document.createElement('a');
    bell.id = 'noticeBell';
    bell.href = '/notice.html';
    bell.title = '温控越界告警';
    bell.style.cssText = 'position:relative;margin-right:16px;text-decoration:none;font-size:19px;color:var(--color-secondary,#4a5568)';
    bell.innerHTML = '🔔<span id="noticeBadge" style="display:none;position:absolute;top:-7px;right:-9px;min-width:17px;height:17px;line-height:17px;text-align:center;border-radius:9px;background:#e53e3e;color:#fff;font-size:10px;padding:0 4px"></span>';
    topbar.insertBefore(bell, actions);
    refresh();
    setInterval(refresh, 30000);
  }

  function refresh() {
    fetch('/notice/unread-count', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        var badge = document.getElementById('noticeBadge');
        if (!badge || !d || d.code !== 200) return;
        var n = (d.data && d.data.count) || 0;
        badge.textContent = n > 99 ? '99+' : String(n);
        badge.style.display = n > 0 ? 'block' : 'none';
      })
      .catch(function () { /* 未登录或网络失败静默，不阻断页面 */ });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mount);
  } else {
    mount();
  }
})();
