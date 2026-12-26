# Playwright UI 自动化用例清单（162 条）

> 被测系统：冷链物流运输管理平台（Spring Boot 8084 / `transport_db`）
> 运行工程：仓库 `02-ui-automation/`（2026-12-26 由 Selenium 118 条工程撤下后迁入；CI 由 `.github/workflows/ci.yml` 的 `ui-nightly` 驱动）
> 技术栈：Python + Playwright(sync) + pytest + MySQL 探针（`utils/db.py`）
> 最近一次全量：2026-12-26（框架加固后），**162 项 = 162 passed + 0 failed**（205.58s；11 条缺陷修复 + 四轮补充 59 条 + 全 UI 拒单退款 E2E 1 条后全绿）
> 口径：`passed` = 主链路与断言全绿。2026-12-25 曾有 11 条产品缺陷以 `xfailed(strict=True)` 固化，2026-12-26 全部修复转 `passed`，标记已移除；2026-12-26 同日补充 12 条缺口用例（103~114），其中发现并修复 BUG-174；随后再补 2 条行为用例（115~116：角色权限变更重新登录生效、未支付采购单确认被拒）；同日再把 `08-脚本` 已执行但未进清单的 14 条结论转成自动化用例（117~130：状态机矩阵、D/E 类守卫、并发唯一性与外键矩阵、门禁/车辆联动/商品引用拦截）；同日三轮补充 26 条（131~156：金额口径/审计脱敏与显式错误/关联默认值与 409 守卫/订单号与异常描述与分页参数契约/拒单退款与超时关单/首页看板与溯源导出/司机↔车辆双向绑定矩阵/H5 异常上报与消息中心/订单运输跟踪与轨迹去重/供应商结算汇总/温度页低温与湿度 UI/司机端湿度全链）；同日四轮抽查补漏 5 条（157~161：对照 `08-脚本` 与手工探针剩余结论，补 dispatcher1 权限矩阵、被引用删除文案与计数、报关单订单号校验、DB 层 5 个物理外键、出发自动登记首条温控与报关兜底）。

## 1. 覆盖总览

| 分组 | 测试文件 | 条数 | 结果 | 覆盖范围 |
|---|---|---:|---|---|
| A. 登录与会话 / 权限 | `test_login.py`、`test_permission.py` | 10 | 10 passed | 后台登录退出、H5 客户/司机/供应商/通关登录、只读角色前端禁用 + 后端 403、401 过期回登录、角色权限变更重新登录生效 |
| B. 交易主链与运营 | `test_paging.py`、`test_purchase.py`、`test_task_customs.py`、`test_temperature.py`、`test_exception.py`、`test_goods.py`、`test_supplier.py`、`test_trace.py`、`test_main_chain.py` | 27 | 27 passed | 分页（含越界安全）、采购单（含未支付确认被拒）、运输任务、报关流转（合法/非法/四态筛选）、温度越界告警与统计卡（含时间范围）、异常处置/去重再告警/湿度独立展示、货物与回收站、供应商、溯源时间线、C→B→通关→司机→签收全链 |
| C. 基础档案与系统管理 | `test_warehouse.py`、`test_node.py`、`test_route.py`、`test_vehicle.py`、`test_driver.py`、`test_user_role.py`、`test_notice.py`、`test_audit.py`、`test_import.py`、`test_register.py` | 35 | 35 passed | 仓库/节点/路线/车辆/司机 CRUD 与引用约束、用户与角色、权限落库、通知已读与跳转、审计分页筛选/时间范围边界/空态、Excel 导入、注册校验 + 默认只读角色 |
| D. H5 移动端 | `test_h5_order.py`、`test_h5_driver.py`、`test_h5_customs.py`、`test_h5_supplier.py`、`test_h5_register.py`、`test_h5_staff_home.py`、`test_h5_trace.py`、`test_h5_warehouse.py` | 24 | 24 passed | 下单/支付/取消/收货、司机出发/到达/温控上报（正常/越界/空温拦截）、通关推进/驳回/重新发起、供应商改货/接单/拒单、开通司机账号、员工工作台分流、物流溯源、仓库看板 |
| E. 越权 / 幂等 / 边界 | `test_authz_matrix.py`、`test_idempotency.py`、`test_boundaries.py` | 20 | 20 passed | 匿名/司机/客户/供应商/通关专员/B端会话互不越界、跨客户订单归属、重复支付/取消/收货/出发/到达/温控/接单/报关推进、前端双击防重、温度闭区间端点、湿度 0/100、下单数量边界 |
| G. 脚本结论转自动化 | `test_state_machine.py`、`test_guards_disposal.py`、`test_concurrency_fk.py`、`test_gates_links.py` | 14 | 14 passed | 四类单据状态机矩阵（任务/采购/报关双入口/异常）、D 类守卫（删不存在/自我改角色/角色编码重复）、E 类处置（空值拒绝+闭环通知+恢复幂等+viewer 403）、名称唯一性与空白字段守卫、8 线程并发唯一性、14 个物理外键缺失 id、完成/收货门禁、车辆状态联动、被引用商品删除拦截 |
| H. 2026-12-26 三轮补充（接口契约 + H5 全链 + 绑定矩阵 + 温度 UI） | `test_amount_rules.py`、`test_audit_security.py`、`test_relations_guards.py`、`test_api_contracts.py`、`test_cascade_refund.py`、`test_dashboard_export.py`、`test_binding_matrix.py`、`test_h5_driver_extra.py`、`test_h5_order_track.py`、`test_h5_supplier_summary.py`、`test_temperature_ui.py`、`test_h5_humidity.py` | 26 | 26 passed | 金额服务端重算/明细删除与空明细守卫/C 端改单边界、写审计脱敏与只读直连、关联默认值与非法外键 400/被引用仓库与在途车辆 409/司机 off 守卫、任务订单号校验/异常描述长度/分页参数归一化与深度上限、供应商拒单已支付自动退款与任务作废/未支付订单 15 分钟超时自动关单回库存、首页看板卡片与趋势图对账/溯源报告导出 JSON 与查询同构、司机↔车辆双向绑定矩阵与选项文案/日志、H5 司机异常上报（UI+接口契约）/消息中心未读红点与跳转、C 端订单运输跟踪/温度轨迹图/同地点 ≤120s 去重、供应商结算汇总与拒单退款联动、温度页低温异常与补救/改温重算/删除记录/湿度偏低异常、司机端湿度上报全链与越界去重 |
| I. 2026-12-26 四轮抽查补漏（dispatcher 权限 + 引用删除文案 + 报关单订单校验 + DB 外键 + 出发自动登记） | `test_perm_dispatcher.py`、`test_reference_messages.py`、`test_db_foreign_keys.py`、`test_api_contracts.py`、`test_h5_driver.py` | 5 | 5 passed | dispatcher1 有 biz:write 无 system:manage（写端点 200 / 建用户·角色·审计·回收站 403，UI 写按钮可用 + 系统页遮罩）、被引用删除文案点名引用方与数量（仓库=采购订单+运输路线、路线=运输任务/路线节点、节点=运输路线）、报关单 add/update 挂不存在订单号 400 不落库 + 缺 orderNo + 非 0 初始状态 400、DB 层 5 个无接口物理外键直插缺失父 id 被拒、司机出发联动自动登记首条温控（requireTemp±2）+ 订单→运输中 + 报关兜底 + 车辆→在途 |
| J. 2026-12-26 全 UI 端到端（拒单退款） | `test_e2e_purchase_reject_refund.py` | 1 | 1 passed | C 端 H5 下单+支付 → 后台采购页确认（自动生成待执行任务）→ 供应商 H5 拒单：订单取消(4)/已退款(2)/任务作废(3)/库存精确归还；全程页面对象驱动，无接口代劳 |
| **合计** | 52 个文件 | **162** | **162 passed** | 双端：后台 admin / viewer1 / 新注册用户；H5：客户 / 司机 / 供应商 / 通关；接口级会话（`ApiSession`） |

