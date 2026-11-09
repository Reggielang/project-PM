import { useEffect } from 'react';
import { App } from 'antd';
import { useBlocker } from 'react-router';

export function UnsavedChangesGuard({ dirty }: { dirty: boolean }) {
  const { modal } = App.useApp();
  const blocker = useBlocker(dirty);
  useEffect(() => {
    if (blocker.state !== 'blocked') return;
    const dialog = modal.confirm({
      title: '有尚未保存的改动', content: '返回底单保存，或明确放弃后离开。',
      okText: '放弃并离开', cancelText: '继续编辑',
      onOk: () => blocker.proceed(), onCancel: () => blocker.reset(),
    });
    return () => dialog.destroy();
  }, [blocker.state, blocker.location?.key, modal]);
  return null;
}
