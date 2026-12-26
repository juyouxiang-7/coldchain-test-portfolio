package com.example.coldchain.service.impl;

import com.example.coldchain.mapper.CustomerMapper;
import com.example.coldchain.pojo.Customer;
import com.example.coldchain.service.CustomerService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

@Service
public class CustomerServiceImpl implements CustomerService {

    @Autowired
    private CustomerMapper customerMapper;

    @Override
    public Customer getByUsername(String username) {
        return customerMapper.getByUsername(username);
    }

    @Override
    public Customer getById(Long id) {
        return customerMapper.getById(id);
    }

    @Override
    public int add(Customer customer) {
        return customerMapper.insert(customer);
    }
}
