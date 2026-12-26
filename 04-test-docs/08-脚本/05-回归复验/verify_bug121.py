# -*- coding: utf-8 -*-
"""BUG-121 修复复验：H5 司机端湿度上报（前端表单 + DriverTaskController 透传 + 服务端校验/告警链）

用法：
    python _自动化/05-回归复验/verify_bug121.py

覆盖场景：
  V1 不带湿度上报（回归旧行为：null 放行，湿度列 NULL）
  V2 带合法湿度上报 → DB current_humidity 落库
  V3 湿度超值域 101 → 400（服务层 validateHumidity）
  V4 湿度格式非法 → 400「湿度格式非法」
  V5 越货物湿度标准（牛奶 75~90，报 50）→ 生成「湿度异常」，且不篡改温度 status
  V6 同任务重复越界 → 去重（未处理湿度异常仍为 1 条）

设计原则：
  断言以 DB 为准，接口返回只作辅助证据；数据自带清理，跑完回基线。
"""
import sys
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timedelta

import pymysql

BASE = 'http://localhost:8084'
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
_ADMIN = _os.environ.get('ADMIN_PASSWORD', '')  # 公开版：口令走环境变量
TAG = 'BUG121'
RESULTS = []


def check(name, cond, detail=''):
    RESULTS.append((name, bool(cond), detail))
    print(('  [PASS] ' if cond else '  [FAIL] ') + name + (('  | ' + detail) if detail else ''))


def db():
    return pymysql.connect(**DB_CFG)


def q(sql, args=None):
    conn = db()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(sql, args or ())
            return cur.fetchall()
    finally:
        conn.close()


def q1(sql, args=None):
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql, args=None):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.rowcount
    finally:
        conn.close()