## 2. 用例明细

### A. 登录与会话 / 权限（8 条）

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 1 | `test_login.py::test_backend_login_success` | admin 登录 → 页头出现「退出登录」，登录态成立 | passed |
| 2 | `test_login.py::test_backend_logout_success` | 确认退出 → 调 `/api/logout` → 跳回登录页，重访受保护页被拦截 | passed |
| 3 | `test_login.py::test_h5_customer_login_ok` | 注册一次性客户 → H5 客户登录 → URL 到 `m/index.html` 且页面加载完成 | passed |
| 4 | `test_login.py::test_h5_customer_login_wrong_password` | 错误密码 → toast「用户名或密码错误」，停留 `m/login.html` | passed |
| 5 | `test_login.py::test_h5_driver_login` | `driver1` 登录 → 跳 `driver.html`，顶部显示司机姓名「张德胜」 | passed |
| 6 | `test_permission.py::test_g1_write_buttons_disabled` | viewer1 打开商品页 → 写按钮全部禁用，title 含「当前账号无写权限」 | passed |
| 7 | `test_permission.py::test_g6_forbidden_write_message` | viewer1 绕过前端 POST 写接口 → 403 且 msg 含「权限不足」 | passed |
| 8 | `test_permission.py::test_g5_expired_session_redirects_login` | 清会话后取列表 → 401（不兜底成 500「系统繁忙」），页面被送回登录 | passed |

### B. 交易主链与运营（20 条）

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 9 | `test_paging.py::test_i1_first_page` | 模块级造 ≥21 条数据；首屏 20 行，total / 当前页 / pages 与接口一致，上一页禁用 | passed |
| 10 | `test_paging.py::test_i2_last_page` | 翻至末页行数 = `total-(pages-1)*20`，下一页禁用 | passed |
| 11 | `test_paging.py::test_i4_page_size_switch` | 每页 20→50：回到第 1 页，行数、总数、页数与接口 `size=50` 一致 | passed |
| 12 | `test_purchase.py::test_create_order_search_delete` | 新建采购单 → 按单号搜索唯一命中（1 行）→ 删除 | passed |
| 13 | `test_purchase.py::test_update_remark` | 改备注 → 列表状态仍「待确认」，DB `remark` 对质一致 | passed |
| 14 | `test_purchase.py::test_create_order_missing_required` | 缺必填保存 → 前端拦截，DB 无该单号 | passed |
| 15 | `test_task_customs.py::test_create_task_search_delete` | 新建运输任务 → `task_no` 落库 → 搜索命中 1 行 → 删除 | passed |
| 16 | `test_task_customs.py::test_customs_create_search_delete` | 种子订单新增报关 → 报关单号 `CN*`，删除后列表 0 行且 DB 0 条 | passed |
| 17 | `test_task_customs.py::test_customs_status_advance` | 待报关(0)→报关中(1) 合法流转，列表与 DB `customs_status=1` 一致 | passed |
| 18 | `test_task_customs.py::test_customs_jump_transition_rejected` | 0→2 跳变被拒：toast「非法流转」，DB 保持 0 | passed |
| 19 | `test_task_customs.py::test_customs_rollback_rejected` | 1→0 回退被拒：toast「非法流转」，DB 保持 1 | passed |
| 20 | `test_task_customs.py::test_task_illegal_transition_rejected` | 任务 0→2 跳变：toast「非法状态流转」，DB 保持 0 | passed |
| 21 | `test_temperature.py::test_temp_out_of_range_creates_exception` | 录入越界温度(-10℃) → 温度记录 `status=0`，自动生成「温度异常」异常单(`handle_status=0`) + 告警通知 | passed |
| 22 | `test_exception.py::test_exception_process_via_ui` | 异常单页面处置「已处理」→ DB `handle_status=2`、`handler=admin`(服务端注入)、结果文本落库、徽标变「已处理」 | passed |
| 23 | `test_goods.py::test_goods_create_edit_delete` | 新增货物(12.5/30) → 改价 19.9 落库并回显 → 删除为软删 `deleted=1` | passed |
| 24 | `test_goods.py::test_goods_recycle_restore` | 回收站「商品」页恢复 → `deleted=0`，商品列表按编号可搜到 | passed |
| 25 | `test_supplier.py::test_supplier_create_delete_and_restore` | 新增供应商 → 删除软删 `deleted=1` → 回收站「供应商」恢复 `deleted=0` | passed |
| 26 | `test_supplier.py::test_supplier_delete_blocked_when_referenced` | `supplier1` 被采购单引用 → 删除被拒，msg 含引用数，`deleted` 仍 0 | passed |
| 27 | `test_trace.py::test_trace_timeline_and_node_filter` | 任务+温控记录 → 时间线节点数=记录数且站点名命中；按节点类型筛选 warehouse 保留、customs 清空并提示「暂无流转轨迹」 | passed |
| 28 | `test_main_chain.py::test_order_to_signoff_main_chain` | 全链：C 端下单→支付 → B 端确认(自动派车+待报关单) → 供应商接单 → H5 通关开始报关→放行 → 司机出发(任务1/订单2)→到达(任务2/订单仍2) → 客户确认收货 → DB 订单 `order_status=3` 已签收 | passed |

