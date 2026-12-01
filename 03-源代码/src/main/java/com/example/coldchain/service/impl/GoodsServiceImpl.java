package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.GoodsMapper;
import com.example.coldchain.pojo.Goods;
import com.example.coldchain.service.GoodsService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;

@Service
public class GoodsServiceImpl implements GoodsService {

    @Autowired
    private GoodsMapper goodsMapper;

    @Autowired
    private com.example.coldchain.service.SupplierService supplierService;

    @Override
    public List<Goods> listAll() {
        return goodsMapper.listAll();
    }

    @Override
    public List<Goods> listBySupplierId(Long supplierId, String keyword) {
        return goodsMapper.listBySupplierId(supplierId, keyword);
    }

    @Override
    public Goods getById(Long id) {
        return goodsMapper.getById(id);
    }

    @Override
    public Goods getByGoodsNo(String goodsNo) {
        return goodsMapper.getByGoodsNo(goodsNo);
    }

    @Override
    public int delete(Long id) {
        // BUG-128：先判存在，避免"不存在"被报成 500「删除失败」
        if (goodsMapper.getById(id) == null) {
            throw new RuntimeException("商品不存在或已被删除：" + id);
        }
        // BUG-125：软删除不触发外键约束，被采购明细引用的商品照样被删 →
        // 商品从列表消失但明细仍指向它（用户以为删干净了），同族 BUG-115 供应商口径。
        int refItems = goodsMapper.countPurchaseItems(id);
        if (refItems > 0) {
            throw new RuntimeException("该商品被【" + refItems + "】条采购明细引用，无法删除");
        }
        return goodsMapper.deleteById(id);
    }

    @Override
    public long count() {
        return goodsMapper.count();
    }

    @Override
    public List<Goods> searchByKeyword(String keyword) {
        return goodsMapper.searchByKeyword(keyword);
    }

    @Override
    public List<Goods> searchByCategory(String category) {
        return goodsMapper.searchByCategory(category);
    }

    @Override
    public int add(Goods goods) {
        // BUG-129：货物编号 trim 后非空（原先空串会撞 DB 约束，被兜成 409「被其他数据引用」）
        if (goods.getGoodsNo() == null || goods.getGoodsNo().trim().isEmpty()) {
            throw new RuntimeException("货物编号（goodsNo）不能为空");
        }
        String goodsNo = goods.getGoodsNo().trim();
        goods.setGoodsNo(goodsNo);
        Goods existing = goodsMapper.getByGoodsNo(goodsNo);
        if (existing != null) {
            throw new RuntimeException("货物编号 " + goodsNo + " 已存在");
        }
        // F-08：已删除的供应商禁止被新商品引用
        if (goods.getSupplierId() != null && supplierService != null) {
            com.example.coldchain.pojo.Supplier supplier = supplierService.getById(goods.getSupplierId());
            if (supplier == null) {
                throw new RuntimeException("供应商不存在");
            }
            if (supplier.getDeleted() != null && supplier.getDeleted() == 1) {
                throw new RuntimeException("数据已删除，不可引用");
            }
        }
        return goodsMapper.insert(goods);
    }

    @Override
    public int update(Goods goods) {
        Goods existing = goodsMapper.getByGoodsNo(goods.getGoodsNo());
        if (existing != null && !existing.getId().equals(goods.getId())) {
            throw new RuntimeException("货物编号 " + goods.getGoodsNo() + " 已被其他货物使用");
        }
        return goodsMapper.update(goods);
    }

    @Override
    public int deductStock(Long id, int qty) {
        return goodsMapper.deductStock(id, qty);
    }

    @Override
    public int offlineIfSoldOut(Long id) {
        return goodsMapper.offlineIfSoldOut(id);
    }

    @Override
    public int restoreStock(Long id, int qty) {
        return goodsMapper.restoreStock(id, qty);
    }

}