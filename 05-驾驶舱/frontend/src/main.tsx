import { createRoot } from 'react-dom/client';
import { BoardApplication } from './app/BoardApplication';
import './app/styles.css';

createRoot(document.getElementById('root')!).render(<BoardApplication />);
