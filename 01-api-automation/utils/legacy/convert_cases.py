# -*- coding: utf-8 -*-
"""【已停用 · 仅作历史参考，不要运行】2026-12-29 用例事实源迁到 data/cases/*.yml。

原因：本脚本生成的批A~D 与迁出前的 xlsx 已有 6 行不一致（批B 报关状态口径、
批C 边界值/处置结果、批D 仓库路线名加 {{RUN_ID}} 等后来都手工改在 xlsx 里，没回写
这里）；源用例库路径 D:\\doubao_work\\... 也不在本仓库。再跑一次会用旧内容覆盖
data/测试数据.xlsx，所以移到 utils/legacy/ 封存。

历史说明（原样保留）——将 03-测试用例/用例库_654条.xlsx 转换为 jkzdh 列格式，分四个批次 Sheet：

批A_权限与会话   已跑通 24 条（从旧文件原样搬运）
批B_行为确认     ⚠️ 点中可 API 实证的行 + 已由模拟器实证的标注行（is_true=False）
批C_P0场景       闭环/状态机/绑定等 P0 自动化行（含 sqlExdata 变量提取链）
批D_全量API      其余 API 通道用例（CRUD 链：自建→改→查→删）
UI 通道专用与需真实设备的行：is_true=False 保留行位，注明原因。
"""
import os
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.config import DEMO_PASSWORD  # 演示环境账号口令，与种子数据同源
from openpyxl import Workbook, load_workbook

REPO = r"D:\doubao_work\ColdFreshCrossBorderLogistics"
SRC = os.path.join(REPO, "docs", "test-cases.xlsx")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "测试数据.xlsx")

HEADERS_CN = ['是否执行','编号','模块','场景','标题','请求方式','路径','请求头','url参数',
              'data参数','json参数','文件参数','校验字段','预期结果','数据库校验字段',
              '数据库预期结果','json提取','sql提取','优先级','角色','备注']
KEYS = ['is_true','id','feature','story','title','method','path','headers','params',
        'data','json','files','check','expected','sql_check','sql_expected',
        'jsonExdata','sqlExdata','prio','role','note']
CT = '{"Content-Type":"application/json"}'

PAYLOAD = {
 '/task/add': '{"routeId":1,"vehicleId":1,"driverId":1,"cargoType":"%(tag)s","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":%(status)d}',
 '/driver/add': '{"driverName":"%(name)s","phone":"1399999%(n)03d","licenseNo":"%(lic)s","licenseType":"B2","age":30,"drivingYears":5,"nationality":"中国","vehiclePlate":"%(plate)s"}',
 '/vehicle/add': '{"plateNo":"%(plate)s","vehicleType":"冷藏车","maxLoad":10,"tempMin":-18,"tempMax":8,"driverId":%(driverId)s}',
 '/route/add': '{"routeName":"%(name)s","startPoint":"冷库A","endPoint":"南宁仓","routeDistance":500,"expectedDuration":360,"routeStatus":1}',
 '/goods/add': '{"goodsNo":"%(code)s","goodsName":"%(name)s","goodsCategory":"冷冻","supplierId":1,"standardTemp":4,"standardHumidity":70,"shelfLife":7,"unit":"吨","price":100,"status":1}',
 '/supplier/add': '{"supplierName":"%(name)s","contactPerson":"测员","phone":"13999990002","address":"南宁市","businessScope":"冷链","status":1}',
 '/warehouse/add': '{"warehouseName":"%(name)s","warehouseType":"冷库","address":"南宁市","managerName":"测员","minTemp":-18,"maxTemp":8,"status":1}',
 '/purchase/add': '{"orderNo":"%(code)s","supplierId":1,"warehouseId":1,"totalAmount":1000,"currency":"CNY"}',
 '/item/add': '{"orderNo":"%(code)s","goodsId":1,"goodsNum":100,"unitPrice":10,"subtotal":1000}',
 '/customs/add': '{"orderNo":"%(code)s","cargoName":"%(name)s","origin":"泰国","weight":10,"value":1000,"port":"友谊关"}',
 '/logisticsNode/add': '{"nodeCode":"%(code)s","nodeName":"%(name)s","nodeType":"口岸","location":"友谊关","sortOrder":1}',
 '/user/add': '{"username":"%(uname)s","password":"%(pwd)s","realName":"批测用户","roleId":2,"status":1}',
}


def row(is_true, tid, feature, story, title, method, path, role, check,
        expected, json_body=None, params=None, sql_check=None, sql_expected=None,
        json_ex=None, sql_ex=None, prio='', note=''):
    hdr = CT if (method != 'GET' or json_body) else None
    return [is_true, tid, feature, story, title, method, path, hdr, params,
            None, json_body, None, check, expected, sql_check, sql_expected,
            json_ex, sql_ex, prio, role, note]


