package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.common.StatusConstants;
import com.example.coldchain.pojo.Customer;
import com.example.coldchain.pojo.Goods;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.pojo.PurchaseOrderItem;
import com.example.coldchain.pojo.Temperature;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.Warehouse;
import com.example.coldchain.service.AutoDispatchService;
import com.example.coldchain.service.CendOrderService;
import com.example.coldchain.service.CustomerService;
import com.example.coldchain.service.GoodsService;
import com.example.coldchain.service.OrderAmountService;
import com.example.coldchain.service.OrderCompensationService;
import com.example.coldchain.service.PurchaseOrderItemService;
import com.example.coldchain.service.PurchaseOrderService;
import com.example.coldchain.service.TemperatureService;
import com.example.coldchain.service.TransportTaskService;
import com.example.coldchain.service.WarehouseService;

import java.math.BigDecimal;
import com.example.coldchain.util.PasswordUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * C 端 H5 接口（前缀 /c）。
 * 鉴权：CustomerInterceptor 校验 session.loginCustomer（登录/注册/商品浏览放行）。
 * 返回体与 B 端一致：Result{code=200 成功}。
 */
@RestController
@RequestMapping("/c")
public class CustomerApiController {

    @Autowired
    private CustomerService customerService;

    @Autowired
    private GoodsService goodsService;

    @Autowired
    private WarehouseService warehouseService;

    @Autowired
    private CendOrderService cendOrderService;

    @Autowired
    private PurchaseOrderService purchaseOrderService;

    @Autowired
    private PurchaseOrderItemService purchaseOrderItemService;

    @Autowired
    private OrderAmountService orderAmountService;

    @Autowired
    private TransportTaskService transportTaskService;

    @Autowired
    private AutoDispatchService autoDispatchService;

    @Autowired
    private OrderCompensationService orderCompensationService;

    @Autowired
    private TemperatureService temperatureService;

    @Autowired
    private com.example.coldchain.service.CustomsDeclarationService customsDeclarationService;

    @Autowired
    private com.example.coldchain.service.LoginAttemptService loginAttemptService;

    // ==================== 账号 ====================

    @PostMapping("/register")
    public Result<Map<String, Object>> register(@RequestBody Map<String, Object> body) {
        String username = (String) body.get("username");
        String password = (String) body.get("password");

        if (username == null || username.trim().isEmpty()) {
            return Result.fail(400, "用户名不能为空");
        }
        username = username.trim();
        if (username.length() < 3 || username.length() > 20) {
            return Result.fail(400, "用户名长度需在3-20位之间");
        }
        if (password == null || password.isEmpty()) {
            return Result.fail(400, "密码不能为空");
        }
        // C 端注册不做强口令校验（区别于后台），仅限长度 6-20
        if (password.length() < 6 || password.length() > 20) {
            return Result.fail(400, "密码长度需在6-20位之间");
        }
        if (customerService.getByUsername(username) != null) {
            return Result.fail(400, "用户名已存在");
        }

        Customer customer = new Customer();
        customer.setUsername(username);
        customer.setPassword(PasswordUtil.encode(password));
        customer.setNickname((String) body.get("nickname"));
        customer.setPhone((String) body.get("phone"));
        customer.setEmail((String) body.get("email"));

        if (customerService.add(customer) <= 0) {
            return Result.fail(500, "注册失败");
        }

        Map<String, Object> data = new HashMap<>();
        data.put("id", customer.getId());
        data.put("username", customer.getUsername());
        return Result.ok("注册成功", data);
    }

