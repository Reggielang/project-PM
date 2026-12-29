import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { ApiError, request } from '../api/client';
import type { Bootstrap, UiSnapshot } from '../api/types';
import { normalizeSnapshot } from '../domain/business';
import { savedFilters } from './navigation';

interface BoardState {
  bootstrap: Bootstrap | null;
  snapshot: UiSnapshot | null;
  loading: boolean;
  error: ApiError | null;
  refresh: (year?: number) => Promise<void>;
  userState: Record<string, unknown>;
  stateSaveError: string;
  saveUserState: (patch: Record<string, unknown>) => void;
}
const BoardContext = createContext<BoardState | null>(null);

export function BoardProvider({ children, entry = 'board' }: {
  children: ReactNode; entry?: 'board' | 'permissions' | 'whoami';
}) {
  const [bootstrap, setBootstrap] = useState<Bootstrap | null>(null);
  const [snapshot, setSnapshot] = useState<UiSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiError | null>(null);
  const [userState, setUserState] = useState<Record<string, unknown>>({});
  const [stateSaveError, setStateSaveError] = useState('');
  const stateRef = useRef<Record<string, unknown>>({});
  const stateQueue = useRef(Promise.resolve());
  const saveUserState = useCallback((patch: Record<string, unknown>) => {
    const previous = stateRef.current;
    const next = { ...previous, ...patch, ...(patch.f ? { f: { ...savedFilters(previous),
      ...(patch.f as Record<string, unknown>) } } : {}) };
    stateRef.current = next; setUserState(next);
    stateQueue.current = stateQueue.current.then(async () => {
      try { await request('/api/user-state', { method: 'PUT', body: { state: next } }); setStateSaveError(''); }
      catch (failure) { setStateSaveError(`页面状态未保存：${(failure as Error).message}`); }
    });
  }, []);
  const generation = useRef(0);
  const selectedYear = useRef<number | undefined>(undefined);
  const refresh = useCallback(async (year = selectedYear.current) => {
    const current = ++generation.current;
    try {
      const latest = await request<UiSnapshot>('/api/ui-context' + (year ? '?year=' + year : ''));
      if (current !== generation.current) return;
      selectedYear.current = latest.context.annual?.year;
      setSnapshot(normalizeSnapshot(latest));
      setBootstrap(latest.context.bootstrap);
      setError(null);
    } catch (failure) {
      if (current === generation.current && failure instanceof ApiError && [401, 403].includes(failure.status)) {
        setSnapshot(null);
        setError(failure);
      }
      throw failure;
    }
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    void (async () => {
      try {
        const identity = await request<Bootstrap>('/api/bootstrap');
        if (!active) return;
        setBootstrap(identity);
        if (entry === 'board' && identity.allowedPages.length) {
          const latest = await request<UiSnapshot>('/api/ui-context');
          if (!active) return;
          selectedYear.current = latest.context.annual?.year;
          setSnapshot(normalizeSnapshot(latest));
          setBootstrap(latest.context.bootstrap);
          stateRef.current = latest.context.state; setUserState(latest.context.state);
        }
        setError(null);
      } catch (failure) {
        if (active) setError(failure as ApiError);
      } finally { if (active) setLoading(false); }
    })();
    return () => { active = false; generation.current++; };
  }, [entry]);

  return <BoardContext.Provider value={{ bootstrap, snapshot, loading, error, refresh, userState, stateSaveError, saveUserState }}>
    {children}
  </BoardContext.Provider>;
}

export function useBoard(): BoardState {
  const board = useContext(BoardContext);
  if (!board) throw new Error('页面未连接应用上下文');
  return board;
}
