package com.example.coldchain.service;

import java.util.List;
import java.util.Map;

/** F-04：Excel 批量导入 */
public interface ExcelImportService {

    /**
     * 全量校验 + 全量入库；任何一行校验失败则整批回滚
     * @return {successCount, total}
     */
    Map<String, Object> importRows(String type, List<Map<String, Object>> rows);

    /** 校验失败异常（携带行号与原因） */
    class ImportValidationException extends RuntimeException {
        private final List<Map<String, Object>> errors;
        public ImportValidationException(List<Map<String, Object>> errors) {
            super("导入校验失败");
            this.errors = errors;
        }
        public List<Map<String, Object>> getErrors() { return errors; }
        public Map<String, Object> toResult() {
            java.util.Map<String, Object> data = new java.util.HashMap<>();
            data.put("errors", errors);
            return data;
        }
    }
}
