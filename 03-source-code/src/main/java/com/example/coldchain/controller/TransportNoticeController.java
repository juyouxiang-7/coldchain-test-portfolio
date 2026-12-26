package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.TransportNotice;
import com.example.coldchain.service.TransportNoticeService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** F-02：温控越界告警通知（B 端） */
@RestController
@RequestMapping("/notice")
public class TransportNoticeController {

    @Autowired
    private TransportNoticeService transportNoticeService;

    /** 通知列表（可按已读状态筛选） */
    @GetMapping("/list")
    public Result<List<TransportNotice>> list(@RequestParam(required = false) Integer isRead) {
        return Result.ok(transportNoticeService.list(isRead));
    }

    /** 未读角标数字 */
    @GetMapping("/unread-count")
    public Result<Map<String, Object>> unreadCount() {
        Map<String, Object> data = new HashMap<>();
        data.put("count", transportNoticeService.countUnread());
        return Result.ok(data);
    }

    /** 单条标记已读（写操作挂 biz:write，G5） */
    @RequirePermission("biz:write")
    @PostMapping("/{id}/read")
    public Result<Void> markRead(@PathVariable Long id) {
        return transportNoticeService.markRead(id) > 0 ? Result.ok("已读", null) : Result.fail(404, "通知不存在");
    }
}
