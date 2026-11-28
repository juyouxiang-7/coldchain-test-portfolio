package com.example.coldchain.service;

import com.example.coldchain.pojo.CustomsDeclaration;
import java.util.List;
import java.util.Map;

public interface CustomsDeclarationService {
    List<CustomsDeclaration> listAll();
    List<CustomsDeclaration> search(Map<String, Object> params);
    CustomsDeclaration getById(Long id);

    List<CustomsDeclaration> getByOrderNo(String orderNo);
    int add(CustomsDeclaration declaration);
    int update(CustomsDeclaration declaration);
    int delete(Long id);
}