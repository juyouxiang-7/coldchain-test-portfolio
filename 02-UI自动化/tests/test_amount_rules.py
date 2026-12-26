"""金额口径与 C 端改单：订单金额服务端重算、空明细/删明细守卫、改单库存/金额/归属/状态校验。"""
import uuid
from decimal import Decimal, ROUND_HALF_UP

from config import LOGIN_PASSWORD, LOGIN_USERNAME
from pages.api import ApiSession
"""金额口径与 C 端改单：订单金额服务端重算、空明细/删明细守卫、改单库存/金额/归属/状态校验。"""

from utils import queries as Q
from utils.seed import (cleanup_customer, cleanup_order, cleanup_order_chain,
                        insert_pw_order, register_customer)
from utils import seed as S

def test_order_amount_recalculated_server_side():
    """RQ-01：新建忽略入参金额、明细小计=单价×数量、订单更新不收金额、C 端改单重算总额"""
    admin = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    sup = Q.first_supplier_id()["id"]
    order_no = f"PWAMT-{uuid.uuid4().hex[:8].upper()}"
    goods = Q.sale_goods_amount_base()
    assert goods, "缺少有库存的在售商品"
    username = None
    c_order_no = None
    try:
        # B 端建单：入参 totalAmount=999 应被忽略，初始 0.00
        r = admin.post("/purchase/add", {"orderNo": order_no, "supplierId": sup,
                                         "warehouseId": 1, "totalAmount": 999, "orderStatus": 0})
        assert r.code == 200, f"建单失败: {r}"
        row = Q.order_id_amount_by_no(order_no)
        assert str(row["total_amount"]) == "0.00", f"新建应忽略入参金额: {row}"

        # 加明细：忽略前端 subtotal=99999，小计=12.5*10=125，总额同步 125.00
        r = admin.post("/item/add", {"orderNo": order_no, "goodsId": goods["id"], "goodsNum": 10,
                                     "unitPrice": 12.5, "subtotal": 99999})
        assert r.code == 200, f"加明细失败: {r}"
        tot = Q.order_total_amount_by_no(order_no)
        item = Q.order_item_subtotal_goods_num_by_order_no(order_no)
        assert str(tot["total_amount"]) == "125.00" and str(item["subtotal"]) == "125.00", \
            f"金额未按 单价×数量 重算: order={tot} item={item}"
        assert item["goods_num"] == 10

        # 订单更新不接收金额字段：传 888 后仍为 125.00
        r = admin.put("/purchase/update", {"id": row["id"], "totalAmount": 888})
        assert r.code == 200, f"订单更新失败: {r}"
        tot2 = Q.order_total_amount_by_no(order_no)
        assert str(tot2["total_amount"]) == "125.00", f"更新不应改金额: {tot2}"

        # C 端改单：数量 1→2，总额=单价×2，明细行数不变
        username, password = register_customer()
        cust = ApiSession().login_customer(username, password)
        base_stock = Q.goods_stock_by_id(goods['id'])["stock"]
        r = cust.create_order(goods["id"], 1, 1)
        assert r.code == 200, f"C 端下单失败: {r}"
        c_order_no = r.data["orderNo"]
        cid = r.data["id"]
        item0 = Q.order_item_unit_price_goods_num_by_order_no(c_order_no)
        price = Decimal(str(item0["unit_price"]))
        r = cust.post(f"/c/order/{cid}/modify", {"quantity": 2})
        assert r.code == 200, f"C 端改单失败: {r}"
        exp_total = (price * 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        tot3 = Q.order_total_amount_by_no(c_order_no)
        it3 = Q.order_item_goods_num_subtotal_by_order_no(c_order_no)
        stock_after = Q.goods_stock_by_id(goods['id'])["stock"]
        assert str(tot3["total_amount"]) == str(exp_total), \
            f"C 端改单总额不符: {tot3} vs {exp_total}"
        assert it3["goods_num"] == 2 and str(it3["subtotal"]) == str(exp_total), f"明细未重算: {it3}"
        assert stock_after == base_stock - 2, f"改大数量应补扣库存: {stock_after} vs {base_stock - 2}"
        assert Q.count_order_item_by_order_no(c_order_no)["c"] == 1, "改单不应新增明细行"
    finally:
        cleanup_order(order_no)
        if c_order_no:
            cleanup_order_chain(c_order_no)
        if username:
            cleanup_customer(username)

def test_item_delete_and_empty_detail_guards():
    """RQ-01：禁止直接删明细；空明细订单支付/确认均 400 且状态不变"""
    admin = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    username, password = register_customer()
    cust = ApiSession().login_customer(username, password)
    cust_id = Q.customer_id_by_username(username)["id"]
    goods = Q.sale_goods_amount_base()
    c_order_no = None
    empty_no = f"PWEMPTY-{uuid.uuid4().hex[:8].upper()}"
    try:
        # 直接删明细被拒 400，明细与金额不变
        r = cust.create_order(goods["id"], 1, 1)
        assert r.code == 200, f"下单失败: {r}"
        c_order_no, oid = r.data["orderNo"], r.data["id"]
        before = Q.order_total_amount_by_id(oid)["total_amount"]
        d = admin.delete(f"/item/order/{c_order_no}")
        assert d.code == 400, f"直接删明细应被拒 400: {d}"
        n = Q.count_order_item_by_order_no(c_order_no)["c"]
        after = Q.order_total_amount_by_id(oid)["total_amount"]
        assert n == 1 and str(before) == str(after), f"删明细被拒后数据变化: n={n} {before}->{after}"

        # 空明细订单：支付被拒 400「明细」，订单保持待确认未支付
        S.insert_empty_detail_order(empty_no, cust_id)
        eid = Q.order_id_by_no(empty_no)["id"]
        r = cust.pay_order(eid)
        assert r.code == 400 and "明细" in r.msg, f"空明细支付应被拒: {r}"
        row = Q.order_status_payment_by_id(eid)
        assert row["order_status"] == 0 and row["payment_status"] == 0, f"支付被拒后状态变化: {row}"

        # 置为已支付后后台确认仍被拒 400「明细」
        S.update_order_payment_status(1, eid)
        r = admin.put("/purchase/update", {"id": eid, "orderStatus": 1})
        assert r.code == 400 and "明细" in r.msg, f"空明细确认应被拒: {r}"
        row2 = Q.order_status_by_id(eid)
        assert row2["order_status"] == 0, f"确认被拒后订单状态变化: {row2}"
    finally:
        cleanup_order(empty_no)
        if c_order_no:
            cleanup_order_chain(c_order_no)
        cleanup_customer(username)

def test_customer_modify_order_guards():
    """C 端改单边界：非正整数/超库存拒绝且不改数据；他人订单 403；非待确认 400"""
    admin = ApiSession().login_backend(LOGIN_USERNAME, LOGIN_PASSWORD)
    goods = Q.sale_goods_amount_base()
    assert goods, "缺少有库存的在售商品"
    u1, p1 = register_customer()
    u2, p2 = register_customer()
    c1 = ApiSession().login_customer(u1, p1)
    c2 = ApiSession().login_customer(u2, p2)
    order_no = None
    try:
        r = c1.create_order(goods["id"], 1, 1)
        assert r.code == 200, f"下单失败: {r}"
        order_no, oid = r.data["orderNo"], r.data["id"]
        base_stock = Q.goods_stock_by_id(goods['id'])["stock"]

        for bad_qty, hint in ((0, "正整数"), (-1, "正整数"), (1.5, "正整数")):
            r = c1.post(f"/c/order/{oid}/modify", {"quantity": bad_qty})
            assert r.code == 400 and hint in r.msg, f"非法数量 {bad_qty} 应被拒: {r}"
        too_much = base_stock + 50
        r = c1.post(f"/c/order/{oid}/modify", {"quantity": too_much})
        assert r.code == 400 and "库存不足" in r.msg, f"超库存改单应被拒: {r}"
        row = Q.order_item_goods_num_by_order_no(order_no)
        assert row["goods_num"] == 1, f"被拒后数量被改: {row}"
        assert Q.goods_stock_by_id(goods['id'])["stock"] == base_stock

        # 他人订单改单被拒 403
        r = c2.post(f"/c/order/{oid}/modify", {"quantity": 2})
        assert r.code == 403 and "无权" in r.msg, f"他人订单应 403: {r}"

        # 非待确认（支付后后台确认 0→1）后不可改单 400
        assert c1.pay_order(oid).code == 200, "支付失败"
        r = admin.put("/purchase/update", {"id": oid, "orderStatus": 1})
        assert r.code == 200, f"确认订单失败: {r}"
        r = c1.post(f"/c/order/{oid}/modify", {"quantity": 2})
        assert r.code == 400 and "待确认" in r.msg, f"非待确认订单应拒改: {r}"
        assert Q.order_item_goods_num_by_order_no(order_no)["goods_num"] == 1, "非待确认被拒后数量被改"
    finally:
        if order_no:
            cleanup_order_chain(order_no)
        cleanup_customer(u1)
        cleanup_customer(u2)
