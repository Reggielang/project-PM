import { Fragment, type ReactNode } from 'react';

function inline(text: string): ReactNode[] {
  const nodes: ReactNode[] = [], pattern = /(\*\*[^*\n]+?\*\*|`[^`\n]+?`)/g;
  let cursor = 0, match: RegExpExecArray | null;
  while ((match = pattern.exec(text))) {
    if (match.index > cursor) nodes.push(text.slice(cursor, match.index));
    const token = match[0], bold = token.startsWith('**');
    nodes.push(bold ? <strong key={match.index}>{token.slice(2, -2)}</strong> : <code key={match.index}>{token.slice(1, -1)}</code>);
    cursor = match.index + token.length;
  }
  if (cursor < text.length) nodes.push(text.slice(cursor));
  return nodes;
}
const cells = (line: string) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim());
const separator = (line?: string) => !!line?.includes('|') && cells(line).every((cell) => /^:?-{3,}:?$/.test(cell));
const listItem = /^\s*(?:[-*+]|\d+[.、])\s+(.*)$/;
export function SafeMarkdown({ content }: { content: string }) {
  const lines = content.replace(/\r/g, '').split('\n'), nodes: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const start = i, line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (/^\s*```/.test(line)) {
      i++; const body: string[] = [];
      while (i < lines.length && !/^\s*```/.test(lines[i])) body.push(lines[i++]);
      if (i < lines.length) i++;
      nodes.push(<pre key={start}><code>{body.join('\n')}</code></pre>); continue;
    }
    const heading = line.match(/^\s*(#{1,4})\s+(.+?)\s*$/);
    if (heading) { nodes.push(heading[1].length >= 3 ? <h5 key={start}>{inline(heading[2])}</h5> : <h4 key={start}>{inline(heading[2])}</h4>); i++; continue; }
    if (line.includes('|') && separator(lines[i + 1])) {
      const headers = cells(line), rows: string[][] = []; i += 2;
      while (i < lines.length && lines[i].trim() && lines[i].includes('|')) rows.push(cells(lines[i++]).slice(0, headers.length));
      nodes.push(<div key={start} className="ai-markdown-table"><table><thead><tr>{headers.map((cell, c) => <th key={c}>{inline(cell)}</th>)}</tr></thead>
        <tbody>{rows.map((row, r) => <tr key={r}>{row.map((cell, c) => <td key={c}>{inline(cell)}</td>)}</tr>)}</tbody></table></div>); continue;
    }
    if (listItem.test(line)) {
      const ordered = /^\s*\d+[.、]/.test(line), items: ReactNode[] = [];
      while (i < lines.length) { const item = lines[i].match(listItem); if (!item) break; items.push(<li key={i}>{inline(item[1])}</li>); i++; }
      nodes.push(ordered ? <ol key={start}>{items}</ol> : <ul key={start}>{items}</ul>); continue;
    }
    const paragraph: ReactNode[] = [];
    do {
      if (paragraph.length) paragraph.push(' ');
      paragraph.push(<Fragment key={i}>{inline(lines[i].trim())}</Fragment>); i++;
    } while (i < lines.length && lines[i].trim() && !/^\s*(#{1,4}\s|```)/.test(lines[i]) && !listItem.test(lines[i]) && !(lines[i].includes('|') && separator(lines[i + 1])));
    nodes.push(<p key={start}>{paragraph}</p>);
  }
  return <div className="ai-markdown">{nodes}</div>;
}
