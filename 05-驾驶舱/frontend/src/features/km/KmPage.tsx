import { useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Flex, Progress, Select, Space, Statistic, Table, Tag, Typography } from 'antd';
import { useSearchParams } from 'react-router';
import { request } from '../../api/client';
import { useBoard } from '../../app/BoardProvider';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { KmRowEditor } from './KmRowEditor';
import { normalizeChain } from './fields';
import { Attachments } from './Attachments';
import type { KmAlerts, KmMeta, KmModule, KmRow } from './types';
import { FormulaSection } from './FormulaSection';
import { FdaSection } from './FdaSection';
import { TemplateBox } from './TemplateBox';
import { StabilitySection } from './StabilitySection';

export function KmPage({ onChanged }: { onChanged: () => void }) {
  const { snapshot } = useBoard();
  const [params, setParams] = useSearchParams();
  const [meta, setMeta] = useState<KmMeta | null>(null), [alerts, setAlerts] = useState<KmAlerts>({ alerts: [], counts: {} });
  const [rows, setRows] = useState<KmRow[]>([]), [loading, setLoading] = useState(false), [error, setError] = useState('');
  const [loadedKey, setLoadedKey] = useState('');
  const [editing, setEditing] = useState<{ code: string; module: KmModule; row?: KmRow } | null>(null), [dirty, setDirty] = useState(false);
  const [extraDirty, setExtraDirty] = useState<Record<string, boolean>>({});
  const anyDirty = dirty || Object.values(extraDirty).some(Boolean);
  const [revision, setRevision] = useState(0), generation = useRef(0), cache = useRef<Record<string, KmRow[]>>({});
  const [page, setPage] = useState(1);
  const located = useRef('');
  const scopeKey = JSON.stringify(snapshot?.context.bootstrap);
  const code = params.get('code') || meta?.projects[0]?.code || '';
  const moduleKey = params.get('module') || meta?.modules[0]?.key || 'ref';
  const module = meta?.modules.find((item) => item.key === moduleKey), project = meta?.projects.find((item) => item.code === code);
  const highlighted = params.get('row') || '';
  const activeKey = `${moduleKey}|${code}`;
  const visibleRows = loadedKey === activeKey ? rows : [];
  const canEdit = !!meta?.canEdit && !!snapshot?.context.bootstrap.flags.edit;
  useEffect(() => {
    if (meta?.projects.length && !params.get('code')) setParams({ code: meta.projects[0].code, module: moduleKey }, { replace: true });
  }, [meta, params, setParams, moduleKey]);
  useEffect(() => {
    let active = true;
    setMeta(null); setRows([]); cache.current = {}; setEditing(null); setDirty(false); setExtraDirty({});
    void Promise.all([request<KmMeta>('/api/km/meta'), request<KmAlerts>('/api/alerts')])
      .then(([metadata, warnings]) => { if (active) { setMeta(metadata); setAlerts(warnings); } })
      .catch((failure) => { if (active) setError((failure as Error).message); });
    return () => { active = false; };
  }, [scopeKey]);
  useEffect(() => {
    const current = ++generation.current;
    setRows([]); setLoadedKey(''); setError(''); setPage(1);
    if (!module?.enabled || !project) return;
    const key = `${module.key}|${project.code}`;
    if (cache.current[key]) { setRows(cache.current[key]); setLoadedKey(key); setLoading(false); return; }
    setLoading(true);
    void request<{ rows: KmRow[] }>(`/api/km/${encodeURIComponent(module.key)}?code=${encodeURIComponent(project.code)}`)
      .then((data) => { if (current === generation.current) { cache.current[key] = data.rows; setRows(data.rows); setLoadedKey(key); } })
      .catch((failure) => { if (current === generation.current) setError((failure as Error).message); })
      .finally(() => { if (current === generation.current) setLoading(false); });
    return () => { generation.current++; };
  }, [project, module, revision]);
  useEffect(() => { setEditing(null); setDirty(false); setExtraDirty({}); }, [code, moduleKey]);
  useEffect(() => {
    if (!highlighted || loading || loadedKey !== activeKey || !rows.length) return;
    const targetKey = `${code}|${moduleKey}|${highlighted}`;
    if (located.current === targetKey) return;
    const index = rows.findIndex((row) => row.rowKey === highlighted);
    if (index >= 0 && page !== Math.floor(index / 50) + 1) { setPage(Math.floor(index / 50) + 1); return; }
    const row = document.querySelector(`[data-km-row="${CSS.escape(highlighted)}"]`);
    row?.scrollIntoView({ block: 'center' }); (row as HTMLElement | null)?.focus({ preventScroll: true });
    if (row) located.current = targetKey;
  }, [highlighted, loading, rows, page, code, moduleKey, loadedKey, activeKey]);
  useEffect(() => {
    if (!anyDirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard); return () => window.removeEventListener('beforeunload', guard);
  }, [anyDirty]);
  async function refresh() {
    if (!module || !project) return;
    const [latest, warnings] = await Promise.all([request<{ rows: KmRow[] }>(`/api/km/${encodeURIComponent(module.key)}?code=${encodeURIComponent(project.code)}`), request<KmAlerts>('/api/alerts')]);
    const key = `${module.key}|${project.code}`;
    cache.current = { [key]: latest.rows }; setRows(latest.rows); setLoadedKey(key); setAlerts(warnings); onChanged();
  }
  function select(nextCode: string, nextModule = moduleKey) { setParams({ code: nextCode, module: nextModule }); }
  const warnings = alerts.alerts.filter((item) => item.code === code);
  return <section className="business-page"><UnsavedChangesGuard dirty={anyDirty} />
    <Typography.Title level={3}>关键指标</Typography.Title>
    {error && <Alert type="error" showIcon title={error} action={<Button onClick={() => {
      if (meta) { cache.current = {}; setRevision((before) => before + 1); }
      else void request<KmMeta>('/api/km/meta').then(setMeta).catch((failure: Error) => setError(failure.message));
    }}>重新读取</Button>} />}
    {meta && <><Flex gap="small" align="center" wrap><Typography.Text strong>项目</Typography.Text><Select showSearch aria-label="关键指标项目" style={{ minWidth: 330, maxWidth: '100%' }} value={project?.code}
      options={meta.projects.map((item) => ({ value: item.code, label: `${item.code}${item.name ? ` — ${item.name}` : ''}（${item.dept} / ${item.owner}）` }))}
      optionFilterProp="label" onChange={(value) => select(value)} />
      {project?.parent && <Typography.Text type="secondary">主项目：{project.parent}</Typography.Text>}</Flex>
      {!project && <Alert type="warning" title="项目不存在或不在当前可见范围内，请选择获准的项目。" />}
      <div className="business-kpis"><Card size="small"><Statistic title="专项台账" value={meta.modules.length} suffix="个" /><Typography.Text type="secondary">{meta.modules.filter((item) => item.enabled).length}个开放填报</Typography.Text></Card>
        <Card size="small"><Statistic title="本项目到期预警" value={warnings.filter((item) => item.level !== 'gray').length} suffix="条" /><Typography.Text type="secondary">已逾期{warnings.filter((item) => item.level === 'bad').length} · 临期{warnings.filter((item) => item.level === 'warn').length}</Typography.Text></Card>
        <Card size="small"><Statistic title="缺日期锚点" value={warnings.filter((item) => item.level === 'gray').length} suffix="条" /><Typography.Text type="secondary">缺日期不会自动提醒</Typography.Text></Card></div>
      <div className="km-module-matrix">{meta.modules.map((item) => <Card key={item.key} size="small" hoverable role="button" tabIndex={0}
        aria-label={`专项：${item.title}`} aria-pressed={moduleKey === item.key}
        className={moduleKey === item.key ? 'km-module-selected' : ''} onClick={() => select(code, item.key)} onKeyDown={(event) => { if (['Enter', ' '].includes(event.key)) { event.preventDefault(); select(code, item.key); } }}>
        <Space wrap><Typography.Text strong>{item.icon} {item.title}</Typography.Text>{item.draft && <Tag color="orange">建议稿</Tag>}
          <Badge count={warnings.filter((warning) => warning.module === item.key && warning.level !== 'gray').length} /></Space>
        <Typography.Paragraph type="secondary">锚点：{item.anchorLabel}</Typography.Paragraph>
      </Card>)}</div>
      {module && project && <Card size="small" title={`${module.title} · ${code} · 台账`} extra={canEdit && module.enabled && <Button type="primary" disabled={loading || loadedKey !== activeKey} onClick={() => setEditing({ code, module })}>新增台账行</Button>}>
        {!module.enabled ? <Alert type="info" title="本专项字段口径尚未确认，暂不开放填报。" /> : <>
          {module.draft && <Alert type="warning" title="字段为建议稿，请专业口径负责人确认字段、日期锚点和预警提前量。" />}
          {module.chain.length > 0 && <Typography.Paragraph type="secondary">进度链：{module.chain.join(' → ')}。逐步填写完成日期，留空为未完成；{module.anchorLabel}。</Typography.Paragraph>}
          <Table<KmRow> size="small" rowKey="rowKey" loading={loading || loadedKey !== activeKey} dataSource={visibleRows} scroll={{ x: 'max-content' }} pagination={{ current: page, onChange: setPage, pageSize: 50, showSizeChanger: false }}
            rowClassName={(row) => row.rowKey === highlighted ? 'km-highlighted-row' : ''} onRow={(row) => ({ 'data-km-row': row.rowKey, tabIndex: -1,
              onDoubleClick: () => setEditing({ code, module, row }) })}
            columns={[{ key: 'actions', title: '操作', fixed: 'left', width: 80, render: (_value, row) => <Button size="small" onClick={() => setEditing({ code, module, row })}>{canEdit ? '编辑' : '查看'}</Button> },
              ...module.fields.filter((field) => field.kind !== 'longtext' || field.key === 'desc' || module.key === 'nc' && field.key === 'note').map((field) => ({
                key: field.key, title: field.label, dataIndex: field.key, width: field.kind === 'chain' ? 230 : 180,
                render: (value: unknown) => field.kind === 'chain' ? <Progress size="small" percent={Math.round(normalizeChain(value, module.chain.length).filter(Boolean).length / Math.max(1, module.chain.length) * 100)} />
                  : field.kind === 'attach' ? <Typography.Text type="secondary">详情中维护附件</Typography.Text>
                    : <Typography.Text title={String(value ?? '')} strong={field.key === module.anchorField}>{String(value ?? '') || '—'}</Typography.Text>,
              }))]} locale={{ emptyText: '本项目还没有这个专项的记录' }} />
          <Typography.Paragraph type="secondary">共{visibleRows.length}行；点击编辑/查看打开详情。</Typography.Paragraph>
          <Attachments key={`${code}-${module.key}`} location={{ code, module: module.key, rowKey: '', sectionKey: '' }} canEdit={canEdit} title="专项附件" />
        </>}
      </Card>}
    </>}
    {module?.enabled && project && <>
      {module.key === 'frm' && <FormulaSection key={`${code}-frm`} code={code} module={module} canEdit={canEdit} onSaved={refresh}
        onDirty={(value) => setExtraDirty((before) => before.formula === value ? before : { ...before, formula: value })} />}
      {module.key === 'fda' && <FdaSection key={`${code}-fda`} code={code} module={module} canEdit={canEdit} onSaved={refresh}
        onDirty={(value) => setExtraDirty((before) => before.fda === value ? before : { ...before, fda: value })} />}
      {['dos', 'dev'].includes(module.key) && <TemplateBox key={`${code}-${module.key}`} code={code} module={module} canEdit={canEdit} onSaved={refresh} />}
      {module.key === 'stb' && <StabilitySection key={`${code}-stb`} code={code} rows={visibleRows} canEdit={canEdit} onSaved={refresh}
        onDirty={(value) => setExtraDirty((before) => before.stability === value ? before : { ...before, stability: value })} />}
    </>}
    {editing && <KmRowEditor key={`${editing.code}-${editing.module.key}-${editing.row?.rowKey ?? 'new'}`} code={editing.code} module={editing.module} row={editing.row}
      canEdit={canEdit} onDirty={setDirty} onSaved={refresh} onClose={() => { setEditing(null); setDirty(false); }} />}
  </section>;
}
