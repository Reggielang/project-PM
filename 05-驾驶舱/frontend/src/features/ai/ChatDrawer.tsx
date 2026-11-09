import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Drawer, Flex, Input, Tag } from 'antd';
import { startChat, type ChatTurn } from '../../api/chat';
import type { UiSnapshot } from '../../api/types';
import { chatContext } from '../../domain/ai';
import { SafeMarkdown } from './SafeMarkdown';

interface Message extends ChatTurn { state?: 'running' | 'incomplete' | 'complete' }
const examples = ['优先度前十的项目里，哪几个进度滞后了', '哪些项目立项预算超支了？分别超了多少', '今年偏离计划的项目，纠偏措施落实到哪一步了', '有哪些问题已经过了目标闭环月还没闭环'];
export function ChatDrawer({ source, page, open, onClose }: { source: UiSnapshot; page: string; open: boolean; onClose: () => void }) {
  const [question, setQuestion] = useState(''), [messages, setMessages] = useState<Message[]>([]), [error, setError] = useState('');
  const [running, setRunning] = useState(false);
  const completed = useRef<ChatTurn[]>([]), controller = useRef<AbortController | null>(null), end = useRef<HTMLDivElement>(null);
  const identity = JSON.stringify(source.context.bootstrap);
  const identityRef = useRef(identity); identityRef.current = identity;
  useEffect(() => () => { controller.current?.abort(); }, []);
  useEffect(() => { controller.current?.abort(); completed.current = []; setMessages([]); setError(''); }, [identity]);
  useEffect(() => { if (open) end.current?.scrollIntoView?.({ block: 'end' }); }, [messages, open]);
  function close() { controller.current?.abort(); onClose(); }
  async function send(override?: string) {
    const text = (override ?? question).trim();
    if (!text || text.length > 1000 || controller.current) return;
    const active = new AbortController(); controller.current = active;
    const scopeAtSend = identityRef.current;
    const history = completed.current.slice(-12);
    setError(''); setRunning(true); if (!override) setQuestion('');
    setMessages((before) => [...before, { role: 'user', content: text }, { role: 'assistant', content: '', state: 'running' }]);
    const update = (content: string, state: Message['state']) => setMessages((before) => {
      if (scopeAtSend !== identityRef.current) return before;
      const next = [...before], last = next.at(-1);
      if (last?.role === 'assistant') next[next.length - 1] = { ...last, content, state };
      return next;
    });
    let partial = '';
    try {
      const answer = await startChat({ question: text, history, context: chatContext(source, page), page, asOf: source.context.defaultMonth },
        (content) => { partial = content; update(content, 'running'); }, active.signal);
      if (active.signal.aborted) throw new DOMException('生成已停止', 'AbortError');
      completed.current = [...completed.current, { role: 'user', content: text }, { role: 'assistant', content: answer }].slice(-12) as ChatTurn[];
      update(answer, 'complete');
    } catch (failure) {
      update(partial, 'incomplete');
      if (scopeAtSend === identityRef.current) setError(active.signal.aborted ? '生成已停止，部分回答未进入完成历史。' : `回答未完整生成：${(failure as Error).message}`);
    } finally { if (controller.current === active) { controller.current = null; setRunning(false); } }
  }
  return <Drawer aria-label="AI 助手" open={open} className="ai-chat-original" title={<><b>🤖 AI 助手</b><p>只读当前可见范围内的看板数据；结论仅供参考，不写回底单。</p></>} onClose={close} size={520} styles={{ body: { display: 'flex', flexDirection: 'column', padding: 0 } }}>
    <div className="ai-chat-examples">{examples.map((example) => <Button key={example} size="small" disabled={running} onClick={() => void send(example)}>{example}</Button>)}</div>
    <div className="ai-chat-messages" aria-live="polite">
      <div className="ai-chat-note">可以问项目进度、预算超支、年度目标、问题闭环、风险和人员编制。我只看得到你当前可见范围内的数据（{source.context.bootstrap.displayName || '当前账号'}·{source.context.bootstrap.role || '—'}）。</div>
      {messages.map((item, i) => <div key={i} className={`ai-chat-message ${item.role}`}>
      {item.state === 'incomplete' && <Tag color="orange">未完成</Tag>}
      {item.role === 'user' ? <div style={{ whiteSpace: 'pre-wrap' }}>{item.content}</div> : <SafeMarkdown content={item.content || (item.state === 'running' ? '正在生成…' : '未返回正文')} />}
    </div>)}<div ref={end} /></div>
    {error && <Alert showIcon type="warning" title={error} />}
    <div className="ai-chat-footer"><Input.TextArea aria-label="向AI提问" value={question} maxLength={1000} placeholder="问点什么…（Enter 发送，Shift+Enter 换行）" rows={2}
      disabled={running} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => {
        if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void send(); }
      }} />
    <Flex align="center" gap={8}>{running ? <Button onClick={() => controller.current?.abort()}>停止生成</Button> : <Button type="primary" onClick={() => void send()}>发送</Button>}
      <Button aria-label="清空对话" onClick={() => { controller.current?.abort(); completed.current = []; setMessages([]); setError(''); }}>清空</Button><span className="detail-muted">最多 1000 字</span></Flex></div>
  </Drawer>;
}
