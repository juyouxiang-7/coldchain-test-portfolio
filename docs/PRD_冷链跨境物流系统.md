# PRD · 冷链跨境物流管理系统（逆向版）

> 文档性质：**逆向 PRD**——基于现有源代码反推整理，用于理清项目全貌  
> 依据：26 个 Controller、23 张数据表、28 个前端页面、102 条数据关联矩阵（02-测试点评审/关联矩阵.csv）、490 个测试点  
> 路径基准：文中 `02-测试点评审/`、`05-BUG闭环/`、`docs/` 等引用均相对**测试资产仓库**的 `04-公开版/` 目录，不在本源码仓库内  
> 副本说明：本文件与测试资产仓 `04-公开版/00-被测系统/PRD_冷链跨境物流系统.md` 内容一致，任一处改动需双向同步  
> 标注约定：代码可直接证实的事实不标注；**【推断】** = 业务动机/用户故事由功能合理反推；**【缺口】** = 代码显示想做但未完成  
> 版本：v1.1 · 2026-11-19 · 依据 commit：H5 多角色版（V6 迁移前）
> v1.1 变更：**产品决策——角色模型收敛**：B 端角色收敛为 3 个（ADMIN/DISPATCHER/VIEWER），H5 角色收敛为 4 个（customer/driver/supplier/customs）；仓库看板定位为免登录页面（非角色），SUPPLIER/RECEIVER 两个 B 端角色废弃

---

## 1. 项目目标

### 1.1 业务背景【推断】

跨境冷链贸易（泰国/越南 → 中国）中，生鲜货物在跨国运输链路上面临**温控合规**与**全程可溯源**两大痛点：口岸通关需温度合规证明，货主需要知道货物「在哪、几度、有没有坏」。

本系统【推断】是一个**教学/演示级**的冷链跨境物流管理平台，覆盖「顾客下单 → 采购入库 → 调度运输 → 全程温控 → 口岸通关 → 签收溯源」的完整业务闭环，同时作为**双端双轨鉴权**（B 端 RBAC + C 端/H5 数据归属）的架构实践载体。

### 1.2 系统定位

| 端               | 载体                             | 用户               | 核心职责                         |
| --------------- | ------------------------------ | ---------------- | ---------------------------- |
| **B 端后台管理**     | 19 个管理页面                       | 平台内部人员（管理员/调度员）  | 基础数据维护、运输调度、温控监控、异常处理、统计看板   |
| **C 端顾客**（遗留通道） | `/c/*` 接口                      | 顾客（customer 表）   | 注册登录、浏览商品、下单/支付/取消           |
| **C 端 H5 多角色**  | `/m/` 11 页 + `/m/{role}/**` 接口 | 顾客/司机/供应商/通关员（看板免登录非角色） | 移动端作业视图：下单、任务执行、商品管理、通关推进、看板 |

### 1.3 核心价值主张【推断】

1. **温控合规闭环**：温度上报 → 自动越界判定 → 异常单自动生成 → 处理留痕 → 统计呈现
2. **全程可溯源**：任务维度的轨迹（节点流转 + 温度记录）一键查询、导出报告
3. **数据强关联**：19 个外键、102 条关联约束（详见第 5 章），保证链路数据一致性
4. **多角色隔离**：B 端 RBAC + H5 数据归属双轨，垂直越权防护

---

## 2. 角色与权限模型

### 2.1 双轨鉴权架构

```
B 端（后台管理）                      H5 / C 端（移动端）
┌─────────────────────┐            ┌─────────────────────┐
│ sys_user 登录        │            │ 业务表账号登录        │
│ Session Cookie       │            │ H5Auth: driver/supplier/ │
│ LoginInterceptor     │            │ customs/customer 四轨  │
│ → PermissionInterceptor │         │ → RoleInterceptor     │
│   按 @RequirePermission │         │   按登录身份拦截       │
│   校验权限码          │            │ → Controller 数据归属校验│
└─────────────────────┘            └─────────────────────┘
  权限码：system:manage /            数据归属：司机只看自己的任务、
  biz:write / system:user:list       供应商只看自己 supplier_id 的
  / system:role:list                 商品和订单（越权 → 403）
```

