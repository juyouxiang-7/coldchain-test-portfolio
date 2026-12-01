# import pytest
# from config import ENABLE_AI_ANALYSIS
# from selenium import webdriver
# from selenium.webdriver.chrome.options import Options
# from page.backend_login_page import BackendLoginPage
# import threading
# from concurrent.futures import ThreadPoolExecutor, as_completed
# from ai_analyzer import analyze_and_save, generate_markdown
#
# @pytest.fixture(scope="function")
# def get_driver():
#     # Options() 是 Selenium 中 Chrome 的启动参数配置对象
#     opt = Options()
#     opt.add_argument("--start-maximized")
#     # opt.add_argument("--headless")   # CI 环境可开启无头模式
#     driver = webdriver.Chrome(options=opt)
#     driver.implicitly_wait(10)         # 隐式等待，常用搭配
#     yield driver
#     driver.quit()
#
# @pytest.fixture(scope="function")
# def backend_login(get_driver):
#     bc_login_page = BackendLoginPage(get_driver)
#     yield bc_login_page
#
#
# # 用一个全局列表，跨钩子传递失败用例信息
# _ai_failed_cases = []
# def pytest_sessionstart(session):
#     """测试开始时：清空失败列表"""
#     global _ai_failed_cases
#     _ai_failed_cases = []
#
#
# def pytest_runtest_logreport(report):
#     """每个用例跑完时：失败就收集"""
#     if not ENABLE_AI_ANALYSIS:
#         return
#     # 只看"用例执行阶段"的失败（setup/call/teardown 中主要关注 call）
#     if report.when == "call" and report.failed:
#         test_name = report.nodeid   # 例：script/test_login.py::test_login[case_2]
#         failure_text = str(report.longrepr)
#         _ai_failed_cases.append((test_name, failure_text))
#
#
# def pytest_sessionfinish(session, exitstatus):
#     """测试结束时：并发 AI 分析 + 入库 + 生成 Markdown 报告"""
#     if not ENABLE_AI_ANALYSIS:
#         print("\n[AI分析] 已关闭（ENABLE_AI_ANALYSIS=False）")
#         return
#
#     if not _ai_failed_cases:
#         print("\n[AI分析] 本轮无失败用例，跳过")
#         return
#
#
#
#     print(f"\n[AI分析] 本轮失败 {len(_ai_failed_cases)} 个用例，开始并发分析...")
#
#     # 共享缓存 + 锁
#     analysis_cache = {}
#     cache_lock = threading.Lock()
#
#     def worker(idx, test_name, failure_text):
#         """单个用例的处理逻辑，在线程池里跑"""
#         result = analyze_and_save(
#             test_name, failure_text, analysis_cache=analysis_cache,
#             cache_lock=cache_lock,
#         )
#         return idx, test_name, result
#
#     results = []
#     # max_workers=5：最多同时 5 个 AI 请求
#     with ThreadPoolExecutor(max_workers=5) as pool:
#         futures = [
#             pool.submit(worker, idx, name, text)
#             for idx, (name, text) in enumerate(_ai_failed_cases, 1)
#         ]
#
#         for fut in as_completed(futures):
#             idx, test_name, result = fut.result()
#             if result:
#                 print(f"  ✓ [{idx}] {test_name} → {result.get('summary', '')}")
#                 result["test_name"] = test_name
#                 results.append(result)
#             else:
#                 print(f"  ✗ [{idx}] {test_name} 分析失败")
#
#     # 生成 Markdown 报告
#     if results:
#         try:
#             report_path = generate_markdown(results)
#             print(f"\n[AI分析] 报告已生成：{report_path}")
#         except Exception as e:
#             print(f"\n[AI分析] 生成报告失败：{e}")
#
#     print(f"[AI分析] 全部完成（共 {len(results)} 条）\n")
