import { useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Checkbox, Collapse, Drawer, Input, Segmented, Space, Tag, Typography } from 'antd';
import { BellOutlined } from '@ant-design/icons';
import { useLocation, useNavigate } from 'react-router';
import type { UiSnapshot } from '../../api/types';
import { request } from '../../api/client';
import type { KmAlert, KmAlerts } from './types';
import { rowsOf } from '../../domain/fields';

export function AlertBell({ source, revision }: { source: UiSnapshot; revision: number }) {
  const [result, setResult] = useState<KmAlerts>({ alerts: [], counts: {} }), [open, setOpen] = useState(false);
  const [scope, setScope] = useState('all'), [level, setLevel] = useState('all'), [search, setSearch] = useState(''), [gray, setGray] = useState(false);
  const [error, setError] = useState(''), [reload, setReload] = useState(0), generation = useRef(0);
  const navigate = useNavigate(), location = useLocation();
  const currentCode = new URLSearchParams(location.search).get('code') || '';
  const scopeKey = JSON.stringify(source.context.bootstrap);
  useEffect(() => {
    const current = ++generation.current, controller = new AbortController();
    setResult({ alerts: [], counts: {} }); setError('');
    void request<KmAlerts>('/api/alerts', { signal: controller.signal })
      .then((data) => { if (current === generation.current) setResult(data); })
      .catch((failure) => { if (current === generation.current) setError((failure as Error).message); });
    return () => { generation.current++; controller.abort(); };
  }, [scopeKey, revision, reload]);
  const projects = rowsOf(source, 'projects');
  const label = (code: string) => { const project = projects.find((row) => row.code === code); return project?.name ? `${code} — ${project.name}` : code; };
  const scoped = result.alerts.filter((item) => (scope !== 'current' || item.code === currentCode)
    && `${label(item.code)} ${item.title}`.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));
  const shown = scoped.filter((item) => item.level === 'gray' ? gray && level === 'all' : level === 'all' || item.level === level);
  function locate(item: KmAlert) {
    setOpen(false);
    void navigate(`/km?${new URLSearchParams({ code: item.code, module: item.module, row: item.rowKey })}`);
  }
  const card = (item: KmAlert, index: number) => <Card key={`${item.code}-${item.rowKey}-${index}`} size="small" title={<Space wrap><Tag color={item.level === 'bad' ? 'red' : item.level === 'warn' ? 'orange' : 'default'}>{item.level === 'bad' ? '已逾期' : item.level === 'warn' ? '临期' : '缺日期'}</Tag>{item.title}</Space>}
    extra={<Button size="small" onClick={() => locate(item)}>定位台账</Button>}>
    <Typography.Paragraph style={{ whiteSpace: 'pre-wrap' }}>{item.detail}</Typography.Paragraph><Typography.Text type="secondary">{item.moduleTitle} · {label(item.code)}</Typography.Text>
    {(item.reasons?.length ?? 0) > 1 && <Collapse size="small" items={[{ key: 'reasons', label: `查看全部${item.reasons!.length}项原因`, children: item.reasons!.map((reason, i) => <Typography.Paragraph key={i}><Typography.Text strong>{reason.title}：</Typography.Text>{reason.detail}</Typography.Paragraph>) }]} />}
  </Card>;
  return <><Badge count={result.alerts.filter((item) => item.level !== 'gray').length} overflowCount={999}><Button icon={<BellOutlined />} aria-label="到期预警" onClick={() => {
    setScope(location.pathname === '/km' && currentCode ? 'current' : 'all'); setLevel('all'); setSearch(''); setGray(false); setOpen(true);
  }}>到期预警</Button></Badge>
    <Drawer open={open} title="到期与超期事项" size={620} onClose={() => setOpen(false)}>
      {error && <Alert type="warning" showIcon title={error} action={<Button onClick={() => setReload((before) => before + 1)}>重新读取</Button>} />}
      <Space orientation="vertical" style={{ width: '100%' }}>
        <Segmented aria-label="预警项目范围" value={scope} options={[{ value: 'all', label: '全部项目' }, { value: 'current', label: '当前项目', disabled: !currentCode || location.pathname !== '/km' }]}
          onChange={(value) => { setScope(String(value)); setGray(false); setSearch(''); }} />
        <Input.Search aria-label="预警项目搜索" placeholder="搜索项目代码、名称或预警标题" value={search} onChange={(event) => setSearch(event.target.value)} />
        <Segmented aria-label="预警等级" value={level} options={[{ value: 'all', label: `全部 ${scoped.filter((item) => item.level !== 'gray').length}` },
          { value: 'bad', label: `已逾期 ${scoped.filter((item) => item.level === 'bad').length}` }, { value: 'warn', label: `临期 ${scoped.filter((item) => item.level === 'warn').length}` }]}
          onChange={(value) => { setLevel(String(value)); setGray(false); }} />
        {scope === 'current' ? shown.map(card) : <Collapse items={[...new Set(shown.map((item) => item.code))].map((code) => ({ key: code,
          label: `${label(code)} · 已逾期${shown.filter((item) => item.code === code && item.level === 'bad').length} · 临期${shown.filter((item) => item.code === code && item.level === 'warn').length}`,
          children: <Space orientation="vertical" style={{ width: '100%' }}>{shown.filter((item) => item.code === code).map(card)}</Space>,
        }))} />}
        {!shown.length && <Typography.Paragraph type="secondary">当前筛选下没有到期事项。</Typography.Paragraph>}
        {level === 'all' && scoped.some((item) => item.level === 'gray') && <Checkbox checked={gray} onChange={(event) => setGray(event.target.checked)}>另有{scoped.filter((item) => item.level === 'gray').length}行缺日期锚点（默认收起）</Checkbox>}
        <Typography.Paragraph type="secondary">日期和进度预警按台账行合并计数，展开可查看全部原因。完成状态及实际日期会消除对应提醒；有效期和质量风险仍保留。</Typography.Paragraph>
      </Space>
    </Drawer>
  </>;
}
