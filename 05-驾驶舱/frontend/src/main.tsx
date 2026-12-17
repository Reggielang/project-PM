import { createRoot } from 'react-dom/client';
import { BoardApplication } from './app/BoardApplication';
import './app/styles.css';

// 根地址经门户按授权分流，保留驾驶舱原有查询参数和哈希深链。
if (location.pathname === '/' && !location.hash && !location.search) {
  location.replace('/portal');
} else {
  createRoot(document.getElementById('root')!).render(<BoardApplication />);
}
