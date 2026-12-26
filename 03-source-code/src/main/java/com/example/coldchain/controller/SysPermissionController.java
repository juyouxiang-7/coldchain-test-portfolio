package com.example.coldchain.controller;

import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.SysPermission;
import com.example.coldchain.service.SysPermissionService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("/permission")
public class SysPermissionController {

    @Autowired
    private SysPermissionService sysPermissionService;

    @GetMapping("/list")
    public Result<List<SysPermission>> list() {
        return Result.ok(sysPermissionService.findAll());
    }

    @GetMapping("/byRole/{roleId}")
    public Result<List<String>> getByRoleId(@PathVariable Long roleId) {
        return Result.ok(sysPermissionService.findPermissionCodesByRoleId(roleId));
    }
}