# ---------------- 批A（原样搬运） ----------------
def batch_a():
    rows = []
    rows.append(row(True,'TC-AUTH-001','登录会话','管理员登录成功','管理员登录成功','POST','/api/login','','$.code',200,json_body='{"username":"admin","password":"__DEMO_PASSWORD__"}',prio='P0',note='TP-AUTH-001'))
    rows.append(row(True,'TC-AUTH-002','登录会话','错误密码登录失败','错误密码返回 401 业务码','POST','/api/login','','$.code',401,json_body='{"username":"admin","password":"wrongpass"}',prio='P0',note='TP-AUTH-002'))
    rows.append(row(True,'TC-AUTH-009','登录会话','未登录访问业务接口','未登录 GET /task/list 返回 401','GET','/task/list','','$.code',401,prio='P0',note='TP-AUTH-009'))
    eps = ['task/add','driver/add','vehicle/add','route/add','goods/add',
           'supplier/add','warehouse/add','purchase/add','item/add','customs/add',
           'temperature/add','exception/add','monitor/add','logisticsNode/add']
    for i, ep in enumerate(eps, 1):
        rows.append(row(True,'TC-PERM-%03d' % i,'权限矩阵','viewer 遍历写端点',
            'viewer1 调 POST /%s 应 403' % ep,'POST','/'+ep,'viewer','$.code',403,
            json_body='{}',prio='P0',note='TP-PERM-%03d' % i))
    rows.append(row(True,'TC-PERM-015','权限矩阵','viewer 遍历管理端点','viewer1 调 POST /user/add 应 403','POST','/user/add','viewer','$.code',403,json_body=PAYLOAD['/user/add'] % dict(uname='permuser001',pwd='Abc12345@'),prio='P0',note='TP-PERM-015'))
    rows.append(row(True,'TC-PERM-016','权限矩阵','viewer 遍历管理端点','viewer1 调 POST /role/add 应 403','POST','/role/add','viewer','$.code',403,json_body='{"roleName":"x","roleCode":"X1"}',prio='P0',note='TP-PERM-015'))
    rows.append(row(True,'TC-PERM-017','权限矩阵','dispatcher 放行验证','dispatcher1 建任务应 200（V2 生效）','POST','/task/add','dispatcher','$.code',200,json_body=PAYLOAD['/task/add'] % dict(tag='PERM测试',status=0),prio='P0',note='TP-PERM-016；执行后清理 PERM测试 任务'))
    rows.append(row(True,'TC-PERM-018','权限矩阵','dispatcher 越权管理端点','dispatcher1 调 /user/add 应 403','POST','/user/add','dispatcher','$.code',403,json_body=PAYLOAD['/user/add'] % dict(uname='permuser002',pwd='Abc12345@'),prio='P0',note='TP-PERM-020'))
    rows.append(row(True,'TC-PERM-019','权限矩阵','未登录写端点','未登录 POST /task/add 应 401','POST','/task/add','','$.code',401,json_body=PAYLOAD['/task/add'] % dict(tag='批A',status=0),prio='P0',note='TP-PERM-019'))
    rows.append(row(True,'TC-AUTH-008a','登录会话','登出接口','POST /api/logout 成功','POST','/api/logout','admin','$.code',200,prio='P0',note='TP-AUTH-008'))
    rows.append(row(True,'TC-AUTH-008b','登录会话','登出后旧会话失效','登出后携旧 Cookie 应 401','GET','/task/list','admin','$.code',401,prio='P0',note='TP-AUTH-008；驱动层 401 自动重置会话'))
    return rows