### C. 基础档案与系统管理（33 条）

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 29 | `test_warehouse.py::test_warehouse_create_search_edit_delete` | 新增仓库(口岸仓/2~8℃/管理员) → 落库字段全对 → 搜索/状态筛选 → 编辑地址 → 删除 | passed |
| 30 | `test_warehouse.py::test_warehouse_delete_referenced_blocked` | 被订单/路线引用的仓库删除 → 拒绝且 msg 含「引用」，数据仍在 | passed |
| 31 | `test_warehouse.py::test_warehouse_duplicate_name_rejected` | 重名新增 → 后端拒绝(含「已存在」)，DB 仍仅 1 条（数据安全） | passed |
| 32 | `test_warehouse.py::test_warehouse_duplicate_keeps_modal_with_feedback` | 重名时弹窗不得关闭、需有失败反馈 | passed（原 xfail `BUG-WHAREHOUSE-DUP-SILENT`，2026-12-26 修复） |
| 33 | `test_node.py::test_node_create_search_edit_delete` | 新增节点(中转/排序/备注) → 落库 → 编辑名称/位置 → 删除 | passed |
| 34 | `test_node.py::test_node_contact_persisted` | 填写的联系人/联系电话必须落库 | passed（原 xfail `BUG-NODE-CONTACT`，2026-12-26 修复） |
| 35 | `test_node.py::test_node_search_and_filter_work` | 节点页关键字搜索与类型筛选生效 | passed（原 xfail `BUG-NODE-SEARCH`，2026-12-26 修复） |
| 36 | `test_node.py::test_node_duplicate_code_rejected` | 重复节点编码 → 后端拒绝(含「已存在」)，DB 无新增 | passed |
| 37 | `test_node.py::test_node_delete_referenced_blocked` | 被路线引用的节点删除 → 拒绝且 msg 含「引用」 | passed |
| 38 | `test_route.py::test_route_create_relation_edit_delete` | 新增路线(起终点/距离 1200/时长 1800/途经点/维护中) → 落库 → 关联任务弹窗 → 编辑名称/距离/状态 → 删除 | passed |
| 39 | `test_route.py::test_route_required_fields_and_duplicate_name` | 空表单保存 → toast「请填写必填字段」；同名路线 → 拒绝且不新增 | passed |
| 40 | `test_vehicle.py::test_vehicle_create_search_edit_delete` | 新增车辆(冷藏车/载重 8.5/-20~5℃) → 落库 → 搜索/状态筛选 → 编辑车型与状态(维修中=2) | passed |
| 41 | `test_vehicle.py::test_vehicle_delete_via_ui` | 车辆页删除按钮可用，删除后 DB 无记录 | passed（原 xfail `BUG-VEHICLE-DELETE`，2026-12-26 修复） |
| 42 | `test_vehicle.py::test_vehicle_duplicate_plate_rejected` | 重复车牌 → 拒绝且 DB 仅 1 条 | passed |
| 43 | `test_vehicle.py::test_vehicle_bind_and_unbind_driver` | 绑定司机 → `vehicle.driver_id` 与 `driver.vehicle_plate` 双向同步；解绑两侧同时清空 | passed |
| 44 | `test_driver.py::test_driver_create_search_edit_delete` | 新增司机(默认中国/active/年龄驾龄落库) → 关键字搜索与重置 → 驾驶证弹层信息 → 编辑姓名/休息中 → 删除 | passed |
| 45 | `test_driver.py::test_driver_invalid_phone_blocked_locally` | 非法手机号(12345)前端拦截 toast，DB 未落库 | passed |
| 46 | `test_driver.py::test_driver_duplicate_license_rejected` | 重复驾驶证号 → 409「驾驶证号…」toast，DB 仅 1 条 | passed |
| 47 | `test_user_role.py::test_user_create_search_edit_delete` | 新增用户(角色 3/邮箱/手机) → 落库 → 搜索 → 编辑姓名 → 删除 | passed |
| 48 | `test_user_role.py::test_user_weak_password_and_duplicate_name` | 弱密码前端 toast「密码需至少8位」且不落库；重复用户名 → 409「用户名已存在」 | passed |
| 49 | `test_user_role.py::test_user_delete_self_blocked` | 删除当前登录账号 → 400「不能删除当前登录账号」，账号仍在 | passed |
| 50 | `test_user_role.py::test_role_create_edit_delete` | 新增角色并勾选 `biz:write` → 落库含权限关联 → 编辑描述+追加 `system:manage` → 权限集为两者 → 删除后角色消失 | passed |
| 51 | `test_user_role.py::test_role_system_and_in_use_delete_guards` | 超管仅「系统预设」1 个按钮不可编辑；删除在用角色 → 400「该角色已被用户使用」，其权限不被清空 | passed |
| 52 | `test_user_role.py::test_viewer_cannot_open_system_pages` | viewer1 访问 用户/角色/审计 三页 → 整页「无权限访问」遮罩 | passed |
| 53 | `test_notice.py::test_notice_filter_and_mark_read` | 插入未读通知 → 未读/已读/全部筛选正确 → 标记已读 `is_read=1` → 筛选互斥 | passed |
| 54 | `test_notice.py::test_notice_exception_link_navigates` | 点「查看异常单」→ 跳 `exception.html?exceptionId=990112` | passed |
| 55 | `test_audit.py::test_audit_filter_and_pagination` | 造 25 条审计 → 操作人筛选 20 行/第 1/2 页，翻页 5 行，切换 50 条/页 25 行 1 页 | passed |
| 56 | `test_audit.py::test_audit_endpoint_filter` | 同操作人 3 条 `/pw/alpha` + 2 条 `/pw/beta` → 端点模糊筛选只出 alpha 3 条 | passed |
| 57 | `test_import.py::test_import_template_download_and_goods_success` | 下载模板名 `goods_导入模板.xlsx`；上传合法 1 行 → 「共入库 1 条」，商品字段/供应商/价格/状态落库 | passed |
| 58 | `test_import.py::test_import_file_selection_shows_preview_not_fake_success` | 仅选择文件未提交：不得出现成功横幅，应显示解析预览 | passed（原 xfail `BUG-IMPORT-PREVIEW`，2026-12-26 修复） |
| 59 | `test_import.py::test_import_invalid_batch_rolls_back_all` | 合法行+重复编号行整批提交 → 「校验失败」，`errors[0].row=2` 且原因含「已存在」，合法行也未入库 | passed |
| 60 | `test_register.py::test_register_page_frontend_validation` | 弱密码/两次不一致/必填空 → 三处 alert 文案精确匹配，DB 无用户 | passed |
| 61 | `test_register.py::test_register_page_success_creates_viewer` | 注册成功 → 回登录页；DB `role_id=3`(只读查看员)、`status=1` | passed |

### D. H5 移动端（21 条）

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 62 | `test_h5_order.py::test_h5_submit_order_ok` | H5 提交订单 → 落库且 `total_amount = 单价 × 5`；结束后回补库存并清理客户 | passed |
| 63 | `test_h5_order.py::test_h5_order_list_filter_and_search` | 新单在「全部」可见且状态「待确认」；搜索保留，切「已签收」被过滤，切回「全部」可见 | passed |
| 64 | `test_h5_order.py::test_h5_order_detail_cancel_sets_cancelled` | 下单扣 2 库存；订单详情取消 → DB `order_status=4`(已取消) | passed |
| 65 | `test_h5_order.py::test_h5_order_detail_cancel_restores_stock` | 取消订单后应回补预扣库存 | passed（原 xfail `BUG-C-CANCEL-STOCK`，2026-12-26 修复） |
| 66 | `test_h5_order.py::test_h5_confirm_receive_ui_feedback` | 确认收货前端提示应与真实结果一致（成功 → 「确认收货成功」，卡片「已签收」） | passed（原 xfail `BUG-C-RECEIVE-UI`，2026-12-26 修复） |
| 67 | `test_h5_driver.py::test_h5_driver_depart_and_arrive` | 司机端出发 → 任务 1(运输中)；到达 → 任务 2(已完成) | passed |
| 68 | `test_h5_customs.py::test_h5_customs_filter_and_advance_to_release` | 状态筛选(待报关/放行)正确；开始报关→1，放行→2 且卡片回显「放行」 | passed |
| 69 | `test_h5_customs.py::test_h5_customs_reject_to_rejected` | 驳回 → 状态 3(报关受阻) 且原因落库 | passed（原 xfail `BUG-H5CUS-REJECT`，2026-12-26 修复） |
| 70 | `test_h5_customs.py::test_h5_customs_reopen_to_pending` | 报关受阻「重新发起」→ 状态回 0，清空驳回原因 | passed（原 xfail `BUG-H5CUS-REOPEN`，2026-12-26 修复） |
| 71 | `test_h5_supplier.py::test_supplier_goods_edit_and_toggle` | 供应商改价 19.9/补货 35 落库 → 下架 `status=0`「已下架」→ 上架 `status=1`「上架中」 | passed |
| 72 | `test_h5_supplier.py::test_supplier_accept_order` | 接单 → `supplier_confirm_time` 落库、`supplier_confirm_by=supplier#1`，订单状态不变 | passed |
| 73 | `test_h5_supplier.py::test_supplier_reject_order` | 拒单 → 订单 `order_status=4`，拒单原因写入 `remark` | passed |
| 74 | `test_h5_register.py::test_h5_register_driver_account_then_login` | admin 在 H5 开通司机账号(id=2) → 「开通成功，去登录」→ 跳 `m/login.html`；密码非明文；新账号可登司机端且显示「李国栋」 | passed |
| 75 | `test_h5_register.py::test_h5_register_guards_unauthenticated_and_opened` | 无管理端登录态 → 「未登录管理端」不落库；已开通的 driver1 重复开通 → 「该司机已开通账号」且不覆盖 `driver1` | passed |
| 76 | `test_h5_staff_home.py::test_h5_staff_home_customer_sees_identity_without_redirect` | 客户进工作台应显示「客户 · 姓名」且不被踢走，可退出 | passed（原 xfail `BUG-H5-CUSTOMER-H5ROLE`，2026-12-26 修复） |
| 77 | `test_h5_staff_home.py::test_h5_staff_home_customs_auto_redirect_and_stay` | 通关专员进入 → 显示身份 + 即将跳转；点「留在此页」3.2s 后仍停留；再次进入自动跳 `m/customs.html` | passed |
| 78 | `test_h5_staff_home.py::test_h5_staff_home_driver_redirects_to_driver_home` | 司机进入工作台 → 自动跳 `m/driver.html` | passed |
| 79 | `test_h5_trace.py::test_h5_trace_timeline_for_own_task` | 自有任务 2 条温控记录 → 时间线 2 个节点、顺序与站名正确、异常节点 1 个 | passed |
| 80 | `test_h5_trace.py::test_h5_trace_empty_not_found_and_input_guard` | 无轨迹任务提示空态；空输入查询 → toast「请输入任务编号」；他人任务 → 「未找到/无权查看」 | passed |
| 81 | `test_h5_warehouse.py::test_h5_warehouse_requires_staff_session` | 无 H5 会话访问仓库看板 → 跳 `m/login.html` | passed |
| 82 | `test_h5_warehouse.py::test_h5_warehouse_board_shows_tasks` | 通关专员进看板：待发任务带「待出发」标签、在途任务可见 | passed |

