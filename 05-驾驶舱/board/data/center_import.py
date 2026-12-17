"""统筹工作簿只读预览，保留原始列和每期反馈。"""
import io
import re
from datetime import datetime
from zipfile import ZipFile
from xml.etree import ElementTree

from openpyxl import load_workbook
from data.coordination import digest


def document(raw):
    with ZipFile(io.BytesIO(raw)) as archive:
        root = ElementTree.fromstring(archive.read('word/document.xml'))
    return '\n'.join(''.join(t.text or '' for t in p.iter('{*}t')) for p in root.findall('.//{*}p'))


def text(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    return '' if value is None else str(value).strip()


def preview(raw, book, filename):
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    if book == 'construction':
        from data.construction import records
        try:
            return records({s.title: [[text(v) for v in row] for row in s.values
                                      if any(x is not None for x in row)] for s in workbook})
        finally:
            workbook.close()
    title = {'meetings': '事项具体内容', 'daily': '跟进内容', 'zeyu': '具体内容'}[book]
    records = []
    for sheet in workbook:
        civil = book == 'zeyu' and sheet.title == '土建验收计划'
        if book == 'zeyu':
            title = '事项' if civil else '具体内容'
        values = iter(sheet.values)
        headers = next(([text(v) for v in row] for row in values if title in row), None)
        if not headers:
            continue
        for row in values:
            fields = {key: text(v) for key, v in zip(headers, row) if key and text(v)}
            if not fields.get(title):
                continue
            due = fields.get('预计完成时间', fields.get('最新计划完成时间', ''))
            if re.fullmatch(r'\d{4}[./-]\d{1,2}[./-]\d{1,2}', due):
                try:
                    due = datetime.strptime(re.sub('[./]', '-', due), '%Y-%m-%d').date().isoformat()
                except ValueError:
                    pass
            source = filename + ' / ' + sheet.title
            patch = dict(title=fields[title], source=fields.get('信息来源', source),
                         names=fields.get('责任人', ''), department=fields.get('责任部门', ''),
                         due=due, priority=next((v for k, v in fields.items() if k.startswith('重要级别')), ''),
                         status=fields.get('当前任务状态', fields.get('完成情况', '')),
                         progress=fields.get('完成进度', ''), original=fields,
                         feedback=next((v for k, v in fields.items() if k.startswith('进度详情')), ''),
                         area=fields.get('区域', ''), bottleneck=fields.get('瓶颈问题', ''),
                         project=fields.get('对应项目', ''), codes=[])
            if civil:
                patch.update(area=fields.get('位置', ''), project=fields.get('项目', ''),
                             bottleneck=fields.get('瓶颈/前置项', ''), civil=True,
                             feedback=next((v for k,v in fields.items() if k.startswith('目前状态')), ''))
            patch.update(category=fields.get('类别', ''), note=fields.get('备注',''),
                         assessment=next((v for k,v in fields.items() if '绩效考核' in k), ''),
                         ppt=next((v for k,v in fields.items() if 'PPT' in k), ''))
            key = digest('|'.join([source, fields.get('年份',''), fields.get('月份',''), patch['title'], patch['area']]))
            records.append(dict(book=book, id=key, version=0, patch=patch))
    workbook.close()
    return records
