import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { SafeMarkdown } from './SafeMarkdown';

describe('模型Markdown只生成固定React节点', () => {
  it('保留标题、列表、代码和表格，HTML与链接作为文本', () => {
    const { container } = render(<SafeMarkdown content={'## 结论\n- **加粗** `代码`\n- \n\n|项目|建议|\n|---|---|\n|P1|<img src=x onerror=alert(1)>|\n\n```html\n<script>alert(1)</script>\n```\n[jump](javascript:alert(1))'} />);
    expect(screen.getByRole('heading', { name: '结论' })).toBeInTheDocument();
    expect(container.querySelector('strong')).toHaveTextContent('加粗');
    expect(container.querySelectorAll('li')).toHaveLength(2);
    expect(screen.getByRole('table')).toHaveTextContent('<img src=x onerror=alert(1)>');
    expect(container.querySelector('pre')).toHaveTextContent('<script>alert(1)</script>');
    expect(container.querySelector('script,img,a')).toBeNull();
  });
});
