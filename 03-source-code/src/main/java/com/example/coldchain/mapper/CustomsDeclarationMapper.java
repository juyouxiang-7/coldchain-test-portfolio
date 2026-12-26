package com.example.coldchain.mapper;

import com.example.coldchain.pojo.CustomsDeclaration;
import java.util.List;
import java.util.Map;

public interface CustomsDeclarationMapper {
    List<CustomsDeclaration> listAll();
    List<CustomsDeclaration> search(Map<String, Object> params);
    CustomsDeclaration getById(Long id);

    List<CustomsDeclaration> getByOrderNo(String orderNo);
    int insert(CustomsDeclaration declaration);
    int update(CustomsDeclaration declaration);
    int deleteById(Long id);
}