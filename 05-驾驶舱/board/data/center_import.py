"""统筹工作簿只读预览，保留原始列和每期反馈。"""
import io
import json
import re
from datetime import datetime
from pathlib import Path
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


# 首次上线的底单只保存了非空单元格。按原始行 ID 取回合并单元格及表头日期，
# 不依赖列表的排序、筛选或权限范围，不回写历史事项。
_LEGACY_DATES = json.loads(Path(__file__).with_name('meeting_dates.json').read_text(encoding='utf-8'))


def meeting_category(fields):
    # 研发当月表的“类别”和其他月例会表的“事项”存放事项类型，另一列可能是项目编号。
    category = fields.get('类别', '')
    for value in (category, fields.get('事项', '')):
        if value and not re.fullmatch(r'(?:ALL|[A-Z]{2,}-?\d[\w./-]*)', value, re.I):
            return value
    return '项目相关' if category and category != 'ALL' else ''


def meeting_display(row):
    original = row.get('original') or {}
    if 'meetingDate' not in row:
        date = _LEGACY_DATES.get(row.get('id')) or original.get('会议日期')
        if not date:
            date = meeting_date(original.get('年份', ''), original.get('月份', ''))
        if not date:
            # 旧版纪要将日期拼接在“会议类型 · 日期 · 标题”中。
            match = re.search(r'(?:^|·\s*)(\d{4}-\d{1,2}-\d{1,2})(?:\s*·|$)', row.get('source') or '')
            date = match[1] if match else ''
        if date:
            row['meetingDate'] = date
    if original.get('事项') and row.get('category', '') == original.get('类别', ''):
        row['category'] = meeting_category(original)


def meeting_date(year, month):
    year = re.match(r'^(\d{4})', str(year))
    if not year:
        return ''
    if month == '年度':
        return year[1] + ' 年度'
    month = re.fullmatch(r'(\d{1,2})月?', str(month))
    if month and 1 <= int(month[1]) <= 12:
        return f'{year[1]}-{int(month[1]):02d}'
    return year[1]


def sheet_date(row):
    for value in row:
        match = re.search(r'会议(?:时间|日期)\s*[:：]\s*(\d{4})[./年-](\d{1,2})[./月-](\d{1,2})', text(value))
        if match:
            try:
                return datetime(*map(int, match.groups())).date().isoformat()
            except ValueError:
                return ''
    return ''


def preview(raw, book, filename):
    workbook = load_workbook(io.BytesIO(raw), read_only=book != 'meetings', data_only=True)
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
        date = ''
        for header_index, row in enumerate(values, 1):
            if title in row:
                headers = [text(v) for v in row]
                break
            if book == 'meetings':
                date = sheet_date(row) or date
        else:
            continue
        merged = {}
        if book == 'meetings':
            for cells in sheet.merged_cells.ranges:
                if cells.min_row <= header_index or cells.min_col != cells.max_col or cells.min_col > len(headers):
                    continue
                label = headers[cells.min_col - 1]
                if label in ('年份', '月份'):
                    value = text(sheet.cell(cells.min_row, cells.min_col).value)
                    for i in range(cells.min_row, cells.max_row + 1):
                        merged[i, label] = value
        for index, row in enumerate(values, header_index + 1):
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
            if book == 'meetings':
                year = fields.get('年份', merged.get((index, '年份'), ''))
                month = fields.get('月份', merged.get((index, '月份'), ''))
                patch['category'] = meeting_category(fields)
                patch['meetingDate'] = fields.get('会议日期') or meeting_date(year, month) or date
            # 继续用原单元格生成标识，避免再次导入变成新的事项。
            key = digest('|'.join([source, fields.get('年份',''), fields.get('月份',''), patch['title'], patch['area']]))
            records.append(dict(book=book, id=key, version=0, patch=patch))
    workbook.close()
    return records
