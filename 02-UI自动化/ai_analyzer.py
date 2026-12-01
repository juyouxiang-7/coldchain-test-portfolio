# # ai_analyzer.py
# # -*- coding: utf-8 -*-
# """
# AI 失败日志分析器
# - extract_error_blocks : 从 pytest 失败信息中抽取报错块
# - analyze_block        : 调用 DeepSeek 分析一个报错块，返回结构化字典
# """
#
# import re
# import json
# import threading
#
# from openai import OpenAI
# from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL
# from tools import Tools
# from datetime import datetime
# from pathlib import Path
# from config import AI_REPORT_PATH
# import hashlib
#
# # ========== DeepSeek 客户端 ==========
# _client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)
#
#
# # ========== System Prompt ==========
# SYSTEM_PROMPT = """你是一位资深的后端测试与运维专家，负责分析冷链运输后台系统的 pytest 自动化失败日志。
#
# 请**只返回一个 JSON 对象**，不要 Markdown 代码块标记，不要任何解释文字。
#
# JSON 字段固定如下：
# {
#   "summary": "一句话故障摘要（20字以内）",
#   "root_cause": "根本原因分析，结合堆栈和业务逻辑",
#   "troubleshooting": ["排查步骤1", "排查步骤2", "排查步骤3"],
#   "fix_suggestion": "代码或配置层面的具体修复方向",
#   "confidence": "高/中/低",
#   "confidence_reason": "给出这个置信度的理由"
# }
#
# 分析时请重点关注：
# - 堆栈中最深一层的异常类型和位置
# - 是否是网络、数据库、MQ、缓存、第三方接口问题
# - 是否是业务状态冲突（订单/运单/温控/库存）
# """
#
#
# # ========== 正则 & 常量 ==========
# PYTEST_ERROR_LINE = re.compile(r"^E\s{3,}")
# PYTEST_SECTION_LINE = re.compile(r"^_+\s.*\s_+$")
# MAX_LINES_PER_BLOCK = 40
# MAX_CHARS_PER_BLOCK = 4000
#
#
# # ========== 功能 1：抽取报错块 ==========
# def extract_error_blocks(failure_text: str) -> list[str]:
#     """从 pytest 失败信息中抽取报错块"""
#     if not failure_text or not failure_text.strip():
#         return []
#
#     lines = failure_text.splitlines()
#     blocks = []
#     used = set()
#
#     for i, line in enumerate(lines):
#         if not PYTEST_ERROR_LINE.match(line):
#             continue
#
#         # 向上找边界
#         start = i
#         for j in range(i, -1, -1):
#             if PYTEST_SECTION_LINE.match(lines[j]):
#                 start = j
#                 break
#
#         # 向下找边界
#         end = len(lines)
#         for j in range(i + 1, len(lines)):
#             if PYTEST_SECTION_LINE.match(lines[j]):
#                 end = j
#                 break
#
#         # 去重
#         if any(k in used for k in range(start, end)):
#             continue
#         used.update(range(start, end))
#
#         # 截断
#         block_lines = lines[start:end]
#         if len(block_lines) > MAX_LINES_PER_BLOCK:
#             block_lines = block_lines[-MAX_LINES_PER_BLOCK:]
#
#         block = "\n".join(block_lines).strip()
#         if len(block) > MAX_CHARS_PER_BLOCK:
#             block = block[-MAX_CHARS_PER_BLOCK:]
#
#         blocks.append(block)
#
#     if not blocks:
#         text = failure_text.strip()
#         blocks.append(text[-MAX_CHARS_PER_BLOCK:])
#
#     return blocks
#
# # ========== 优化 1：本轮内去重 ==========
# def block_fingerprint(block: str) -> str:
#     """
#     对报错块计算指纹，用于去重。
#     只看「异常类型 + 异常消息」，忽略文件路径、行号、变量值等易变内容。
#     """
#     # 匹配 pytest 的报错行，例如：
#     #   E       AssertionError: 故意失败：1 不等于 2
#     #   E       pymysql.err.OperationalError: (2003, "Can't connect...")
#     #   E       selenium.common.exceptions.TimeoutException: Message: ...
#     pattern = re.compile(r"^E\s+(?P<exc>[\w\.]+(?:Error|Exception|Warning)):\s*(?P<msg>.*)")
#
#     exc_type = ""
#     exc_msg = ""
#     for line in block.splitlines():
#         m = pattern.match(line)
#         if m:
#             exc_type = m.group("exc")
#             exc_msg = m.group("msg").strip()
#             break  # 取第一个匹配到的即可
#
#     # 没匹配到任何异常行 → 兜底用整块
#     if not exc_type and not exc_msg:
#         normalized = re.sub(r"\s+", " ", block).strip()
#         return hashlib.md5(normalized.encode("utf-8")).hexdigest()
#
#     key = f"{exc_type}::{exc_msg}"
#     return hashlib.md5(key.encode("utf-8")).hexdigest()
#
# # ========== 功能 2：解析 AI 返回的 JSON ==========
# def parse_llm_json(content: str) -> dict:
#     """解析大模型返回的 JSON 字符串（兼容 ```json 包裹）"""
#     content = (content or "").strip()
#
#     if content.startswith("```"):
#         content = re.sub(r"^```[a-zA-Z]*\s*", "", content)
#         content = re.sub(r"\s*```$", "", content)
#
#     try:
#         return json.loads(content)
#     except json.JSONDecodeError as e:
#         return {
#             "summary": "解析失败",
#             "root_cause": content[:500],
#             "troubleshooting": [],
#             "fix_suggestion": "",
#             "confidence": "低",
#             "confidence_reason": f"JSON解析失败: {e}",
#         }
#
# # ========== 功能 3：调 DeepSeek 分析一个报错块 ==========
# def analyze_block(test_name: str, block: str) -> dict:
#     """调用 DeepSeek 分析报错块，返回结构化字典"""
#     user_prompt = f"""用例名：{test_name}
#
# 下面是 pytest 的失败日志片段：
# {block}
#
# 请分析并按要求返回 JSON。
# """
#     resp = _client.chat.completions.create(
#         model=LLM_MODEL,
#         messages=[
#             {"role": "system", "content": SYSTEM_PROMPT},
#             {"role": "user", "content": user_prompt},
#         ],
#         temperature=0.2,
#         max_tokens=1200,
#         response_format={"type": "json_object"},
#     )
#     content = resp.choices[0].message.content
#     return parse_llm_json(content)
#
# def save_to_mysql(test_name: str, analysis: dict, raw_block: str) -> int:
#     """
#     把 AI 分析结果写入 MySQL 的 failure_analysis 表。
#     :param test_name: 用例名
#     :param analysis: AI 返回的分析字典
#     :param raw_block: 原始报错块
#     :return: 影响行数
#     """
#     sql = """
#         INSERT INTO failure_analysis
#         (test_name, summary, root_cause, troubleshooting,
#          fix_suggestion, confidence, confidence_reason, raw_log)
#         VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
#     """
#     params = (
#         test_name,
#         analysis.get("summary", ""),
#         analysis.get("root_cause", ""),
#         json.dumps(analysis.get("troubleshooting", []), ensure_ascii=False),
#         analysis.get("fix_suggestion", ""),
#         analysis.get("confidence", ""),
#         analysis.get("confidence_reason", ""),
#         raw_block[:6000],   # 原始日志截断，防止超大
#     )
#     return Tools.execute(sql, params)
#
# # ========== 给 conftest.py 用的：批量分析 ==========
# def analyze_and_save(test_name: str, failure_text: str,
#                      analysis_cache: dict = None,
#                      cache_lock: threading.Lock = None) -> dict | None:
#     """
#     一个失败用例的完整处理流程：抽取 → AI分析 → 入库
#     :param test_name: 用例名
#     :param failure_text: pytest 失败信息
#     :param analysis_cache: 去重缓存 {指纹: analysis_dict}
#     :param cache_lock: 保护缓存的锁（并发场景必需）
#     :return: 分析结果字典；失败返回 None
#     """
#     try:
#         blocks = extract_error_blocks(failure_text)
#         if not blocks:
#             return None
#
#         block = blocks[0]
#         fp = block_fingerprint(block)
#
#         # 先无锁查一次缓存（快速命中）
#         if analysis_cache is not None and fp in analysis_cache:
#             analysis = analysis_cache[fp]
#             save_to_mysql(test_name, analysis, block)
#             print(f"     ⚡ 复用（指纹 {fp[:8]}）")
#             return analysis
#
#         # 未命中 → 调 AI
#         analysis = analyze_block(test_name, block)
#         save_to_mysql(test_name, analysis, block)
#
#         # 写回缓存（加锁，防并发写冲突）
#         if analysis_cache is not None:
#             if cache_lock:
#                 with cache_lock:
#                     analysis_cache[fp] = analysis
#             else:
#                 analysis_cache[fp] = analysis
#
#         return analysis
#     except Exception as e:
#         print(f"[AI分析异常] {test_name}: {e}")
#         return None
#
#
# # ========== 生成 Markdown 报告 ==========
# def generate_markdown(results: list[dict], output_dir: str = None) -> str:
#     """
#     根据分析结果列表，生成 Markdown 报告文件。
#     :param results: [{test_name, summary, root_cause, troubleshooting,
#                      fix_suggestion, confidence, confidence_reason}, ...]
#     :param output_dir: 输出目录（默认用 config 里的 AI_REPORT_PATH）
#     :return: 报告文件路径
#     """
#     if output_dir is None:
#         output_dir = AI_REPORT_PATH
#
#     Path(output_dir).mkdir(parents=True, exist_ok=True)
#
#     now = datetime.now()
#     filename = f"ai_report_{now.strftime('%Y%m%d_%H%M%S')}.md"
#     filepath = Path(output_dir) / filename
#
#     lines = []
#     lines.append("# 冷链后台自动化失败分析报告\n")
#     lines.append(f"- 生成时间：{now.strftime('%Y-%m-%d %H:%M:%S')}")
#     lines.append(f"- 失败用例数：{len(results)}\n")
#     lines.append("---\n")
#
#     for idx, r in enumerate(results, 1):
#         lines.append(f"## {idx}. {r.get('test_name', '')}\n")
#         lines.append(f"**摘要**：{r.get('summary', '')}")
#         lines.append(f"**置信度**：{r.get('confidence', '')} — {r.get('confidence_reason', '')}\n")
#
#         lines.append("### 根本原因")
#         lines.append(r.get("root_cause", "") + "\n")
#
#         lines.append("### 排查建议")
#         ts = r.get("troubleshooting", [])
#         if ts:
#             for i, step in enumerate(ts, 1):
#                 lines.append(f"{i}. {step}")
#         else:
#             lines.append("（无）")
#         lines.append("")
#
#         lines.append("### 修复建议")
#         lines.append(r.get("fix_suggestion", "") + "\n")
#
#         lines.append("---\n")
#
#     filepath.write_text("\n".join(lines), encoding="utf-8")
#     return str(filepath)
#
#
# # ========== 自测区 ==========
# if __name__ == "__main__":
#     fake_failure = """
# ___________________________ test_login[case_2] ___________________________
#
# get_driver = <selenium.webdriver.chrome.webdriver.WebDriver object>
# username = 'admin', password = '<wrong>', code = '1234', expected = 'success'
#
#     def test_login(username, password, code, expected, get_driver):
#         driver = get_driver
#         driver.get(BACKEND_BASE_URL)
#         driver.find_element(By.ID, "username").send_keys(username)
# >       assert "登录成功" in driver.page_source
# E       AssertionError: assert '登录成功' in '<html>...登录失败...</html>'
#
# script/test_login.py:25: AssertionError
# ___________________________ test_order_create[case_1] ___________________________
#
# get_driver = <selenium.webdriver.chrome.webdriver.WebDriver object>
#
#     def test_order_create(get_driver):
#         driver = get_driver
#         driver.get(BACKEND_BASE_URL + "order/create")
# >       order = Tools.query_one("SELECT * FROM orders WHERE order_no='ORD123'")
# E       pymysql.err.OperationalError: (2003, "Can't connect to MySQL server on '127.0.0.1' ([WinError 10061] 由于目标计算机积极拒绝，无法连接。)")
#
# script/test_order.py:18: OperationalError
# """
#
#     # 1. 抽取报错块
#     result = extract_error_blocks(fake_failure)
#     print(f"共抽取到 {len(result)} 个报错块\n")
#     for idx, block in enumerate(result, 1):
#         print(f"========== 报错块 {idx} ==========")
#         print(block)
#         print()
#
#     # 2. 调用 DeepSeek 分析第 1 个块
#     print("========== 调用 DeepSeek 分析第 1 个块 ==========")
#     analysis = analyze_block("test_login[case_2]", result[0])
#     print(json.dumps(analysis, ensure_ascii=False, indent=2))
#
#     # 3. 写入 MySQL
#     print("\n========== 写入 MySQL ==========")
#     rows = save_to_mysql("test_login[case_2]", analysis, result[0])
#     print(f"写入成功，影响行数：{rows}")