    @PostMapping("/login")
    public Result<Map<String, Object>> login(@RequestBody Map<String, Object> body, HttpServletRequest request) {
        HttpSession session = request.getSession();
        String username = (String) body.get("username");
        String password = (String) body.get("password");

        if (username == null || username.trim().isEmpty() || password == null || password.isEmpty()) {
            return Result.fail(400, "用户名和密码不能为空");
        }

        // F-07：锁粒度 = 凭证域。与 H5 customer 分支共用 customer: 前缀，避免换个入口重置计数
        String lockKey = "customer:" + username.trim();
        int locked = loginAttemptService.lockedSeconds(lockKey);
        if (locked > 0) {
            return Result.fail(423, "账号已锁定，请在 " + Math.ceil(locked / 60.0) + " 分钟后重试");
        }

        Customer customer = customerService.getByUsername(username.trim());
        if (customer == null || !PasswordUtil.matches(password, customer.getPassword())) {
            loginAttemptService.recordFailure(lockKey);
            return Result.fail(400, "用户名或密码错误");
        }
        if (customer.getStatus() == null || customer.getStatus() != 1) {
            return Result.fail(403, "账号已被禁用");
        }

        loginAttemptService.clear(lockKey); // F-07：登录成功清零计数
        // BUG-153：轮换会话 ID，防会话固定
        request.changeSessionId();
        // BUG-168/173：清空其余 H5 身份属性并写入 h5Role，客户账号才能通过 /m/auth/me 识别为已登录客户
        session.removeAttribute("loginDriver");
        session.removeAttribute("loginSupplier");
        session.removeAttribute("loginStaff");
        session.removeAttribute("loginCustomer");
        session.removeAttribute("h5Role");
        session.setAttribute("loginCustomer", customer.getId());
        session.setAttribute("h5Role", "customer");

        Map<String, Object> data = new HashMap<>();
        data.put("id", customer.getId());
        data.put("username", customer.getUsername());
        data.put("nickname", customer.getNickname());
        return Result.ok("登录成功", data);
    }

    @PostMapping("/logout")
    public Result<Void> logout(HttpSession session) {
        session.removeAttribute("loginCustomer");
        session.removeAttribute("h5Role");
        return Result.ok("已退出登录", null);
    }

    @GetMapping("/customer/info")
    public Result<Map<String, Object>> info(HttpServletRequest request) {
        Customer customer = currentCustomer(request);
        if (customer == null) {
            return Result.fail(401, "未登录，请先登录");
        }
        customer.setPassword(null); // 脱敏
        Map<String, Object> data = new HashMap<>();
        data.put("id", customer.getId());
        data.put("username", customer.getUsername());
        data.put("nickname", customer.getNickname());
        data.put("phone", customer.getPhone());
        data.put("email", customer.getEmail());
        data.put("createTime", customer.getCreateTime());
        return Result.ok(data);
    }

    // ==================== 商品 / 仓库 ====================

    @GetMapping("/goods/list")
    public Result<List<Map<String, Object>>> goodsList(@RequestParam(required = false) String keyword) {
        List<Goods> goods = goodsService.listAll();
        List<Map<String, Object>> data = new ArrayList<>();
        for (Goods g : goods) {
            // 只展示上架商品
            if (g.getStatus() == null || g.getStatus() != 1) {
                continue;
            }
            if (keyword != null && !keyword.trim().isEmpty()
                    && (g.getGoodsName() == null || !g.getGoodsName().contains(keyword.trim()))) {
                continue;
            }
            Map<String, Object> item = new HashMap<>();
            item.put("id", g.getId());
            item.put("goodsNo", g.getGoodsNo());
            item.put("goodsName", g.getGoodsName());
            item.put("goodsCategory", g.getGoodsCategory());
            item.put("price", g.getPrice());
            item.put("unit", g.getUnit());
            item.put("standardTemp", g.getStandardTemp());
            item.put("shelfLife", g.getShelfLife());
            item.put("stock", g.getStock()); // G3：库存可见，前端可提示售罄
            data.add(item);
        }
        return Result.ok(data);
    }

