// ========== Axios 全局配置 ==========
axios.defaults.baseURL = '';
axios.defaults.withCredentials = true;

// ========== 响应拦截器：统一错误处理 ==========
axios.interceptors.response.use(
    response => response,
    error => {
        if (error.response) {
            switch (error.response.status) {
                case 401:
                    // 未登录，跳转登录页
                    if (!window.location.pathname.endsWith('login.html')) {
                        window.location.href = 'login.html';
                    }
                    break;
                case 403:
                    console.warn('权限不足');
                    break;
                case 500:
                    console.error('服务器内部错误');
                    break;
            }
        }
        return Promise.reject(error);
    }
);