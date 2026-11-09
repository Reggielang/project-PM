import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Space, Tag, Typography } from 'antd';
import { request } from '../../api/client';
import type { UiSnapshot } from '../../api/types';
import { aiRule, analysisPrompt, cleanAnalysis, type AnalysisPage } from '../../domain/ai';
import { auditEntry, writeAudit } from '../../domain/audit';
import { pageLabels } from '../../app/navigation';

interface Analysis { content?: string; at?: string; cached?: boolean }
export function AnalysisPanel({ source, page, staffDepartments, staffStages }: {
  source: UiSnapshot; page: AnalysisPage; staffDepartments?: string[]; staffStages?: string[];
}) {
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [loading, setLoading] = useState(true), [running, setRunning] = useState(false), [error, setError] = useState('');
  const busy = useRef(false), generation = useRef(0);
  const { message } = App.useApp();
  const identity = source.context.bootstrap, asOf = source.context.defaultMonth;
  const scopeKey = JSON.stringify([identity.userId, identity.scope, identity.dept, identity.person, identity.configuredRole, identity.allowedPages]);
  const rule = aiRule(source, page, staffDepartments, staffStages);
  useEffect(() => {
    const current = ++generation.current, controller = new AbortController();
    setAnalysis(null); setLoading(true); setError(''); setRunning(false); busy.current = false;
    void request<Analysis>(`/api/ai/analysis?page=${encodeURIComponent(page)}&asOf=${encodeURIComponent(asOf)}`, { signal: controller.signal })
      .then((result) => { if (current === generation.current) setAnalysis(result); })
      .catch((failure) => { if (current === generation.current) setError(`分析缓存读取失败：${(failure as Error).message}`); })
      .finally(() => { if (current === generation.current) setLoading(false); });
    return () => { generation.current++; controller.abort(); };
  }, [page, asOf, scopeKey]);
  async function analyze() {
    if (busy.current) return;
    busy.current = true; setRunning(true); setError('');
    const current = generation.current;
    try {
      const result = await request<Analysis>('/api/ai/analyze', { method: 'POST', body: {
        prompt: analysisPrompt(source, page, rule), page, asOf, refresh: true,
      } });
      if (!result.content?.trim()) throw new Error('AI没有返回正文。');
      if (current !== generation.current) return;
      setAnalysis(result);
      const warning = await writeAudit([auditEntry(identity, page, 'AI分析', pageLabels[page])]);
      if (warning) void message.warning(warning);
    } catch (failure) { if (current === generation.current) setError(`AI分析暂不可用：${(failure as Error).message}`); }
    finally { if (current === generation.current) { busy.current = false; setRunning(false); } }
  }
  const content = analysis?.content ? cleanAnalysis(analysis.content) : '';
  const when = analysis?.at ? new Date(analysis.at) : null;
  return <Card className="analysis-panel" size="small" title={<Space wrap>🔎 AI 分析结论<Tag color={content ? 'blue' : 'default'}>{content ? 'AI分析' : running ? '分析中' : loading ? '读取中' : '规则引擎'}</Tag>
    {content && when && !Number.isNaN(when.getTime()) && <Typography.Text type="secondary">分析于 {when.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}</Typography.Text>}</Space>}
    extra={<Button loading={running} disabled={loading} onClick={() => void analyze()}>重新分析</Button>}>
    {error && <Alert type="warning" showIcon title={error} />}
    {content ? <Typography.Paragraph style={{ whiteSpace: 'pre-wrap' }}>{content}</Typography.Paragraph> : running ? <p>正在按本页数据调用 AI，约需数秒…</p> : loading ? <p>正在读取上次的分析结论…</p> : <div className="analysis-rule"><p>{rule.split('\n')[0]}</p><ul>{rule.split('\n').slice(1).map((line,index) => <li key={index}>{line}</li>)}</ul></div>}
    {!content && !loading && !running && <Typography.Text type="secondary">本页还没有 AI 结论，以上是规则引擎按当前数据给出的结论；点右侧「重新分析」生成。</Typography.Text>}
  </Card>;
}
