package com.example.coldchain.mapper;

import com.example.coldchain.pojo.Goods;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface GoodsMapper {
    List<Goods> listAll();

    /** F3：按归属供应商查询（supplier_id 索引），keyword 为空返回全部 */
    List<Goods> listBySupplierId(@Param("supplierId") Long supplierId,
                                 @Param("keyword") String keyword);
    Goods getById(Long id);
    Goods getByGoodsNo(String goodsNo);
    int insert(Goods goods);
    int update(Goods goods);
    int deleteById(Long id);
    long count();

    /** BUG-125：软删不触发外键约束，删前必须自查采购明细引用数 */
    int countPurchaseItems(@Param("goodsId") Long goodsId);

    List<Goods> searchByKeyword(String keyword);

    List<Goods> searchByCategory(String category);

    /** G3：原子扣减库存（where stock >= qty 保证并发不为负），返回 0 = 库存不足 */
    int deductStock(@Param("id") Long id, @Param("qty") int qty);

    /** G3：库存归零自动下架 */
    int offlineIfSoldOut(@Param("id") Long id);

    /** G1：订单取消后归还库存 */
    int restoreStock(@Param("id") Long id, @Param("qty") int qty);

    /** F-08 回收站：所有已软删除记录 */
    List<Goods> listDeleted();

    /** F-08 回收站：恢复 */
    int restore(@Param("id") Long id);
}
