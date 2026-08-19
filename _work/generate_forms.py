# -*- coding: utf-8 -*-
"""将两个源 Excel 的数据拆解到 FX 表单补充文件。
源1: 化学药物研究所研发优先顺序表-立项管理部-2026.7.1-发送群组更新_1.xlsx
源2: 项目2026年实际支出及项目累计至20260631实际支出数据.xlsx
输出: D:\project-PM\assets\补充文件\ 下 9 个 xlsx
"""
import json, os, re, sys
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

SRC = json.load(open(r"D:\project-PM\_work\source_full.json", encoding="utf-8"))
OUT = r"D:\project-PM\assets\补充文件"
os.makedirs(OUT, exist_ok=True)

EMPTY_MARK = {"N/A", "NA", "/", ""}

def clean(v):
    """去占位符，空值返回 None"""
    if v is None:
        return None
    s = str(v).strip()
    if s in EMPTY_MARK:
        return None
    return s

def parse_date(text):
    """从源文本解析立项通过时间 -> 'YYYY-MM-DD' 或 'YYYY-MM' 或 None"""
    if text is None:
        return None
    s = str(text).strip()
    if s in EMPTY_MARK:
        return None
    if "时间未知" in s:  # 研发先行，时间未知(...) 无确定日期
        return None
    m = re.search(r"(\d{4})\.(\d{1,2})(?:\.(\d{1,2}))?", s)
    if not m:
        return None
    y, mo = m.group(1), m.group(2).zfill(2)
    d = m.group(3)
    return f"{y}-{mo}" if d is None else f"{y}-{mo}-{d.zfill(2)}"

def sheet_rows(sheet_name, start_row):
    """sheet 数据行（start_row 起，1-based，跳过表头）"""
    return SRC[sheet_name]["rows"][start_row - 1:]

def hdr(sheet_name):
    """sheet 首行表头 -> {col_letter: header_text}"""
    rows = SRC[sheet_name]["rows"]
    out = {}
    for k, v in rows[0].items():
        if v is not None:
            out[k] = str(v)
    return out

def write_sheet(ws, headers, rows):
    """写表头 + 数据行"""
    bold = Font(bold=True)
    fill = PatternFill("solid", fgColor="D9E1F2")
    for c, h in enumerate(headers, 1):
        cell = ws.cell(1, c, h)
        cell.font = bold
        cell.fill = fill
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for r, row in enumerate(rows, 2):
        for c, v in enumerate(row, 1):
            if v is not None:
                ws.cell(r, c, v)
    # 列宽
    for c in range(1, len(headers) + 1):
        col = get_column_letter(c)
        widths = [ws.cell(r, c) for r in range(1, min(len(rows) + 2, 30))]
        lens = [len(str(w.value)) for w in widths if w.value is not None]
        ws.column_dimensions[col].width = min(max((max(lens) + 2 if lens else 8), 10), 45)

# ============ 1. F1 项目主数据表 ============
# 列序与现有 F1 导出文件一致（37列）
F1_HEADERS = ["项目代码", "产品名称", "英文名称", "立项通过时间", "产品类别", "项目类型",
    "项目阶段", "项目负责人", "剂型", "规格", "适应症", "批量", "注册分类", "包材", "专利",
    "原料药外购货源情况", "技术要点", "成功标准", "关注要点及风险点", "项目负责科室", "团队成员",
    "总体进度目标-处方工艺", "总体进度目标-非临床研究", "总体进度目标-临床研究",
    "总体进度目标-工艺验证", "总体进度目标-注册申报", "总体进度目标-发补回复",
    "总体进度目标-产品获批", "总周期(月)", "立项总预算", "年度预算-2025", "年度预算-2026",
    "年度预算-2027", "年度预算-2028", "提交人", "创建时间", "修改时间"]

def f1_row(code, name, en_name, date, category, spec, stage, leader, dept):
    row = [None] * len(F1_HEADERS)
    row[0] = code
    row[1] = name
    row[2] = en_name
    row[3] = date
    row[4] = category
    row[6] = stage
    row[7] = leader
    row[9] = spec
    row[19] = dept
    return row

f1_rows = []

