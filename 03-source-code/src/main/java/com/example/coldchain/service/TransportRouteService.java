package com.example.coldchain.service;

import com.example.coldchain.pojo.TransportRoute;
import java.util.List;

public interface TransportRouteService {
    List<TransportRoute> listAll();
    TransportRoute getById(Long id);
    int add(TransportRoute route);
    int update(TransportRoute route);
    int delete(Long id);
}