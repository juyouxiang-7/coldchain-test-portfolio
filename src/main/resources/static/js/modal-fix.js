/* ============================================================
   BUG-157 同族兜底：内联弹窗高于视口时可滚动
   ------------------------------------------------------------
   现象：13 个列表页的弹窗用内联 style 在遮罩上 align-items/justify-content
        居中（position:fixed;inset:0）。弹窗高于视口时顶部被裁，遮罩本身
        不可滚，底部按钮既看不到也够不着（1366×768 实际可视 616px，
        用户表单高 836px）。
   为什么不改 CSS：各页的内联 style 是运行时写入的，JS 一动就被浏览器
        序列化成 "position: fixed; inset: 0px;"，属性选择器
        [style*="inset:0"] 会失效；且 style.css 未被任何页面引用。
   做法：运行时给遮罩补三件事 ——
        1. overflow-y:auto（滚轮有载体）
        2. align-items:flex-start + 内容 margin:auto
           （空间充足时仍垂直居中，不足时从顶部开始并可滚到底）
        3. 不改 display，弹窗的显示/隐藏逻辑原样保留
   覆盖：初始渲染 + 之后动态插入的遮罩（MutationObserver），且幂等。
   ============================================================ */
(function () {
    'use strict';

    var PADDING = '24px 16px';

    function isOverlay(el) {
        if (!el || el.nodeType !== 1) return false;
        var st = el.getAttribute && el.getAttribute('style');
        if (!st) return false;
        if (st.indexOf('position') < 0) return false;
        // fixed 且 inset:0（含序列化后的 "inset: 0px"）
        if (!/inset\s*:\s*0(px)?/i.test(st)) return false;
        return window.getComputedStyle(el).position === 'fixed';
    }

    function patch(el) {
        if (!isOverlay(el) || el.dataset.modalScrollFix === '1') return;
        el.dataset.modalScrollFix = '1';
        el.style.overflowY = 'auto';
        el.style.padding = PADDING;
        el.style.boxSizing = 'border-box';
        el.style.alignItems = 'flex-start';
        var card = el.firstElementChild;
        if (card) {
            card.style.margin = 'auto';
            card.style.flexShrink = '0';
        }
    }

    function scan(root) {
        if (!root || !root.querySelectorAll) return;
        var list = root.querySelectorAll('div[style]');
        for (var i = 0; i < list.length; i++) patch(list[i]);
    }

    function boot() {
        scan(document);
        if (!window.MutationObserver) return;
        new MutationObserver(function (records) {
            for (var i = 0; i < records.length; i++) {
                var added = records[i].addedNodes;
                for (var j = 0; j < added.length; j++) {
                    var n = added[j];
                    if (n.nodeType !== 1) continue;
                    if (isOverlay(n)) patch(n);
                    else scan(n);
                }
            }
        }).observe(document.documentElement, { childList: true, subtree: true });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
