"""接口级会话对象：供越权矩阵、幂等、边界值用例直接驱动后端，不经过浏览器。

约定：所有用例只通过本文件的 ApiSession 发请求，不直接 import requests。
"""
import requests

from config import BASE_URL


class ApiResponse:
    def __init__(self, status, body):
        self.status = status
        self.body = body if isinstance(body, dict) else {"_raw": body}

    @property
    def code(self):
        return self.body.get("code")

    @property
    def msg(self):
        return self.body.get("msg") or ""

    @property
    def data(self):
        return self.body.get("data")

    def __repr__(self):
        return f"ApiResponse(status={self.status}, body={self.body})"


class ApiSession:
    """一个独立 cookie 会话，可分别登录 B 端后台 / H5 各角色 / C 端客户。"""

    def __init__(self, base_url=BASE_URL):
        self.base_url = base_url.rstrip("/")
        self._s = requests.Session()

    def _parse(self, r):
        try:
            data = r.json()
        except ValueError:
            data = {"_raw": r.text[:300]}
        return ApiResponse(r.status_code, data)

    def get(self, path, params=None):
        return self._parse(self._s.get(self.base_url + path, params=params, timeout=15))

    def post(self, path, payload=None):
        return self._parse(self._s.post(self.base_url + path, json=payload or {}, timeout=15))

    def put(self, path, payload=None):
        return self._parse(self._s.put(self.base_url + path, json=payload or {}, timeout=15))

    def delete(self, path):
        return self._parse(self._s.delete(self.base_url + path, timeout=15))

    def post_raw(self, path, raw_body, content_type="application/json"):
        """直接发原始请求体（用于非法 JSON 等契约测试）"""
        r = self._s.post(self.base_url + path, data=raw_body,
                         headers={"Content-Type": content_type}, timeout=15)
        return self._parse(r)

    def concurrent_post(self, path, payload=None, n=8, timeout=20):
        """同一登录态并发发 n 个相同 POST（线程屏障同时放行），返回 [(http_status, code, msg), ...]

        每个线程独立 requests 会话（只共享 cookie），避免 Session 本身线程不安全。
        并发后由调用方断言 DB 落库数与响应码域（只允许 200/400/409，不允许 500）。
        """
        import threading

        cookies = self._s.cookies.get_dict()
        barrier = threading.Barrier(n)
        results = []
        lock = threading.Lock()

        def worker():
            try:
                barrier.wait(timeout=10)
                r = requests.post(self.base_url + path, json=payload or {},
                                  cookies=cookies, timeout=timeout)
                try:
                    body = r.json()
                except ValueError:
                    body = {"_raw": r.text[:120]}
                item = (r.status_code, body.get("code"), body.get("msg") or "")
            except Exception as e:  # noqa: BLE001
                item = (0, "EXC", str(e)[:120])
            with lock:
                results.append(item)

        threads = [threading.Thread(target=worker) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout + 10)
        assert len(results) == n, f"并发请求未全部返回: {len(results)}/{n}"
        return results

    # ---------- 登录态 ----------
    def login_backend(self, username, password):
        r = self.post("/api/login", {"username": username, "password": password})
        assert r.code == 200, f"后台登录失败: {r}"
        return self

    def login_h5(self, role_type, username, password):
        r = self.post("/m/auth/login", {"roleType": role_type, "username": username,
                                        "password": password})
        assert r.code == 200, f"H5 登录失败({role_type}): {r}"
        return self

    def login_customer(self, username, password):
        r = self.post("/c/login", {"username": username, "password": password})
        assert r.code == 200, f"C 端登录失败: {r}"
        return self

    def logout_h5(self):
        return self.post("/m/auth/logout")

    def me_h5(self):
        return self.get("/m/auth/me")

    def me_backend(self):
        return self.get("/api/me")

    # ---------- C 端订单 ----------
    def create_order(self, goods_id, warehouse_id, quantity):
        return self.post("/c/order", {"goodsId": goods_id, "warehouseId": warehouse_id,
                                      "quantity": quantity})

    def list_orders(self):
        return self.get("/c/order/list")

    def pay_order(self, order_id):
        return self.post(f"/c/order/{order_id}/pay")

    def cancel_order(self, order_id):
        return self.post(f"/c/order/{order_id}/cancel")

    def receive_order(self, order_id):
        return self.post(f"/c/order/{order_id}/receive")

    # ---------- H5 司机端 ----------
    def driver_tasks(self):
        return self.get("/m/driver/tasks")

    def driver_depart(self, task_id):
        return self.post(f"/m/driver/task/{task_id}/depart")

    def driver_arrive(self, task_id):
        return self.post(f"/m/driver/task/{task_id}/arrive")

    def report_temperature(self, task_id, current_temp, humidity=None, record_time=None,
                           location="PW边界测试点", remark="PW边界"):
        payload = {"taskId": task_id, "currentTemp": current_temp, "location": location,
                   "remark": remark}
        if humidity is not None:
            payload["currentHumidity"] = humidity
        if record_time is not None:
            payload["recordTime"] = record_time
        return self.post("/m/driver/temperature", payload)

    # ---------- H5 供应商端 ----------
    def supplier_goods(self):
        return self.get("/m/supplier/goods")

    def supplier_accept(self, order_id):
        return self.post(f"/m/supplier/order/{order_id}/accept")

    # ---------- H5 通关端 ----------
    def customs_declarations(self):
        return self.get("/m/customs/declarations")

    def customs_advance(self, declaration_id, target_status, reject_reason=None):
        payload = {"customsStatus": target_status}
        if reject_reason is not None:
            payload["rejectReason"] = reject_reason
        return self.post(f"/m/customs/declaration/{declaration_id}/status", payload)

    # ---------- 其他探针 ----------
    def warehouse_board(self):
        return self.get("/m/warehouse/board")

    def goods_list(self):
        return self.get("/goods/list")