class Sess:
    """带 cookie 的极简 HTTP 会话（同 verify_bug74_84 口径）"""

    def __init__(self):
        import http.cookiejar
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method, path, body=None):
        url = BASE + path
        data = None
        headers = {'Content-Type': 'application/json'}
        if body is not None:
            import json as _json
            data = _json.dumps(body).encode('utf-8')
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            resp = self.opener.open(req, timeout=15)
            return resp.getcode(), _parse(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, _parse(e.read())
        except Exception as e:  # noqa: BLE001
            return 0, {'code': -1, 'msg': str(e)}

    def post(self, p, b=None):
        return self.call('POST', p, b)

    def get(self, p):
        return self.call('GET', p)


def _parse(raw):
    try:
        import json as _json
        return _json.loads(raw.decode('utf-8'))
    except Exception:  # noqa: BLE001
        return {'code': -2, 'msg': raw[:120]}


def code(r):
    return r[0]


def body(r):
    return r[1]


def rt_ago(minutes):
    return (datetime.now() - timedelta(minutes=minutes)).strftime('%Y-%m-%d %H:%M:%S')


def main():
    print('== BUG-121 复验：H5 司机端湿度上报 ==')
    # ---- 前置：造一个 driver1 名下的运输中任务（货物含「牛奶」→ 湿度标准 75~90）----
    admin = Sess()
    st, r = admin.post('/api/login', {'username': 'admin', 'password': _ADMIN})
    assert st == 200 and r.get('code') == 200, 'B 端 admin 登录失败: %s %s' % (st, r)

    d1 = q1("select id, username from driver where username='driver1'")
    assert d1, 'driver1 账号不存在'
    vehicle = q1('select id, plate_no from vehicle where temp_min is not null and temp_max is not null limit 1')
    route = q1('select id from transport_route limit 1')
    cargo = TAG + '牛奶'

    st, r = admin.post('/task/add', {
        'routeId': route['id'], 'vehicleId': vehicle['id'], 'driverId': d1['id'],
        'cargoType': cargo, 'requireTemp': 4,
        'planStartTime': '2026-11-25T08:00:00', 'planEndTime': '2026-11-26T08:00:00',
        'remark': TAG})
    task = q1('select * from transport_task where remark=%s', (TAG,))
    assert task, '任务创建失败: %s %s' % (st, r)
    task_id, task_no = task['id'], task['task_no']
    ex('update transport_task set task_status=1 where id=%s', (task_id,))  # 直接置运输中
    print('前置任务: id=%s taskNo=%s vehicle=%s cargo=%s' % (task_id, task_no, vehicle['plate_no'], cargo))

    drv = Sess()
    st, r = drv.post('/m/auth/login', {'roleType': 'driver', 'username': 'driver1', 'password': 'driver123'})
    assert code((st, r)) == 200 and r.get('code') == 200, 'driver1 H5 登录失败'
    ep = '/m/driver/temperature'

    try:
        # ---- V1 不带湿度（旧行为回归）----
        st, r = drv.post(ep, {'taskId': task_id, 'currentTemp': 4, 'location': '站点A',
                              'remark': 'BUG121-V1', 'recordTime': rt_ago(4)})
        row = q1('select current_humidity, status from temperature where task_id=%s order by id desc limit 1',
                 (task_no,))
        check('V1 不带湿度上报成功且 humidity 列为 NULL',
              st == 200 and r.get('code') == 200 and row and row['current_humidity'] is None,
              'http=%s code=%s row=%s' % (st, r.get('code'), row))

        # ---- V2 带合法湿度 80（牛奶 75~90 内）----
        st, r = drv.post(ep, {'taskId': task_id, 'currentTemp': 4, 'location': '站点A',
                              'currentHumidity': 80, 'remark': 'BUG121-V2', 'recordTime': rt_ago(3)})
        row = q1('select current_humidity, status from temperature where task_id=%s order by id desc limit 1',
                 (task_no,))
        check('V2 合法湿度 80 落库',
              st == 200 and row and row['current_humidity'] is not None
              and float(row['current_humidity']) == 80.0,
              'http=%s row=%s' % (st, row))

        # ---- V3 超值域 101 → 400 ----
        st, r = drv.post(ep, {'taskId': task_id, 'currentTemp': 4, 'location': '站点A',
                              'currentHumidity': 101, 'remark': 'BUG121-V3', 'recordTime': rt_ago(2)})
        n = q1('select count(*) c from temperature where task_id=%s and remark="BUG121-V3"', (task_no,))['c']
        check('V3 湿度 101 被拒 400 且不入库',
              r.get('code') == 400 and n == 0, 'code=%s msg=%s rows=%s' % (r.get('code'), r.get('msg'), n))

        # ---- V4 格式非法 → 400 ----
        st, r = drv.post(ep, {'taskId': task_id, 'currentTemp': 4, 'location': '站点A',
                              'currentHumidity': 'abc', 'remark': 'BUG121-V4', 'recordTime': rt_ago(2)})
        n = q1('select count(*) c from temperature where task_id=%s and remark="BUG121-V4"', (task_no,))['c']
        check('V4 湿度格式非法被拒 400',
              r.get('code') == 400 and n == 0, 'code=%s msg=%s' % (r.get('code'), r.get('msg')))

        # ---- V5 越货物湿度标准 → 生成「湿度异常」，温度 status 不被篡改 ----
        st, r = drv.post(ep, {'taskId': task_id, 'currentTemp': 4, 'location': '站点A',
                              'currentHumidity': 50, 'remark': 'BUG121-V5', 'recordTime': rt_ago(1)})
        row = q1('select status from temperature where task_id=%s and remark="BUG121-V5"', (task_no,))
        exc = q1("select id, handle_status from transport_exception where task_id=%s "
                 "and exception_type='湿度异常' order by id desc limit 1", (task_id,))
        check('V5 越标准湿度 50 上报成功并生成「湿度异常」',
              st == 200 and exc is not None and exc['handle_status'] == 0,
              'code=%s exc=%s' % (r.get('code'), exc))
        check('V5b 湿度异常不篡改温度 status（温度 4°C 在区间内仍为正常）',
              row is not None and row['status'] != 0, 'temp_status=%s' % (row and row['status']))

        # ---- V6 同任务重复越界 → 去重 ----
        st, r = drv.post(ep, {'taskId': task_id, 'currentTemp': 5, 'location': '站点A',
                              'currentHumidity': 55, 'remark': 'BUG121-V6', 'recordTime': rt_ago(0)})
        n = q1("select count(*) c from transport_exception where task_id=%s "
               "and exception_type='湿度异常' and handle_status=0", (task_id,))['c']
        check('V6 重复越界湿度去重（未处理湿度异常仍 1 条）',
              st == 200 and n == 1, 'http=%s open_count=%s' % (st, n))

    finally:
        # ---- 清理（子表先删，按 task 关联）----
        ex('delete from temperature where task_id=%s', (task_no,))
        ex('delete from transport_exception where task_id=%s', (task_id,))
        ex('delete from transport_notice where task_id=%s', (task_id,))
        ex('delete from driver_message where task_id=%s', (task_id,))
        ex('delete from transport_monitor where task_id in (select id from transport_task where id=%s)', (task_id,))
        ex('delete from trace_record where task_no=%s', (task_no,))
        # driver_vehicle_log 按 driver_id/vehicle_plate 记录、无 task_id 列；本场景未走绑定操作，无关联行
        ex('delete from transport_task where id=%s', (task_id,))
        print('清理完成：任务 %s 及关联子表已删除' % task_no)

    # ---- 汇总 ----
    fails = [x for x in RESULTS if not x[1]]
    print('== 结果: %d/%d 通过 ==' % (len(RESULTS) - len(fails), len(RESULTS)))
    if fails:
        for name, _, detail in fails:
            print('  FAIL: %s | %s' % (name, detail))
        sys.exit(1)
    print('全部通过。提示：本脚本未触发登录锁定，无需重启应用。')


if __name__ == '__main__':
    try:
        main()
    except AssertionError as e:
        print('[ABORT] 前置失败：%s' % e)
        sys.exit(2)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(3)