# --- 制剂已获批 ---
for i, r in enumerate(sheet_rows("制剂已获批 ", 2), 2):
    if not clean(r.get("B")):
        continue
    f1_rows.append(f1_row(clean(r.get("B")), clean(r.get("C")), None,
                          parse_date(r.get("D")), clean(r.get("E")),
                          None, None, None, None))

# --- 制剂（待）已申报 ---
for i, r in enumerate(sheet_rows("制剂（待）已申报（整合）", 3), 3):
    code = clean(r.get("A"))
    if not code:
        continue
    f1_rows.append(f1_row(code, clean(r.get("B")), clean(r.get("C")),
                          parse_date(r.get("D")), clean(r.get("R")),
                          clean(r.get("S")), None, None, None))

# --- 制剂研发阶段（GO086 组合拆两条）---
for i, r in enumerate(sheet_rows("制剂研发阶段 ", 3), 3):
    b = clean(r.get("B"))
    if not b:
        continue
    # 阶段词提取：Q 或 U 中简短词（<=10 字符且无标点分隔）
    def stage_word(v):
        v = clean(v)
        if not v:
            return None
        first = v.split("\n")[0].strip()
        if len(first) <= 10 and "；" not in first and "，" not in first and "：" not in first:
            return first
        return None
    stage = stage_word(r.get("Q")) or stage_word(r.get("U"))
    if "/" in b:
        # 组合项目 GO086（中美英加）/GO086-1（中英加）
        codes = [x.strip() for x in b.split("/")]
        spec_txt = clean(r.get("P")) or ""
        spec_map = {}
        for line in spec_txt.split("\n"):
            m = re.match(r"(GO086-?\d*)\s*[:：]\s*(.+)", line.strip())
            if m:
                spec_map[m.group(1).strip()] = m.group(2).strip()
        # 立项时间解析
        date_map = {}
        for line in (str(r.get("E")) or "").split("\n"):
            m = re.search(r"(GO086-?\d*)[:：](.*?)(\d{4}\.\d{1,2}(?:\.\d{1,2})?)", line)
            if m:
                date_map[m.group(1).strip()] = parse_date(m.group(3))
        for code in codes:
            c_key = "GO086-1" if code.startswith("GO086-1") else "GO086"
            f1_rows.append(f1_row(code, clean(r.get("C")), clean(r.get("D")),
                                  date_map.get(c_key), clean(r.get("O")),
                                  spec_map.get(c_key), stage,
                                  clean(r.get("S")), clean(r.get("T"))))
    else:
        f1_rows.append(f1_row(b, clean(r.get("C")), clean(r.get("D")),
                              parse_date(r.get("E")), clean(r.get("O")),
                              clean(r.get("P")), stage, clean(r.get("S")), clean(r.get("T"))))

# --- 原料药已获批 / 待已申报 / 研发阶段 ---
for sheet, code_col, name_col, start in [("原料药已获批 ", "B", "C", 2),
                                         ("原料药、辅料（待）已申报", "B", "C", 4),
                                         ("原料药、辅料研发阶段", "B", "C", 3)]:
    for i, r in enumerate(sheet_rows(sheet, start), start):
        code = clean(r.get(code_col))
        if not code:
            continue
        leader = clean(r.get("G")) if sheet != "原料药已获批 " else None
        dept = clean(r.get("H")) if sheet != "原料药已获批 " else None
        f1_rows.append(f1_row(code, clean(r.get(name_col)), None, None, None,
                              None, None, leader, dept))

# 去重（同代码保留第一条，其余报重）
seen = {}
dup = []
uniq = []
for row in f1_rows:
    code = row[0]
    if code in seen:
        dup.append(code)
    else:
        seen[code] = 1
        uniq.append(row)
print(f"F1: 共 {len(f1_rows)} 条，去重后 {len(uniq)} 条；重复代码: {dup}")

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "数据"
write_sheet(ws, F1_HEADERS, uniq)
wb.save(os.path.join(OUT, "F1-项目主数据表_补充_20260817.xlsx"))

