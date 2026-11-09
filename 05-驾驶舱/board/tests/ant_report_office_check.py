# -*- coding: utf-8 -*-
"""使用单独的Word/Excel实例原生打开本次合成报告；不改变文件及用户的Office实例。"""
from pathlib import Path
import json
import win32com.client

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "output/ant-design-frontend/report-ai"


def main():
    result = json.loads((OUT / "result.json").read_text(encoding="utf-8"))
    doc_path, csv_path = [OUT / name for name in result["archives"]]
    month = doc_path.stem.rsplit("_", 1)[-1]
    word = win32com.client.DispatchEx("Word.Application")
    document = None
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3
        document = word.Documents.Open(str(doc_path), ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False)
        assert f"研发项目月度工作报告（{month}）" in document.Content.Text
        assert "<script>不执行</script>" in document.Content.Text
        assert "财务数据截止：2026-09" in document.Content.Text
        pdf_path = OUT / "report-word-preview.pdf"
        document.ExportAsFixedFormat(str(pdf_path), 17)
        print("Microsoft Word: opened downloaded .doc, checked title/month/literal HTML/finance cutoff, exported PDF", flush=True)
    finally:
        if document is not None: document.Close(False)
        word.Quit()
    excel = win32com.client.DispatchEx("Excel.Application")
    workbook = None
    try:
        excel.Visible = False
        excel.DisplayAlerts = False
        excel.AutomationSecurity = 3
        workbook = excel.Workbooks.Open(str(csv_path), ReadOnly=True, Local=True)
        worksheet = workbook.Worksheets(1)
        assert worksheet.Cells(1, 1).Text == "研发项目月度报告 · 数据明细"
        assert worksheet.Cells(3, 1).Text == "报告月份"
        assert "P1" in str(worksheet.UsedRange.Value)
        print(f"Microsoft Excel: opened downloaded .csv, checked headers and P1, used rows={worksheet.UsedRange.Rows.Count}", flush=True)
    finally:
        if workbook is not None: workbook.Close(False)
        excel.Quit()
    print("Office report open checks: PASS; exported PDF remains DLP-protected, visual layout not verified", flush=True)


if __name__ == "__main__": main()