**越权判定口径**（测试实证）：角色不符走 `RoleInterceptor` → HTTP 401；数据归属不符走 Controller → HTTP 200 + body code 403。

### 2.2 角色清单

**B 端角色**（sys_role，RBAC）——v1.1 收敛为 3 个：

| 角色码        | 角色    | 权限授权                 | 典型账号           |
| ---------- | ----- | -------------------- | -------------- |
| ADMIN      | 超级管理员 | 全部 4 个权限码            | admin          |
| DISPATCHER | 物流调度员 | biz:write（业务写）       | dispatcher1/2  |
| VIEWER     | 只读查看员 | 待授权规划：system:user:list 等（见施工图） | viewer1【V6 改绑】 |

> **v1.1 决策**：SUPPLIER（供货方）/ RECEIVER（收货方）两个角色**废弃**——供应商与收货方视角由 H5 侧 supplier 角色承担，B 端不再保留；两角色当前 0 授权、无功能意义。V6 迁移需删除这两个角色并把 warehouse1 等挂靠账号改绑或删除。

**H5 角色**（无角色表，按登录身份 + 数据归属）——v1.1 收敛为 4 个：

| 角色           | 账号来源                                              | 功能域                  |
| ------------ | ------------------------------------------------- | -------------------- |
| 顾客 customer  | customer 表（username/password）                     | 下单/支付/取消、订单查询、溯源查看   |
| 司机 driver    | driver 表（V5 迁移加 username/password/account_status） | 任务列表/出发/到达、温控上报、异常上报 |
| 供应商 supplier | supplier 表（V5 同上）                                 | 商品管理（上下架）、订单查看       |
| 通关员 customs  | H5Auth 动态映射                                       | 报关单列表、状态推进           |

> 仓库看板（/m/warehouse）为**免登录只读页面，不设角色**——任何未登录访客可看，仅展示脱敏汇总数据。

---

## 3. 功能描述

### 3.1 B 端功能模块（19 页 · 15 个业务 Controller）

| 模块   | 页面                          | 核心功能                                         | 关键接口                         |
| ---- | --------------------------- | -------------------------------------------- | ---------------------------- |
| 认证会话 | login/register              | 登录、注册（默认只读角色 role_id=3）、登出                   | `/api/login` `/api/register` |
| 用户管理 | user.html                   | 用户 CRUD、改密；【缺口】列表无分页                         | `/user/*`                    |
| 角色权限 | role.html                   | 角色 CRUD、角色-权限分配；【缺口】permission 模块无管理接口仅 list | `/role/*` `/permission/*`    |
| 供应商  | supplier.html               | 供应商 CRUD（重名校验）                               | `/supplier/*`                |
| 仓库   | warehouse.html              | 仓库 CRUD（含温控范围 min/max）                       | `/warehouse/*`               |
| 商品   | goods.html                  | 商品 CRUD（挂供应商）                                | `/goods/*`                   |
| 司机   | driver.html                 | 司机 CRUD、驾驶证信息展示、车辆绑定                         | `/driver/*`                  |
| 车辆   | vehicle.html                | 车辆 CRUD、司机绑定（双向同步）                           | `/vehicle/*`                 |
| 运输路线 | route.html                  | 路线 CRUD（起止仓库+途经节点）、启停状态（停用路线禁止被任务引用）         | `/route/*`                   |
| 物流节点 | node.html                   | 节点 CRUD（仓库/中转/口岸/配送/提货 5 类）                  | `/logisticsNode/*`           |
| 采购订单 | purchase.html               | 订单 CRUD、结算状态（payment_status 0/1/2）、明细管理      | `/purchase/*` `/item/*`      |
| 运输任务 | task.html                   | 任务 CRUD（绑路线/车辆/司机）、状态机（0 待出发→1 运输中→2 已签收→3?） | `/task/*`                    |
| 温控监控 | temperature.html            | 温度上报（自动越界判定+异常单联动）、异常视图                      | `/temperature/*`             |
| 监控矩阵 | index.html 内嵌               | 车辆实时监控数据上报                                   | `/monitor/*`                 |
| 异常处理 | （无独立页【缺口】exception.html 缺失） | 异常 CRUD、处理状态流转                               | `/exception/*`               |
| 溯源查询 | trace.html                  | 任务溯源时间线（节点+温度）、导出报告                          | `/trace/query`               |
| 统计看板 | index.html                  | dashboard（完成率含除零防护）、订单趋势、商品分布                | `/stat/*`                    |
| 通关管理 | customs.html                | 报关单 CRUD、状态推进                                | `/customs/*`                 |