### E. 越权 / 幂等 / 边界（20 条）

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 83 | `test_authz_matrix.py::test_anonymous_cannot_access_any_protected_api` | 匿名访问司机/供应商/通关/仓库看板接口均 401；C 端订单列表、后台商品、`/api/me`、`/m/auth/me` 均 401 | passed |
| 84 | `test_driver_cannot_cross_into_other_roles_or_backend` | 司机会话：自己的任务 200；通关/看板/供应商接口 403「无权访问」；C 端与后台接口 401 | passed |
| 85 | `test_customer_cannot_cross_into_staff_endpoints` | 客户会话：自己的订单列表 200；司机/供应商/通关/看板 403；后台商品接口 401 | passed |
| 86 | `test_supplier_cannot_cross_into_other_roles_or_backend` | 供应商会话：自己的商品 200；其余 H5 角色接口 403；后台与 C 端接口 401 | passed |
| 87 | `test_customs_staff_scope_is_customs_and_warehouse_only` | 通关专员：报关单 200、仓库看板 200；司机/供应商接口 403；后台 `/api/me` 401（未建 B 端 loginUser） | passed |
| 88 | `test_backend_admin_session_cannot_access_h5_endpoints` | B 端管理员：后台商品 200；四个 H5 角色接口一律 401（B 端/H5 双轨隔离） | passed |
| 89 | `test_h5_logout_revokes_all_role_access` | 司机退出后：任务接口 401、`/m/auth/me` 401 | passed |
| 90 | `test_switching_h5_role_does_not_keep_previous_identity` | 同会话先登司机再登客户：me 已返回 customer，仍可读 `/m/driver/tasks` → 旧身份未清除 | passed（原 xfail `BUG-H5-ROLE-RESIDUAL`，2026-12-26 修复） |
| 91 | `test_customer_cannot_operate_another_customers_order` | 客户 B 对客户 A 的订单支付/取消/收货均 403「无权操作该订单」，订单状态与支付状态未被改动 | passed |
| 92 | `test_idempotency.py::test_pay_twice_second_rejected_and_state_unchanged` | 重复支付 400「请勿重复支付」，`payment_status=1` 与首次 `pay_time` 不变 | passed |
| 93 | `test_cancel_twice_second_rejected_and_state_unchanged` | 重复取消 400「不可取消」，`order_status=4` 不变 | passed |
| 94 | `test_receive_twice_second_rejected` | 首次收货成功 `order_status=3`；重复收货 400「不可确认收货」，状态保持 3 | passed |
| 95 | `test_driver_depart_and_arrive_twice_rejected` | 重复出发 400「仅待出发」；重复到达 400「仅运输中」；任务状态 1→2 不被二次改写 | passed |
| 96 | `test_duplicate_temperature_report_at_same_time_rejected` | 同任务/同车/同刻温控重报 400（唯一键兜底），`temperature` 仅 1 条 | passed |
| 97 | `test_supplier_accept_twice_second_rejected` | 重复接单确认 400；`supplier_confirm_time/by=supplier#1` 不被改写 | passed |
| 98 | `test_customs_illegal_transition_rejected` | 0→2 跨状态推进 400「非法状态流转」；0→1 成功后再推进 1→1 被拒，状态保持 1 | passed |
| 99 | `test_h5_order_double_click_submits_once` | H5 同一事件循环连点两次「确认下单」→ 仅生成 1 条订单、库存只扣 1 次（`submitting` 防重） | passed |
| 100 | `test_boundaries.py::test_temperature_boundary_endpoints_inclusive` | 任务要求 4.0℃ → 闭区间 [2.0, 6.0]：2.0/6.0 判正常、1.99/6.01 判异常；`min_temp/max_temp` 落库为 2.0/6.0；两条越界去重为 1 张未处理异常单 | passed |
| 101 | `test_humidity_boundary_endpoints` | 湿度 0 与 100 均接受并落库；-1 与 101 返回 400 且不入库 | passed |
| 102 | `test_order_quantity_boundaries` | 数量 0/-1「购买数量必须大于0」、1.5「必须为整数件数」、超库存 400 提示余量 3 且库存仍 3；正好 3 成功 → 库存 0、自动下架、金额 30、明细数量 3 | passed |

### F. 2026-12-26 补充用例（14 条：前 12 条对应原 Selenium 已覆盖但 Playwright 缺失的缺口，后 2 条为行为类补强）

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 103 | `test_h5_driver.py::test_h5_driver_report_temperature_ok` | 司机出发后在 H5 上报正常温度 -18℃ + 湿度 85 → 无越界确认直接提示「温控上报成功」，DB 落库 `status=1`、温度/湿度值一致，未生成异常单（覆盖 BUG-174 回归面：UI 区间与判定同源） | passed |
| 104 | `test_h5_driver.py::test_h5_driver_report_temperature_out_of_range_creates_exception` | H5 输入 30℃ → 页面即时提示「该温度越界，将自动生成异常单」→ 确认上报后 toast 含「温度越界」，DB `status=0`，自动生成「温度异常」未处理单 + 告警通知 | passed |
| 105 | `test_h5_driver.py::test_h5_driver_report_temperature_invalid_blocked` | 不填温度直接点「上报温度」→ toast「请输入温度」，DB 温控记录数不变 | passed |
| 106 | `test_temperature.py::test_temperature_stat_cards_match_db` | 造 2 正常 + 1 异常记录 → 温度页按任务号筛选后 `#statNormal/#statAbnormal` 与 DB `status` 分布精确对账（2/1） | passed |
| 107 | `test_temperature.py::test_temperature_stat_range_switching` | 同一任务 1 条今日 + 1 条 5 天前正常记录：今日窗口只计今日条数，近 7 天/全部恢复 2 条，与 DB 同口径对账 | passed |
| 108 | `test_exception.py::test_exception_dedup_then_realert_after_process` | 未处置时重复越界（不同分钟）去重仅 1 条异常；UI 处置已处理后再越界 → 生成第 2 条不同 id 未处理异常单，异常页徽标「未处理」 | passed |
| 109 | `test_exception.py::test_exception_humidity_shown_separately` | 任务 A 仅温度越界 → 异常分析弹窗计数 (温度1/湿度0/双0)；任务 B 仅湿度 95%（牛奶标准 75~90 越界）→ (0/1/0)，两卡独立展示 | passed |
| 110 | `test_audit.py::test_audit_time_range_inclusive_boundaries` | 造前日 23:59:59 / 昨日 00:00:00、12:00:00、23:59:59 / 今日 00:00:00 五条：查询 start=end=昨日 仅命中昨日 3 条（含头含尾），前后日边界记录被排除 | passed |
| 111 | `test_audit.py::test_audit_empty_state` | 查不存在的操作人 → 接口 code=200、页面显示「暂无审计记录」空态且标题骨架仍在 | passed |
| 112 | `test_paging.py::test_i3_out_of_range_safe` | API 越过末页返回空列表且 total 不变；`page=501` 返回业务 400「最多可翻至第 500 页」；UI 末页下一页按钮禁用且无「加载失败」 | passed |
| 113 | `test_task_customs.py::test_customs_status_filter_consistent` | 四种状态（待报关/报关中/放行/报关受阻）各造一条种子，按标签筛选 + 报关单号关键字 → 种子可见且全部行徽标文本等于所选状态，无混态 | passed |
| 114 | `test_login.py::test_h5_supplier_and_customs_login` | H5 供应商登录 → 跳 `m/supplier.html` 并加载「我的商品」；通关角色登录 → 跳 `m/customs.html` 并加载状态筛选条 | passed |
| 115 | `test_permission.py::test_g4_role_permission_change_effective_after_relogin` | 基线 viewer1 `/api/me` 无 biz:write、goods 写按钮禁用；admin 在角色页勾上 biz:write 保存 → DB 权限集 = 原集∪{biz:write}；viewer1 全新会话重新登录 → `/api/me` 含 biz:write、goods 写按钮可用；结束后恢复原权限集并校验 DB 一致 | passed |
| 116 | `test_purchase.py::test_confirm_unpaid_order_rejected` | 新建待确认订单（未支付）→ 编辑弹窗改「已确认」保存 → 业务拒绝且 msg 含「尚未支付」，toast 含「尚未支付」，弹窗不关闭（取消后才关）；DB `order_status=0`、`payment_status=0`，列表状态仍「待确认」 | passed |

