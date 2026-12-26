# -*- coding: utf-8 -*-
g_variable = {}  # 全局变量（jinja2 渲染源：{{变量名}}）

# 每轮执行的唯一标记：使建用户类用例幂等，消除轮次间残留数据干扰
import time as _time
g_variable['RUN_ID'] = str(int(_time.time() * 1000))