### 3.2 C 端顾客功能（`/c/*` + H5 顾客视图）

| 功能      | 接口                                   | 说明                         |
| ------- | ------------------------------------ | -------------------------- |
| 顾客注册/登录 | `/c/register` `/c/login` `/c/logout` | customer 表独立账号体系           |
| 商品/仓库浏览 | `/c/goods/list` `/c/warehouse/list`  | 只读，含供应商下架过滤                |
| 下单      | `/c/order`                           | 生成订单号 C 前缀，联动采购单           |
| 支付/取消   | `/c/order/{id}/pay` `/cancel`        | payment_status 0未付/1已付/2退款 |
| H5 订单视图 | `/m/` orders/order-detail            | 移动端订单列表/详情                 |

### 3.3 H5 多角色功能（25 个端点 · 11 页）

| 角色                | 端点数 | 功能                                                         | 状态机/约束                        |
| ----------------- | --- | ---------------------------------------------------------- | ----------------------------- |
| 司机 `/m/driver`    | 7   | 任务列表（只含自己）、详情、**出发确认**（订单联动+自动首条温控）、**到达确认**（签收）、温控上报、异常上报 | 未出发先到达 → 400 拒；到达后再出发 → 400 拒 |
| 供应商 `/m/supplier` | 6   | 商品列表（数据归属过滤）、下架/上架、订单列表                                    | 下架 → C 端立即可见性消失               |
| 通关员 `/m/customs`  | 3   | 报关单列表、状态推进                                                 | 推进 0→1→2；非法跳变拒                |
| 看板 `/m/warehouse` | 4   | 免登录只读看板（非角色）                                              | —                             |
| 统一认证 `/m/auth`    | 5   | 四角色登录、register、me、logout                                   | 角色错配拒、禁用账号 403                |

### 3.4 已知缺口汇总（PRD 视角）

见 05-BUG闭环/缺陷台账_BUG1-150.md 缺口表（截至 2026-11-19）：异常管理页缺失、user/list 无分页、读接口无角色分级、任务/报关 orderNo 无存在性校验、温度骤变无独立告警、半区间静默处理等 17 项。

---

## 4. 核心业务流程（交互逻辑主链）

### 4.1 全链路主流程（端到端闭环）

```
顾客下单(C端) ──→ 采购单生成(B端) ──→ 调度建任务(绑路线/车/司机)
                                        │
     ┌──────────────────────────────────┤
     ▼                                  ▼
司机出发确认 ──→ 温控持续上报 ──→ 越界自动生成异常单 ──→ B端处理
 (首条温控自动)     │                    │
                    ▼                    ▼
              口岸通关推进(0→1→2)     异常统计
                    │
                    ▼
司机到达确认(签收) ──→ 全程溯源可查(时间线: 节点流转+温度) ──→ 统计看板更新
```

### 4.2 关键交互约定