### G. 2026-12-26 二轮补充：脚本结论转自动化（14 条：117~130）

> 来源：`04-test-docs/08-脚本/` 已执行但未写入本清单的 `probe_*` / `verify_*` 结论；按顺序转成接口级用例（`ApiSession` + DB 断言），每条用例自带数据清理。

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 117 | `test_state_machine.py::test_task_state_machine_matrix` | 任务状态机：0→1、1→2 允许且 DB 落地；2→0、3→1、2→3、0→2 均 400、文案含「非法状态流转」且 DB 保持原态 | passed |
| 118 | `test_state_machine.py::test_purchase_order_state_machine_matrix` | 采购单状态机：4→0、3→0 拒绝（DB 不变）；2→1（任务取消回退）、0→4（待确认直接取消）允许且 DB 落地 | passed |
| 119 | `test_state_machine.py::test_customs_state_machine_two_entries` | 报关单双入口：管理页 0→1→2、0→3、3→0 允许；管理页 0→2、2→1 拒绝；移动端 0→3（带原因）、3→0 允许；移动端 2→0、0→2、0→3 无原因拒绝，DB 全程一致 | passed |
| 120 | `test_state_machine.py::test_exception_state_machine_matrix` | 异常处置：0→1、1→2 允许且落库；2→0 回退拒绝；handleStatus=9 枚举拒绝，DB 保持不变 | passed |
| 121 | `test_guards_disposal.py::test_user_guards_nonexistent_and_self_role_change` | 删不存在用户/角色 → 400「不存在或已被删除」；admin 改自己角色 → 400「不能修改自己的角色」且 DB 不变；造数管理员自降级 400、由 admin 删除 200 | passed |
| 122 | `test_guards_disposal.py::test_role_duplicate_code_and_unused_delete` | 角色编码重复 → 400「已存在」且 DB 仅 1 条；未被引用角色删除 200 且 DB 消失 | passed |
| 123 | `test_guards_disposal.py::test_exception_disposal_requires_result_and_notifies_driver` | 处置不带处理结果 / 纯空格 → 400「不能为空」且状态保持 0；带结果处置 → 200、handle_status=2、driver_message 计数 +1 | passed |
| 124 | `test_guards_disposal.py::test_recycle_restore_idempotent_and_viewer_forbidden` | 回收站恢复后二次恢复明确拒绝「不存在或未被删除」；只读角色恢复 → 403 且 deleted 保持 1 | passed |
| 125 | `test_guards_disposal.py::test_class_rules_uniqueness_blank_and_missing_delete` | supplier 重名拒绝（DB 1 条）；supplier/warehouse/node/vehicle/goods 空串或纯空格拒绝且不落库；删不存在 supplier/warehouse/node 业务 400 非 500 | passed |
| 126 | `test_concurrency_fk.py::test_concurrent_same_name_creates_single_row` | 8 线程并发同名创建 warehouse/supplier/logistics_node/route：每实体恰好 1 个 200、DB 只落 1 条、响应码只在 {200,400,409}、无 500 | passed |
| 127 | `test_concurrency_fk.py::test_foreign_key_missing_ids_return_400` | 14 个物理外键传不存在 id 全部业务拒绝（非 200/500）且无任何行落库 | passed |
| 128 | `test_gates_links.py::test_task_completion_and_receive_gates` | 任务完成门禁：无报关单 / 待报关 / 报关受阻分别返回 400 对应文案且任务保持运输中；放行后完成 200。确认收货门禁：任务未全部完成 → 400 且订单保持运输中；任务完成后收货 → 200、订单已签收(3) | passed |
| 129 | `test_gates_links.py::test_vehicle_status_linkage` | 出发→车辆在途(1)、到达→空闲(0)；运输中任务取消→空闲(0)；同车两个进行中任务取消一个车辆保持(1)、全部取消后归 0 | passed |
| 130 | `test_gates_links.py::test_goods_delete_blocked_when_referenced` | 被采购明细引用的商品删除 → 400、msg 含【1】与「采购明细」且 deleted 保持 0；无引用商品删除 → 200、deleted=1 | passed |

### H. 2026-12-26 三轮补充：接口契约 + H5 全链 + 绑定矩阵 + 温度 UI（26 条：131~156）

