package com.example.coldchain.common;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataAccessException;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

/**
 * 全局异常处理器
 * 统一接管 Controller 层异常，替代各 Controller 内的 try/catch + printStackTrace
 */
@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    /**
     * BUG-95：数据完整性约束（外键 1451 / 唯一键 1062 等）单独映射为 409。
     * 原实现被 DataAccessException 兜底成 500「数据操作失败」，前端与运维无法区分
     * 「记录仍被引用（业务拒绝）」和「系统真故障」，删除类操作全部表现为“系统坏了”。
     * BUG-161：唯一键冲突（Duplicate entry）多为并发重复写入/单号重复，提示用户可重试；
     * 外键等其它完整性约束仍保留原文案（先处理关联数据）。
     */
    @ExceptionHandler(DataIntegrityViolationException.class)
    public Result<Void> handleDataIntegrityViolation(DataIntegrityViolationException e) {
        String cause = e.getMostSpecificCause().getMessage();
        log.warn("数据完整性约束拒绝: {}", cause);
        if (cause != null && cause.contains("Duplicate entry")) {
            return Result.fail(409, "数据已存在或正在被并发处理，本次操作未生效，请稍后重试");
        }
        return Result.fail(409, "该记录被其他数据引用或违反数据约束，操作已取消（请先处理关联数据）");
    }

    /** 数据库异常：统一文案，避免 SQL 细节泄漏给前端 */
    @ExceptionHandler(DataAccessException.class)
    public Result<Void> handleDataAccessException(DataAccessException e) {
        log.error("数据库异常", e);
        return Result.fail(500, "数据操作失败，请检查参数后重试");
    }

    /** 业务异常：Service 层主动抛出，携带对用户友好的提示信息，返回 400 */
    @ExceptionHandler(RuntimeException.class)
    public Result<Void> handleRuntimeException(RuntimeException e) {
        log.warn("业务异常: {}", e.getMessage());
        return Result.fail(400, e.getMessage());
    }

    /**
     * BUG-118：请求方法不匹配（GET 打 POST 端点等）原本落进 Exception 兜底成 500「系统繁忙」，
     * 语义应为 405 Method Not Allowed。
     */
    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public Result<Void> handleMethodNotSupported(HttpRequestMethodNotSupportedException e) {
        log.warn("请求方法不支持: {}", e.getMessage());
        return Result.fail(405, "请求方法不支持：" + e.getMessage());
    }

    /** BUG-118 同族：请求体不可读（非法 JSON）显式映射 400，给出统一文案而非 500 */
    @ExceptionHandler(HttpMessageNotReadableException.class)
    public Result<Void> handleMessageNotReadable(HttpMessageNotReadableException e) {
        log.warn("请求体不可读: {}", e.getMessage());
        return Result.fail(400, "请求体格式错误：应为合法 JSON");
    }

    /** 系统异常：统一文案，避免内部细节泄漏给前端 */
    @ExceptionHandler(Exception.class)
    public Result<Void> handleException(Exception e) {
        log.error("系统异常", e);
        return Result.fail(500, "系统繁忙，请稍后重试");
    }
}
