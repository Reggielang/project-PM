# -*- coding: utf-8 -*-
"""在本次新建的临时MySQL容器内运行事务用例，不使用项目业务库配置。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import uuid

import pymysql


BOARD = Path(__file__).resolve().parents[1]
OUTPUT = BOARD.parents[1] / "output" / "ant-design-frontend" / "mysql"
DATABASES = ("pm_access_test", "pm_roster_test", "pm_finance_test", "pm_it_test",
             "pm_engineering_test", "pm_staff_efficiency_test", "pm_km_test", "pm_ui_test")
LABEL = "codex.task=refactor-frontend-ant-design"


def docker(*args):
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True).stdout.strip()


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    name = "pm-ant-frontend-test-" + uuid.uuid4().hex[:10]
    password = secrets.token_urlsafe(32)
    envfile = (OUTPUT / (name + ".env")).resolve()
    assert envfile.parent == OUTPUT.resolve() and not envfile.exists()
    envfile.write_text("MYSQL_ROOT_PASSWORD=" + password + "\n", encoding="utf-8")
    container_id = None
    try:
        container_id = docker("run", "-d", "--name", name, "--label", LABEL,
                              "--env-file", str(envfile), "-p", "127.0.0.1::3306", "mysql:8.0")
        envfile.unlink()
        info = json.loads(docker("inspect", name))[0]
        assert info["Id"] == container_id
        assert info["Config"]["Labels"].get("codex.task") == "refactor-frontend-ant-design"
        binding = info["NetworkSettings"]["Ports"]["3306/tcp"][0]
        assert binding["HostIp"] == "127.0.0.1"
        port = int(binding["HostPort"])
        for attempt in range(60):
            try:
                connection = pymysql.connect(host="127.0.0.1", port=port, user="root", password=password,
                                             connect_timeout=2, autocommit=True)
                break
            except pymysql.MySQLError:
                if attempt == 59:
                    raise RuntimeError("临时MySQL未能在60次连接检查内就绪") from None
                time.sleep(1)
        with connection, connection.cursor() as cursor:
            for database in DATABASES:
                assert database.startswith("pm_") and database.endswith("_test")
                cursor.execute(f"CREATE DATABASE `{database}` CHARACTER SET utf8mb4")
        environment = dict(os.environ)
        for prefix in ("PM_ACCESS_TEST", "PM_FINANCE_TEST", "PM_ROSTER_TEST"):
            environment.update({prefix + "_HOST": "127.0.0.1", prefix + "_PORT": str(port), prefix + "_PASSWORD": password})
        environment.update({"PM_MYSQL_HOST": "127.0.0.1", "PM_MYSQL_PORT": str(port), "PM_MYSQL_USER": "root", "PM_MYSQL_PASS": password, "PM_MYSQL_DB": "pm_km_test", "PM_KM_TEST_DB": "1"})
        initialization = subprocess.run([sys.executable, "-X", "utf8", "-c", "import config; assert config.MYSQL['host'] == '127.0.0.1' and config.MYSQL['db'] == 'pm_km_test'; from db import engine; engine.ensure_schema()"], cwd=BOARD, env=environment)
        initialization.check_returncode()
        cases = [
                   "tests/test_access_mysql.py", "tests/test_permission_management.py", "tests/test_ant_two_sessions.py", "tests/test_roster_mysql.py",
                   "tests/test_annual_finance_mysql.py::test_monthly_create_rechecks_cutoff_inside_write",
                   "tests/test_annual_finance_mysql.py::test_monthly_create_edit_and_clear_are_atomic_with_recompute",
                   "tests/test_annual_finance_mysql.py::test_project_spend_cannot_be_forged_but_budget_is_editable",
                   "tests/test_annual_finance_mysql.py::test_project_replace_cannot_erase_protected_spending",
                   "tests/test_annual_finance_mysql.py::test_monthly_edit_rejects_covered_legacy_row_and_rolls_back_whole_batch",
                   "tests/test_annual_finance_mysql.py::test_http_rejects_forged_spend_and_covered_month",
                   "tests/test_it_projects_mysql.py", "tests/test_engineering_worklist_mysql.py",
                   "tests/test_staff_efficiency_mysql.py", "tests/test_action_log_search_mysql.py", "tests/test_km_specialty_db.py"]
        command = [sys.executable, "-X", "utf8", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", *(sys.argv[1:] or cases)]
        print("临时MySQL已就绪；仅运行固定隔离库用例。", flush=True)
        result = subprocess.run(command, cwd=BOARD, env=environment)
        if result.returncode:
            raise SystemExit(result.returncode)
    finally:
        if envfile.exists():
            envfile.unlink()
        if container_id:
            info = json.loads(docker("inspect", name))[0]
            assert info["Id"] == container_id
            assert info["Config"]["Labels"].get("codex.task") == "refactor-frontend-ant-design"
            docker("rm", "-f", name)
            print("本次临时MySQL容器已移除。", flush=True)


if __name__ == "__main__":
    main()