> 来源：上一轮候选缺口清单 10 组 + A–H 八组全部落地；接口级经 `ApiSession`，H5/后台页经 Page Object，数据均 `PW` 前缀并 `finally` 清理。

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 131 | `test_amount_rules.py::test_order_amount_recalculated_server_side` | B 端建单传 totalAmount 被忽略（初始 0.00）；加明细 12.5×10 小计 125.00 且总额同步；update 传 888 不改金额；C 端下单 1 件后改单 2 件 → 总额=单价×2、明细仍 1 行、库存再扣 1 | passed |
| 132 | `test_amount_rules.py::test_item_delete_and_empty_detail_guards` | `DELETE /item/order/{no}` → 400 且数据不变；空明细订单 pay 400、置已支付后 update → 400 文案含「明细」，状态均不变 | passed |
| 133 | `test_amount_rules.py::test_customer_modify_order_guards` | 改单数量 0/-1/1.5 → 400「正整数」；超库存 → 400「库存不足」且数据不变；他人改单 403「无权」；支付后后台确认再改单 → 400「待确认」 | passed |
| 134 | `test_audit_security.py::test_write_audit_mask_and_readonly_scope` | `/user/add` 前审计 +1、末条 endpoint `/user/add` 操作人=admin、`params_digest` 含 `***` 不含明文；`/audit/list` 无明文；`/user/get` password 为空/脱敏；viewer1 `/recycle/list` 与 `/user/get/1` 403、`/goods/list` 200；登录类不写审计 | passed |
| 135 | `test_audit_security.py::test_explicit_error_json_and_viewer_direct_url_read` | `POST /goods/list` 业务码 405「请求方法不支持」；`/goods/add` 发非法 JSON → 400 且 msg 含 JSON；viewer1 直连 goods.html 仍渲染数据但写按钮全部禁用 | passed |
| 136 | `test_relations_guards.py::test_relation_defaults_and_invalid_fk_guards` | 商品不传库存默认 0、车辆不传状态默认 0；路线起/终点仓库/商品/通关司机/通关车辆/角色传 999999 → 各 400 对应文案且不落库；`/stat/all` 四项计数与 DB 一致 | passed |
| 137 | `test_relations_guards.py::test_referenced_warehouse_409_and_in_transit_vehicle_bind_guard` | 被路线引用仓库删除 → code∈(400,409) 且 msg 含引用数与【1】，仓库仍在；运输中车辆带 driverId 更新 → 400「运输中」且 driver_id 仍空 | passed |
| 138 | `test_relations_guards.py::test_driver_off_guard_when_has_ongoing_task` | 有进行中任务的司机改离职 → 400 含「未完成的任务」且状态仍 active；清任务后再改 → 200 且落库 off | passed |
| 139 | `test_api_contracts.py::test_task_order_no_existence_validation` | 任务订单号不存在 → 400 文案含该单号且不落库；不传/真实单号 → 200；update 改不存在单号 → 400 且保持原号 | passed |
| 140 | `test_api_contracts.py::test_exception_description_validation` | 缺异常描述 → 400 含「异常描述」；600 字超长 → 400；合法 → 200 且 `handle_status=0` | passed |
| 141 | `test_api_contracts.py::test_purchase_paging_normalization_and_depth_limits` | 默认 page1/size20 键齐全；size=0→20、page=0→1、size=201→200、非数值 size→400；size=20 时 page=500 通过/501 拒，size=200 时 page=50 通过/51 拒（文案含 50/500/10000/筛查）；size=99999 归一 200；page=2147483647 → 400 | passed |
| 142 | `test_cascade_refund.py::test_supplier_reject_paid_order_refunds_and_cancels_task` | 已支付订单供应商拒单 → `order_status=4`、`payment_status=2`、关联任务 `task_status=3` 且备注含取消联动、库存精确回补基线 | passed |
| 143 | `test_cascade_refund.py::test_unpaid_order_timeout_auto_cancel_restores_stock` | 未支付订单把 `order_time` 拨到 20 分钟前 → 调度器自动关单（`order_status=4`、`payment_status=0`）并归还预扣库存 | passed |
| 144 | `test_dashboard_export.py::test_dashboard_cards_and_order_trend_match_db` | `/stat/orderTrend` ≥30 天、连续且末日=今天，近 5 天 counts 与 DB 按日聚合一致；首页看板活跃任务/总数/运输中卡片值与 DB 一致；`#orderTrendChart` 与 `#abnormalChart` canvas 均渲染 | passed |
| 145 | `test_dashboard_export.py::test_trace_export_report_json_matches_query` | 溯源导出文件名 `溯源报告_{taskNo}_*.json`、code=200、`traceCount` 与页面查询条数一致，逐条字段 keys 与 `/trace/query` 同构 | passed |
| 146 | `test_binding_matrix.py::test_driver_page_bind_rebind_and_vehicle_option_labels` | 司机页编辑弹窗车辆下拉：空闲「可用」、被占「已占用」禁用、运输中「不可绑」禁用；绑定/换绑双向落库（新旧车 driver_id 与司机 plate 同步）、绑定日志 ≥2 且车牌覆盖两车、`/bindingLog/list` 200 | passed |
| 147 | `test_binding_matrix.py::test_vehicle_page_bind_rebind_unbind_and_driver_candidates` | 车辆页绑定弹窗初始「当前未绑定司机」，候选仅在职且未绑车（离职不出现）；绑定后显示当前绑定与「（当前）」；换绑/解绑双向同步、日志含 BIND/CHANGE/UNBIND、`/bindingLog/list` 200 | passed |
| 148 | `test_h5_driver_extra.py::test_h5_driver_exception_report_ui` | H5 异常上报空描述 → toast「请填写异常描述」且不落库；选「通关异常」+描述提交 → toast「异常上报成功」、DB `exception_type/exception_desc` 一致、`handle_status=0` | passed |
| 149 | `test_h5_driver_extra.py::test_driver_exception_api_validation_and_scope` | 异常类型非法/空描述/缺任务 ID → 400 对应文案；任务不存在 → 404；他人任务 → 403；非法请求不落库；合法「延时」→ 200 返回 exceptionId 且字段落库未处理 | passed |
| 150 | `test_h5_driver_extra.py::test_h5_driver_message_center_unread_and_jump` | 未读角标=DB 未读数（含新建未读），未读数/列表接口一致；打开消息中心显示标题与内容、全部标已读且红点消失；点消息加载对应任务详情（`/m/driver/task/{id}` 200 且出现「提交异常」） | passed |
| 151 | `test_h5_order_track.py::test_h5_order_detail_tracking_and_temp_chart` | 订单详情「运输跟踪」显示任务编号与任务状态；温度轨迹 2 节点按时间顺序含站点与温度；`#tempChart canvas` 折线图可见 | passed |
| 152 | `test_h5_order_track.py::test_h5_order_track_dedup_same_location_within_120s` | 接口 `/c/order/track` 返回全量 3 条；页面时间线去重为 2 节点：同地点（括号后缀视为同基名）≤120s 由司机采集覆盖并并入「含出发自动登记」，不同地点保留 | passed |
| 153 | `test_h5_supplier_summary.py::test_h5_supplier_summary_matches_db_and_refund_updates` | 供应商结算汇总「已收/待收/退款」金额（¥x.xx）与单数（N 单）同 DB `payment_status` 聚合一致；拒单已支付订单后订单转已取消/已退款，汇总刷新为退款 +12.34/单数 +1、已收 −12.34/单数 −1 | passed |
| 154 | `test_temperature_ui.py::test_temperature_low_temp_remedy_edit_and_delete` | 录入 -22℃ 越界 → 区间 2~6℃、`status=0`、生成未处理「温度异常」；矩阵红格、异常分析 (1,0,0)、补救含「温度偏低」；详情改温 4.0 → DB 重算 `status=1`、红格变绿格；删除记录 → DB 0 条且矩阵清空 | passed |
| 155 | `test_temperature_ui.py::test_temperature_humidity_low_anomaly_remedy` | 牛奶任务 4℃/湿度 50（标准 75~90）：温度 `status=1` 且矩阵绿格，仅生成 1 条未处理「湿度异常」+告警通知，异常分析 (0,1,0)、补救含「湿度过低」 | passed |
| 156 | `test_h5_humidity.py::test_h5_humidity_report_chain_and_thresholds` | 司机上报不带湿度 → NULL 且无异常；湿度 80 → 落库不告警；101 与非数值 → 400 且不落库；湿度 50 → 温度 `status` 保持 1、生成未处理「湿度异常」+通知；未处置再次低湿度去重仍 1 条 | passed |

### I. 2026-12-26 四轮抽查补漏：脚本剩余结论（5 条：157~161）

> 来源：对照 `04-test-docs/08-脚本`（probe_r3 / probe_d_class_guard / verify_bug90_99 / verify_r9_affected）与 `02-ui-automation/script`（manual_perm_recheck，已随 Selenium 工程于 2026-12-26 撤下）尚未进清单的结论，逐条转成自动化用例。

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 157 | `test_perm_dispatcher.py::test_dispatcher_biz_write_allowed_system_manage_denied` | dispatcher1 有 biz:write：`/goods/add` 200 且落库；无 system:manage：`/user/add`、`/role/add`、`/audit/list`、`/recycle/list` 均 403「权限不足」且不落库；UI 写按钮可用、用户/审计页整页「无权限访问」遮罩 | passed |
| 158 | `test_reference_messages.py::test_referenced_delete_messages_name_referrer_and_counts` | 仓库同时被采购单+路线引用删除 400 文案含「【1】张采购订单」「【1】条运输路线」；路线被任务引用 400 含「【1】个运输任务」，仅节点关联 400 含「【1】个路线节点」且不提任务；节点被路线引用 400 含「【1】条运输路线」；记录均未被删 | passed |
| 159 | `test_api_contracts.py::test_customs_declaration_order_validation` | `/customs/add` 缺 orderNo 400 含「orderNo」；不存在订单号 400「关联订单不存在」且不落库；`customsStatus=1` 400「只能为 0」不落库；合法 200 落库 `customs_status=0`；`/customs/update` 改挂不存在订单 400 且原单号不变 | passed |
| 160 | `test_db_foreign_keys.py::test_db_foreign_keys_reject_missing_parent` | 5 个无 Java 接口的物理外键（`transport_route_node.route_id/node_id`、`sys_role_permission.role_id/permission_id`、`sys_user_permission.user_id`）直插 999999 均 `IntegrityError`，无脏行落库 | passed |
| 161 | `test_h5_driver.py::test_depart_auto_registers_first_temperature_and_ensures_declaration` | 司机出发：自动落 1 条温控 `任务出发自动登记`（温度=requireTemp 4.0、区间 2~6、`status=1`、位置以「（出发）」结尾）；订单联动 1→2；无报关单时兜底生成待报关(0)；车辆→在途(1) | passed |

