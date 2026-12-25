"""统筹中心私有底单，不注册到一所的通用读写接口。"""
import json
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256

from fastapi import HTTPException
from db import engine

BEIJING = timezone(timedelta(hours=8))
PAGES = ('overview', 'progress', 'meetings', 'daily', 'construction', 'zeyu', 'launch', 'optimization')
BOOKS = {'meetings', 'daily', 'minutes', 'zeyu', 'construction', 'access', 'roles'}
FEEDBACK = {'due', 'status', 'progress', 'feedback'}


def rows(book):
    name = 'center_' + book
    records = engine.fetch_dataset_rows_with_versions([name]).get(name, [])
    return [dict(data, id=key, version=v) for key, data, v in records]


def effective_grants(individuals, roles):
    grants = {row['id']: dict(row) for row in individuals}
    for role in roles:
        for uid in role.get('members', []):
            grant = grants.setdefault(uid, {'id': uid})
            if role.get('title'):
                grant.setdefault('roleNames', []).append(role['title'])
            grant['pages'] = sorted(set(grant.get('pages', [])) | set(role.get('pages', [])))
            for key in ('manager', 'editMeetings', 'editZeyu', 'editConstruction', 'readAll'):
                if role.get(key):
                    grant[key] = True
    return grants


def space_admin(uid):
    return any(uid in entry['admins'] for entry in rows('administrators'))


def _book_owners(dataset, uid=None):
    # 只取当前绑定账号，避免把整份底单、原表和修改历史载入登录流程。
    with engine.get_conn() as conn, conn.cursor() as cur:
        sql = ("SELECT JSON_EXTRACT(payload, '$.owners') AS owners FROM board_dataset_rows "
               "WHERE dataset=%s AND deleted_at IS NULL "
               "AND COALESCE(JSON_UNQUOTE(JSON_EXTRACT(payload, '$.removed')), 'false')='false'")
        if uid is not None:
            cur.execute(sql + " AND JSON_CONTAINS(payload, JSON_QUOTE(%s), '$.owners') LIMIT 1", (dataset, uid))
            if not cur.fetchone():
                return set()
            cur.execute("SELECT user_id FROM board_roster_members WHERE user_id=%s LIMIT 1", (uid,))
            person = cur.fetchone()
            return {uid} if person and person['user_id'] == uid else set()
        cur.execute(sql, (dataset,))
        owners = {owner for row in cur.fetchall() for owner in (json.loads(row['owners'] or '[]') or [])}
        cur.execute("SELECT DISTINCT user_id FROM board_roster_members")
        return owners.intersection(person['user_id'] for person in cur.fetchall())


def meeting_owners(uid=None):
    return _book_owners('center_meetings', uid)


def daily_owners(uid=None):
    return _book_owners('center_daily', uid)


def add_meeting_access(grants, owners):
    for uid in owners:
        grant = grants.setdefault(uid, {'id': uid})
        if 'meetings' in pages(grant):
            continue
        grant['pages'] = [*grant.get('pages', []), 'meetings']
        # 只因本人事项获得入口时，不激活其他授权中未配会议模块的“查看全部”。
        grant['readAll'] = False
        grant['roleNames'] = [*grant.get('roleNames', []), '会议责任人（自动）']


def add_daily_access(grants, owners):
    for uid in owners:
        grant = grants.setdefault(uid, {'id': uid})
        if grant.get('autoDaily'):
            continue
        grant['autoDaily'] = True
        if 'daily' not in grant.get('pages', []):
            grant['pages'] = [*grant.get('pages', []), 'daily']
        grant['roleNames'] = [*grant.get('roleNames', []), '日常事项责任人（自动）']


def active_grants(uid=None):
    grants = effective_grants(rows('access'), rows('roles'))
    if uid is None or 'meetings' not in pages(grants.get(uid, {})):
        add_meeting_access(grants, meeting_owners(uid))
    if uid is None or 'daily' not in pages(grants.get(uid, {})):
        add_daily_access(grants, daily_owners(uid))
    for entry in rows('spaces'):
        if not entry.get('center', True):
            grants.pop(entry['id'], None)
    return grants


def rights(uid):
    return active_grants(uid).get(uid, {})


def pages(grant):
    if grant.get('manager'):
        return list(PAGES)
    return [key for key in PAGES if key in grant.get('pages', []) and (key != 'daily' or grant.get('autoDaily'))]


def visible(book, row, uid, grant):
    if grant.get('manager'):
        return True
    if book not in pages(grant):
        return False
    if book == 'meetings':
        return bool(grant.get('readAll') or grant.get('editMeetings') or uid in row.get('owners', []))
    if book == 'daily':
        return uid in row.get('owners', [])
    return True


def risk(item, today):
    if item.get('removed') or item.get('status') in ('完成', '已完成', '已关闭', '关闭'):
        return ''
    try:
        days = (date.fromisoformat(item.get('due') or '') - today).days
    except ValueError:
        return ''
    if days > 15:
        return ''
    level = 0 if days > 7 else 1 if days > 3 else 2 if days >= -7 else 3
    if str(item.get('priority')) == '1':
        level = min(level + 1, 2 if days >= 0 else 3)
    return ('低', '中', '高', '严重')[level]


def digest(text):
    return sha256(text.encode()).hexdigest()


