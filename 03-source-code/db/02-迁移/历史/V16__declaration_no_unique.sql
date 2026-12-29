-- BUG-116：报关单号并发碰撞产生重复（declarationNo = "CN-" + currentTimeMillis，
-- 并发同毫秒必撞，且表上无唯一索引 → 同号多行）。
-- 实测：8 并发建 9 张，CN-1795237553904 重复 5 行、CN-1795237553905 重复 2 行。
-- 处置：清理存量重复（保留最早一行）后补唯一索引，此后并发撞号由 DB 兜底 → 409。
ALTER TABLE customs_declaration ADD UNIQUE KEY uq_declaration_no (declaration_no);
