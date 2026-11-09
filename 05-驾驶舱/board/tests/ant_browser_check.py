# -*- coding: utf-8 -*-
"""在with_server管理的本地Vite服务上依次执行新前端浏览器验收。"""
import subprocess
import sys
from pathlib import Path


tests = Path(__file__).resolve().parent
for name in ['ant_frontend_browser_check.py', 'ant_business_browser_check.py', 'ant_km_browser_check.py',
             'ant_report_ai_browser_check.py', 'ant_permissions_log_browser_check.py', 'ant_auth_browser_check.py']:
    subprocess.run([sys.executable, '-X', 'utf8', str(tests / name)], check=True)
print('All six Ant Design browser suites: PASS', flush=True)
