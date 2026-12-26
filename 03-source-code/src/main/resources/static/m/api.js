/* C 端 H5 公共请求封装：同源 baseURL、Result 结构展开、401 统一跳登录 */
(function () {
  var instance = axios.create({ baseURL: '/', timeout: 10000 });

  instance.interceptors.response.use(
    function (resp) {
      var body = resp.data;
      // 后端统一 Result{code,msg,data}，失败时把 Promise 打断
      if (body && typeof body.code === 'number' && body.code !== 200) {
        return Promise.reject(new Error(body.msg || '请求失败'));
      }
      return body; // 调用方拿到的直接是 {code,msg,data}
    },
    function (err) {
      var body = err.response && err.response.data;
      if (err.response && err.response.status === 401) {
        // 未登录：除登录页外统一跳走，携带来源页（F2），登录成功后回跳
        if (location.pathname.indexOf('/m/login.html') === -1) {
          var back = location.pathname + location.search;
          location.href = '/m/login.html?redirect=' + encodeURIComponent(back);
        }
        return Promise.reject(new Error((body && body.msg) || '未登录'));
      }
      // H5-10：仅 401 跳登录；网络类错误（超时/断网）一律原地提示，不跳转
      if (!err.response || err.code === 'ECONNABORTED' || err.code === 'ERR_NETWORK') {
        return Promise.reject(new Error('网络超时，请重试'));
      }
      var msg = (body && body.msg) || err.message || '网络异常';
      return Promise.reject(new Error(msg));
    }
  );

  window.cApi = {
    get: function (url) { return instance.get(url); },
    post: function (url, data) { return instance.post(url, data || {}); }
  };

  // H5-02：toast 去重——同文案 2 秒内只显示一条；同屏最多 3 条，超出移除最旧
  var lastToast = { msg: '', ts: 0 };
  window.cToast = function (msg, ms) {
    var now = Date.now();
    if (msg === lastToast.msg && now - lastToast.ts < 2000) {
      return; // 重复文案 2 秒内去重
    }
    lastToast = { msg: msg, ts: now };
    var toasts = document.querySelectorAll('.toast');
    if (toasts.length >= 3) {
      toasts[0].remove(); // 移除最旧
    }
    var el = document.createElement('div');
    el.className = 'toast';
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(function () { el.remove(); }, ms || 1800);
  };
})();