### J. 2026-12-26 全 UI 端到端：拒单退款（1 条：162）

| # | 用例 | 验证点与断言 | 结果 |
|---:|---|---|---|
| 162 | `test_e2e_purchase_reject_refund.py::test_purchase_reject_refund_ui_chain` | C 端 H5 注册客户登录 → 对 supplier1 在售商品下单 2 件 → 订单详情模拟支付（`payment_status=1`，库存扣 2）→ admin 后台采购页搜索并确认订单（`order_status=1`，自动生成任务 `task_status=0`）→ 供应商 H5 订单页填原因拒单 → 断言订单 `order_status=4`、`payment_status=2`、任务 `task_status=3`、库存精确回到基线；异常路径 finally 按是否已退款决定是否补回库存，避免双重归还 | passed |

## 3. 已修复产品缺陷（原 11 条 xfail，2026-12-26 修复并回归通过；另补充发现 1 条 BUG-174）

| 台账编号 | 别名（原 xfail 原因） | 对应用例 | 根因摘要 | 影响 |
|---|---|---|---|---|
| BUG-163 | `BUG-NODE-CONTACT` | #34 `test_node_contact_persisted` | `LogisticsNodeMapper.xml` 的 resultMap/insert/update 均未映射 `contact_person/contact_phone` | 节点联系人、电话永远不落库，列表恒显示 `-` |
| BUG-164 | `BUG-NODE-SEARCH` | #35 `test_node_search_and_filter_work` | `node.html` 查询按钮 onclick 绑定不存在的 `loadVehicleList()`，输入框/下拉无 keyup/change 监听 | 节点页关键字搜索与类型筛选完全无反应 |
| BUG-165 | `BUG-WHAREHOUSE-DUP-SILENT` | #32 `test_warehouse_duplicate_keeps_modal_with_feedback` | 重名时后端返回 `code!=200`（HTTP 200），`saveWarehouse` 不校验业务码直接关弹窗刷新 | 页面零提示，用户误以为创建成功（数据侧安全） |
| BUG-166 | `BUG-VEHICLE-DELETE` | #41 `test_vehicle_delete_via_ui` | `deleteVehicle` 把 `/vehicle/get/{id}` 的 `{code,msg,data}` 包装体当 vehicle 用，`id=undefined` | 发 `DELETE /vehicle/delete/undefined` 被 400 拒绝，车辆删除完全不可用 |
| BUG-167 | `BUG-IMPORT-PREVIEW` | #58 `test_import_file_selection_shows_preview_not_fake_success` | `import.html` `onFile` 写 `success.value = []`（应为 `''`），空数组为真值 | 选择文件即渲染伪造「✅」成功横幅，解析预览永不显示 |
| BUG-168 | `BUG-H5-CUSTOMER-H5ROLE` | #76 `test_h5_staff_home_customer_sees_identity_without_redirect` | H5 客户登录只写 `loginCustomer` 不写 `h5Role`，`/m/auth/me` 判 `h5Role` 返回 401 | `staff-home.html` 客户分支成死代码，客户进工作台被踢回登录页 |
| BUG-169 | `BUG-H5CUS-REJECT` | #69 `test_h5_customs_reject_to_rejected` | `m/customs.html` setup 返回对象漏 `reject` | 点「驳回」抛 `TypeError: reject is not a function`，确认弹窗不出现 |
| BUG-170 | `BUG-H5CUS-REOPEN` | #70 `test_h5_customs_reopen_to_pending` | 同上漏 `reopen` | 报关受阻后点「重新发起报关」抛 TypeError，无法重新发起 |
| BUG-171 | `BUG-C-CANCEL-STOCK` | #65 `test_h5_order_detail_cancel_restores_stock` | `/c/order/{id}/cancel` 只调 `cancelOrderCascade`，未回补 C 端下单预扣库存 | 取消成功但库存少 2，长期可售库存虚减/超卖口径错 |
| BUG-172 | `BUG-C-RECEIVE-UI` | #66 `test_h5_confirm_receive_ui_feedback` | `orders.html` 用 `r.data.code===200` 判成功，但 `cApi` 已拆包 `{code,msg,data}`，应判 `r.code` | 后端已签收成功，前端却弹「确认收货失败」且卡片停在运输中 |
| BUG-173 | `BUG-H5-ROLE-RESIDUAL` | #90 `test_switching_h5_role_does_not_keep_previous_identity` | `H5AuthController#login` 切换角色只写新 `loginXxx/h5Role`，不清旧角色 session 属性；`RoleInterceptor` 按 URI 前缀对应属性放行 | 同一会话切换账号后旧角色权限残留（先司机后客户，me 是 customer 仍可读司机任务），共享设备越权风险 |
| BUG-174 | `BUG-H5-TEMP-RANGE` | #103 `test_h5_driver_report_temperature_ok` / #104 `test_h5_driver_report_temperature_out_of_range_creates_exception` | `DriverTaskController.taskDetail` 下发 `minTemp/maxTemp` 取车辆温区（`vehicle.tempMin/tempMax`），而 `TemperatureServiceImpl.add` 判定口径是任务 `requireTemp±2`（BUG-144 收口时漏改详情接口） | H5 司机端温控区间展示/越界预提醒与实际落库判定不一致：应判正常的温度被页面警告并二次确认、实际异常的温度却不预警 | **已修复（2026-12-26 回归通过）**：`taskDetail` 有要求温度时下发 `requireTemp±2`（无要求时退回车辆温区），与判定同源，重新打包重启 8084 后全量通过 |

> 11 + 1 条已登记到 `04-test-docs/05-BUG闭环/缺陷台账.md`（2026-12-25 节 BUG-163~173、2026-12-26 补充节 BUG-174）；2026-12-26 全部修复、复测 **162 passed**，用例 xfail 标记已移除。

## 4. 工程结构与页面对象

- `pages/backend/`：后台页面对象包（23 个类 = 1 基类 `BackendPage` + 22 个页面对象），按页面拆 21 个模块，`__init__.py` 统一导出，外部 `from pages.backend import XxxPage` 写法不变：
  - `base.py`(BackendPage) `auth.py`(LoginPage/IndexPage) `purchase.py` `customs.py` `task.py` `temperature.py` `exception.py` `goods.py` `supplier.py`(SupplierPage/RecyclePage) `trace.py` `warehouse.py` `node.py` `route.py` `vehicle.py` `driver.py` `user.py` `role.py` `audit.py` `import_page.py`(ImportPage) `register.py` `notice.py`。
- `pages/api.py`：接口级会话对象 `ApiSession`（`requests.Session` 封装：B 端/H5 各角色/C 端登录退出，下单/支付/取消/收货、司机出发到达与温控上报、供应商接单、通关状态推进），另有 `delete`、`post_raw`（原始请求体，用于非法 JSON 契约）、`login_customer` 与 `concurrent_post`（并发唯一性：独立会话共享 cookie + 线程屏障同时放行）；越权矩阵、幂等、边界、状态机、守卫、并发与外键用例全部经它调用接口，测试文件不直接 `import requests`。
- `pages/h5.py`：H5 11 个 Page Object —— `H5LoginPage`、`H5IndexPage`、`H5DriverPage`（另含异常上报/消息中心/未读角标）、`H5OrdersPage`、`H5OrderDetailPage`（另含运输跟踪/温度轨迹/折线图）、`H5SupplierPage`（另含结算汇总）、`H5CustomsPage`、`H5RegisterStaffPage`、`H5StaffHomePage`、`H5TracePage`、`H5WarehousePage`。
- `utils/db.py`：`q/q1/ex/wait_for` 底层连接与等待（仅被 queries/seed 调用，tests 不直接 import）；`utils/queries.py`：只读数据访问层，230 个按领域命名的查询函数（参数顺序与 SQL 占位符一致、返回字典别名不变），tests 的落库对质全部经 `from utils import queries as Q` 调用；`utils/seed.py`：造数/清理/状态写入（PW 前缀订单/报关/任务/温度/异常/通知/审计/仓库/节点等，`cleanup_*` 在 `finally` 兜底；共 86 个函数，2026-12-26 分层清理追加 52 个写入/清理/固定造数封装，含日期回拨 `backdate_order_time`、消息已读重置等）。
- `conftest.py`：`admin_page`、`viewer_page`、`anon_page`、`h5_page`、`h5_pages`（多角色独立 context）、`fresh_page`（需要全新未登录会话 / 重新登录时的页面工厂，夹具统一关闭 context）；失败用例自动截图 + 采集浏览器 console/pageerror/requestfailed 日志，落 `reports/artifacts/<用例>/` 并内嵌进 pytest-html 报告。
- 约定：`tests/` 中不出现裸定位器、不写 SQL、不直接 `import requests`：UI 操作走 Page Object，接口调用走 `ApiSession`，DB 读写走 `Q.*`（queries.py）/`S.*`（seed.py）；测试数据统一 `PW` 前缀，跑完自查残留为 0，种子数据（`goods id=2` 库存、车辆 3/4 状态、`driver1` 账号、角色权限）不被改动。

