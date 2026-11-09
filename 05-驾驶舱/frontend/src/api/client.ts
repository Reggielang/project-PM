export class ApiError extends Error {
  constructor(public readonly status: number, message: string, public readonly detail?: unknown) {
    super(message);
    this.name = 'ApiError';
  }
}

export function detailMessage(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((item: { loc?: (string | number)[]; msg?: string }) =>
    `${(item.loc ?? []).filter((part) => part !== 'body').join('.')}：${item.msg ?? '输入无效'}`).join('；');
  return `请求失败（HTTP ${status}）`;
}

type Options = Omit<RequestInit, 'body'> & { body?: unknown };

export async function request<T>(path: string, options: Options = {}): Promise<T> {
  const { body, ...init } = options;
  const headers = new Headers(init.headers);
  if (body !== undefined) headers.set('Content-Type', 'application/json');
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers: Object.fromEntries(headers.entries()),
      credentials: 'same-origin', ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError(0, init.method && init.method !== 'GET'
      ? '网络连接中断，提交结果尚未确认，请核对服务器数据后再操作。'
      : '网络连接中断，请重试读取。');
  }
  let payload: unknown;
  try { payload = await response.json(); }
  catch { throw new ApiError(response.status, '服务器未返回有效数据，请核对登录状态和提交结果。'); }
  if (!response.ok) {
    const detail = (payload as { detail?: unknown })?.detail;
    throw new ApiError(response.status, detailMessage(detail, response.status), detail);
  }
  return payload as T;
}