| 约定        | 说明                                                                                  | 依据                   |
| --------- | ----------------------------------------------------------------------------------- | -------------------- |
| 司机↔车辆双向绑定 | driver.vehicle_plate ⇄ vehicle.driver_id 双写，专用置空 SQL 防动态 SQL 吞置空                    | BUG-57/62/64/69 四次教训 |
| 温控越界自动异常单 | temperature/add 判定 status=0 时自动 insert transport_exception（仅 add 路径，update 重判不重复报警） | BUG-48 设计行为          |
| 司机出发联动    | H5 出发确认自动生成首条温控记录 + 订单状态联动                                                          | H5-DRV 实测            |
| 静态资源零缓存   | WebConfig 对 html 加 noCache 头，防改版后浏览器缓存旧页                                            | 11-17 治本             |
| 错误提示口径    | 后端 Result{code,msg,data} 统一；msg 说人话（含合法值列表为最佳实践）                                    | BUG-34 修复验收          |

### 4.3 鉴权时序（B 端示例）

```
登录: POST /api/login → session.setAttribute("loginUser") → Cookie
请求: Cookie → LoginInterceptor(未登录 401) → PermissionInterceptor
      → @RequirePermission 注解 → roleId==1 放行 → 用户∪角色权限码匹配 → 403/放行
前端: fetch 带 credentials:'include'
```

---

## 5. 数据结构（23 张表）

### 5.1 业务主数据（8 张）

| 表              | 说明               | 关键关系                                              |
| -------------- | ---------------- | ------------------------------------------------- |
| supplier       | 供应商              | ← goods.supplier_id, purchase_order.supplier_id   |
| warehouse      | 仓库（温控范围）         | ← purchase_order.warehouse_id, transport_route 起止 |
| goods          | 商品               | supplier_id FK；← purchase_order_item.goods_id     |
| driver         | 司机（含 H5 账号列）     | vehicle_plate ⇄ vehicle.driver_id 双向              |
| vehicle        | 车辆（温控范围）         | driver_id FK 双向                                   |
| logistics_node | 物流节点（5 类）        | ← transport_route_node.node_id                    |
| customer       | 顾客（C 端账号）        | ← purchase_order.customer_id                      |
| sys\_*（5 张）    | 用户/角色/权限/两张授权关系表 | RBAC 三层                                           |

### 5.2 业务过程表（8 张）

| 表                    | 说明                                | 关键关系                                            |
| -------------------- | --------------------------------- | ----------------------------------------------- |
| transport_route      | 运输路线（start/end warehouse + 状态）    | ← transport_task.route_id；route_node 子表         |
| transport_route_node | 路线途经节点（有序）                        | route_id + node_id 双 FK                         |
| purchase_order       | 采购订单（C 端订单落此表，payment_status 结算态） | customer/supplier/warehouse 三 FK；← item 子表      |
| purchase_order_item  | 订单明细                              | order_no + goods_id                             |
| transport_task       | 运输任务（状态机 0-3）                     | route/vehicle/driver 三 FK；order_no 逻辑关联【缺口：无校验】 |
| temperature          | 温度记录（task_id 存**字符串任务号**）         | 逻辑关联 transport_task.task_no                     |
| transport_monitor    | 车辆实时监控                            | task_id 数值 FK + vehicle_id                      |
| transport_exception  | 异常单（handle_status 0/1/2）          | task_id 数值 FK                                   |
| trace_record         | 轨迹记录（task_no 字符串）                 | 逻辑关联                                            |
| customs_declaration  | 报关单（status 0/1/2）                 | order_no 逻辑关联【缺口：无校验】                           |

> **口径警告**：`temperature.task_id` / `trace_record.task_no` 存字符串任务号，`transport_exception.task_id` / `transport_monitor.task_id` 存数值主键——**同语义不同型**，SQL 关联禁止 JOIN 数值 id，必须按业务键 IN 匹配（11-18 误删事故教训，详见 05-BUG闭环/调试笔记.md 案例 9）。

### 5.3 数据完整性

- 19 个数据库级外键（DELETE_RULE 以 NO ACTION 为主 → 删除被引用父记录 DB 层拒绝）
- 102 条关联完整性测试项（REL 矩阵，02-测试点评审/关联矩阵.csv）：19 FK × 3 场景 + 逻辑关联 + 双向绑定 + 生命周期 + 跨接口 + 孤立表
- 关联类缺陷历史集中地：BUG-53/57/62/64/66/67/68 均为引用校验/双向同步类