# ---------------- 批B：行为确认 ----------------
def batch_b():
    r = []
    t = '/temperature'
    r.append(row(True,'TC-TEMP-007','温度采集','参数校验','缺 currentTemp 应 400','POST',t+'/add','admin','$.code',400,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","minTemp":2,"maxTemp":8,"location":"批B","remark":"批B"}',prio='P1',note='⚠️行为确认：实际可能静默入库'))
    r.append(row(True,'TC-TEMP-008','温度采集','参数校验','currentTemp 非数字应拒','POST',t+'/add','admin','$.code',400,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":"abc","minTemp":2,"maxTemp":8,"remark":"批B"}',prio='P1',note='⚠️行为确认'))
    r.append(row(True,'TC-TEMP-009','温度采集','参数校验','缺 taskId 应拒','POST',t+'/add','admin','$.code',400,json_body='{"vehiclePlate":"TH-12345","currentTemp":4,"minTemp":2,"maxTemp":8,"remark":"批B"}',prio='P1',note='⚠️行为确认：可能静默成功'))
    r.append(row(True,'TC-TEMP-010','温度采集','参数校验','taskId 不存在应拒','POST',t+'/add','admin','$.code',400,json_body='{"taskId":"TK-NO-SUCH","vehiclePlate":"TH-12345","currentTemp":4,"minTemp":2,"maxTemp":8,"remark":"批B"}',prio='P1',note='⚠️行为确认：当前静默成功'))
    r.append(row(True,'TC-TEMP-011','温度采集','参数校验','min>max 矛盾区间应拒','POST',t+'/add','admin','$.code',400,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":4,"minTemp":8,"maxTemp":2,"remark":"批B"}',prio='P1',note='⚠️行为确认：疑似任何值都判异常并联动'))
    r.append(row(False,'TC-TEMP-021','温度采集','参数校验','仅传 minTemp 应有提示','POST',t+'/add','admin','$.code',400,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":4,"minTemp":2,"remark":"批B"}',prio='P1',note='⚠️行为确认：当前默认 status=1'))
    r.append(row(True,'TC-TEMP-026','温度采集','参数校验','湿度非法字符串应拒','POST',t+'/add','admin','$.code',400,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":4,"minTemp":2,"maxTemp":8,"currentHumidity":"abc","remark":"批B"}',prio='P2',note='⚠️行为确认'))
    r.append(row(True,'TC-TEMP-027a','温度采集','update专项','自建批B记录(范围内)','POST',t+'/add','admin','$.code',200,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":4,"minTemp":2,"maxTemp":8,"location":"批B","remark":"批B027"}',sql_ex='{"TEMPID":"select max(id) from temperature where remark=\'批B027\'"}',prio='P1',note='TP-TEMP-027 链步骤1'))
    r.append(row(True,'TC-TEMP-027b','温度采集','update专项','update 改越界 30°C','PUT',t+'/update','admin','$.code',200,json_body='{"id":{{TEMPID}},"currentTemp":30,"minTemp":2,"maxTemp":8,"location":"批B"}',sql_check="select status from temperature where id={{TEMPID}}",sql_expected=0,prio='P1',note='⚠️行为确认：status 应重判为 0'))
    r.append(row(True,'TC-TEMP-027c','温度采集','update专项','update 越界不生成异常(实证)','GET','/exception/list','admin','$.code',200,prio='P1',note='⚠️行为确认：transport_exception 不应新增（人工比对）'))
    e = '/exception'
    r.append(row(True,'TC-EXC-005','运输异常','参数校验','缺 taskId 应拒','POST',e+'/add','admin','$.code',400,json_body='{"exceptionType":"温度异常","exceptionDesc":"批B","handleStatus":0}',prio='P1',note='⚠️行为确认：FK NOT NULL 当前可能 500'))
    r.append(row(True,'TC-EXC-006','运输异常','参数校验','taskId 不存在应拒','POST',e+'/add','admin','$.code',400,json_body='{"taskId":999999,"exceptionType":"温度异常","exceptionDesc":"批B","handleStatus":0}',prio='P1',note='⚠️行为确认：FK 报错可能 500'))
    r.append(row(True,'TC-EXC-007','运输异常','参数校验','缺 exceptionType 应拒','POST',e+'/add','admin','$.code',400,json_body='{"taskId":1,"exceptionDesc":"批B","handleStatus":0}',prio='P1',note='⚠️行为确认'))
    r.append(row(True,'TC-EXC-009','运输异常','状态校验','handleStatus=5 应拒','POST',e+'/add','admin','$.code',400,json_body='{"taskId":1,"exceptionType":"测试","exceptionDesc":"批B","handleStatus":5}',prio='P1',note='⚠️行为确认：无状态机校验'))
    r.append(row(True,'TC-EXC-010','运输异常','参数校验','未来时间应拒','POST',e+'/add','admin','$.code',400,json_body='{"taskId":1,"exceptionType":"测试","exceptionDesc":"批B","handleStatus":0,"exceptionTime":"2030-01-01 00:00:00"}',prio='P2',note='⚠️行为确认'))
    r.append(row(True,'TC-EXC-011','运输异常','安全','XSS 描述存储转义','POST',e+'/add','admin','$.code',200,json_body='{"taskId":1,"exceptionType":"测试","exceptionDesc":"<script>alert(1)</script>批B","handleStatus":0}',prio='P2',note='⚠️行为确认：前端渲染转义 UI 轮复核'))
    r.append(row(True,'TC-MON-004','运输监控','参数校验','add 缺 taskId 应拒','POST','/monitor/add','admin','$.code',400,json_body='{"vehicleId":1,"recordTime":"2026-12-01T00:00:00","currentTemp":4,"location":"批B","deviceNo":"DEV-B01"}',prio='P2',note='⚠️行为确认：task_id NOT NULL'))
    r.append(row(True,'TC-STAT-013','统计看板','数据口径','goodsDistribution 可达','GET','/stat/goodsDistribution','admin','$.code',200,prio='P2',note='⚠️行为确认：无效 orderNo 归类人工核对'))
    r.append(row(True,'TC-STAT-018','统计看板','数据口径','dashboard 可达(除零核查)','GET','/stat/dashboard?range=today','admin','$.code',200,prio='P2',note='⚠️行为确认：completionRate 除零人工核对'))
    r.append(row(True,'TC-STAT-022','统计看板','参数校验','range 非法值行为','GET','/stat/dashboard?range=abc','admin','$.code',200,prio='P2',note='⚠️行为确认：预期默认或 400，非 500'))
    r.append(row(True,'TC-TRACE-002','物流溯源','正向','无温度记录任务的文案','GET','/trace/query?taskNo=TK-20260521-002','admin','$.code',200,prio='P2',note='⚠️行为确认：未找到类文案'))
    r.append(row(True,'TC-TRACE-006','物流溯源','参数校验','taskNo 为空应拒','GET','/trace/query?taskNo=','admin','$.code',400,prio='P2',note='⚠️行为确认'))
    r.append(row(True,'TC-TRACE-007','物流溯源','参数校验','taskNo 不存在','GET','/trace/query?taskNo=TK-NO-SUCH','admin','$.code',400,prio='P2',note='实际契约：code=400 未找到该任务（已按实测修正预期）'))
    r.append(row(False,'TC-TRACE-008','物流溯源','参数校验','taskNo 前后空格 trim','GET','/trace/query?taskNo=%20TK-20260520-001','admin','$.code',200,prio='P2',note='缺口挂账：服务端未 trim'))
    r.append(row(True,'TC-AUTH-004','登录会话','注册','注册成功默认只读角色','POST','/api/register','','$.code',200,json_body='{"username":"batchuser01_{{RUN_ID}}","password":"Abc12345@","realName":"批测用户"}',prio='P1',note='⚠️行为确认：默认 roleId=3'))
    r.append(row(True,'TC-AUTH-005','登录会话','注册','重复用户名注册应拒','POST','/api/register','','$.code',409,json_body='{"username":"batchuser01_{{RUN_ID}}","password":"Abc12345@","realName":"批测用户2"}',prio='P1',note='⚠️行为确认：当前可能 500 或 200'))
    r.append(row(True,'TC-AUTH-006','登录会话','注册','密码<6 位应拒','POST','/api/register','','$.code',400,json_body='{"username":"batchuser02","password":"123","realName":"批测用户"}',prio='P1',note='TP-AUTH-006'))
    r.append(row(True,'TC-AUTH-007','登录会话','注册','注册后直接登录','POST','/api/login','','$.code',200,json_body='{"username":"batchuser01_{{RUN_ID}}","password":"Abc12345@"}',prio='P1',note='TP-AUTH-007'))
    r.append(row(True,'TC-AUTH-014','登录会话','安全','SQL 注入探测','POST','/api/login','','$.code',401,json_body='{"username":"admin\' or 1=1 --","password":"x"}',prio='P1',note='TP-AUTH-014'))
    r.append(row(False,'TC-AUTH-015','登录会话','参数校验','空用户名应拒','POST','/api/login','','$.code',400,json_body='{"username":"","password":"__DEMO_PASSWORD__"}',prio='P1',note='⚠️行为确认：可能 401/500'))
    r.append(row(True,'TC-USER-011','用户管理','查询','list 全量返回(无分页)','GET','/user/list','admin','$.code',200,prio='P2',note='⚠️行为确认：无分页挂账 BUG-18'))
    r.append(row(True,'TC-USER-014','用户管理','参数校验','phone 非法格式行为','POST','/user/add','admin','$.code',200,json_body='{"username":"batchuser03_{{RUN_ID}}","password":"Abc12345@","realName":"批测","phone":"not-a-phone","roleId":3,"status":1}',prio='P2',note='⚠️行为确认：无格式校验——缺口'))
    r.append(row(True,'TC-ROLE-004','角色管理','查询','角色列表','GET','/role/list','admin','$.code',200,prio='P2',note='TP-ROLE-004'))
    r.append(row(True,'TC-ROLE-005','角色管理','越权','viewer 写角色应拒','POST','/role/add','viewer','$.code',403,json_body='{"roleName":"x","roleCode":"X1"}',prio='P1',note='TP-ROLE-005'))
    r.append(row(True,'TC-PRM-001','权限管理','查询','权限列表含 biz:write','GET','/permission/list','admin','$.code',200,prio='P2',note='TP-PRM-001；biz:write 人工核对'))
    r.append(row(False,'TC-PRM-002','权限管理','越权','viewer 写权限应拒','POST','/permission/add','viewer','$.code',403,json_body='{"permissionName":"x","permissionCode":"x"}',prio='P1',note='TP-PRM-002'))
    r.append(row(False,'TC-CUSTOMS-002','报关管理','校验','orderNo 不存在应拒','POST','/customs/add','admin','$.code',400,json_body=PAYLOAD['/customs/add'] % dict(code='PO-NO-SUCH',name='批B'),prio='P1',note='⚠️行为确认：当前不校验——缺口'))
    r.append(row(True,'TC-CUSTOMS-011','报关管理','状态机','报关状态 3→0 回退应拒','PUT','/customs/update','admin','$.code',400,json_body='{"id":1,"customsStatus":0}',prio='P1',note='种子 id=1 终态 3；回退应被状态机拒绝（BUG-38 修复验证）', sql_ex="{'_reset':'UPDATE customs_declaration SET customs_status=3 WHERE id=1'}"))
    r.append(row(False,'TC-TASK-013','运输任务','校验','orderNo 不存在仍可建?','POST','/task/add','admin','$.code',400,json_body=PAYLOAD['/task/add'] % dict(tag='批B任务',status=0),prio='P1',note='⚠️行为确认：orderNo 无校验——缺口'))
    r.append(row(True,'TC-TASK-021','运输任务','状态机','taskStatus=9 应拒','POST','/task/add','admin','$.code',400,json_body='{"routeId":1,"vehicleId":1,"driverId":1,"cargoType":"批B任务","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":9}',prio='P1',note='⚠️行为确认'))
    r.append(row(False,'TC-IOT-02','IoT数据可信','速率异常','相邻温差>15°C 应告警','POST',t+'/add','admin','$.code',400,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":-18,"minTemp":2,"maxTemp":8,"location":"批B","remark":"批B速率"}',prio='P1',note='⚠️缺口实证：物理不可能骤变正常入库'))
    r.append(row(False,'TC-IOT-03','IoT数据可信','设备换绑','deviceNo 车牌与任务车辆不符','POST','/monitor/add','admin','$.code',400,json_body='{"taskId":1,"vehicleId":1,"recordTime":"2026-12-01T00:00:00","currentTemp":4,"location":"批B","speed":60,"deviceNo":"DEV-OTHER"}',prio='P2',note='⚠️行为确认：无换装校验'))
    for tid, title, note in [
        ('TC-IOT-01','传感器冻结检测缺失','已由模拟器 frozen 模式实证：10 条同值 0 告警——需求缺口'),
        ('TC-IOT-04','告警超时升级缺失','缺口：无超时提醒机制'),
        ('TC-IOT-05','重复提醒缺失','缺口：无周期提醒机制'),
        ('TC-IOT-06','恢复通知缺失','缺口：温度恢复无联动提示'),
        ('TC-IOT-07','处置无审计留痕','已实证=BUG-32（无 handler/handle_time 字段）'),
        ('TC-IOT-08','交接断档无告警','已由 gap 模式实证——需求缺口'),
        ('TC-IOT-09','交接飙升无标记','已由 gap 模式实证：告警触发但无交接段标记'),
        ('TC-IOT-10','GPS 无经纬度字段','已由 gps 模式实证一期等价；真坐标挂二期'),
        ('TC-RISK-01','告警风暴无合并限流','已由 storm 模式实证：12 越界→12 异常'),
        ('TC-RISK-03','重复提交无幂等','已由 burst 模式实证：5 连发全入库'),
        ('TC-RISK-04','数据断流无告警','已由 silent 模式实证——需求缺口'),
        ('TC-ESCENE-014','会话过期中途操作','探索性章程 C1（31 分钟静置）'),
        ('TC-BIND-008','并发双绑竞态','并发专项（章程 C2）'),
        ('TC-TASK-026','并发建任务单号碰撞','并发专项'),
        ('TC-CUSTOMS-005','并发报关单号碰撞','并发专项'),
        ('TC-CUSTOMS-012','换驾字段无读写入口','已知需求缺口'),
        ('TC-ESCENE-012','采购金额汇总','多步场景，系统测试轮'),
        ('TC-USER-007','删除有关联用户','需专用关联数据，系统测试轮'),
        ('TC-USER-008','admin 删除自己','高风险，需专库环境'),
        ('TC-ROLE-001','角色+授权事务一致性','注入失败场景后补'),
        ('TC-ROLE-003','删角色关联清理','多步场景，系统测试轮'),
        ('TC-CUSTOMS-004','放行回写任务状态','已知缺口，系统测试轮'),
        ('TC-CUSTOMS-008','删有关联报关单','多步场景，系统测试轮'),
        ('TC-TASK-022','完成自动回写车辆闲置','已知缺口：无回写逻辑'),
        ('TC-TASK-023','删有温度记录任务','孤儿数据场景，系统测试轮'),
        ('TC-TASK-024','删运输中任务','随状态机链执行'),
        ('TC-TRACE-014','删任务后溯源孤儿','系统测试轮'),
        ('TC-TRACE-016','温度指向已删任务','系统测试轮'),
        ('TC-VEH-013','删有温度记录车牌','系统测试轮'),
        ('TC-DRV-005','绑定非运输状态车辆','批D 链'),
    ]:
        r.append(row(False, tid, 'IoT/场景', '标注行', title, 'GET', '/stat/all', '', None, None, prio='P1', note=note))
    return r


# ---------------- 批C：P0 场景 ----------------
def batch_c():
    r = []
    t = '/task'
    r.append(row(True,'TC-CHAIN-001a','温控闭环','P0','建闭环测试任务','POST',t+'/add','admin','$.code',200,json_body=PAYLOAD['/task/add'] % dict(tag='闭环测试',status=0),sql_ex='{"TASKID":"select id from transport_task where cargo_type=\'闭环测试\' order by id desc limit 1","TASKNO":"select task_no from transport_task where cargo_type=\'闭环测试\' order by id desc limit 1"}',prio='P0',note='TP-CHAIN-001 步骤1'))
    r.append(row(True,'TC-CHAIN-001b','温控闭环','P0','录越界温度 30°C','POST','/temperature/add','admin','$.code',200,json_body='{"taskId":"{{TASKNO}}","vehiclePlate":"TH-12345","currentTemp":30,"minTemp":2,"maxTemp":8,"location":"批C","remark":"批C"}',sql_ex='{"EXCID":"select id from transport_exception where task_id={{TASKID}} and exception_type=\'温度异常\' order by id desc limit 1"}',prio='P0',note='TP-CHAIN-001 步骤2'))
    r.append(row(True,'TC-CHAIN-001c','温控闭环','P0','异常自动生成且未处理','GET','/exception/list','admin','$.code',200,sql_check="select handle_status from transport_exception where task_id={{TASKID}} and exception_type='温度异常' order by id desc limit 1",sql_expected=0,prio='P0',note='TP-CHAIN-001 步骤3（BUG-15 回归）'))
    r.append(row(True,'TC-CHAIN-001d','温控闭环','P0','处置流转 0→2','PUT','/exception/update','admin','$.code',200,json_body='{"id":{{EXCID}},"handleStatus":2}',prio='P0',note='TP-CHAIN-001 步骤4'))
    r.append(row(True,'TC-CHAIN-001e','温控闭环','P0','看板可达','GET','/stat/dashboard?range=today','admin','$.code',200,prio='P0',note='TP-CHAIN-001 步骤5'))
    r.append(row(True,'TC-CHAIN-002','温控闭环','P0','下界-0.1 触发联动','POST','/temperature/add','admin','$.code',200,json_body='{"taskId":"{{TASKNO}}","vehiclePlate":"TH-12345","currentTemp":1.9,"minTemp":2,"maxTemp":8,"location":"批C","remark":"批C"}',sql_check="select handle_status from transport_exception where task_id={{TASKID}} and exception_type='温度异常' order by id desc limit 1",sql_expected=0,prio='P0',note='TP-CHAIN-002；desc 含温度人工核对'))
    r.append(row(True,'TC-CHAIN-004','温控闭环','P0','边界内值不产生异常','POST','/temperature/add','admin','$.code',200,json_body='{"taskId":"{{TASKNO}}","vehiclePlate":"TH-12345","currentTemp":2,"minTemp":2,"maxTemp":8,"location":"批C","remark":"批C"}',sql_check="select count(*) from transport_exception where task_id={{TASKID}} and exception_type='温度异常' and exception_desc like '%当前 2°C%'",sql_expected=0,prio='P0',note='TP-CHAIN-004：边界内值未产生新异常（按描述精确匹配）'))
    r.append(row(True,'TC-CHAIN-008','温控闭环','P0','viewer 全链路写被拦','POST','/temperature/add','viewer','$.code',403,json_body='{"taskId":"{{TASKNO}}","vehiclePlate":"TH-12345","currentTemp":30,"minTemp":2,"maxTemp":8}',prio='P0',note='TP-CHAIN-008'))
    r.append(row(True,'TC-TASK-001','运输任务','P0','全字段建任务 join 回填','POST',t+'/add','admin','$.code',200,json_body=PAYLOAD['/task/add'] % dict(tag='P0主链',status=0),sql_check="select driver_id from transport_task where cargo_type='P0主链' order by id desc limit 1",sql_expected=1,prio='P0',note='TP-TASK-001（BUG-01 回归）'))
    r.append(row(True,'TC-TASK-009','运输任务','P0','routeId 不存在应 400','POST',t+'/add','admin','$.code',400,json_body='{"routeId":999999,"vehicleId":1,"driverId":1,"cargoType":"批C","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00"}',prio='P0',note='TP-TASK-009'))
    r.append(row(True,'TC-TASK-010','运输任务','P0','vehicleId 不存在应 400','POST',t+'/add','admin','$.code',400,json_body='{"routeId":1,"vehicleId":999999,"driverId":1,"cargoType":"批C","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00"}',prio='P0',note='TP-TASK-010'))
    r.append(row(True,'TC-TASK-011','运输任务','P0','driverId 不存在应 400','POST',t+'/add','admin','$.code',400,json_body='{"routeId":1,"vehicleId":1,"driverId":999999,"cargoType":"批C","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00"}',prio='P0',note='TP-TASK-011'))
    r.append(row(True,'TC-TASK-012','运输任务','P0','缺三外键应 400','POST',t+'/add','admin','$.code',400,json_body='{"cargoType":"批C","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00"}',prio='P0',note='TP-TASK-012'))
    r.append(row(True,'TC-TASK-015','运输任务','P0','0→1 待出发→运输中','PUT',t+'/update','admin','$.code',200,json_body='{"id":{{TASKID}},"routeId":1,"vehicleId":1,"driverId":1,"cargoType":"闭环测试","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":1}',prio='P0',note='TP-TASK-015'))
    r.append(row(True,'TC-TASK-016','运输任务','P0','1→2 完成并写完成时间','PUT',t+'/update','admin','$.code',200,json_body='{"id":{{TASKID}},"routeId":1,"vehicleId":1,"driverId":1,"cargoType":"闭环测试","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":2}',sql_check="select actual_end_time is not null from transport_task where id={{TASKID}}",sql_expected=1,prio='P0',note='TP-TASK-016'))
    r.append(row(True,'TC-TASK-018','运输任务','P0','2→0 非法流转应拒','PUT',t+'/update','admin','$.code',400,json_body='{"id":{{TASKID}},"routeId":1,"vehicleId":1,"driverId":1,"cargoType":"闭环测试","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":0}',prio='P0',note='TP-TASK-018（BUG-16 回归）'))
    r.append(row(True,'TC-TASK-019','运输任务','P0','2→3 终态互跳应拒','PUT',t+'/update','admin','$.code',400,json_body='{"id":{{TASKID}},"routeId":1,"vehicleId":1,"driverId":1,"cargoType":"闭环测试","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":3}',prio='P0',note='TP-TASK-019'))
    for tid, tempv, exp_status in [('TC-TEMP-015','2',1),('TC-TEMP-016','8',1),('TC-TEMP-017','1.9',0),('TC-TEMP-018','8.1',0)]:
        r.append(row(True,tid,'温度采集','P0边界','边界值 %s 判定' % tempv,'POST','/temperature/add','admin','$.code',200,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":%s,"minTemp":2,"maxTemp":8,"location":"批C","remark":"批C边界"}' % tempv,sql_check="select status from temperature where remark='批C边界' order by id desc limit 1",sql_expected=exp_status,prio='P0',note='TP-%s' % tid[3:]))
    r.append(row(True,'TC-TEMP-014','温度采集','P0越权','viewer 写温度应拒','POST','/temperature/add','viewer','$.code',403,json_body='{"taskId":"TK-20260520-001","vehiclePlate":"TH-12345","currentTemp":4,"minTemp":2,"maxTemp":8}',prio='P0',note='TP-TEMP-014'))
    r.append(row(True,'TC-USER-005','用户管理','P0越权','viewer 自我提权应拒','PUT','/user/update','viewer','$.code',403,json_body='{"id":3,"roleId":1,"realName":"李查看"}',prio='P0',note='TP-USER-005'))
    r.append(row(True,'TC-TRACE-001','物流溯源','P0','按 taskNo 查轨迹','GET','/trace/query?taskNo=TK-20260520-001','admin','$.code',200,prio='P0',note='TP-TRACE-001'))
    r.append(row(True,'TC-TRACE-005','物流溯源','P0','轨迹与温度表一致性','GET','/trace/query?taskNo=TK-20260520-001','admin','$.code',200,prio='P0',note='TP-TRACE-005；条数一致性人工核对'))
    r.append(row(True,'TC-ESCENE-006','端到端协同','P0','建占用车辆','POST','/vehicle/add','admin','$.code',200,json_body=PAYLOAD['/vehicle/add'] % dict(plate='TH-ESC{{RUN_ID}}',driverId='None'),sql_ex='{"VID":"select id from vehicle where plate_no=\'TH-ESC{{RUN_ID}}\'"}',prio='P0',note='TP-ESCENE-006 步骤1'))
    r.append(row(True,'TC-ESCENE-006b','端到端协同','P0','用该车建任务','POST',t+'/add','admin','$.code',200,json_body='{"routeId":1,"vehicleId":{{VID}},"driverId":1,"cargoType":"批C车辆占用","requireTemp":4,"planStartTime":"2026-12-01T00:00:00","planEndTime":"2026-12-02T00:00:00","taskStatus":0}',prio='P0',note='TP-ESCENE-006 步骤2'))
    r.append(row(True,'TC-ESCENE-006c','端到端协同','P0','删除占用车辆应 400','DELETE','/vehicle/{{VID}}','admin','$.code',400,prio='P0',note='TP-ESCENE-006 步骤3'))
    r.append(row(True,'TC-ESCENE-009','端到端协同','P0','跨页数据一致(列表可达)','GET',t+'/list','admin','$.code',200,prio='P0',note='TP-ESCENE-009；join 字段人工核对'))
    r.append(row(True,'TC-ESCENE-003','端到端协同','P0','viewer 只读旅程','GET',t+'/list','viewer','$.code',200,prio='P0',note='TP-ESCENE-003'))
    r.append(row(True,'TC-BIND-003','绑定一致性','P0','绑定已占用车牌应拒','POST','/driver/add','admin','$.code',400,json_body=PAYLOAD['/driver/add'] % dict(name='批测占用司机',lic='BATCH-003_{{RUN_ID}}',plate='云E11111',n=1),prio='P0',note='TP-BIND-003'))
    r.append(row(True,'TC-BIND-004','绑定一致性','P0','车辆绑定已占用司机应拒','POST','/vehicle/add','admin','$.code',400,json_body=PAYLOAD['/vehicle/add'] % dict(plate='TH-BIND04',driverId=1),prio='P0',note='TP-BIND-004'))
    r.append(row(True,'TC-BIND-010','绑定一致性','P0','绑定在途车辆应拒','POST','/driver/add','admin','$.code',400,json_body=PAYLOAD['/driver/add'] % dict(name='批测状态司机',lic='BATCH-010_{{RUN_ID}}',plate='TH-88888',n=2),prio='P0',note='TP-BIND-010（TH-88888 在途）'))
    return r


# ---------------- 批D：全量 API ----------------
def batch_d():
    r = []
    r.append(row(True,'TC-GOODS-001','货物管理','CRUD链','新增货物','POST','/goods/add','admin','$.code',200,json_body=PAYLOAD['/goods/add'] % dict(code='BATCH-G001_{{RUN_ID}}',name='批测货物'),sql_ex='{"DID":"select id from goods where goods_no=\'BATCH-G001_{{RUN_ID}}\'"}',prio='P2',note='TP-GOODS-001'))
    r.append(row(True,'TC-GOODS-002','货物管理','CRUD链','goodsNo 重复应拒','POST','/goods/add','admin','$.code',400,json_body=PAYLOAD['/goods/add'] % dict(code='BATCH-G001_{{RUN_ID}}',name='批测货物2'),prio='P1',note='TP-GOODS-002'))
    r.append(row(True,'TC-GOODS-003','货物管理','CRUD链','修改货物(唯一性排除自身)','PUT','/goods/update','admin','$.code',200,json_body='{"id":{{DID}},"goodsNo":"BATCH-G001_{{RUN_ID}}","goodsName":"批测货物V2","goodsCategory":"冷冻","supplierId":1,"standardTemp":4,"shelfLife":7,"unit":"吨","price":101,"status":1}',prio='P2',note='TP-GOODS-003'))
    r.append(row(True,'TC-GOODS-006','货物管理','CRUD链','货物详情','GET','/goods/{{DID}}','admin','$.code',200,prio='P2',note='TP-GOODS-006'))
    r.append(row(True,'TC-GOODS-008','货物管理','越权','viewer 写货物应拒','POST','/goods/add','viewer','$.code',403,json_body=PAYLOAD['/goods/add'] % dict(code='BATCH-GX',name='x'),prio='P1',note='TP-GOODS-008'))
    r.append(row(True,'TC-SUP-001','供应商管理','CRUD链','新增供应商','POST','/supplier/add','admin','$.code',200,json_body=PAYLOAD['/supplier/add'] % dict(name='批测供应商_{{RUN_ID}}'),sql_ex='{"SID":"select id from supplier where supplier_name=\'批测供应商_{{RUN_ID}}\'"}',prio='P2',note='TP-SUP-001'))
    r.append(row(True,'TC-SUP-002','供应商管理','CRUD链','重复名称行为','POST','/supplier/add','admin','$.code',400,json_body=PAYLOAD['/supplier/add'] % dict(name='批测供应商_{{RUN_ID}}'),prio='P2',note='BUG-41 修复验证：重名应拒'))
    r.append(row(True,'TC-WH-001','仓储管理','CRUD链','新增仓库','POST','/warehouse/add','admin','$.code',200,json_body=PAYLOAD['/warehouse/add'] % dict(name='批测仓库001'),sql_ex='{"WID":"select id from warehouse where warehouse_name=\'批测仓库001\'"}',prio='P2',note='TP-WH-001'))
    r.append(row(True,'TC-WH-006','仓储管理','越权','viewer 写仓库应拒','POST','/warehouse/add','viewer','$.code',403,json_body=PAYLOAD['/warehouse/add'] % dict(name='批测仓库X'),prio='P1',note='TP-WH-006'))
    r.append(row(True,'TC-ROUTE-001','运输路线','CRUD链','新增路线','POST','/route/add','admin','$.code',200,json_body=PAYLOAD['/route/add'] % dict(name='批测路线001'),sql_ex='{"RID":"select id from transport_route where route_name=\'批测路线001\'"}',prio='P2',note='TP-ROUTE-001'))
    r.append(row(True,'TC-ROUTE-006','运输路线','越权','viewer 写路线应拒','POST','/route/add','viewer','$.code',403,json_body=PAYLOAD['/route/add'] % dict(name='批测路线X'),prio='P1',note='TP-ROUTE-006'))
    r.append(row(True,'TC-NODE-001','物流节点','CRUD链','新增节点','POST','/logisticsNode/add','admin','$.code',200,json_body=PAYLOAD['/logisticsNode/add'] % dict(code='BATCH-N01_{{RUN_ID}}',name='批测节点001'),prio='P2',note='TP-NODE-001'))
    r.append(row(True,'TC-NODE-004','物流节点','越权','viewer 写节点应拒','POST','/logisticsNode/add','viewer','$.code',403,json_body=PAYLOAD['/logisticsNode/add'] % dict(code='BATCH-NX',name='x'),prio='P1',note='TP-NODE-004'))
    r.append(row(True,'TC-PO-001','采购订单','CRUD链','新增采购单','POST','/purchase/add','admin','$.code',200,json_body=PAYLOAD['/purchase/add'] % dict(code='BATCH-PO-001_{{RUN_ID}}'),prio='P2',note='TP-PO-001'))
    r.append(row(True,'TC-PO-008','采购订单','CRUD链','缺必填应拒','POST','/purchase/add','admin','$.code',400,json_body='{"supplierId":1}',prio='P2',note='⚠️行为确认'))
    r.append(row(True,'TC-PO-009','采购订单','CRUD链','明细数量为0行为','POST','/item/add','admin','$.code',400,json_body='{"orderNo":"BATCH-PO-001_{{RUN_ID}}","goodsId":1,"goodsNum":0,"unitPrice":10,"subtotal":0}',prio='P2',note='⚠️行为确认'))
    r.append(row(True,'TC-ITEM-001','采购明细','CRUD链','新增明细','POST','/item/add','admin','$.code',200,json_body=PAYLOAD['/item/add'] % dict(code='BATCH-PO-001_{{RUN_ID}}'),prio='P2',note='TP-ITEM-001'))
    r.append(row(True,'TC-CUSTOMS-001','报关管理','CRUD链','新增报关单(单号自动生成)','POST','/customs/add','admin','$.code',200,json_body=PAYLOAD['/customs/add'] % dict(code='BATCH-PO-001_{{RUN_ID}}',name='批测报关货'),sql_check="select declaration_no like 'CN-%' from customs_declaration where order_no='BATCH-PO-001_{{RUN_ID}}' limit 1",sql_expected=1,prio='P2',note='TP-CUSTOMS-001'))
    r.append(row(True,'TC-DRV-010','司机管理','查询','分页+三条件过滤','GET','/driver/list?pageNum=1&pageSize=2&keyword=王&status=active&licenseType=B2','admin','$.code',200,prio='P2',note='TP-DRV-010'))
    r.append(row(True,'TC-PG-001','分页契约','边界','分页边界 pageNum=0','GET','/driver/list?pageNum=0&pageSize=0','admin','$.code',200,prio='P2',note='⚠️行为确认：不 500'))
    r.append(row(True,'TC-PG-003','分页契约','契约','非法 JSON body','POST','/task/add','admin','$.code',400,json_body='raw:{"routeId":1,broken',prio='P2',note='⚠️行为确认：全局兜底'))
    r.append(row(True,'TC-PG-004','分页契约','契约','GET 打 POST 端点','GET','/task/add','admin','$.code',400,prio='P2',note='⚠️行为确认：405 或统一错误体'))
    r.append(row(True,'TC-DRV-015','司机管理','查询','checkLicenseNoExists','GET','/driver/checkLicenseNoExists?licenseNo=B2-2026001&id=1','admin','$.code',200,prio='P2',note='TP-DRV-015；分支值人工核对'))
    r.append(row(True,'TC-TEMP-002','温度采集','查询','按 taskId 过滤','GET','/temperature/list?taskId=TK-20260520-001','admin','$.code',200,prio='P2',note='TP-TEMP-002'))
    r.append(row(True,'TC-TEMP-003','温度采集','查询','按 status 过滤','GET','/temperature/list?status=0','admin','$.code',200,prio='P2',note='TP-TEMP-003'))
    r.append(row(True,'TC-TEMP-004','温度采集','查询','按车牌过滤','GET','/temperature/list?vehiclePlate=TH-12345','admin','$.code',200,prio='P2',note='TP-TEMP-004'))
    r.append(row(True,'TC-TEMP-006','温度采集','查询','getById 详情','GET','/temperature/1','admin','$.code',200,prio='P2',note='TP-TEMP-006'))
    r.append(row(True,'TC-TEMP-029','温度采集','查询','组合查询优先级','GET','/temperature/list?taskId=TK-20260520-001&status=0','admin','$.code',200,prio='P1',note='⚠️行为确认：if-else 串联非 AND——疑似设计缺陷'))
    r.append(row(True,'TC-EXC-002','运输异常','查询','异常列表','GET','/exception/list','admin','$.code',200,prio='P2',note='TP-EXC-002'))
    r.append(row(True,'TC-EXC-003','运输异常','查询','按任务查异常','GET','/exception/task/1','admin','$.code',200,prio='P2',note='TP-EXC-003'))
    r.append(row(True,'TC-MON-001','运输监控','查询','监控列表','GET','/monitor/list','admin','$.code',200,prio='P2',note='TP-MON-001'))
    r.append(row(True,'TC-MON-002','运输监控','查询','按任务查监控','GET','/monitor/task/1','admin','$.code',200,prio='P2',note='TP-MON-002'))
    r.append(row(True,'TC-STAT-001','统计看板','数值','statAll 可达','GET','/stat/all','admin','$.code',200,prio='P2',note='TP-STAT-001；数值一致性人工核对'))
    r.append(row(True,'TC-STAT-006','统计看板','数值','orderTrend 结构','GET','/stat/orderTrend','admin','$.code',200,prio='P2',note='TP-STAT-006；等长人工核对'))
    r.append(row(True,'TC-STAT-024','统计看板','数值','dashboard 可达','GET','/stat/dashboard','admin','$.code',200,prio='P2',note='TP-STAT-024'))
    r.append(row(True,'TC-USER-001','用户管理','CRUD链','新增批测用户','POST','/user/add','admin','$.code',200,json_body=PAYLOAD['/user/add'] % dict(uname='batchuser10_{{RUN_ID}}',pwd='Abc12345@'),prio='P2',note='TP-USER-001'))
    r.append(row(True,'TC-USER-002','用户管理','CRUD链','重复用户名应拒','POST','/user/add','admin','$.code',409,json_body=PAYLOAD['/user/add'] % dict(uname='batchuser10_{{RUN_ID}}',pwd='Abc12345@'),prio='P1',note='TP-USER-002'))
    r.append(row(True,'TC-USER-010','用户管理','CRUD链','update 缺 id 应 400','PUT','/user/update','admin','$.code',400,json_body='{"realName":"x"}',prio='P1',note='TP-USER-010（NPE 修复回归）'))
    r.append(row(True,'TC-USER-012','用户管理','越权','viewer 增删改应拒','POST','/user/add','viewer','$.code',403,json_body=PAYLOAD['/user/add'] % dict(uname='batchuserX',pwd='Abc12345@'),prio='P1',note='TP-USER-012'))
    return r


def main():
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in [('批A_权限与会话', batch_a()), ('批B_行为确认', batch_b()),
                       ('批C_P0场景', batch_c()), ('批D_全量API', batch_d())]:
        ws = wb.create_sheet(name)
        ws.append(HEADERS_CN)
        ws.append(KEYS)
        for row_ in rows:
            ws.append(row_)
    wb.save(OUT)
    print('已生成:', OUT)
    for name in wb.sheetnames:
        print(' ', name, load_workbook(OUT)[name].max_row - 2, '条')


if __name__ == '__main__':
    raise SystemExit("已停用：用例事实源是 data/cases/*.yml，不要运行本脚本（会用过期内容覆盖 xlsx）")
