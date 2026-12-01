package com.example.coldchain.mapper;

import com.example.coldchain.pojo.PurchaseOrderItem;
import org.apache.ibatis.annotations.Mapper;
import java.util.List;

@Mapper
public interface PurchaseOrderItemMapper {
    List<PurchaseOrderItem> listAll();
    List<PurchaseOrderItem> listByOrderNo(String orderNo);
    int insert(PurchaseOrderItem item);
    int deleteByOrderNo(String orderNo);

    /** G2：更新明细数量/小计 */
    int update(PurchaseOrderItem item);
}