    @GetMapping("/warehouse/list")
    public Result<List<Map<String, Object>>> warehouseList() {
        List<Warehouse> warehouses = warehouseService.listAll();
        List<Map<String, Object>> data = new ArrayList<>();
        for (Warehouse w : warehouses) {
            Map<String, Object> item = new HashMap<>();
            item.put("id", w.getId());
            item.put("warehouseName", w.getWarehouseName());
            item.put("address", w.getAddress());
            data.add(item);
        }
        return Result.ok(data);
    }

    // ==================== 订单 ====================

    @PostMapping("/order")
    public Result<Map<String, Object>> createOrder(@RequestBody Map<String, Object> body, HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        Long goodsId = toLong(body.get("goodsId"));
        Long warehouseId = toLong(body.get("warehouseId"));
        Double quantity = toDouble(body.get("quantity"));
        if (goodsId == null) {
            return Result.fail(400, "缺少商品ID");
        }
        if (warehouseId == null) {
            return Result.fail(400, "请选择收货仓库");
        }
        if (quantity == null || quantity <= 0) {
            return Result.fail(400, "购买数量必须大于0");
        }

        try {
            PurchaseOrder order = cendOrderService.createCustomerOrder(customerId, goodsId, warehouseId, quantity);
            Map<String, Object> data = new HashMap<>();
            data.put("id", order.getId());
            data.put("orderNo", order.getOrderNo());
            data.put("totalAmount", order.getTotalAmount());
            return Result.ok("下单成功", data);
        } catch (IllegalArgumentException e) {
            return Result.fail(400, e.getMessage());
        } catch (Exception e) {
            return Result.fail(500, "下单失败");
        }
    }

    /**
     * G2：客户修改待确认订单（数量/备注）
     * 仅 order_status=0 可改；金额自动重算写回；不产生新订单号、不新增明细行
     */
    @PostMapping("/order/{id}/modify")
    public Result<Map<String, Object>> modifyOrder(@PathVariable Long id,
                                                   @RequestBody Map<String, Object> body,
                                                   HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (order.getCustomerId() == null || !order.getCustomerId().equals(customerId)) {
            return Result.fail(403, "无权操作该订单");
        }
        if (order.getOrderStatus() == null || order.getOrderStatus() != 0) {
            return Result.fail(400, "仅「待确认」订单可修改");
        }

        List<PurchaseOrderItem> items = purchaseOrderItemService.listByOrderNo(order.getOrderNo());
        if (items == null || items.isEmpty()) {
            return Result.fail(500, "订单明细缺失，无法修改");
        }
        PurchaseOrderItem item = items.get(0); // C 端下单单商品，取首行明细，不新增行

        // 数量修改（可选）：整数件数，金额重算（下单时价格快照不变）
        Double quantity = toDouble(body.get("quantity"));
        BigDecimal subtotal = item.getSubtotal();
        if (quantity != null) {
            if (quantity <= 0 || quantity != Math.floor(quantity)) {
                return Result.fail(400, "购买数量必须为正整数件数");
            }
            // 库存校验：改大数量时需有足够库存（G3）
            Goods goods = goodsService.getById(item.getGoodsId());
            int oldQty = item.getGoodsNum() != null ? item.getGoodsNum().intValue() : 0;
            int diff = quantity.intValue() - oldQty;
            if (diff > 0 && (goods.getStock() == null || goods.getStock() < diff)) {
                return Result.fail(400, "库存不足，剩余库存 " + (goods.getStock() != null ? goods.getStock() : 0) + " 件");
            }
            // 占用差额库存（改大补扣、改小归还）
            if (diff > 0) {
                goodsService.deductStock(item.getGoodsId(), diff);
            } else if (diff < 0) {
                goodsService.restoreStock(item.getGoodsId(), -diff);
            }
            item.setGoodsNum(BigDecimal.valueOf(quantity).setScale(2, java.math.RoundingMode.HALF_UP));
            BigDecimal price = item.getUnitPrice() != null ? item.getUnitPrice() : BigDecimal.ZERO;
            subtotal = price.multiply(item.getGoodsNum()).setScale(2, java.math.RoundingMode.HALF_UP);
            item.setSubtotal(subtotal);
            purchaseOrderItemService.update(item);
        }

        // 备注修改（可选）
        String remark = body.get("remark") instanceof String ? ((String) body.get("remark")).trim() : null;
        if (remark != null) {
            PurchaseOrder upd = new PurchaseOrder();
            upd.setId(id);
            upd.setRemark(remark);
            if (purchaseOrderService.update(upd) <= 0) {
                return Result.fail(500, "修改失败");
            }
        }

        // RQ-01：总额统一由明细聚合回写，与下单/加明细同一出口，不在本处手算
        BigDecimal total = orderAmountService.recalcTotal(order.getOrderNo());
        if (total == null) {
            return Result.fail(500, "订单总额重算失败");
        }

        Map<String, Object> data = new HashMap<>();
        data.put("orderNo", order.getOrderNo());
        data.put("totalAmount", total);
        return Result.ok("订单已修改", data);
    }