def validate_feedback_styles(text, styles):
    if not isinstance(text, str) or not isinstance(styles, list):
        raise HTTPException(422, '反馈格式必须与反馈文字一起提交')
    # 与浏览器 textarea 的选区一致，使用 UTF-16 偏移。
    length = len(text.encode('utf-16-le')) // 2
    end = 0
    for part in styles:
        if (not isinstance(part, dict) or set(part) != {'start', 'end', 'bold', 'color'}
                or type(part['start']) is not int or type(part['end']) is not int
                or not end <= part['start'] < part['end'] <= length
                or type(part['bold']) is not bool or part['color'] not in ('', 'red', 'orange', 'green', 'blue')):
            raise HTTPException(422, '反馈文字格式无效')
        end = part['end']


def change(book, before, patch, uid, grant):
    if book not in BOOKS:
        raise HTTPException(404)
    if not grant.get('manager'):
        if before.get('removed'):
            raise HTTPException(403, '事项已移除')
        owner = book in ('meetings', 'daily') and before and book in pages(grant) and uid in before.get('owners', [])
        meetings_editor = book == 'meetings' and before and book in pages(grant) and grant.get('editMeetings')
        if owner or meetings_editor:
            if patch.keys() - FEEDBACK - {'feedbackStyles'}:
                raise HTTPException(403, '仅可更新会议事项进度' if meetings_editor else '仅可反馈本人事项')
            if book == 'meetings':
                patch = dict(patch, review='待复核')
        elif not (book in pages(grant) and ((book == 'zeyu' and grant.get('editZeyu')) or
                                          (book == 'construction' and grant.get('editConstruction')))):
            raise HTTPException(403, '没有编辑权限')
    if any(not isinstance(value, str) for key, value in patch.items() if key in FEEDBACK):
        raise HTTPException(422, '反馈字段必须为文本')
    if book in ('meetings', 'daily'):
        if 'feedbackStyles' in patch:
            validate_feedback_styles(patch.get('feedback'), patch['feedbackStyles'])
        elif before.get('feedbackStyles') and 'feedback' in patch and patch['feedback'] != before.get('feedback'):
            patch = dict(patch, feedbackStyles=[])
        if 'due' in patch and patch['due'] != before.get('due') and before.get('due') and 'originalDue' not in before:
            first = next((h['old']['due'] for h in before.get('history', []) if h.get('old', {}).get('due')), before['due'])
            patch = {'originalDue': first, **patch}
    if book == 'access' and uid == patch.get('userId'):
        raise HTTPException(403, '不能修改本人授权')
    if {'id', 'history', 'version'} & patch.keys():
        raise HTTPException(422, '不可修改系统字段')
    data = {**before, **patch}
    if book in ('access', 'roles'):
        if book == 'roles':
            members = data.get('members', [])
            if not isinstance(members, list) or any(not isinstance(m, str) or not m for m in members):
                raise HTTPException(422, '成员账号无效')
            if not isinstance(data.get('title'), str) or not data['title'].strip():
                raise HTTPException(422, '请填写角色名')
            if before.get('manager') and uid in before.get('members', []) and (
                    not data.get('manager') or uid not in members):
                raise HTTPException(403, '不可取消本人的管理权限')
        if any(type(data.get(key, False)) is not bool for key in ('limited','editMeetings','editZeyu','editConstruction','readAll','manager')):
            raise HTTPException(422, '无效的授权选项')
        if not isinstance(data.get('pages', []), list) or any(p not in PAGES for p in data.get('pages', [])):
            raise HTTPException(422, '未知板块')
    elif not data.get('title'):
        raise HTTPException(422, '请填写内容')
    if not isinstance(data.get('owners', []), list) or not isinstance(data.get('codes', []), list):
        raise HTTPException(422, '人员与项目应为列表')
    if any(not isinstance(value, str) for key in ('owners', 'codes') for value in data.get(key, [])):
        raise HTTPException(422, '无效的人员或项目编号')
    if data.get('limited') and not data.get('codes'):
        raise HTTPException(422, '请选择指定研发项目')
    history = data.setdefault('history', [])
    history.append(dict(actor=uid, time=datetime.now(BEIJING).isoformat(timespec='seconds'),
                        old={k: before.get(k) for k in patch}, new=patch))
    return data


def save_batch(uid, grant, changes, *, actor_name='', ip=''):
    if not changes:
        raise HTTPException(422, '没有提交记录')
    if not grant.get('manager') and not pages(grant):
        raise HTTPException(403, '没有中心权限')
    with engine.get_conn() as conn:
        with conn.cursor() as cur:
            for entry in changes:
                book, key = entry['book'], entry['id']
                if book not in BOOKS or not key or len(key) > 191:
                    raise HTTPException(422, '无效的记录标识')
                if book == 'access' and (key.strip().casefold() == uid.strip().casefold() or key != entry['patch'].get('userId')):
                    raise HTTPException(403, '请核对授权账号')
                name = 'center_' + book
                cur.execute('SELECT payload,version FROM board_dataset_rows WHERE dataset=%s AND row_key=%s FOR UPDATE',
                            (name, key))
                old = cur.fetchone()
                if (old['version'] if old else 0) != entry['version']:
                    raise HTTPException(409, '记录已存在或已被更新，请刷新核对。本批未保存。')
                data = change(book, json.loads(old['payload']) if old else {}, entry['patch'], uid, grant)
                data['history'][-1].update(actorName=actor_name, ip=ip)
                payload = json.dumps(data, ensure_ascii=False)
                if old:
                    cur.execute('UPDATE board_dataset_rows SET payload=%s,version=version+1,updated_by=%s '
                                'WHERE dataset=%s AND row_key=%s', (payload, uid, name, key))
                else:
                    cur.execute('INSERT INTO board_dataset_rows(dataset,row_key,payload,updated_by) VALUES(%s,%s,%s,%s)',
                                (name, key, payload, uid))
        conn.commit()
