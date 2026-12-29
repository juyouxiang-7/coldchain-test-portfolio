# 冷链跨境物流管理系统

面向跨境生鲜贸易（泰国 / 越南 → 中国）的冷链物流管理平台，覆盖 **顾客下单 → 采购入库 → 调度运输 → 全程温控 → 口岸通关 → 签收溯源** 的业务闭环。

双端双轨：**B 端后台**做基础数据与调度管理（RBAC 权限），**C 端 H5** 给顾客 / 司机 / 供应商 / 通关员四个角色做移动作业视图（按数据归属隔离，非角色表授权）。

## 界面预览

| B 端 · 仪表盘 | B 端 · 温控监控 | C 端 H5 · 顾客首页 |
|:---:|:---:|:---:|
| <img src="docs/原型参考图/02-仪表盘.png" width="330"> | <img src="docs/原型参考图/05-温控监控.png" width="330"> | <img src="docs/原型参考图/10-C端H5顾客首页.png" width="200"> |

更多页面见 [docs/原型参考图/](docs/原型参考图/)，共 10 张。

## 功能概览

**B 端后台（19 个页面）**

认证会话、用户 / 角色 / 权限、供应商、仓库（含温控上下限）、商品、司机、车辆（司机双向绑定）、运输路线、物流节点（5 类）、采购订单（订单 + 明细 + 结算三态）、运输任务（状态机）、温控监控（越界自动生成异常单）、异常处理工作台、物流溯源（时间线 + 导出）、统计看板、通关管理、消息通知、回收站、Excel 导入。

**C 端 H5（`/m/` 12 个页面）**

| 角色 | 主要能力 | 关键约束 |
|---|---|---|
| 顾客 customer | 商品浏览、下单、支付 / 取消、订单查询、溯源查看 | 只看自己的订单 |
| 司机 driver | 任务列表、出发确认、到达签收、温控上报、异常上报 | 未出发先到达 → 400 拒 |
| 供应商 supplier | 商品上下架、订单查看 | 只看自己 `supplier_id` 的数据 |
| 通关员 customs | 报关单列表、状态推进 | 状态只能 0→1→2，非法跳变拒 |
| 仓库看板 | 免登录只读汇总看板 | 非角色，脱敏数据 |

越权口径：角色不符 → `RoleInterceptor` 返回 401；数据归属不符 → Controller 返回 200 + body `code 403`。

## 技术栈

| 层 | 选型 |
|---|---|
| 运行时 | JDK 8 · Spring Boot 2.7.18 |
| 持久层 | MyBatis 2.2.2（XML mapper）· MySQL 8 |
| 认证加密 | spring-security-crypto（BCrypt） |
| 前端 | 原生 HTML/CSS/JS，无构建步骤，静态资源由 Boot 直接托管 |
| 测试 | JUnit 5 · H2 内存库（解除单测对真实 MySQL 的依赖）· JaCoCo |
| 构建 | Maven（surefire 2.22.2，老版本不识别 Jupiter 引擎） |

## 目录结构

```
├─ src/main/java/com/example/coldchain/
│  ├─ controller/    31 个控制器（B 端业务 + /c/ 遗留通道 + /m/ H5）
│  ├─ service/       业务实现
│  ├─ mapper/        MyBatis 接口
│  ├─ interceptor/   登录 / 权限 / 角色三类拦截器
│  ├─ annotation/    @RequirePermission 等自定义注解
│  ├─ aspect/        审计日志切面
│  ├─ scheduler/     订单超时补偿等定时任务
│  └─ pojo/ common/ config/ util/
├─ src/main/resources/
│  ├─ static/        33 个页面（B 端 19 + H5 12 + 注册/导入）
│  ├─ mapper/        MyBatis XML
│  └─ application.properties
├─ src/test/java/    14 个测试类（契约 / 白盒 / 工具）
├─ db/               建表 → 迁移 → 基线数据，见 db/README.md
└─ docs/             PRD 与原型参考图，见 docs/README.md
```

## 快速开始

**前置**：JDK 8、Maven 3.6+、MySQL 8。

**1. 建库并导入数据**

```bash
mysql -uroot -p < db/01-建表/transport_db.sql
# 只有存在 V21+ 增量迁移时才需要这一步（当前为空）
for f in $(ls db/02-迁移/*.sql 2>/dev/null | sort -V); do mysql -uroot -p transport_db < "$f" || break; done
mysql -uroot -p transport_db < db/03-基线数据/seed_baseline.sql
mysql -uroot -p transport_db < db/03-基线数据/seed_test_accounts.sql
```

顺序不能换：先结构基线（27 张表）→ 再增量迁移（如有）→ 最后数据 + H5 测试账号。种子是严格 INSERT，有重复会直接失败。细节见 [db/README.md](db/README.md)。

**2. 配置数据库连接**

编辑 `src/main/resources/application.properties`，把 `spring.datasource.password` 改成本机 MySQL 口令（默认端口 8084、库名 `transport_db`）。

**3. 构建运行**

```bash
mvn clean package -DskipTests
java -jar target/coldchain-0.0.1-SNAPSHOT.jar
```

**4. 访问**

- B 端后台：<http://localhost:8084/login.html>
- C 端 H5：<http://localhost:8084/m/>

## 文档

- [docs/PRD_冷链跨境物流系统.md](docs/PRD_冷链跨境物流系统.md) —— 逆向 PRD：角色模型、19 模块功能表、主流程、数据模型、已知缺口
- [docs/原型参考图/](docs/原型参考图/) —— 10 张页面截图，含逐页说明
- [db/README.md](db/README.md) —— 数据库脚本规则（结构基线 / 增量迁移 / 种子）与建库门禁

## 测试

```bash
mvn test
```

覆盖接口契约（`integration/ApiContractTest`）与关键白盒规则（温控阈值、湿度标准、报关单 / 异常单状态机、审计脱敏、Excel 导入、订单补偿等），JaCoCo 报告输出在 `target/site/jacoco/index.html`。

本系统为教学 / 演示级实现，数据均为伪造（电话 `138000xxxxx` 类），不含真实业务信息。
