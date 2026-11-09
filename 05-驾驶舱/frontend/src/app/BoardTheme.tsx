import type { ReactNode } from 'react';
import { App, ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import dayjs from 'dayjs';
import 'dayjs/locale/zh-cn';

dayjs.locale('zh-cn');

export function BoardTheme({ children }: { children: ReactNode }) {
  return <ConfigProvider locale={zhCN} theme={{ token: {
    colorPrimary: '#1677ff', borderRadius: 6, fontSize: 14,
    fontFamily: '"Microsoft YaHei UI", "Microsoft YaHei", sans-serif',
  }, components: { Table: { cellPaddingBlockSM: 8 } } }}>
    <App>{children}</App>
  </ConfigProvider>;
}