    @PostMapping("/order/{id}/pay")
    public Result<Map<String, Object>> payOrder(@PathVariable Long id, HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (order.getCustomerId() == null || !order.getCustomerId().equals(customerId)) {
            return Result.fail(403, "无权操作该订单");
        }
        if (order.getPaymentStatus() != null && order.getPaymentStatus() == 1) {
            return Result.fail(400, "订单已支付，请勿重复支付");
        }
        if (order.getOrderStatus() == null || order.getOrderStatus() == 4) {
            return Result.fail(400, "已取消订单不能支付");
        }
        // RQ-01：空明细订单不允许支付——金额无凭据，结算后无法对账
        List<PurchaseOrderItem> payItems = purchaseOrderItemService.listByOrderNo(order.getOrderNo());
        if (payItems == null || payItems.isEmpty()) {
            return Result.fail(400, "订单无商品明细，不能支付，请先维护订单明细");
        }
        order.setPaymentStatus(1);
        order.setPayTime(java.time.LocalDateTime.now());
        if (purchaseOrderService.update(order) <= 0) {
            return Result.fail(500, "支付失败");
        }
        // G1：并发加固——支付写入后重读校验，若恰逢超时关单已取消订单则回滚支付状态
        PurchaseOrder after = purchaseOrderService.getById(id);
        if (after != null && after.getOrderStatus() != null && after.getOrderStatus() == 4) {
            order.setPaymentStatus(0);
            order.setPayTime(null);
            purchaseOrderService.update(order);
            return Result.fail(400, "订单已取消，不能支付");
        }
        Map<String, Object> data = new HashMap<>();
        data.put("orderNo", order.getOrderNo());
        data.put("paymentStatus", 1);
        return Result.ok("支付成功（模拟）", data);
    }

    /**
     * BUG-146：客户确认收货（H5「确认收货」按钮）——签收是客户的确认动作，不再是任务完成时自动发生。
     * 前置：订单属于当前客户、状态=2（运输中/已送达待收货）、关联任务全部完成
     * （任务完成已被 BUG-140/145 门禁约束「报关单存在且放行」，收货自然继承该口径）。
     */
    @PostMapping("/order/{id}/receive")
    public Result<Map<String, Object>> receiveOrder(@PathVariable Long id, HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (order.getCustomerId() == null || !order.getCustomerId().equals(customerId)) {
            return Result.fail(403, "无权操作该订单");
        }
        if (order.getOrderStatus() == null || order.getOrderStatus() != 2) {
            return Result.fail(400, "订单当前不可确认收货（仅「运输中」状态可收货，当前：" + order.getOrderStatus() + "）");
        }
        List<TransportTask> tasks = transportTaskService.getByOrderNo(order.getOrderNo());
        boolean allCompleted = tasks != null && !tasks.isEmpty()
                && tasks.stream().allMatch(t -> t.getTaskStatus() != null && t.getTaskStatus() == 2);
        if (!allCompleted) {
            return Result.fail(400, "运输任务尚未全部完成，暂不能确认收货");
        }
        order.setOrderStatus(3);
        if (purchaseOrderService.update(order) <= 0) {
            return Result.fail(500, "确认收货失败");
        }
        Map<String, Object> data = new HashMap<>();
        data.put("orderNo", order.getOrderNo());
        data.put("orderStatus", 3);
        return Result.ok("确认收货成功", data);
    }