# ============ 2. F3 预算使用表单 ============
wb = openpyxl.Workbook()
ws = wb.active
ws.title = "数据"
F3_HEADERS = ["实例标题", "关联项目", "使用月份", "实际使用金额", "提交人", "创建时间", "修改时间"]
f3_rows = []
wb2 = openpyxl.load_workbook(r"D:\project-PM\assets\项目2026年实际支出及项目累计至20260631实际支出数据.xlsx", data_only=True)
ws2 = wb2["项目支出情况"]
no_amount = 0
for r in range(2, ws2.max_row + 1):
    code = ws2.cell(r, 1).value
    if code is None or str(code).strip() == "":
        continue
    code = str(code).strip()
    amt = ws2.cell(r, 3).value  # 2026年1-6月累计投入
    if amt is None or (isinstance(amt, str) and amt.strip() in ("-", "")):
        amt = None
        no_amount += 1
    f3_rows.append([f"{code} 2026年1-6月实际支出", code, "2026-06", amt, None, None, None])
print(f"F3: {len(f3_rows)} 条，其中无金额(空) {no_amount} 条")
write_sheet(ws, F3_HEADERS, f3_rows)
wb.save(os.path.join(OUT, "F3-预算使用表单_补充_20260817.xlsx"))

# ============ 3. F4 制剂管线维护表单（已获批版） ============
F4_APPROVED = ["项目代码", "产品名称", "产品类别", "一致性评价", "原研国内上市/申报情况",
    "仿制药新注册分类", "中国市场阶段", "美国市场阶段", "欧洲市场阶段", "已获批 - 备注",
    "提交人", "创建时间", "修改时间"]
f4a = []
for i, r in enumerate(sheet_rows("制剂已获批 ", 2), 2):
    code = clean(r.get("B"))
    if not code:
        continue
    stage = clean(r.get("I"))  # 阶段（中美欧各市场）=已获批
    f4a.append([code, clean(r.get("C")), clean(r.get("E")), clean(r.get("H")),
                clean(r.get("F")), clean(r.get("G")), stage, stage, stage,
                clean(r.get("J")), None, None, None])
print(f"F4已获批: {len(f4a)} 条")
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "数据"
write_sheet(ws, F4_APPROVED, f4a)
wb.save(os.path.join(OUT, "F4-制剂管线维护表单_已获批_补充_20260817.xlsx"))

# ============ 4. F4 制剂管线维护表单（待已申报版 64列） ============
F4_PENDING = ["项目代码", "产品名称", "英文名称", "在研/立项规格", "立项通过时间", "产品类别",
    "立项管理部综合排序", "中国区 - 中国市场排序", "中国区 - 重点产品筛选及理由", "管线类型",
    "一致性评价", "项目关键节点时间", "立项管理部理由备注", "2025年米内网公立机构销售额（万元）",
    "中国市场5年利润（万元）", "美国市场5年利润（万元）", "欧洲市场（英国+欧盟）5年利润（万元）",
    "中美欧5年总利润（万元）", "研发总投入（万元）", "投入产出比", "是否重点考虑国外市场",
    "国外市场竞争情况", "美国PIV情况", "是否需要PIV", "总体获批和申报家数", "汇宇（预计）排位",
    "原研国内上市/申报情况", "原料药登记情况及状态", "国内参比制剂公示情况", "是否集采",
    "国外客户签了协议的（欧洲市场）", "国外客户感兴趣的（欧洲市场）",
    "国外客户签了协议的（北美市场）", "国外客户感兴趣的（北美市场）", "PV状态", "项目负责人", "科室",
    "药物研究一所反馈潜在竞争情况", "欧洲事业部 - 注册优先顺序", "北美仿制药和原料药事业部 - 注册优先顺序",
    "提交人", "创建时间", "修改时间", "仿制药新注册分类", "（待）已申报 - 备注", "研发投入明细",
    "数值", "国内基药情况", "国内医保情况", "仿制药国内老分类未提交一致性评价企业数",
    "是否赶得上集采", "制剂技术难度", "API技术难度", "小适应症/专科", "中国市场阶段",
    "美国市场阶段", "欧洲市场阶段", "中国注册", "欧洲注册", "美国注册", "（待）已申报 - 排序",
    "欧洲事业部 - 理由备注", "北美仿制药和原料药事业部 - 理由备注", "中国区 - 理由备注"]
