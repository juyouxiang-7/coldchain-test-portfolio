# -*- coding: utf-8 -*-
"""MySQL 环境守卫：识别 3306 上到底是哪个实例，防止误连旧库

典型场景：本机同时装了三套 MySQL，默认端口都是 3306——真库、MariaDB 旧库、
其他工具自带的 MySQL。连错了站点会全链路 500，而且测试结论全部作废。

用法：
  python _自动化/env/mysql_env.py status   # 体检：谁占了 3306、schema 是否齐全
  python _自动化/env/mysql_env.py start    # 用 my.ini 拉起真库并等待就绪
  python _自动化/env/mysql_env.py stop     # 停掉 3306 上的 mysqld（仅当它是真库时才停）

需要配置（start/stop 用）：
  MYSQL_HOME     真库安装目录，含 bin/mysqld.exe 与 my.ini
  MYSQL_DATADIR  可选，真库 datadir 的绝对路径；不配则跳过 datadir 比对

退出码：0 真库正常；2 3306 空；3 3306 被别的实例占用（危险）
"""
import os
import socket
import subprocess
import sys
import time

import pymysql

REAL_HOME = os.getenv('MYSQL_HOME', '')
REAL_BIN = os.path.join(REAL_HOME, 'bin', 'mysqld.exe')
REAL_INI = os.path.join(REAL_HOME, 'my.ini')
REAL_DATADIR = os.getenv('MYSQL_DATADIR', '')   # 不配则不比对 datadir
# 数据库配置统一从环境变量读取（公开版已脱敏；见 _自动化/README.md）
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'lib'))
from _dbconfig import DB
DB_CFG = DB
REQUIRED_TABLES = ['customer', 'driver_message', 'purchase_order', 'transport_task']


def port_open(port=3306, host='127.0.0.1'):
    s = socket.socket()
    s.settimeout(2)
    try:
        s.connect((host, port))
        return True
    except Exception:
        return False
    finally:
        s.close()


def probe():
    """连 3306 取版本/datadir/关键表，失败返回 None"""
    try:
        conn = pymysql.connect(**DB)
    except Exception as e:
        return {'error': str(e)}
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute('select version() v, @@port p, @@datadir d')
            row = cur.fetchone()
            cur.execute("select table_name t from information_schema.tables "
                        "where table_schema='transport_db'")
            tables = {x['t'] for x in cur.fetchall()}
            row['tables'] = tables
            return row
    finally:
        conn.close()


def status():
    if not port_open(3306):
        print('[空] 3306 无监听 —— 真库未启动')
        print('     启动: python _自动化/env/mysql_env.py start')
        return 2

    info = probe()
    if not info or 'error' in info:
        print('[未知] 3306 有监听但无法用 root/<DB_PASSWORD> 登录: %s' % (info or {}).get('error'))
        print('       极可能不是真库（MariaDB 旧库/禅道库/其他实例），先查进程: netstat -ano | findstr :3306')
        return 3

    datadir_ok = (not REAL_DATADIR) or (
        str(info['d']).rstrip('\\').lower() == REAL_DATADIR.rstrip('\\').lower())
    missing = [t for t in REQUIRED_TABLES if t not in info['tables']]

    print('版本     : %s' % info['v'])
    print('端口     : %s' % info['p'])
    print('datadir  : %s' % info['d'])
    print('库表数量 : %s' % len(info['tables']))

    if datadir_ok and not missing:
        print('[OK] 3306 = 真库 MySQL8，schema 完整，可以跑应用')
        return 0

    print('[危险] 3306 不是真库：')
    if not datadir_ok:
        print('       datadir 期望 %s' % REAL_DATADIR)
    if missing:
        print('       缺少关键表: %s' % ', '.join(missing))
    print('       这个实例是旧库（MariaDB/禅道），应用连上会导致登录全部 500。')
    print('       处理: 停掉它，再用 python _自动化/env/mysql_env.py start')
    return 3


def start():
    if port_open(3306):
        print('3306 已被占用，先确认是谁：')
        return status()
    if not os.path.exists(REAL_BIN):
        print('找不到 %s' % REAL_BIN)
        return 1
    log = os.path.join(REAL_HOME, 'mysqld_console.log')
    print('启动真库: %s' % REAL_INI)
    # 注意：从短命 shell 里拉起可能随父进程退出被杀，长会话请用后台任务方式启动
    with open(log, 'wb') as f:
        subprocess.Popen([REAL_BIN, '--defaults-file=' + REAL_INI],
                         stdout=f, stderr=subprocess.STDOUT)
    for _ in range(30):
        time.sleep(1)
        if port_open(3306):
            return status()
    print('30s 内未监听 3306，看日志: %s' % log)
    return 1


def stop():
    if not port_open(3306):
        print('3306 没在跑，无需停止')
        return 0
    rc = status()
    if rc != 0:
        print('3306 上不是真库，未自动停止。请人工确认进程后处理。')
        return rc
    pids = subprocess.run(['netstat', '-ano'], capture_output=True, text=True,
                          encoding='utf-8', errors='ignore').stdout.splitlines()
    pid = None
    for line in pids:
        if line.strip().startswith('TCP') and line.split()[-2].endswith(':3306') \
                and line.split()[-1].isdigit() and line.split()[3] == 'LISTENING':
            pid = line.split()[-1]
            break
    if not pid:
        print('未找到监听 3306 的 PID')
        return 1
    subprocess.run(['taskkill', '/PID', pid, '/F'], capture_output=True)
    print('已停止真库 PID=%s' % pid)
    return 0


if __name__ == '__main__':
    action = sys.argv[1] if len(sys.argv) > 1 else 'status'
    fn = {'status': status, 'start': start, 'stop': stop}.get(action)
    if not fn:
        print(__doc__)
        sys.exit(1)
    sys.exit(fn())
