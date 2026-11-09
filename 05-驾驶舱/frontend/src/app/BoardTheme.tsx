import type { ReactNode } from 'react';
import { App, ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import dayjs from 'dayjs';
import 'dayjs/locale/zh-cn';

dayjs.locale('zh-cn');

export function BoardTheme({ children }: { children: ReactNode }) {
  return <ConfigProvider locale={zhCN} theme={{ token: {
    colorPrimary: '#2e75b6', colorText: '#222a33', colorTextSecondary: '#6b7c8f', colorBorder: '#dbe7f3',
    colorBgLayout: '#f4f8fc', colorSuccess: '#2e9e6b', colorWarning: '#e8a33d', colorError: '#d9534f',
    borderRadius: 8, fontSize: 13, lineHeight: 1.55, controlHeight: 28,
    fontFamily: '"Microsoft YaHei", "微软雅黑", "PingFang SC", -apple-system, "Segoe UI", sans-serif',
  }, components: {
    Table: { cellPaddingBlockSM: 6, cellPaddingInlineSM: 9, cellFontSizeSM: 12, headerBg: '#d6e4f3', headerColor: '#1f5c99', borderColor: '#dbe7f3', rowHoverBg: '#eaf3fb' },
    Card: { headerHeightSM: 41, headerFontSizeSM: 13.5, bodyPaddingSM: 14 },
    Menu: { darkItemBg: 'transparent', darkSubMenuItemBg: 'transparent', darkItemColor: 'rgba(255,255,255,.86)', darkItemSelectedBg: 'rgba(255,255,255,.14)', itemHeight: 40, itemMarginInline: 0, itemMarginBlock: 0, itemBorderRadius: 0 },
    Button: { borderRadius: 4, fontSize: 12, paddingInline: 10 },
    Select: { borderRadius: 4, fontSize: 12 },
    Modal: { titleFontSize: 14, borderRadiusLG: 10 },
  } }}>
    <App>{children}</App>
  </ConfigProvider>;
}