## 5. 运行方式

```bash
cd 02-ui-automation   # 仓库根下
# 首次 / 换机：装依赖（版本已锁定在 requirements.txt）
python -m pip install -r requirements.txt
python -m playwright install chromium
# DB_PASSWORD 可通过环境变量传入，或放在 02-ui-automation/.db_password
python -m pytest tests -q
```

- 前置：被测服务运行在 `http://localhost:8084`，MySQL `transport_db` 可连（`DB_PASSWORD` 来源与被测工程 `config/application.properties` 一致；也支持 `.env` / `.db_password`）。可先跑 `python scripts/preflight.py` 自检服务、数据库、管理员登录。
- 期望输出：`162 passed`（无 failed / xfailed）。
- 单文件调试：`python -m pytest tests/test_warehouse.py -q`。
- 标记：`-m smoke` 只跑登录 + 主链；`-m e2e` 跑跨角色端到端（`test_main_chain`、`test_exception_process_via_ui`、`test_purchase_reject_refund_ui_chain`）。
- **稳定性默认值**：`--reruns 1 --reruns-delay 1`（失败重试 1 次）、`--timeout=300`（单测硬超时）；如需看真实失败可加 `--reruns 0`。
- **报告与取证**：`reports/report.html`（自包含，含环境元数据、失败截图与浏览器日志）、`reports/junit.xml`、`reports/run-summary.json`（计数/耗时/重试/worker）；失败页面截图与日志在 `reports/artifacts/<用例>/`，pytest-playwright 产物在 `reports/playwright-artifacts/`；`scripts/ci_run.sh` 额外写 `reports/run.log`。
- **数据清理**：跑完 `python scripts/check_residue.py` 巡检 23 个关键列 `PW` 前缀残留，应为 0。
- **并行**：已装 `pytest-xdist`，可用 `-n 2 --dist loadfile` 加速独立子集；全量并行受共享 MySQL 全局统计口径影响（实测出现过首页看板趋势计数竞态失败），全量/CI 默认顺序执行。详见 `docs/playwright-framework-hardening-2026-12-26.md`。

## 6. 历史：原 18 条冒烟选型（Selenium → Playwright 首批迁移映射）

> 两套工具在这 18 条同源用例上的实测对比（耗时 292.25s → 29.05s，10.06×；代码量 -36%/-40%）见 [selenium-vs-playwright-comparison.md](selenium-vs-playwright-comparison.md)。

| 原 # | Selenium 来源 | 对应 Playwright 用例 |
|---:|---|---|
| 1 | `test_01_bklogin.py::TestBkLogin::test_bk_login_success` | #1 `test_backend_login_success` |
| 2 | `test_01_bklogin.py::TestBkLogin::test_bk_logout_success` | #2 `test_backend_logout_success` |
| 3 | `test_09_m_login.py::test_a2_customer_login_ok` | #3 `test_h5_customer_login_ok` |
| 4 | `test_09_m_login.py::test_a3_customer_login_wrong_pwd` | #4 `test_h5_customer_login_wrong_password` |
| 5 | `test_09_m_login.py::test_a4_driver_login` | #5 `test_h5_driver_login` |
| 6 | `test_21_rq04_paging.py::test_i1_first_page` | #9 `test_i1_first_page` |
| 7 | `test_21_rq04_paging.py::test_i2_last_page` | #10 `test_i2_last_page` |
| 8 | `test_21_rq04_paging.py::test_i4_page_size_switch` | #11 `test_i4_page_size_switch` |
| 9 | `test_03_purchase.py::test_create_order_success_and_cleanup` | #12 `test_create_order_search_delete` |
| 10 | `test_03_purchase.py::test_update_remark_success` | #13 `test_update_remark` |
| 11 | `test_03_purchase.py::test_create_order_missing_required` | #14 `test_create_order_missing_required` |
| 12 | `test_02_task.py::test_create_task_success_and_cleanup` | #15 `test_create_task_search_delete` |
| 13 | `test_06_customs.py::test_create_search_delete_closed_loop` | #16 `test_customs_create_search_delete` |
| 14 | `test_06_customs.py::test_status_advance_legal` | #17 `test_customs_status_advance` |
| 15 | `test_10_m_order_chain.py::test_b2_submit_order_ok` | #62 `test_h5_submit_order_ok` |
| 16 | `test_15_permission.py::test_g1_write_buttons_disabled` | #6 `test_g1_write_buttons_disabled` |
| 17 | `test_15_permission.py::test_g6_forbidden_write_clear_message` | #7 `test_g6_forbidden_write_message` |
| 18 | `test_15_permission.py::test_g5_expired_session_guides_relogin` | #8 `test_g5_expired_session_redirects_login` |

后续批次（19–102）在首批基线之外补齐了：报关/任务非法流转拦截、温度越界→异常单→处置链路、货物/供应商软删与回收站、主链 E2E、H5 下单/司机/通关/供应商全角色，以及后台 11 个管理页与 H5 4 个页面。2026-12-26 补充批（103–114）补齐 Selenium 已有而 Playwright 缺失的 12 条：H5 司机温控上报（正常/越界/空值）、温度统计卡与时间范围、异常去重再告警与湿度异常独立展示、审计时间边界与空态、分页越界、报关状态四态筛选、H5 供应商/通关登录。

2026-12-26 二轮补充（117–130）：把 `08-脚本` 已执行但未进清单的 14 条结论转成自动化用例——状态机矩阵 4 条、D/E 类守卫与处置 5 条、并发唯一性与外键缺失矩阵 2 条、完成/收货门禁 + 车辆状态联动 + 被引用商品拦截 3 条。

2026-12-26 三轮补充（131–156）：把上一轮候选缺口 10 组与 A–H 八组全部落地——金额口径/明细守卫/C 端改单 3 条、审计脱敏与显式错误 2 条、关联默认值/非法外键/409 守卫/司机离职守卫 3 条、任务订单号/异常描述/分页参数契约 3 条、供应商拒单已支付退款与未支付超时关单 2 条、首页看板与溯源导出 2 条、司机↔车辆双向绑定矩阵 2 条、H5 异常上报与消息中心 3 条、订单运输跟踪与轨迹去重 2 条、供应商结算汇总 1 条、温度页低温/湿度 UI 2 条、司机端湿度全链 1 条。

2026-12-26 四轮抽查补漏（157–161）：复核 `08-脚本` 与 Selenium `script/` 剩余未覆盖结论，补 dispatcher1 权限矩阵（API+UI 双面）、被引用删除文案与计数（仓库/路线/节点）、报关单订单号校验（add/update）、DB 层 5 个物理外键直插、司机出发自动登记首条温控与报关兜底；恢复后供应商可重新挂商品与回收站能力边界说明条并入既有供应商回收站用例。
