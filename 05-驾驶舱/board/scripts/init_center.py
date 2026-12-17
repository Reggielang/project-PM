"""项目统筹中心首次装载。默认预演，禁止覆盖已有中心。"""
import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from openpyxl import load_workbook
from api.routes_center import projects, roster
from data.center_import import preview, text
from db import engine


def initial(root):
    source = next(root.rglob('项目统筹中心_本地试用版 (45).html'))
    html = source.read_text(encoding='utf-8-sig')
    board, _ = json.JSONDecoder().raw_decode(html.split('const engSeed = ', 1)[1])
    name, data = re.search(r'"8":\{name:"([^"]+)",base64:"([a-zA-Z0-9+/=]+)"', html.split('var bA=',1)[1]).groups()
    return dict(engineeringBoard=board,progressBooks={'8':dict(name=name,base64=data)},meta={'revision':1})


def prepare(folder, people, codes, admin):
    directory = defaultdict(set)
    for person in people:
        directory[person['name']].add(person['id'])
    if admin not in {person['id'] for person in people}:
        raise ValueError('门户管理员不在花名册')
    unmatched = set()

    def ids(names, missing=None):
        result = set()
        names = names.replace('IT部叶韬', '叶韬').replace('行政部刘静默', '刘静默')
        for name in re.split(r'[、,，;；/\s]+', names.replace('@', '')):
            if not name:
                continue
            if len(directory[name]) == 1:
                result.update(directory[name])
            else:
                unmatched.add(name)
                if missing is not None:
                    missing.append(name)
        return sorted(result)

    def file(prefix):
        [path] = [p for p in folder.rglob(prefix + '*.xlsx') if not p.name.startswith('~$')]
        return path

    books = {'administrators': {'portal': {'admins': [admin], 'events': []}},
             'engineering45': {'plans': initial(folder)}, 'roles': {}}
    workbook = load_workbook(file('项目统筹中心权限'), read_only=True, data_only=True)
    try:
        names = {int(r[0]): text(r[3]) for r in workbook.worksheets[0].values if text(r[0]).isdigit()}
    finally:
        workbook.close()

    def role(key, title, number, pages, **flags):
        members = re.sub(r'[^、（）\n]+（([^）]+)）', r'、\1、', names[number]) if number == 2 else names[number]
        books['roles'][key] = dict(title=title, members=ids(members), pages=pages, **flags)

    role('pmo', '项目管理部', 3, [], manager=True)
    role('research', '研发项目查看', 1, ['overview', 'progress'])
    role('meeting', '会议责任人', 2, ['meetings'])
    role('construction', '车间建设', 4, ['construction'], editConstruction=True)
    role('zeyu', '泽宇进度维护', 5, ['zeyu'], editZeyu=True)
    role('launch', '国内上市筹备', 8, ['launch'])
    role('unmapped', '上市后变更（待核对）', 9, [])
    if not books['roles']['pmo']['members']:
        raise ValueError('未匹配项目管理部账号，停止装载')
    patterns = [(c, re.compile(r'(?<![A-Z0-9-])' + re.escape(c) + r'(?![A-Z0-9-])', re.I)) for c in codes]
    for prefix, book in [('一所研发月例会', 'meetings'), ('生产月例会', 'meetings'), ('日常跟进', 'daily'),
                         ('泽宇工程', 'zeyu'), ('三期项目', 'construction')]:
        path = file(prefix)
        for entry in preview(path.read_bytes(), book, path.name):
            key, row = entry['id'], entry['patch']
            if key in books.setdefault(book, {}):
                raise ValueError('底单记录重复 ' + book + '/' + key)
            if book != 'construction':
                missing = []
                row['owners'] = ids(row['names'], missing)
                if missing:
                    row['question'] = row.get('question') or '责任人待核对'
            original = row.get('original', {})
            if book == 'zeyu' and not row.get('civil'):
                row['feedback'] = next((v for k, v in original.items() if re.match(r'^20\d\d-', k)), '')
            if book in ('zeyu', 'construction'):
                content = row['project'] if book == 'zeyu' else ' '.join(original.values())
                row['codes'] = [c for c, pattern in patterns if pattern.search(content)]
            books[book][key] = row
    print('未唯一匹配，不授权或指派', sorted(unmatched))
    print('角色人数', {k: len(v['members']) for k, v in books['roles'].items()})
    return books


def initialize(books, admin, commit):
    with engine.get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT dataset FROM board_dataset_rows WHERE LEFT(dataset,7)='center_' LIMIT 1")
        if cur.fetchone():
            raise ValueError('已有统筹数据，停止初始化，未覆盖')
        for book, rows in books.items():
            print(book, len(rows))
            for key, payload in rows.items():
                raw = json.dumps(payload, ensure_ascii=False, allow_nan=False)
                if commit:
                    cur.execute('INSERT INTO board_dataset_rows(dataset,row_key,payload,updated_by) VALUES(%s,%s,%s,%s)',
                                ('center_' + book, key, raw, admin))
        if commit:
            conn.commit()
        else:
            conn.rollback()
    print('已初始化' if commit else '预演完成，未写入')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('--admin', required=True, help='首位门户超级管理员的钉钉 userId')
    parser.add_argument('--commit', action='store_true')
    args = parser.parse_args()
    people = roster()
    person = next((p for p in people if p['id'] == args.admin), None)
    if not person:
        parser.error('未匹配管理员')
    print('首位门户超级管理员', person['name'], person['departments'])
    data = prepare(args.folder, people, [p['code'] for p in projects('overview', {})], args.admin)
    initialize(data, args.admin, args.commit)
