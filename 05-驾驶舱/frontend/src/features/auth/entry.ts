import type { Bootstrap } from '../../api/types';

export type UiEntry = { kind: 'board' | 'permissions' | 'whoami' | 'login' | 'denied';
  clientId?: string; corpId?: string; displayName?: string; bootstrap?: Bootstrap };
export function readUiEntry(): UiEntry {
  const raw = document.getElementById('pm-entry')?.textContent;
  if (raw?.trim()) return JSON.parse(raw) as UiEntry;
  return { kind: window.location.pathname === '/admin/permissions' ? 'permissions' : window.location.pathname === '/whoami' ? 'whoami' : 'board' };
}
