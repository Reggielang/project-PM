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
    setRows([]); setLoadedKey(''); setError('');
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
    const row = document.querySelector(`[data-km-row="${CSS.escape(highlighted)}"]`);
    row?.scrollIntoView({ block: 'center' }); (row as HTMLElement | null)?.focus({ preventScroll: true });
    if (row) located.current = targetKey;
  }, [highlighted, loading, rows, code, moduleKey, loadedKey, activeKey]);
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
  return <section className="business-page km-page"><UnsavedChangesGuard dirty={anyDirty} />
    <Typography.Title level={3}>关键指标</Typography.Title>
    {error && <Alert type="error" showIcon title={error} action={<Button onClick={() => {
      if (meta) { cache.current = {}; setRevision((before) => before + 1); }
      else void request<KmMeta>('/api/km/meta').then(setMeta).catch((failure: Error) => setError(failure.message));
    }}>重新读取</Button>} />}
    {meta && <><Flex gap="small" align="center" wrap><Typography.Text>项目</Typography.Text><Select showSearch aria-label="关键指标项目" style={{ width: 420, maxWidth: '100%' }} value={project?.code}
      options={meta.projects.map((item) => ({ value: item.code, label: `${item.code}${item.name ? ` · ${item.name}` : ''}${item.parent ? `（主数据 ${item.parent}）` : ''}` }))}
      optionFilterProp="label" onChange={(value) => select(value)} />
      <Typography.Text type="secondary">共 {meta.projects.length} 个可见项目{meta.scope === 'all' ? '' : '（已按可见范围过滤）'}</Typography.Text></Flex>
      {!project && <Alert type="warning" title="项目不存在或不在当前可见范围内，请选择获准的项目。" />}
      <div className="business-kpis"><Card size="small"><Statistic title="专项台账" value={meta.modules.length} suffix="个" /><Typography.Text type="secondary">{meta.modules.filter((item) => item.enabled).length} 个已开放填报</Typography.Text></Card>
        <Card size="small" className={warnings.some((item) => item.level === 'bad') ? 'metric-bad' : warnings.some((item) => item.level === 'warn') ? 'metric-warn' : 'metric-ok'}><Statistic title="本项目到期预警" value={warnings.filter((item) => item.level !== 'gray').length} suffix="条" /><Typography.Text type="secondary">{warnings.filter((item) => item.level === 'bad').length} 条已过期 / {warnings.filter((item) => item.level === 'warn').length} 条临近</Typography.Text></Card>
        <Card size="small" className={warnings.some((item) => item.level === 'gray') ? 'metric-warn' : ''}><Statistic title="缺日期锚点" value={warnings.filter((item) => item.level === 'gray').length} suffix="条" /><Typography.Text type="secondary">{warnings.some((item) => item.level === 'gray') ? '这些行不会自动提醒' : '锚点齐全'}</Typography.Text></Card><Card size="small"><Statistic title="当前项目" value={code} /><Typography.Text type="secondary">{meta.scope === 'all' ? '可见全部项目' : '按可见范围过滤'}</Typography.Text></Card></div>
      <Card size="small" title={<>十四个专项 <Typography.Text type="secondary">{code}</Typography.Text></>} extra="点卡片切换下方台账"><div className="km-module-matrix">{meta.modules.map((item) => <Card key={item.key} size="small" hoverable role="button" tabIndex={0}
        aria-label={`专项：${item.title}`} aria-pressed={moduleKey === item.key}
        className={[moduleKey === item.key ? 'km-module-selected' : '', warnings.some((warning) => warning.module === item.key && warning.level !== 'gray') ? 'km-module-alert' : item.draft ? 'km-module-draft' : ''].join(' ')} onClick={() => select(code, item.key)} onKeyDown={(event) => { if (['Enter', ' '].includes(event.key)) { event.preventDefault(); select(code, item.key); } }}>
        <Space wrap><Typography.Text strong>{item.icon} {item.title}</Typography.Text>{item.draft && <Tag color="orange">建议稿</Tag>}
          <Badge count={warnings.filter((warning) => warning.module === item.key && warning.level !== 'gray').length} /></Space>
        <div className="km-anchor-note"><b>锚点</b> {item.anchorLabel}</div>
      </Card>)}</div></Card>
      {module && project && <Card size="small" title={<>{module.icon} {module.title} · 台账 <small className="detail-muted">{code}</small></>} extra={canEdit && module.enabled && <Button type="primary" disabled={loading || loadedKey !== activeKey} onClick={() => setEditing({ code, module })}>＋ 新增一行</Button>}>
        {!module.enabled ? <Alert type="info" title="本专项字段口径尚未确认，暂不开放填报。" /> : <>
          {module.draft && <Alert type="warning" title="字段为建议稿，请专业口径负责人确认字段、日期锚点和预警提前量。" />}
          {module.chain.length > 0 && <div className="km-chain-note">{module.key === 'ref' ? '采购' : ''}进度{module.chain.length === 10 ? '十步' : '链'}：{module.chain.join(' → ')}。点击编辑打开详情逐步勾选。{module.anchorLabel}</div>}
          <Table<KmRow> size="small" rowKey="rowKey" loading={loading || loadedKey !== activeKey} dataSource={visibleRows} scroll={{ x: 'max-content' }} pagination={false}
            rowClassName={(row) => row.rowKey === highlighted ? 'km-highlighted-row' : ''} onRow={(row) => ({ 'data-km-row': row.rowKey, tabIndex: -1, onClick: () => setEditing({ code, module, row }) })}
            columns={[...(canEdit ? [{ key: 'actions', title: '操作', fixed: 'left' as const, width: 64, render: (_value: unknown, row: KmRow) => <Button size="small" onClick={(event) => { event.stopPropagation(); setEditing({ code, module, row }); }}>编辑</Button> }] : []),
              ...module.fields.filter((field) => field.kind !== 'longtext' || field.key === 'desc' || module.key === 'nc' && field.key === 'note').map((field) => ({
                key: field.key, title: field.label, dataIndex: field.key, width: field.kind === 'chain' ? 128 : undefined,
                render: (value: unknown) => field.kind === 'chain' ? <><Progress size="small" showInfo={false} style={{ width:70 }} percent={Math.round(normalizeChain(value, module.chain.length).filter(Boolean).length / Math.max(1, module.chain.length) * 100)} /> {normalizeChain(value, module.chain.length).filter(Boolean).length}/{module.chain.length}
                    {normalizeChain(value, module.chain.length).filter(Boolean).length > 0 && <div className="detail-muted">最近 {normalizeChain(value, module.chain.length).filter(Boolean).sort().at(-1)}</div>}</>
                  : field.kind === 'attach' ? <Typography.Text type="secondary">{Array.isArray(value) && value.length ? `${value.length} 张` : 'P2 提供'}</Typography.Text>
                    : field.kind === 'enum' && value ? <span className={`km-value-tag ${['已办理','已解除'].includes(String(value)) ? 'ok' : value === '待决策' ? 'warn' : 'gray'}`}>{String(value)}</span>
                    : <Typography.Text title={String(value ?? '')} strong={field.key === module.anchorField}>{String(value ?? '').length > 40 ? String(value).slice(0,40) + '…' : String(value ?? '') || '—'}</Typography.Text>,
              }))]} locale={{ emptyText: '本项目还没有这个专项的记录' }} />
          <Typography.Paragraph className="table-hint" type="secondary">{canEdit ? '点击每行左侧的「编辑」按钮进入编辑。' : '点击行查看详情。'}共 {visibleRows.length} 行。</Typography.Paragraph>
          <Attachments key={`${code}-${module.key}`} location={{ code, module: module.key, rowKey: '', sectionKey: '' }} canEdit={canEdit} title="专项公共附件" />
          <>
      {module.key === 'frm' && <FormulaSection key={`${code}-frm`} code={code} module={module} canEdit={canEdit} onSaved={refresh}
        onDirty={(value) => setExtraDirty((before) => before.formula === value ? before : { ...before, formula: value })} />}
      {module.key === 'fda' && <FdaSection key={`${code}-fda`} code={code} module={module} canEdit={canEdit} onSaved={refresh}
        onDirty={(value) => setExtraDirty((before) => before.fda === value ? before : { ...before, fda: value })} />}
      {['dos', 'dev'].includes(module.key) && <TemplateBox key={`${code}-${module.key}`} code={code} module={module} canEdit={canEdit} onSaved={refresh} />}
      {module.key === 'stb' && <StabilitySection key={`${code}-stb`} code={code} rows={visibleRows} canEdit={canEdit} onSaved={refresh}
        onDirty={(value) => setExtraDirty((before) => before.stability === value ? before : { ...before, stability: value })} />}
          </>

        </>}
      </Card>}
    </>}
    {editing && <KmRowEditor key={`${editing.code}-${editing.module.key}-${editing.row?.rowKey ?? 'new'}`} code={editing.code} module={editing.module} row={editing.row}
      canEdit={canEdit} onDirty={setDirty} onSaved={refresh} onClose={() => { setEditing(null); setDirty(false); }} />}
  </section>;
}
