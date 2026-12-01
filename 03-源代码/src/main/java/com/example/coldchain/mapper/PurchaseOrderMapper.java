package com.example.coldchain.mapper;

import com.example.coldchain.pojo.PurchaseOrder;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface PurchaseOrderMapper {
    List<PurchaseOrder> listAll();

    /**
     * RQ-04 A：服务端分页查询（筛选 + 分页同一 SQL，保证「先筛后分页」语义正确）。
     * keyword 匹配订单号/供应商名，status 精确匹配；offset/size 由调用方换算。
     */
    List<PurchaseOrder> pageQuery(@Param("keyword") String keyword,
                                  @Param("status") Integer status,
                                  @Param("offset") int offset,
                                  @Param("size") int size);

    /** RQ-04 A：与 pageQuery 同条件的总数（分页条展示用） */
    int countQuery(@Param("keyword") String keyword,
                   @Param("status") Integer status);

    /** F3：按归属供应商查询（supplier_id 索引），orderStatus 为空返回全部 */
    List<PurchaseOrder> listBySupplierId(@Param("supplierId") Long supplierId,
                                         @Param("orderStatus") Integer orderStatus);
    PurchaseOrder getById(Long id);
    PurchaseOrder getByOrderNo(String orderNo);

    List<PurchaseOrder> listByCustomerId(Long customerId);
    int insert(PurchaseOrder purchaseOrder);
    int update(PurchaseOrder purchaseOrder);
    int deleteById(Long id);

    /** BUG-114：按订单号统计采购明细数（purchase_order_item 无外键，删除订单前须校验） */
    int countItemsByOrderNo(@Param("orderNo") String orderNo);

    /** G1：原子超时关单（仅未支付待确认订单命中），返回 0 = 状态已变化（并发时另一方生效） */
    int expireUnpaid(@Param("id") Long id);
}