f4p = []
for i, r in enumerate(sheet_rows("制剂（待）已申报（整合）", 3), 3):
    code = clean(r.get("A"))
    if not code:
        continue
    node = []
    for col, label in [("E", "中国注册"), ("F", "欧洲注册"), ("G", "美国注册")]:
        v = clean(r.get(col))
        if v:
            node.append(f"{label}：{v}")
    node_txt = "\n".join(node) if node else None
    row = [code, clean(r.get("B")), clean(r.get("C")), clean(r.get("S")),
           parse_date(r.get("D")), clean(r.get("R")), clean(r.get("H")),
           clean(r.get("J")), clean(r.get("K")), "（待）已申报",
           clean(r.get("AQ")), node_txt, clean(r.get("I")),
           clean(r.get("U")), clean(r.get("AA")), clean(r.get("AB")),
           clean(r.get("AC")), clean(r.get("AD")), clean(r.get("AF")),
           clean(r.get("AG")), clean(r.get("AH")), clean(r.get("AI")),
           clean(r.get("AJ")), clean(r.get("AK")), clean(r.get("AL")),
           clean(r.get("AM")), clean(r.get("AO")), clean(r.get("AS")),
           clean(r.get("AT")), clean(r.get("AV")), clean(r.get("AW")),
           clean(r.get("AX")), clean(r.get("AY")), clean(r.get("AZ")),
           None, None, None, None, clean(r.get("N")), clean(r.get("P")),
           None, None, None, clean(r.get("AP")), clean(r.get("BA")),
           clean(r.get("AE")), clean(r.get("AF")), clean(r.get("V")),
           clean(r.get("W")), clean(r.get("AR")), clean(r.get("AU")),
           clean(r.get("X")), clean(r.get("Y")), clean(r.get("Z")),
           None, None, None, clean(r.get("E")), clean(r.get("F")),
           clean(r.get("G")), None, clean(r.get("O")), clean(r.get("Q")),
           clean(r.get("L"))]
    f4p.append(row)
print(f"F4待已申报: {len(f4p)} 条")
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "数据"
write_sheet(ws, F4_PENDING, f4p)
wb.save(os.path.join(OUT, "F4-制剂管线维护表单_待已申报_补充_20260817.xlsx"))

# ============ 5. F4 制剂管线维护表单（研发阶段版 51列） ============
F4_RD = ["项目代码", "产品名称", "英文名称", "在研/立项规格", "立项通过时间", "产品类别",
    "管线类型", "一致性评价", "项目关键节点时间", "2025年米内网公立机构销售额（万元）",
    "中国市场5年利润（万元）", "美国市场5年利润（万元）", "欧洲市场（英国+欧盟）5年利润（万元）",
    "中美欧5年总利润（万元）", "研发总投入（万元）", "投入产出比", "是否重点考虑国外市场",
    "国外市场竞争情况", "美国PIV情况", "是否需要PIV", "总体获批和申报家数", "汇宇（预计）排位",
    "原研国内上市/申报情况", "原料药登记情况及状态", "国内参比制剂公示情况", "是否集采",
    "国外客户签了协议的（欧洲市场）", "国外客户感兴趣的（欧洲市场）",
    "国外客户签了协议的（北美市场）", "国外客户感兴趣的（北美市场）", "PV状态", "项目负责人", "科室",
    "药物研究一所反馈潜在竞争情况", "提交人", "创建时间", "修改时间", "仿制药新注册分类",
    "研发投入明细", "数值", "国内基药情况", "国内医保情况",
    "仿制药国内老分类未提交一致性评价企业数", "是否赶得上集采", "制剂技术难度", "API技术难度",
    "小适应症/专科", "中国市场阶段", "美国市场阶段", "欧洲市场阶段", "研发阶段 - 排序"]