### 5.4 预留表

- `failure_analysis`：无任何 Java 引用【缺口】预留未实现

---

## 6. 技术栈

| 层      | 选型                            | 版本/说明                                     |
| ------ | ----------------------------- | ----------------------------------------- |
| 运行时    | Java                          | 1.8                                       |
| 框架     | Spring Boot                   | 2.6.13（web starter）                       |
| ORM    | MyBatis                       | spring-boot-starter 2.2.2，注解+XML 混合动态 SQL |
| 数据库    | MySQL                         | 8.0.23（transport_db），19 FK                |
| 密码     | spring-security-crypto        | BCrypt（sys_user `$2a` 前缀）；H5 业务表账号独立加密    |
| 简化     | Lombok                        | pojo                                      |
| 测试     | spring-boot-starter-test + h2 | h2 仅测试域                                   |
| 前端 B 端 | 原生 JS + fetch + Vue3（个别页）     | 19 静态页 + comman.css/style.css 设计变量        |
| 前端 H5  | 原生 JS + m.css + api.js        | 11 页移动端 SPA                               |
| 鉴权     | HttpSession Cookie            | 双轨拦截器（Login/Permission/Role/Customer）     |
| 部署     | 单 jar                         | `java -jar --server.port=8084`，静态资源打进 jar |
| 配套     | Flyway 风格手工迁移                 | db/02-迁移/V1~V6，基线快照 V4             |

**架构特点**：单体分层（Controller → Service → Mapper）+ 前后端同仓（静态页打进 jar）+ 多拦截器责任链（Login → Permission / Role / Customer 分端）。

---

## 7. 非功能需求（从测试资产反推）

| 维度     | 要求                                             | 证据                    |
| ------ | ---------------------------------------------- | --------------------- |
| 安全-权限  | 写接口 biz:write/system:manage 注解全覆盖（39+6 处）      | BUG-13 修复回归           |
| 安全-XSS | 存储层不拦、渲染层转义（0 v-html + escapeHtml）             | 行为确认 2026-11-19       |
| 安全-注册  | 开放注册默认只读角色                                     | TC-AUTH-004 ✅         |
| 数据一致性  | 双向绑定必须同步（巡检 10 项含双向撕裂检查）                       | data_hygiene_check.py |
| 性能     | 统计聚合 SQL 可用（BUG-40 系列修复）；dashboard 除零防护        | TC-STAT-018 ✅         |
| 可观测    | api_test.log 全量断言留痕；binlog 可审计                 | 调试实践                  |
| 测试资产   | 490 测试点 / 508 用例 / 接口 5 批 / UI 8 套件 / H5 专项 39 | docs/ 测试中心            |

---

## 8. 版本演进记录（逆向自迁移脚本与缺陷台账）

| 阶段                         | 内容                                                 |
| -------------------------- | -------------------------------------------------- |
| V1~V2                      | 基础业务表 + 权限体系（权限注解 36 端点）                           |
| V3                         | 种子基线定版 + 数据关联专项测试                                  |
| customer_cend / V4 payment | C 端顾客体系 + 结算状态                                     |
| V5 role_accounts           | H5 多角色账号（driver/supplier 加账号列）                     |
| V6【进行中】                    | 权限体系调整（/api/me + 读接口分级 + 账号清理），见 02-测试点评审/权限体系施工图.md |

---

## 附：文档间引用关系

- 功能边界细节 → 02-测试点评审/测试点清单.md（490 点）
- 数据关联明细 → 02-测试点评审/关联矩阵.csv（102 条）
- 缺陷与缺口 → 05-BUG闭环/缺陷台账_BUG1-150.md（BUG-01~73 + 缺口表）
- 权限重构方案 → 02-测试点评审/权限体系施工图.md
- 界面规范 → docs/UI设计规范.md（待产出）
- 开发拆分 → docs/开发实现文档.md（待产出）
