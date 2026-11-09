import { ApiError, detailMessage } from './client';

export interface ChatTurn { role: 'user' | 'assistant'; content: string }
export interface ChatPayload { question: string; context: string; history: ChatTurn[]; page: string; asOf: string }

export async function consumeChatStream(response: Response, onText: (text: string) => void, signal?: AbortSignal): Promise<string> {
  if (!response.body) throw new Error('AI服务没有返回可读取的正文。');
  const reader = response.body.getReader(), decoder = new TextDecoder('utf-8');
  let buffer = '', text = '', complete = false;
  const abort = () => { void reader.cancel().catch(() => undefined); };
  signal?.addEventListener('abort', abort, { once: true });
  const checkAbort = () => { if (signal?.aborted) throw new DOMException('生成已停止', 'AbortError'); };
  function event(block: string) {
    const lines = block.split('\n');
    const name = lines.find((line) => line.startsWith('event:'))?.slice(6).trim();
    const data = lines.filter((line) => line.startsWith('data:')).map((line) => line.slice(5).trim()).join('\n');
    if (!name || !data || !['delta', 'done', 'error'].includes(name)) return;
    let payload: { text?: string; message?: string };
    try {
      payload = JSON.parse(data);
      if (!payload || typeof payload !== 'object' || Array.isArray(payload)) throw new Error();
    } catch { throw new Error('AI流式响应格式无效，回答未完整生成。'); }
    if (name === 'error') throw new Error(payload.message || 'AI服务中断，回答未完整生成。');
    if (name === 'done') { complete = true; return; }
    if (complete || typeof payload.text !== 'string') throw new Error('AI流式响应格式无效，回答未完整生成。');
    text += payload.text; onText(text);
  }
  try {
    while (true) {
      checkAbort();
      const result = await reader.read();
      checkAbort();
      buffer += result.done ? decoder.decode() : decoder.decode(result.value, { stream: true });
      buffer = buffer.replace(/\r\n/g, '\n');
      let end: number;
      while ((end = buffer.indexOf('\n\n')) >= 0) { event(buffer.slice(0, end)); buffer = buffer.slice(end + 2); }
      if (result.done) break;
    }
    if (buffer.trim()) event(buffer);
    if (!complete) throw new Error('回答未完整生成：未收到结束标记。');
    if (!text.trim()) throw new Error('AI没有返回正文。');
    return text;
  } catch (failure) {
    await reader.cancel().catch(() => undefined);
    throw failure;
  } finally { signal?.removeEventListener('abort', abort); reader.releaseLock(); }
}

export async function startChat(payload: ChatPayload, onText: (text: string) => void, signal?: AbortSignal): Promise<string> {
  const response = await fetch('/api/ai/chat', { method: 'POST', credentials: 'same-origin', signal,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: unknown };
    throw new ApiError(response.status, detailMessage(body.detail, response.status), body.detail);
  }
  return consumeChatStream(response, onText, signal);
}