    @PostMapping("/order/{id}/cancel")
    public Result<Map<String, Object>> cancelOrder(@PathVariable Long id, HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (order.getCustomerId() == null || !order.getCustomerId().equals(customerId)) {
            return Result.fail(403, "无权操作该订单");
        }
        // 业务规则：待确认/已确认可取消；运输中及之后不可（冷链在途商品不支持退货取消，也是测试点）
        Integer s = order.getOrderStatus();
        if (s == null || (s != 0 && s != 1)) {
            return Result.fail(400, "当前状态不可取消（仅待确认、已确认订单支持取消）");
        }
        try {
            // BUG-171：C 端下单已预扣库存，取消必须同步回补（与 B 端拒单/超时关单同一补偿口径）
            int n = orderCompensationService.cancelOrderWithStockRestore(id);
            Map<String, Object> data = new HashMap<>();
            data.put("cancelledTasks", n);
            return Result.ok("订单已取消" + (n > 0 ? "，" + n + "个关联运输任务已同步取消" : ""), data);
        } catch (IllegalStateException e) {
            return Result.fail(400, e.getMessage());
        }
    }

    @GetMapping("/order/list")
    public Result<List<Map<String, Object>>> orderList(HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        List<PurchaseOrder> orders = purchaseOrderService.listByCustomerId(customerId);
        List<Map<String, Object>> data = new ArrayList<>();
        for (PurchaseOrder o : orders) {
            Map<String, Object> item = new HashMap<>();
            item.put("id", o.getId());
            item.put("orderNo", o.getOrderNo());
            item.put("totalAmount", o.getTotalAmount());
            item.put("currency", o.getCurrency());
            item.put("orderStatus", o.getOrderStatus());
            item.put("orderTime", o.getOrderTime());
            item.put("paymentStatus", o.getPaymentStatus());
            item.put("payTime", o.getPayTime());
            item.put("remark", o.getRemark());
            data.add(item);
        }
        return Result.ok(data);
    }

    @GetMapping("/order/{id}")
    public Result<Map<String, Object>> orderDetail(@PathVariable Long id, HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        PurchaseOrder order = purchaseOrderService.getById(id);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        // 归属校验：只能看自己的订单
        if (order.getCustomerId() == null || !order.getCustomerId().equals(customerId)) {
            return Result.fail(403, "无权查看该订单");
        }

        List<PurchaseOrderItem> items = purchaseOrderItemService.listByOrderNo(order.getOrderNo());
        // 订单可能已有对应运输任务（取最新一条）
        List<TransportTask> tasks = transportTaskService.getByOrderNo(order.getOrderNo());
        TransportTask task = (tasks != null && !tasks.isEmpty()) ? tasks.get(0) : null;

        Map<String, Object> data = new HashMap<>();
        data.put("order", order);
        data.put("items", items);
        data.put("task", task);
        return Result.ok(data);
    }

