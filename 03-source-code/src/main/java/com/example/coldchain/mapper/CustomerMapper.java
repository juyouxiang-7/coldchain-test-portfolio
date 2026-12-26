package com.example.coldchain.mapper;

import com.example.coldchain.pojo.Customer;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface CustomerMapper {

    Customer getByUsername(String username);

    Customer getById(Long id);

    int insert(Customer customer);
}
