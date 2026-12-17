"""上线前只读检查，不申请钉钉 token，不调用推送。"""
import config
from db import engine
from dingtalk.robot import WorkNotifier


def check():
    checks = {
        '钉钉登录': all((config.BOARD_AUTH_ENABLED, config.DINGTALK_SSO_APP_KEY,
                       config.DINGTALK_SSO_APP_SECRET, config.DINGTALK_CORP_ID,
                       config.DINGTALK_SSO_REDIRECT_URI)),
        '工作通知配置': WorkNotifier().configured,
        '门户链接': config.PUSH_BOARD_URL.startswith(('https://', 'http://')),
        '调度密钥': bool(config.PM_API_KEY),
    }
    with engine.get_conn() as conn, conn.cursor() as cur:
        cur.execute('START TRANSACTION READ ONLY')
        cur.execute('SELECT dataset,row_key,row_index,payload,version,deleted_at,updated_by FROM board_dataset_rows LIMIT 0')
        cur.execute('SELECT week,kind,user_id,recipient_name,row_keys,ok,error,message_title,message_text,once_key '
                    'FROM board_push_log LIMIT 0')
        cur.execute('SELECT COUNT(DISTINCT user_id) AS n FROM board_roster_members')
        checks['花名册'] = cur.fetchone()['n'] > 0
        cur.execute("SELECT TABLE_NAME AS tbl, GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) AS cols "
                    "FROM information_schema.statistics WHERE TABLE_SCHEMA=DATABASE() AND NON_UNIQUE=0 "
                    "AND TABLE_NAME IN ('board_dataset_rows','board_push_log') GROUP BY TABLE_NAME, INDEX_NAME")
        indexes = {(r['tbl'], r['cols']) for r in cur.fetchall()}
        checks['底单唯一键'] = ('board_dataset_rows', 'dataset,row_key') in indexes
        checks['推送去重键'] = ('board_push_log', 'once_key') in indexes
        conn.rollback()
    for name, ok in checks.items():
        print(name, 'OK' if ok else '缺失')
    if not all(checks.values()):
        raise SystemExit('请先核对缺失项')


if __name__ == '__main__':
    check()
