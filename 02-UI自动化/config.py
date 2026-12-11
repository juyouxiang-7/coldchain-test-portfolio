import os

# 项目根路径
BASE_PATH = os.path.dirname(os.path.abspath(__file__))

# 截图保存路径
IMG_PATH = os.path.join(BASE_PATH, "img")
# 测试报告、日志文件存放目录
REPORT_PATH = os.path.join(BASE_PATH, "report")
# 数据目录：UI 用例为代码即用例，未使用参数化数据文件；init_dir() 仍会创建该目录
DATA_PATH = os.path.join(BASE_PATH, "data")

# ========== 运行环境可配置项（全部走环境变量，默认值兜底）==========
# 浏览器类型
BROWSER = os.getenv("BROWSER", "chrome")
# 是否无头模式（CI 上建议 true）
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"

# 等待时间
# 隐式等待置 0：与显式等待混用会导致等待时间翻倍且不可控
IMPLICIT_WAIT = 0
# 显式等待默认超时（秒）
EXPLICIT_WAIT = int(os.getenv("EXPLICIT_WAIT", "10"))

# 被测系统基础URL（测试环境地址）
BASE_URL = os.getenv("BASE_URL", "http://localhost:8084/")
# 不带尾斜杠的版本，供 "BASE + /api/xxx" 这种拼接使用。
# 用例里不要再写死 http://localhost:8084 —— 流水线把服务起在 8085，
# 写死的端口在云端必然连不上（本地恰好是 8084，所以本地永远发现不了）。
BASE = BASE_URL.rstrip("/")

# ========== 登录账号（避免在用例里硬编码）==========
# 演示环境账号，口令与 db/03-基线数据/seed_baseline.sql 中 admin 账号一致。
# 仅演示/测试环境使用；生产环境必须重置（见种子数据文件头的账号说明）。
# 换环境时用环境变量覆盖，不要改这里的默认值。
LOGIN_USERNAME = os.getenv("LOGIN_USERNAME", "admin")
LOGIN_PASSWORD = os.getenv("LOGIN_PASSWORD", "admin123")

# 登录用例统一入口：page.login(*DEMO_LOGIN)，避免口令散落在各个用例里
DEMO_LOGIN = (LOGIN_USERNAME, LOGIN_PASSWORD)


# ========== AI 失败日志分析配置 ==========
# DeepSeek API Key（从环境变量读，不要写死在代码里）
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
# DeepSeek 的接口地址（固定）
LLM_BASE_URL = "https://api.deepseek.com/v1"
# 使用的模型名（固定）
LLM_MODEL = "deepseek-chat"
# AI 失败分析总开关。ai_analyzer.py / conftest_ai.py 当前整文件注释，功能未启用，故置 False。
# 启用步骤：解注释两个文件 -> 配 LLM_API_KEY 环境变量 -> pytest 加 -p conftest_ai -> 改回 True
ENABLE_AI_ANALYSIS = False
# AI 分析结果存放目录（放在 report 下面）
AI_REPORT_PATH = os.path.join(REPORT_PATH, "ai_analysis")

# 自动创建文件夹：项目启动时，不存在目录则自动生成，避免文件保存时报路径不存在异常
def init_dir():
    """创建项目运行所需目录，已存在则跳过"""
    dir_list = [IMG_PATH, REPORT_PATH, DATA_PATH, AI_REPORT_PATH]
    for path in dir_list:
        os.makedirs(path, exist_ok=True)
