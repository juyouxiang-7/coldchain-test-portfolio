-- V17: 温度上报幂等键（遗留项批次②，R8 TC-IDEM-002 归档项落实）
-- 口径：同一任务 + 同一车辆 + 同一时刻视为同一条上报（IoT 网关重试去重）
--
-- 前置清理：存量重复由 scripts/apply_v17.py 完成（Python 端逐组处理，
-- 保留规则：组内 status=0 越界异常记录优先，其次保留最小 id），
-- 避免在 SQL 里写复杂自连接 DELETE 造成误删。
--
-- 本文件仅保留 schema 变更 DDL：

ALTER TABLE temperature
    ADD UNIQUE KEY uq_temp_report (task_id, vehicle_plate, record_time);
