package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.PurchaseOrderMapper;
import com.example.coldchain.pojo.PurchaseOrder;
import com.example.coldchain.service.PurchaseOrderService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class PurchaseOrderServiceImpl implements PurchaseOrderService {

    @Autowired
    private PurchaseOrderMapper purchaseOrderMapper;

    /** PERF-03：分页 total 每次翻页都全表 count（10,008 行/次，占 DB 时间 86.8%）→ 按 (keyword,status) 做 5s TTL 缓存；
     *  写采购单/明细时立即失效（见 CountCacheEvictInterceptor），保证新增后 total 不滞后。 */
    private static final long COUNT_CACHE_TTL_MS = 5000L;
    private static final java.util.concurrent.ConcurrentHashMap<String, long[]> countCache =
            new java.util.concurrent.ConcurrentHashMap<>();

    /** 写操作后清空分页 total 缓存（供 CountCacheEvictInterceptor 调用） */
    public static void clearCountCache() {
        countCache.clear();
    }

    /**
     * PERF-03 方案A：分页深度上限（可服务的前 N 条）。
     * 依据：10 万行、page=1~5000（平均 offset≈5 万）实测 TPS 从 6.0~6.3k 掉到 1.1k（-82%），
     * DB 时间 98% 在 offset 分页 SQL（每请求扫描 ≈offset 个索引项）。上限 10000 条
     * （size=20 即最多 500 页，正好是业务口径与基准档 page 1~500），超限直接 400 拒绝，
     * 深翻页从「打穿容量」变成不可达；需要更后数据改用筛选条件缩小范围。
     */
    public static final int MAX_OFFSET = 10000;

    @Override
    public List<PurchaseOrder> listAll() {
        return purchaseOrderMapper.listAll();
    }

    @Override
    public java.util.Map<String, Object> page(String keyword, Integer status, int page, int size) {
        // 参数防御：page>=1、size 限定 1~200（防止全量拉取绕过分页）
        int p = page < 1 ? 1 : page;
        int s = size < 1 ? 20 : Math.min(size, 200);
        // 方案A：page*size 超上限拒绝（归一后再判，long 防 p 极大时 int 溢出被绕）
        int maxPage = MAX_OFFSET / s;
        if ((long) p * s > MAX_OFFSET) {
            throw new IllegalArgumentException("最多可翻至第 " + maxPage + " 页（前 " + MAX_OFFSET
                    + " 条，当前每页 " + s + " 条），请用关键词或状态筛选缩小范围");
        }
        int total = cachedCountQuery(keyword, status);
        java.util.List<com.example.coldchain.pojo.PurchaseOrder> list =
                purchaseOrderMapper.pageQuery(keyword, status, (p - 1) * s, s);
        java.util.Map<String, Object> data = new java.util.LinkedHashMap<>();
        data.put("total", total);
        data.put("page", p);
        data.put("size", s);
        data.put("pages", (total + s - 1) / s);
        data.put("maxPage", maxPage);
        data.put("list", list);
        return data;
    }

    /** total 最多滞后 5s：新单写入后列表实时可见，但 total/pages 最长 5s 后更新（高频分页计数的标准代价） */
    private int cachedCountQuery(String keyword, Integer status) {
        String key = String.valueOf(keyword) + '\u0000' + String.valueOf(status);
        long now = System.currentTimeMillis();
        long[] hit = countCache.get(key);
        if (hit != null && now < hit[0]) {
            return (int) hit[1];
        }
        int total = purchaseOrderMapper.countQuery(keyword, status);
        if (countCache.size() > 256) {   // 防任意 keyword 撑爆内存
            countCache.clear();
        }
        countCache.put(key, new long[]{now + COUNT_CACHE_TTL_MS, total});
        return total;
    }

    @Override
    public List<PurchaseOrder> listBySupplierId(Long supplierId, Integer orderStatus) {
        return purchaseOrderMapper.listBySupplierId(supplierId, orderStatus);
    }

    @Override
    public int expireUnpaid(Long id) {
        return purchaseOrderMapper.expireUnpaid(id);
    }

    @Override
    public PurchaseOrder getById(Long id) {
        return purchaseOrderMapper.getById(id);
    }

    @Override
    public PurchaseOrder getByOrderNo(String orderNo) {
        return purchaseOrderMapper.getByOrderNo(orderNo);
    }

    @Override
    public List<PurchaseOrder> listByCustomerId(Long customerId) {
        return purchaseOrderMapper.listByCustomerId(customerId);
    }

    @Override
    public int add(PurchaseOrder purchaseOrder) {
        return purchaseOrderMapper.insert(purchaseOrder);
    }

    @Override
    public int update(PurchaseOrder purchaseOrder) {
        return purchaseOrderMapper.update(purchaseOrder);
    }

    @Override
    public int delete(Long id) {
        // BUG-114：purchase_order_item.order_no 与订单是逻辑关联（无 DB 外键），
        // 原实现直接删订单 → 明细成孤儿（金额、溯源全部悬空）。删除前必须校验明细。
        PurchaseOrder order = purchaseOrderMapper.getById(id);
        if (order == null) {
            // BUG-128：原实现 return 0，被 controller 映射成 500「删除失败」，误导为系统故障
            throw new RuntimeException("订单不存在或已被删除：" + id);
        }
        int itemCount = purchaseOrderMapper.countItemsByOrderNo(order.getOrderNo());
        if (itemCount > 0) {
            throw new RuntimeException("该订单有【" + itemCount + "】条采购明细，无法删除（请先删除明细）");
        }
        return purchaseOrderMapper.deleteById(id);
    }
}