"""三期工程导入。各表逐行保留原列，跟进信息单独维护。"""
import re
from datetime import datetime

from data.coordination import digest

# 标题行、事项、责任人、计划完成、反馈、状态、开始时间。列号从零开始。
LAYOUTS = {
    '楚天设备': (0, 5, 8, 11, 7, 1, None),
    '自动化项目': (0, 2, 4, 3, 5, None, None),
    '注射剂车间': (2, 4, 8, 5, 7, None, None),
    'WMS系统': (3, 1, None, 3, None, None, 2),
    'APS系统': (0, 3, 5, 1, 4, None, None),
    '固体车间': (0, 2, 4, 3, 5, None, None),
}


def date_text(value):
    try:
        return datetime.strptime(value.strip().replace('.', '-').replace('/', '-'), '%Y-%m-%d').date().isoformat()
    except ValueError:
        return value


def records(sheets):
    result = []
    for sheet, rows in sheets.items():
        kind = next((k for k in LAYOUTS if sheet.startswith(k)), None)
        if not kind:
            continue
        header, title, owner, due, feedback, status, start = LAYOUTS[kind]
        group = ''
        for index, values in enumerate(rows[header + 1:], header + 2):
            def cell(i):
                return values[i] if i is not None and i < len(values) else ''
            if not any(values[:5]):
                continue
            if kind == '注射剂车间':
                group = cell(1) or group
                task = ' / '.join(v for v in values[2:5] if v) or group
            elif kind in ('自动化项目','固体车间','APS系统'):
                group = cell(2 if kind == 'APS系统' else 1) or group
                task = cell(title) or cell(4)
            else:
                group = ' / '.join(values[2:4]) if kind == '楚天设备' else ''
                task = cell(title)
            if not task:
                continue
            original = {}
            for n, value in enumerate(values):
                if value:
                    key = rows[header][n] if n < len(rows[header]) and rows[header][n] else f'列{n+1}'
                    if key in original:
                        key += f'（列{n+1}）'
                    original[key] = value
            state = cell(status)
            if kind == '注射剂车间' and re.fullmatch(r'\d{4}-\d{2}-\d{2}',date_text(cell(6))):
                state = '已完成'
            patch = dict(title=task, source=sheet, area=group, names=cell(owner), start=date_text(cell(start)),
                         due=date_text(cell(due)), feedback=cell(feedback), status=state, codes=[], original=original)
            result.append(dict(book='construction',id=digest(f'{sheet}|{index}|{task}'),version=0,patch=patch))
    return result
