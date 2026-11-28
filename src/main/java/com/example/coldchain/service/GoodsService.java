package com.example.coldchain.service;

import com.example.coldchain.pojo.Goods;
import java.util.List;

public interface GoodsService {
    List<Goods> listAll();

    /** F3：按归属供应商查询，keyword 为空返回全部 */
    List<Goods> listBySupplierId(Long supplierId, String keyword);
    Goods getById(Long id);
    Goods getByGoodsNo(String goodsNo);
    int add(Goods goods);
    int update(Goods goods);
    int delete(Long id);

    long count();

    List<Goods> searchByKeyword(String keyword);

    List<Goods> searchByCategory(String category);

    /** G3：原子扣减库存，返回 0 = 库存不足 */
    int deductStock(Long id, int qty);

    /** G3：库存归零自动下架 */
    int offlineIfSoldOut(Long id);

    /** G1：订单取消后归还库存 */
    int restoreStock(Long id, int qty);
}