def f4_rd_row(r, code, spec, date, invest_detail, invest_val, sort_):
    return [code, clean(r.get("C")), clean(r.get("D")), spec, date, clean(r.get("O")),
            "研发阶段", clean(r.get("AR")), clean(r.get("F")), clean(r.get("V")),
            clean(r.get("AB")), clean(r.get("AC")), clean(r.get("AD")), clean(r.get("AE")),
            invest_val, clean(r.get("AH")), clean(r.get("AI")), clean(r.get("AJ")),
            clean(r.get("AK")), clean(r.get("AL")), clean(r.get("AN")), clean(r.get("AO")),
            clean(r.get("AP")), clean(r.get("AT")), clean(r.get("AU")), clean(r.get("AW")),
            clean(r.get("AX")), clean(r.get("AY")), clean(r.get("AZ")), clean(r.get("BA")),
            clean(r.get("R")), clean(r.get("S")), clean(r.get("T")), clean(r.get("AM")),
            None, None, None, clean(r.get("AQ")), invest_detail, invest_val,
            clean(r.get("W")), clean(r.get("X")), clean(r.get("AS")), clean(r.get("AV")),
            clean(r.get("Y")), clean(r.get("Z")), clean(r.get("AA")),
            None, None, None, sort_]

f4r = []
for i, r in enumerate(sheet_rows("制剂研发阶段 ", 3), 3):
    code = clean(r.get("B"))
    if not code:
        continue
    sort_ = clean(r.get("A"))
    invest_detail = clean(r.get("AF"))
    invest_val = clean(r.get("AG"))
    if "/" in code:
        codes = [x.strip() for x in code.split("/")]
        # 规格 & 投入明细按行解析
        spec_map, inv_map = {}, {}
        for line in (clean(r.get("P")) or "").split("\n"):
            m = re.match(r"(GO086-?\d*)\s*[:：]\s*(.+)", line.strip())
            if m:
                spec_map[m.group(1).strip()] = m.group(2).strip()
        for line in (invest_detail or "").split("\n"):
            m = re.search(r"(3\.6mg|10\.8mg).*?([\d,]+\.?\d*)", line)
            if m:
                inv_map["GO086" if m.group(1) == "3.6mg" else "GO086-1"] = float(m.group(2).replace(",", ""))
        date_map = {}
        for line in (str(r.get("E")) or "").split("\n"):
            m = re.search(r"(GO086-?\d*)[:：](.*?)(\d{4}\.\d{1,2}(?:\.\d{1,2})?)", line)
            if m:
                date_map[m.group(1).strip()] = parse_date(m.group(3))
        # 投入明细文本按行拆（3.6mg -> GO086, 10.8mg -> GO086-1）
        detail_map = {}
        for line in (invest_detail or "").split("\n"):
            m = re.search(r"(3\.6mg|10\.8mg)", line)
            if m:
                detail_map["GO086" if m.group(1) == "3.6mg" else "GO086-1"] = line.strip()
        # 行1: GO086 全字段；行2: GO086-1 仅可拆字段
        g086 = f4_rd_row(r, codes[0], spec_map.get("GO086"), date_map.get("GO086"),
                         detail_map.get("GO086"), inv_map.get("GO086"), sort_)
        g086_1 = f4_rd_row(r, codes[1], spec_map.get("GO086-1"), date_map.get("GO086-1"),
                           detail_map.get("GO086-1"), inv_map.get("GO086-1"), None)
        # 行2 清空行级字段（仅保留 代码/英文名/规格/时间/类别/管线/投入）
        for idx in [7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25,
                    26, 27, 28, 29, 30, 31, 32, 33, 37, 40, 41, 42, 43, 44, 45, 46]:
            g086_1[idx] = None
        f4r.append(g086)
        f4r.append(g086_1)
    else:
        f4r.append(f4_rd_row(r, code, clean(r.get("P")), parse_date(r.get("E")),
                             invest_detail, invest_val, sort_))
print(f"F4研发阶段: {len(f4r)} 条")
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "数据"
write_sheet(ws, F4_RD, f4r)
wb.save(os.path.join(OUT, "F4-制剂管线维护表单_研发阶段_补充_20260817.xlsx"))

