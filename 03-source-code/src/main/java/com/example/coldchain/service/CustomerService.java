package com.example.coldchain.service;

import com.example.coldchain.pojo.Customer;

public interface CustomerService {

    Customer getByUsername(String username);

    Customer getById(Long id);

    int add(Customer customer);
}
