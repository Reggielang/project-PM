"""北京时间周一 10:00 调用 python -m scripts.push_center_weekly，默认仅预演。"""
import argparse
from collections import Counter, defaultdict
from urllib.parse import quote
from datetime import datetime, timedelta

import config
from data.coordination import active_grants
from data.coordination import BEIJING, pages, risk, rows
from dingtalk.robot import WorkNotifier
from scripts.push_issue_reminder import already_sent, push_lock, record

KIND = 'center-weekly'


def batches(today, grants, meetings, daily):
    managers = {g['id'] for g in grants if g.get('manager')}
    allowed = {g['id'] for g in grants if 'meetings' in pages(g)}
    groups = defaultdict(dict)
    for book, items in [('meetings', meetings), ('daily', daily)]:
        for item in items:
            level = risk(item, today)
            if not level:
                continue
            owners = set(item.get('owners', []))
            targets = owners & allowed if book == 'meetings' else set()
            if level == '严重' or not targets or owners - allowed or item.get('question'):
                targets |= managers
            for uid in targets:
                groups[uid][book + ':' + item['id']] = (level, item['due'])
    return groups


def recipients():
    from db import engine
    with engine.get_conn() as conn, conn.cursor() as cur:
        cur.execute('SELECT DISTINCT user_id FROM board_roster_members')
        current = {r['user_id'] for r in cur.fetchall()}
    return [grant for uid, grant in active_grants().items() if uid in current]


def run(now, commit=False):
    monday = now.date() - timedelta(days=now.weekday())
    week = monday.strftime('%Y%m%d')
    with push_lock('center-' + week):
        groups = batches(now.date(), recipients(), rows('meetings'), rows('daily'))
        sent = already_sent(week, KIND)
        pending = groups.keys() - sent
        if not commit or not pending:
            return len(pending)
        notifier = WorkNotifier()
        if not notifier.configured or not config.PUSH_BOARD_URL:
            raise RuntimeError('未配置钉钉应用或驾驶舱地址')
        failures = 0
        for uid in sorted(pending):
            items = groups[uid]
            title = '项目统筹中心 · 本周提醒'
            levels = ['严重', '高', '中', '低']
            counts = Counter(level for level, _ in items.values())
            base = config.PUSH_BOARD_URL.rstrip('/') + '/portal#'
            lines = [title, ' · '.join(f'{k}风险 {counts[k]} 条' for k in levels if counts[k])]
            ordered = sorted(items.items(), key=lambda pair: (levels.index(pair[1][0]), pair[1][1]))
            for key, (level, due) in ordered:
                book, identity = key.split(':', 1)
                url = base + book + '/' + quote(identity, safe='')
                label = '会议' if book == 'meetings' else '日常'
                line = f'[{label} · {level}风险 · {due}]({url})'
                if len(('\n\n'.join(lines + [line])).encode()) > 3500:
                    for code, name in [('meetings', '会议事项'), ('daily', '日常事项')]:
                        if any(k.startswith(code + ':') for k in items):
                            lines.append(f'[查看全部{name}]({base}{code}/tasks)')
                    break
                lines.append(line)
            text = '\n\n'.join(lines)
            error = None
            try:
                if not notifier.send_markdown([uid], title, text):
                    raise RuntimeError('钉钉未返回任务编号')
            except Exception as exc:
                error = type(exc).__name__
                failures += 1
            record(week, KIND, uid, uid, list(items), error is None, error, title, text)
        if failures:
            raise RuntimeError(f'{failures} 人投递未成功，请核对回执')
        return len(pending)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--commit', action='store_true')
    args = parser.parse_args()
    print(run(datetime.now(BEIJING), args.commit))
