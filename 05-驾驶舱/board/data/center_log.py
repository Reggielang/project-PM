"""统筹中心独立操作日志。业务记录沿用已有 history，不读驾驶舱日志。"""
import json
from datetime import datetime
from uuid import uuid4

from data import coordination as center
from db import engine

PAGES = {'meetings': '会议事项跟进', 'minutes': '会议纪要整理', 'daily': '日常事项跟进',
         'construction': '工程建设项目', 'zeyu': '泽宇项目进度', 'access': '个人授权与项目范围',
         'roles': '角色权限管理'}
FIELDS = {'title': '标题', 'names': '责任人', 'owners': '责任人账号', 'feedback': '反馈', 'due': '预计完成',
          'status': '状态', 'progress': '进度', 'review': '复核', 'star': '标星', 'note': '备注',
          'codes': '项目编号', 'department': '责任部门', 'assessment': '考核', 'priority': '级别',
          'pages': '可见页面', 'members': '角色成员', 'manager': '项管权限', 'limited': '项目范围',
          'readAll': '查看全部会议事项', 'editMeetings': '会议编辑权', 'editZeyu': '泽宇编辑权', 'editConstruction': '工程编辑权',
          'minutes': '纪要', 'text': '会议原文', 'items': '跟进事项', 'source': '来源',
          'bottleneck': '瓶颈', 'question': '待核实', 'finishedAt': '实际完成时间', 'basis': '完成依据'}


def record(cur, uid, name, ip, page, action, detail):
    data = dict(t=datetime.now(center.BEIJING).isoformat(), who=name or uid, ip=ip,
                pg=page, act=action, det=detail)
    cur.execute('INSERT INTO board_dataset_rows(dataset,row_key,payload,updated_by) VALUES(%s,%s,%s,%s)',
                ('center_activity', uuid4().hex, json.dumps(data, ensure_ascii=False), uid))


def changes(book, row, names):
    for index, h in enumerate(row.get('history', [])):
        if h.get('viaSpace'):
            continue
        new, old = h.get('new', {}), h.get('old', {})
        changed = [k for k in new if new[k] != old.get(k)]
        if 'removed' in new:
            action = '移入回收站' if new['removed'] else '恢复'
        elif index == 0 and new.get('title') and not old.get('title'):
            action = '新增'
        elif book in ('roles','access'):
            action = '调整权限'
        elif 'feedback' in changed:
            action = '反馈进度'
        else:
            action = '更新'
        target = names.get(row['id'], row['id']) if book == 'access' else new.get('title') or row.get('title') or row['id']
        fields = '、'.join(FIELDS[k] for k in changed if k in FIELDS)
        detail = str(target)[:160]
        if fields and action not in ('新增', '移入回收站', '恢复'):
            detail += ' · ' + fields
        uid = h.get('actor', '')
        yield dict(t=h.get('time'), who=h.get('actorName') or names.get(uid, uid), ip=h.get('ip', ''),
                   pg=PAGES[book], act=action, det=detail)


def entries(names):
    # 只投影业务名称和变更历史，跳过工作簿、工程底单及没有历史的导入行。
    datasets = ['center_' + key for key in PAGES]
    with engine.get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT dataset,row_key,JSON_UNQUOTE(JSON_EXTRACT(payload,'$.title')) AS title,"
                    "JSON_EXTRACT(payload,'$.history') AS history FROM board_dataset_rows "
                    "WHERE dataset IN (" + ','.join(['%s']*len(datasets)) + ") AND deleted_at IS NULL "
                    "AND JSON_LENGTH(payload,'$.history')>0 ORDER BY id", datasets)
        records = cur.fetchall()
    for row in records:
        yield from changes(row['dataset'][7:], dict(id=row['row_key'], title=row['title'],
                           history=json.loads(row['history'])), names)
    for state in center.rows('administrators'):
        for event in reversed(state.get('events', [])):
            action = event.get('action', '')
            if action.startswith('驾驶舱'):
                action = action.partition('，')[2]
            if not action.startswith(('统筹中心', '项管开启统筹中心', '项管关闭统筹中心')):
                continue
            yield dict(t=event['time'], who=event['actor'], ip=event.get('ip', ''),
                       pg='统筹空间访问', act=action, det=event['target'])
    for row in center.rows('activity'):
        yield {k: row[k] for k in ('t','who','ip','pg','act','det')}


def search(records, start, end, actor, sort, direction, page, size):
    matched = []
    actor = actor.strip().casefold()
    for item in records:
        if not item.get('t') or actor not in item['who'].casefold():
            continue
        moment = datetime.fromisoformat(item['t'])
        if moment.tzinfo:
            moment = moment.astimezone(center.BEIJING)
        if (start and moment.date() < start) or (end and moment.date() > end):
            continue
        matched.append(dict(item, t=moment.strftime('%Y-%m-%d %H:%M:%S'), id=len(matched)))
    key = 't' if sort == 'id' else sort
    matched.sort(key=lambda r:(r[key], r['t'], r['id']), reverse=direction=='desc')
    offset = (page-1)*size
    return dict(items=matched[offset:offset+size], total=len(matched), page=page, pageSize=size)
