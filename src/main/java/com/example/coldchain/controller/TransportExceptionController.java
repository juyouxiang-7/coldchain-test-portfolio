package com.example.coldchain.controller;

import com.example.coldchain.annotation.RequirePermission;
import com.example.coldchain.common.Result;
import com.example.coldchain.pojo.TransportException;
import com.example.coldchain.pojo.TransportTask;
import com.example.coldchain.pojo.SysUser;
import com.example.coldchain.service.DriverMessageService;
import com.example.coldchain.service.TransportExceptionService;
import com.example.coldchain.service.TransportTaskService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.*;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpSession;
import java.time.LocalDateTime;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/exception")
public class TransportExceptionController {
    @Autowired
    private TransportExceptionService exceptionService;

    @Autowired
    private TransportTaskService taskService;

    @Autowired
    private DriverMessageService driverMessageService;

    @Autowired
    private com.example.coldchain.service.SysUserService sysUserService;

    private static final List<Integer> VALID_HANDLE_STATUS = Arrays.asList(0, 1, 2);

    /** BUG-89：按 transport_exception 实际列宽拦截超长入参，返回提示语；无问题返回 null */
    private String checkLength(TransportException e) {
        if (e.getExceptionType() != null && e.getExceptionType().length() > 32) {
            return "异常类型（exceptionType）不能超过 32 个字符";
        }
        if (e.getExceptionDesc() != null && e.getExceptionDesc().length() > 512) {
            return "异常描述（exceptionDesc）不能超过 512 个字符";
        }
        if (e.getHandleResult() != null && e.getHandleResult().length() > 512) {
            return "处理结果（handleResult）不能超过 512 个字符";
        }
        if (e.getHandler() != null && e.getHandler().length() > 50) {
            return "处理人（handler）不能超过 50 个字符";
        }
        return null;
    }

    @GetMapping("/list")
    public Result<List<TransportException>> list(){
        return Result.ok(exceptionService.listAll());
    }

    @GetMapping("/task/{taskId}")
    public Result<List<TransportException>> listByTask(@PathVariable Long taskId){
        return Result.ok(exceptionService.listByTaskId(taskId));
    }

    @RequirePermission("biz:write")

    @PostMapping("/add")
    public Result<Void> add(@RequestBody TransportException exception){
        // 参数校验（BUG-34）：防 DB 异常直出 500
        if (exception.getTaskId() == null) {
            return Result.fail(400, "关联任务（taskId）不能为空");
        }
        if (taskService.getById(exception.getTaskId()) == null) {
            return Result.fail(400, "关联任务不存在：" + exception.getTaskId());
        }
        if (exception.getExceptionType() == null || exception.getExceptionType().trim().isEmpty()) {
            return Result.fail(400, "异常类型（exceptionType）不能为空");
        }
        // BUG-89：exception_desc 为 NOT NULL 列，缺省时插入会抛 SQL 完整性异常被归成 500
        if (exception.getExceptionDesc() == null || exception.getExceptionDesc().trim().isEmpty()) {
            return Result.fail(400, "异常描述（exceptionDesc）不能为空");
        }
        // 同时按列宽拦截超长，避免 DB 侧截断/报错直出 500
        String tooLong = checkLength(exception);
        if (tooLong != null) {
            return Result.fail(400, tooLong);
        }
        if (exception.getHandleStatus() != null && !VALID_HANDLE_STATUS.contains(exception.getHandleStatus())) {
            return Result.fail(400, "处理状态（handleStatus）非法，允许值：0 未处理 / 1 处理中 / 2 已处理");
        }
        if (exception.getExceptionTime() == null) {
            exception.setExceptionTime(LocalDateTime.now());
        }
        if (exception.getHandleStatus() == null) {
            exception.setHandleStatus(0);
        }
        return exceptionService.add(exception) > 0 ? Result.ok("添加成功", null) : Result.fail(500, "添加失败");
    }

    @RequirePermission("biz:write")

    @PutMapping("/update")
    public Result<Void> update(@RequestBody TransportException exception, HttpServletRequest request){
        if (exception.getId() == null) {
            return Result.fail(400, "异常记录 id 不能为空");
        }
        if (exception.getHandleStatus() != null && !VALID_HANDLE_STATUS.contains(exception.getHandleStatus())) {
            return Result.fail(400, "处理状态（handleStatus）非法，允许值：0 未处理 / 1 处理中 / 2 已处理");
        }
        // BUG-89 同族：更新同样拦超长，避免 DB 异常直出 500
        String tooLongUpd = checkLength(exception);
        if (tooLongUpd != null) {
            return Result.fail(400, tooLongUpd);
        }
        // BUG-105：进入处置（1/2）必须填写处理结果，原实现允许空串/空格入库，
        // 导致「已处理」的异常没有结论，事后无法追溯处置动作。
        if (exception.getHandleStatus() != null && exception.getHandleStatus() != 0
                && (exception.getHandleResult() == null || exception.getHandleResult().trim().isEmpty())) {
            return Result.fail(400, "处理结果（handleResult）不能为空");
        }
        // F-01 G2：处理人 = 当前登录人，服务端注入，前端不采集
        HttpSession session = request.getSession(false);
        SysUser loginUser = session != null ? (SysUser) session.getAttribute("loginUser") : null;
        if (loginUser != null) {
            exception.setHandler(loginUser.getUsername());
        }
        try {
            int rows = exceptionService.update(exception);
            // G5：异常处理完成（→2 已处理）通知该任务司机
            if (rows > 0 && exception.getHandleStatus() != null && exception.getHandleStatus() == 2) {
                TransportException full = exceptionService.getById(exception.getId());
                if (full != null && full.getTaskId() != null) {
                    TransportTask task = taskService.getById(full.getTaskId());
                    if (task != null && task.getDriverId() != null) {
                        driverMessageService.send(task.getDriverId(), task.getId(), "异常处理完成",
                                "您的任务 " + task.getTaskNo() + " 上报的异常「" + full.getExceptionType()
                                        + "」已处理完成，请继续按任务要求执行。");
                    }
                }
            }
            return rows > 0 ? Result.ok("修改成功", null) : Result.fail(500, "修改失败");
        } catch (RuntimeException e) {
            // F-01 G1：状态机非法迁移统一 400 + 说人话文案
            return Result.fail(400, e.getMessage());
        }
    }

    /** F-01 G2：处理上下文一次带出（异常 + 任务/车辆/司机 + 温度概况） */
    @GetMapping("/context/{id}")
    public Result<Map<String, Object>> context(@PathVariable Long id) {
        try {
            return Result.ok("ok", exceptionService.getContext(id));
        } catch (RuntimeException e) {
            return Result.fail(400, e.getMessage());
        }
    }
}
