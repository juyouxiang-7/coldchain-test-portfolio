-- =============================================================================
-- 自动化测试专用账号（仅测试/演示环境使用，禁止用于生产/客户环境）
-- =============================================================================
-- 背景：
--   H5 端司机、供应商登录不走 sys_user，而是查 driver / supplier 表自己的
--   username / password 列（V5__role_accounts.sql 加的列）。
--   seed_baseline.sql 定版于 2026-11-17，早于 V5，因此这份基线里
--   driver / supplier 的 INSERT 不含账号列 —— 从零建库后这两个账号不存在。
--   V5 第 60 行只留了一句注释「测试建议注册 driver1 / supplier1 作为固定自动化账号」，
--   没有真的写数据。
--
--   结果：本地开发库因为历史上手工注册过，一直有这两个账号，用例全绿；
--   CI 用 --fresh 从零建库，账号不存在，H5 登录整批失败。
--
-- 对应代码：
--   02-ui-automation/script/h5_helper.py
--     DRIVER1    = ("driver1",    "driver123")
--     SUPPLIER1  = ("supplier1",  "supplier123")
--
-- 幂等：只 UPDATE 已存在的行，重复执行结果一致。
-- =============================================================================

-- driver1 → id=1 张德胜（test_a4 断言工作台显示「张德胜」）
-- account_status=1 是 H5AuthController 放行的必要条件，0 表示未开通。
UPDATE `driver`
   SET `username` = 'driver1',
       `password` = '$2a$10$TQ.OSLlLswoagfZ6OI4tHOshGEYegVLCUCJh7S5ij5O3emjJNwRS6',
       `account_status` = 1
 WHERE `id` = 1;

-- supplier1 → id=1 泰国尖竹汶榴莲合作社
-- supplier 的放行条件是 status=1（业务状态列，seed 里已是 1），无 account_status 列。
UPDATE `supplier`
   SET `username` = 'supplier1',
       `password` = '$2a$10$gKr0tyRVre4JG56fV0P/De5GgVwLJty2UtTBSsgtnJaVLUGHA9FAG'
 WHERE `id` = 1;

-- driver8 → id=8 黄志强（基线已绑车牌 滇A-88888）
-- 仅 01-api-automation/testcases/test_h5_multirole.py 手工脚本使用（水平越权目标账号），
-- 该脚本不走 pytest 收集，故不影响 CI；但换台干净机器手工跑会缺账号，一并补齐。
UPDATE `driver`
   SET `username` = 'driver8',
       `password` = '$2a$10$0LTMCAE9dUOJS91Kd3MTJ.NT604VQ7/.FJ7Rym8WD3epVeVJJ41gC',
       `account_status` = 1
 WHERE `id` = 8;
