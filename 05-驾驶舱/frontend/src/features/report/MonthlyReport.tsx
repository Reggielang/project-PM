import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, DatePicker, Modal, Space, Typography } from 'antd';
import dayjs from 'dayjs';
import type { UiSnapshot } from '../../api/types';
import { request } from '../../api/client';
import { downloadBlob } from '../../api/files';
import { auditEntry, writeAudit } from '../../domain/audit';
import { defaultReportMonth, reportCsv, reportDoc, reportModel } from '../../domain/monthlyReport';

export function MonthlyReport({ snapshot, onClose }: { snapshot: UiSnapshot; onClose: () => void }) {
  const [source,setSource] = useState(snapshot);
  const [now] = useState(() => new Date());
  const [month, setMonth] = useState(() => defaultReportMonth(now));
  const [exporting, setExporting] = useState('');
  const [error, setError] = useState('');
  const [loaded,setLoaded] = useState('');
  const ready = !snapshot.context.annual || loaded === month;
  useEffect(() => {
    if (!snapshot.context.annual) return;
    const controller = new AbortController();
    setError(''); setLoaded('');
    void request<UiSnapshot>('/api/ui-context?reportMonth=' + month, { signal:controller.signal }).then(data => {
      if (controller.signal.aborted) return;
      if (!data.context.annual?.reportGoals || data.context.annual.year !== Number(month.slice(0,4))) throw Error('报告月数据不匹配');
      setSource(data); setLoaded(month);
    }).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  },[month,snapshot]);
  const busy = useRef(false);
  const { message } = App.useApp();
  const model = reportModel(source, month, now);
  const allowed = ready && source.context.bootstrap.flags.exportMonthly;
  async function exportReport(format: 'doc' | 'csv') {
    if (busy.current || !allowed) return;
    busy.current = true; setExporting(format); setError('');
    try {
      const file = format === 'doc' ? reportDoc(model) : reportCsv(model);
      await request('/api/files', { method: 'POST', body: { category: 'report', filename: file.filename, content: file.content } });
      downloadBlob(new Blob(['\uFEFF', file.content], { type: `${file.mime};charset=utf-8` }), file.filename);
      const warning = await writeAudit([auditEntry(source.context.bootstrap, 'overview',
        format === 'doc' ? '导出月度工作报告' : '导出月度数据明细', `报告月份：${month}`)]);
      if (warning) void message.warning(warning);
    } catch (failure) { setError((failure as Error).message); }
    finally { busy.current = false; setExporting(''); }
  }
  return <Modal open centered className="monthly-report-modal" title={model.title} width={1240} onCancel={onClose} footer={<Space wrap>
    <Button type="primary" disabled={!allowed || !!exporting} loading={exporting === 'doc'} onClick={() => void exportReport('doc')}>导出 Word（.doc）</Button>
    <Button disabled={!allowed || !!exporting} loading={exporting === 'csv'} onClick={() => void exportReport('csv')}>导出数据明细（.csv）</Button>
  </Space>}>
    <Space className="report-summary" wrap><Typography.Text>报告月份</Typography.Text><DatePicker picker="month" aria-label="报告月份"
      value={dayjs(month)} format="YYYY-MM" allowClear={false} inputReadOnly disabled={!!exporting}
      disabledDate={(date) => date.format('YYYY-MM') > defaultReportMonth(now)}
      onChange={(date) => { if (date) setMonth(date.format('YYYY-MM')); }} /><span>范围：{model.scope} ｜ 生成时间 {model.generatedAt}</span></Space>
    {error && <Alert type="error" showIcon title={error} />}
    {!ready ? (!error && <Typography.Text>正在读取报告年度数据…</Typography.Text>) : <Typography className="monthly-report-preview">
      <Typography.Paragraph type="secondary">按当前记录生成，非历史快照</Typography.Paragraph>
      {model.sections.map((section, index) => <section key={section.title}>
        <Typography.Title level={5}>{section.title}</Typography.Title>
        {section.paragraphs.map((paragraph) => <Typography.Paragraph key={paragraph}>{paragraph}</Typography.Paragraph>)}
        {section.items.length ? <ol>{section.items.map((item, index) => <li key={index}>{item.map((line, i) => <div key={i}>{line}</div>)}</li>)}</ol>
          : index < model.sections.length - 1 && <Typography.Paragraph type="secondary">无</Typography.Paragraph>}
      </section>)}
    </Typography>}
  </Modal>;
}
