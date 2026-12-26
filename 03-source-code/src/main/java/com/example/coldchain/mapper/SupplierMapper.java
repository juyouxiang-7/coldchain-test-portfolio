package com.example.coldchain.mapper;

import com.example.coldchain.pojo.Supplier;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import java.util.List;

@Mapper
public interface SupplierMapper {
    List<Supplier> listAll();
    Supplier getById(Long id);
    Supplier getByName(String supplierName);

    Supplier getByUsername(String username);

    int openAccount(@org.apache.ibatis.annotations.Param("id") Long id,
                    @org.apache.ibatis.annotations.Param("username") String username,
                    @org.apache.ibatis.annotations.Param("password") String password);
    int insert(Supplier supplier);
    int update(Supplier supplier);
    int deleteById(Long id);

    /** BUG-115：统计引用该供应商的采购订单数（软删除不触发外键，必须主动校验） */
    int countPurchaseOrders(@Param("id") Long id);
    List<Supplier> searchByKeyword(String keyword);

    List<Supplier> searchByStatus(Integer status);

    /** F-08 回收站：所有已软删除记录 */
    List<Supplier> listDeleted();

    /** F-08 回收站：恢复 */
    int restore(@Param("id") Long id);
}
