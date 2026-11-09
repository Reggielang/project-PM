import { describe, expect, it, vi } from 'vitest';
import { consumeChatStream, startChat } from './chat';

function response(text: string, size = 3) {
  const bytes = new TextEncoder().encode(text);
  return new Response(new ReadableStream({ start(controller) {
    for (let at = 0; at < bytes.length; at += size) controller.enqueue(bytes.slice(at, at + size));
    controller.close();
  } }));
}

describe('原AI对话SSE协议', () => {
  it('逐字节UTF-8及CRLF分块保留中文，收到done才成功', async () => {
    const parts: string[] = [];
    const text = await consumeChatStream(response('event: delta\r\ndata: {"text":"中文"}\r\n\r\nevent: delta\ndata: {"text":"回答"}\n\nevent: done\ndata: {"chars":4}\n\n', 1), (value) => parts.push(value));
    expect(text).toBe('中文回答'); expect(parts).toEqual(['中文', '中文回答']);
  });
  it('EOF不能冒充done，保留已生成部分', async () => {
    const parts: string[] = [];
    await expect(consumeChatStream(response('event: delta\ndata: {"text":"半截"}\n\n'), (value) => parts.push(value))).rejects.toThrow('结束标记');
    expect(parts).toEqual(['半截']);
  });
  it('error事件在部分输出后明确报错，不抹掉先前正文', async () => {
    const parts: string[] = [];
    await expect(consumeChatStream(response('event: delta\ndata: {"text":"已有内容"}\n\nevent: error\ndata: {"message":"模型中断"}\n\n'), (value) => parts.push(value))).rejects.toThrow('模型中断');
    expect(parts).toEqual(['已有内容']);
  });
  it('取消生成会终止读取，畸形协议和空答案不能成功', async () => {
    const controller = new AbortController(); controller.abort();
    await expect(consumeChatStream(response(''), vi.fn(), controller.signal)).rejects.toHaveProperty('name', 'AbortError');
    await expect(consumeChatStream(response('event: delta\ndata: 坏JSON\n\n'), vi.fn())).rejects.toThrow('格式');
    await expect(consumeChatStream(response('event: done\ndata: {}\n\n'), vi.fn())).rejects.toThrow('正文');
  });
  it('HTTP失败保持状态和detail，单次调用不重试', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"无此页面权限"}', { status: 403 }));
    await expect(startChat({ question: '合成问题', context: '', history: [], page: 'overview', asOf: '2026-09' }, vi.fn()))
      .rejects.toMatchObject({ status: 403, message: '无此页面权限' });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});