# ============ 6. F5 原料药管线维护表单（已获批版） ============
F5_APPROVED = ["管线类型", "已获批 - 排序", "产品代码", "产品名称", "原料药研发阶段",
    "外购API质量", "厂家资料及配合度", "API厂家情况", "已获批 - 备注", "提交人", "创建时间", "修改时间"]
f5a = []
for i, r in enumerate(sheet_rows("原料药已获批 ", 2), 2):
    code = clean(r.get("B"))
    if not code:
        continue
    f5a.append(["已获批", clean(r.get("A")), code, clean(r.get("C")), clean(r.get("D")),
                clean(r.get("E")), clean(r.get("F")), clean(r.get("G")), clean(r.get("H")),
                None, None, None])
print(f"F5已获批: {len(f5a)} 条")
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "数据"
write_sheet(ws, F5_APPROVED, f5a)
wb.save(os.path.join(OUT, "F5-原料药管线维护表单_已获批_补充_20260817.xlsx"))

# ============ 7. F5 原料药管线维护表单（研发阶段版 20列） ============
F5_RD = ["研发阶段 - 排序", "管线类型", "产品代码", "产品名称", "制剂项目阶段", "制剂研发顺序",
    "原料药项目阶段", "项目负责人", "科室", "项目关键里程碑", "原料药研发阶段", "外购API质量",
    "厂家资料及配合度", "API厂家情况", "状态（一所补充）", "PV情况", "技术难度", "提交人",
    "创建时间", "修改时间"]
f5r = []
for i, r in enumerate(sheet_rows("原料药、辅料研发阶段", 3), 3):
    code = clean(r.get("B"))
    if not code:
        continue
    f5r.append([clean(r.get("A")), "研发阶段", code, clean(r.get("C")),
                clean(r.get("D")), clean(r.get("E")), None, clean(r.get("G")),
                clean(r.get("H")), clean(r.get("I")), clean(r.get("F")),
                clean(r.get("M")), clean(r.get("N")), clean(r.get("O")),
                clean(r.get("J")), clean(r.get("K")), clean(r.get("L")), None, None, None])
print(f"F5研发阶段: {len(f5r)} 条")
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "数据"
write_sheet(ws, F5_RD, f5r)
wb.save(os.path.join(OUT, "F5-原料药管线维护表单_研发阶段_补充_20260817.xlsx"))

# ============ 8. F5 原料药管线维护表单（待已申报版 24列） ============
F5_PENDING = ["（待）已申报 - 排序", "管线类型", "产品代码", "产品名称", "制剂项目阶段",
    "制剂研发顺序", "原料药项目阶段", "原料药研发阶段", "项目负责人", "科室", "项目关键里程碑",
    "中国注册", "美国注册", "欧洲注册", "外购API质量", "厂家资料及配合度", "API厂家情况",
    "状态（一所补充）", "PV情况", "技术难度", "（待）已申报 - 备注", "提交人", "创建时间", "修改时间"]
f5p = []
for i, r in enumerate(sheet_rows("原料药、辅料（待）已申报", 4), 4):
    code = clean(r.get("B"))
    if not code:
        continue
    # 项目关键里程碑 = 中国注册/美国注册/欧洲注册 合并
    node = []
    for col, label in [("I", "中国注册"), ("J", "美国注册"), ("K", "欧洲注册")]:
        v = clean(r.get(col))
        if v:
            node.append(f"{label}：{v}")
    f5p.append([clean(r.get("A")), "（待）已申报", code, clean(r.get("C")),
                clean(r.get("D")), clean(r.get("E")), clean(r.get("F")), None,
                clean(r.get("G")), clean(r.get("H")),
                "\n".join(node) if node else None,
                clean(r.get("I")), clean(r.get("J")), clean(r.get("K")),
                clean(r.get("O")), clean(r.get("P")), clean(r.get("Q")),
                clean(r.get("L")), clean(r.get("M")), clean(r.get("N")),
                clean(r.get("R")), None, None, None])
print(f"F5待已申报: {len(f5p)} 条")
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "数据"
write_sheet(ws, F5_PENDING, f5p)
wb.save(os.path.join(OUT, "F5-原料药管线维护表单_待已申报_补充_20260817.xlsx"))

print("\n全部生成完成 ->", OUT)
