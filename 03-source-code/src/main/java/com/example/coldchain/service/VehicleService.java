package com.example.coldchain.service;

import com.example.coldchain.pojo.Vehicle;
import java.util.List;

public interface VehicleService {
    List<Vehicle> listAll();
    Vehicle getById(Long id);
    int add(Vehicle vehicle);
    int update(Vehicle vehicle);
    int delete(Long id);

    long count();
}