    @GetMapping("/order/track/{orderNo}")
    public Result<Map<String, Object>> track(@PathVariable String orderNo, HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        PurchaseOrder order = purchaseOrderService.getByOrderNo(orderNo);
        if (order == null) {
            return Result.fail(404, "订单不存在");
        }
        if (order.getCustomerId() == null || !order.getCustomerId().equals(customerId)) {
            return Result.fail(403, "无权查看该订单");
        }

        List<TransportTask> tasks = transportTaskService.getByOrderNo(orderNo);
        TransportTask task = (tasks != null && !tasks.isEmpty()) ? tasks.get(0) : null;
        List<Temperature> temps = new ArrayList<>();
        if (task != null && task.getTaskNo() != null) {
            List<Temperature> found = temperatureService.searchByTaskId(task.getTaskNo());
            if (found != null) {
                temps = found;
            }
        }

        Map<String, Object> data = new HashMap<>();
        data.put("order", order);
        data.put("task", task);       // 可能为 null：B 端尚未派运输任务
        data.put("temperatures", temps);
        return Result.ok(data);
    }

    @GetMapping("/trace/{taskNo}")
    public Result<Map<String, Object>> trace(@PathVariable String taskNo, HttpServletRequest request) {
        Long customerId = currentCustomerId(request);
        // 只允许追自己订单关联的任务
        TransportTask task = transportTaskService.getByTaskNo(taskNo);
        if (task == null) {
            return Result.fail(400, "未找到该任务");
        }
        PurchaseOrder order = purchaseOrderService.getByOrderNo(task.getOrderNo());
        if (order == null || order.getCustomerId() == null || !order.getCustomerId().equals(customerId)) {
            return Result.fail(403, "无权查看该任务溯源");
        }

        List<Temperature> temps = temperatureService.searchByTaskId(task.getTaskNo());
        List<Map<String, Object>> traceList = new ArrayList<>();
        if (temps != null) {
            for (Temperature t : temps) {
                Map<String, Object> node = new HashMap<>();
                node.put("title", t.getLocation());
                node.put("time", t.getRecordTime() != null ? t.getRecordTime().toString() : "");
                node.put("desc", t.getRemark() != null ? t.getRemark() : "温度记录");
                node.put("temperature", t.getCurrentTemp() + "°C");
                node.put("status", t.getStatus() != null && t.getStatus() == StatusConstants.TEMP_NORMAL ? "success" : "danger");
                // G10：合格区间带数据（与温度记录同源）
                node.put("minTemp", t.getMinTemp());
                node.put("maxTemp", t.getMaxTemp());
                traceList.add(node);
            }
        }

        Map<String, Object> data = new HashMap<>();
        data.put("task", task);
        data.put("traces", traceList);
        // G7：报关状态与驳回原因（查验不合格被驳回时向客户展示受阻原因）
        if (task.getOrderNo() != null) {
            List<com.example.coldchain.pojo.CustomsDeclaration> cds = customsDeclarationService.getByOrderNo(task.getOrderNo());
            if (cds != null && !cds.isEmpty()) {
                com.example.coldchain.pojo.CustomsDeclaration cd = cds.get(0);
                Map<String, Object> customs = new HashMap<>();
                customs.put("customsStatus", cd.getCustomsStatus());
                customs.put("customsStatusText", cd.getCustomsStatus() != null && cd.getCustomsStatus() == 3 ? "报关受阻" : null);
                customs.put("rejectReason", cd.getRejectReason());
                data.put("customs", customs);
            }
        }
        return Result.ok("查询成功", data);
    }

    // ==================== 工具方法 ====================

    private Long currentCustomerId(HttpServletRequest request) {
        HttpSession session = request.getSession();
        Object v = session.getAttribute("loginCustomer");
        return v instanceof Long ? (Long) v : null;
    }

    private Customer currentCustomer(HttpServletRequest request) {
        Long id = currentCustomerId(request);
        return id != null ? customerService.getById(id) : null;
    }

    private Long toLong(Object v) {
        if (v == null) return null;
        if (v instanceof Number) return ((Number) v).longValue();
        try {
            return Long.parseLong(v.toString().trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private Double toDouble(Object v) {
        if (v == null) return null;
        if (v instanceof Number) return ((Number) v).doubleValue();
        try {
            return Double.parseDouble(v.toString().trim());
        } catch (NumberFormatException e) {
            return null;
        }
    }
}
