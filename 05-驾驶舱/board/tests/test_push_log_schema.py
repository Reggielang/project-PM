# -*- coding: utf-8 -*-
"""在隔离 MySQL 中验证旧推送台账的加列。"""
import os
import uuid

import pymysql
import pytest
from pymysql.cursors import DictCursor

from db import engine
from scripts import push_issue_reminder as push


@pytest.mark.skipif(not os.environ.get("PM_PUSH_LOG_TEST_PORT"), reason="未配置隔离 MySQL")
def test_旧推送台账加列可重复且保留记录与去重(monkeypatch):
    port = int(os.environ["PM_PUSH_LOG_TEST_PORT"])
    password = os.environ["PM_PUSH_LOG_TEST_PASSWORD"]
    database = "pm_push_log_" + uuid.uuid4().hex[:8]

    def connect(db=None):
        return pymysql.connect(host="127.0.0.1", port=port, user="root",
                               password=password, database=db, charset="utf8mb4",
                               cursorclass=DictCursor, autocommit=False)

    admin = connect()
    try:
        with admin.cursor() as cur:
            cur.execute(f"CREATE DATABASE `{database}` CHARACTER SET utf8mb4")
        admin.commit()

        old_schema = next(s for s in engine.SCHEMA_STATEMENTS
                          if "CREATE TABLE IF NOT EXISTS `board_push_log`" in s)
        old_schema = old_schema.replace("      `message_title` TEXT NULL,\n", "")
        old_schema = old_schema.replace("      `message_text` MEDIUMTEXT NULL,\n", "")
        assert "`message_title`" not in old_schema
        assert "`message_text`" not in old_schema

        conn = connect(database)
        try:
            with conn.cursor() as cur:
                cur.execute(old_schema)
                cur.execute(
                    "INSERT INTO `board_push_log`(`week`,`kind`,`user_id`,`row_keys`,`ok`) "
                    "VALUES(%s,%s,%s,%s,1)",
                    ("2026-W41", "issue-reminder", "u1", '["k1"]'),
                )
            conn.commit()
        finally:
            conn.close()

        monkeypatch.setattr(engine, "get_conn", lambda: connect(database))
        engine.ensure_schema()
        engine.ensure_schema()
        title = "项目未更新提醒"
        body = "### 项目提醒\n" + "项目内容\n" * 12000 + "[打开驾驶舱](https://example.test/board)"
        push.record("2026-09", "project-inactivity", "u2", "乙", ["P2"],
                    True, None, title, body)

        conn = connect(database)
        try:
            with conn.cursor() as cur:
                cur.execute("SHOW COLUMNS FROM `board_push_log`")
                columns = {row["Field"]: row for row in cur.fetchall()}
                assert columns["message_title"]["Type"] == "text"
                assert columns["message_text"]["Type"] == "mediumtext"
                assert columns["message_title"]["Null"] == "YES"
                assert columns["message_text"]["Null"] == "YES"
                cur.execute("SELECT `message_title`,`message_text`,`once_key` "
                            "FROM `board_push_log` WHERE `user_id` = 'u1'")
                row = cur.fetchone()
                assert row == {"message_title": None, "message_text": None,
                               "once_key": "2026-W41|issue-reminder|u1"}
                cur.execute("SELECT `message_title`,`message_text` "
                            "FROM `board_push_log` WHERE `user_id` = 'u2'")
                assert cur.fetchone() == {"message_title": title, "message_text": body}
                with pytest.raises(pymysql.err.IntegrityError):
                    cur.execute(
                        "INSERT INTO `board_push_log`(`week`,`kind`,`user_id`,`row_keys`,`ok`) "
                        "VALUES(%s,%s,%s,%s,1)",
                        ("2026-W41", "issue-reminder", "u1", "[]"),
                    )
            conn.rollback()
        finally:
            conn.close()
    finally:
        with admin.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{database}`")
        admin.commit()
        admin.close()
