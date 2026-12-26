package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.CustomsDeclarationMapper;
import com.example.coldchain.pojo.CustomsDeclaration;
import com.example.coldchain.service.CustomsDeclarationService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import java.util.List;
import java.util.Map;

@Service
public class CustomsDeclarationServiceImpl implements CustomsDeclarationService {

    @Autowired
    private CustomsDeclarationMapper customsDeclarationMapper;

    @Override
    public List<CustomsDeclaration> listAll() {
        return customsDeclarationMapper.listAll();
    }

    @Override
    public List<CustomsDeclaration> search(Map<String, Object> params) {
        return customsDeclarationMapper.search(params);
    }

    @Override
    public CustomsDeclaration getById(Long id) {
        return customsDeclarationMapper.getById(id);
    }

    @Override
    public List<CustomsDeclaration> getByOrderNo(String orderNo) {
        return customsDeclarationMapper.getByOrderNo(orderNo);
    }

    @Override
    public int add(CustomsDeclaration declaration) {
        return customsDeclarationMapper.insert(declaration);
    }

    @Override
    public int update(CustomsDeclaration declaration) {
        return customsDeclarationMapper.update(declaration);
    }

    @Override
    public int delete(Long id) {
        return customsDeclarationMapper.deleteById(id);
    }
}