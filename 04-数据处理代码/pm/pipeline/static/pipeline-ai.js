    const aiState = { controller: null, history: [], conversationId: '', lastFocusedElement: null };
    function newConversationId() {
      if (window.crypto && typeof window.crypto.randomUUID === 'function') return window.crypto.randomUUID();
      return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, char => {
        const value = Math.floor(Math.random() * 16);
        return (char === 'x' ? value : ((value & 3) | 8)).toString(16);
      });
    }
    function appendAiStatusText(target, source) {
      const text = String(source || '');
      const pattern = /\b(RED|YELLOW|GREEN|UNKNOWN)\b|红色预警|黄色预警|绿色预警|预算待配置/gi;
      let cursor = 0;
      let match;
      while ((match = pattern.exec(text))) {
        if (match.index > cursor) target.appendChild(document.createTextNode(text.slice(cursor, match.index)));
        const token = match[0];
        const normalized = token.toUpperCase();
        const className = normalized === 'RED' || token.includes('红色') ? 'ai-rag-red'
          : (normalized === 'YELLOW' || token.includes('黄色') ? 'ai-rag-yellow'
            : (normalized === 'GREEN' || token.includes('绿色') ? 'ai-rag-green' : 'ai-rag-unknown'));
        const status = document.createElement('span');
        status.className = 'ai-rag ' + className;
        status.textContent = token;
        target.appendChild(status);
        cursor = match.index + token.length;
      }
      if (cursor < text.length) target.appendChild(document.createTextNode(text.slice(cursor)));
    }
    function appendInlineMarkdown(target, source) {
      const text = String(source || '');
      const pattern = /(\*\*[^*\n]+?\*\*|`[^`\n]+?`)/g;
      let cursor = 0;
      let match;
      while ((match = pattern.exec(text))) {
        if (match.index > cursor) appendAiStatusText(target, text.slice(cursor, match.index));
        const token = match[0];
        const element = document.createElement(token.startsWith('**') ? 'strong' : 'code');
        if (token.startsWith('**')) appendAiStatusText(element, token.slice(2, -2));
        else element.textContent = token.slice(1, -1);
        target.appendChild(element);
        cursor = match.index + token.length;
      }
      if (cursor < text.length) appendAiStatusText(target, text.slice(cursor));
    }
    function markdownCells(line) {
      return String(line || '').trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
    }
    function isMarkdownTableSeparator(line) {
      const cells = markdownCells(line);
      return cells.length > 0 && cells.every(cell => /^:?-{3,}:?$/.test(cell));
    }
    function markdownHeading(line) {
      return String(line || '').match(/^[\uFEFF\u200B]*\s*(#{1,4})\s+(.+?)\s*$/);
    }
    function isMarkdownBlockStart(lines, index) {
      const line = String(lines[index] || '');
      return Boolean(markdownHeading(line)) || /^\s*[-*+]\s+/.test(line) || /^```/.test(line) || /^>\s?/.test(line) || (line.includes('|') && isMarkdownTableSeparator(lines[index + 1]));
    }
    function appendMarkdownParagraph(target, lines) {
      const paragraph = document.createElement('p');
      lines.forEach((line, index) => {
        if (index) paragraph.appendChild(document.createTextNode(' '));
        appendInlineMarkdown(paragraph, line.trim());
      });
      target.appendChild(paragraph);
    }
    function appendMarkdownTable(target, headerLine, rows) {
      const wrapper = document.createElement('div');
      wrapper.className = 'ai-md-table-wrap';
      const table = document.createElement('table');
      table.className = 'ai-md-table';
      const header = document.createElement('thead');
      const headerRow = document.createElement('tr');
      const headers = markdownCells(headerLine).slice(0, 12);
      headers.forEach(cell => {
        const heading = document.createElement('th');
        appendInlineMarkdown(heading, cell);
        headerRow.appendChild(heading);
      });
      header.appendChild(headerRow);
      const body = document.createElement('tbody');
      rows.slice(0, 60).forEach(row => {
        const rowElement = document.createElement('tr');
        markdownCells(row).slice(0, headers.length).forEach(cell => {
          const value = document.createElement('td');
          appendInlineMarkdown(value, cell);
          rowElement.appendChild(value);
        });
        body.appendChild(rowElement);
      });
      table.append(header, body);
      wrapper.appendChild(table);
      target.appendChild(wrapper);
    }
    function renderAiMarkdown(target, markdown) {
      const lines = String(markdown || '').replace(/\r/g, '').split('\n');
      target.replaceChildren();
      for (let index = 0; index < lines.length;) {
        const line = lines[index];
        if (!line.trim()) { index += 1; continue; }
        if (/^```/.test(line)) {
          const codeLines = [];
          index += 1;
          while (index < lines.length && !/^```/.test(lines[index])) codeLines.push(lines[index++]);
          if (index < lines.length) index += 1;
          const pre = document.createElement('pre');
          const code = document.createElement('code');
          code.textContent = codeLines.join('\n');
          pre.appendChild(code);
          target.appendChild(pre);
          continue;
        }
        const heading = markdownHeading(line);
        if (heading) {
          const element = document.createElement(heading[1].length >= 3 ? 'h4' : 'h3');
          appendInlineMarkdown(element, heading[2]);
          target.appendChild(element);
          index += 1;
          continue;
        }
        if (line.includes('|') && isMarkdownTableSeparator(lines[index + 1])) {
          const headerLine = line;
          const rows = [];
          index += 2;
          while (index < lines.length && lines[index].trim() && lines[index].includes('|')) rows.push(lines[index++]);
          appendMarkdownTable(target, headerLine, rows);
          continue;
        }
        const listMatch = line.match(/^(\s*)[-*+]\s+(.+)$/);
        if (listMatch) {
          const list = document.createElement('ul');
          while (index < lines.length) {
            const item = lines[index].match(/^(\s*)[-*+]\s+(.+)$/);
            if (!item) break;
            const listItem = document.createElement('li');
            const depth = Math.min(3, Math.floor(item[1].replace(/\t/g, '  ').length / 2));
            if (depth) listItem.style.marginLeft = (depth * 14) + 'px';
            appendInlineMarkdown(listItem, item[2]);
            list.appendChild(listItem);
            index += 1;
          }
          target.appendChild(list);
          continue;
        }
        if (/^>\s?/.test(line)) {
          const quote = document.createElement('blockquote');
          const quoteLines = [];
          while (index < lines.length && /^>\s?/.test(lines[index])) quoteLines.push(lines[index++].replace(/^>\s?/, ''));
          appendInlineMarkdown(quote, quoteLines.join(' '));
          target.appendChild(quote);
          continue;
        }
        const paragraphLines = [];
        while (index < lines.length && lines[index].trim() && !isMarkdownBlockStart(lines, index)) paragraphLines.push(lines[index++]);
        appendMarkdownParagraph(target, paragraphLines.length ? paragraphLines : [lines[index++]]);
      }
    }
    function aiMarkdown(answer) {
      return answer.dataset.markdown || '';
    }
    function normalizeAiBusinessTerms(markdown) {
      return String(markdown || '')
        .replace(/JSON\s*事实包|事实包|pipeline_facts/g, '宜搭表单数据')
        .replace(/\*{0,2}[（(]\s*此为建议\s*[，,、\s]+不回写宜搭\s*[）)]\*{0,2}/gi, '')
        .replace(/此为建议\s*[，,、\s]+不回写宜搭/gi, '')
        .replace(/[（(]\s*pipeline_risk_snapshots\s*[）)]/gi, '数据')
        .replace(/[（(]\s*pipeline_issue_snapshots\s*[）)]/gi, '数据')
        .replace(/[（(]\s*pipeline_milestone_snapshots\s*[）)]/gi, '数据')
        .replace(/[（(]\s*pipeline_project_snapshots\s*[）)]/gi, '数据')
        .replace(/[（(]\s*pipeline_person_snapshots\s*[）)]/gi, '数据')
        .replace(/[（(]\s*pipeline_sync_runs\s*[）)]/gi, '数据')
        .replace(/\bpipeline_risk_snapshots\b/gi, 'F9风险预警表数据')
        .replace(/\bpipeline_issue_snapshots\b/gi, 'F8问题跟进表数据')
        .replace(/\bpipeline_milestone_snapshots\b/gi, 'F1阶段计划数据')
        .replace(/\bpipeline_project_snapshots\b/gi, 'F1项目清单数据')
        .replace(/\bpipeline_person_snapshots\b/gi, 'F1人员信息数据')
        .replace(/\bpipeline_sync_runs\b/gi, '驾驶舱同步数据')
        .replace(/[（(]\s*pipeline_[a-z0-9_]+\s*[）)]/gi, '数据')
        .replace(/\bpipeline_[a-z0-9_]+\b/gi, '宜搭表单数据');
    }
    function setAiMarkdown(answer, markdown) {
      answer.dataset.markdown = normalizeAiBusinessTerms(markdown);
      renderAiMarkdown(answer, answer.dataset.markdown);
    }
    function appendAiRenderNotice(answer, message) {
      const note = document.createElement('p');
      note.className = 'ai-md-error';
      note.textContent = message;
      answer.appendChild(note);
    }
    function renderAiSource(answer, status) {
      const existing = answer.querySelector('.ai-source');
      if (existing) existing.remove();
      const source = document.createElement('p');
      source.className = 'ai-source';
      source.textContent = status === 'ok'
        ? '回答来源：Kimi大模型'
        : '回答来源：系统数据摘要';
      answer.appendChild(source);
    }
    function appendAiMessage(kind, content) {
      const answer = document.createElement('article');
      answer.className = 'ai-message ' + kind;
      if (kind === 'assistant') setAiMarkdown(answer, content);
      else answer.textContent = content;
      $('ai-chat-messages').appendChild(answer);
      $('ai-chat-messages').scrollTop = $('ai-chat-messages').scrollHeight;
      return answer;
    }
    function renderAiFacts(cards, limitations) {
      const target = $('ai-chat-facts');
      target.replaceChildren();
      (cards || []).forEach(item => {
        const card = document.createElement('div');
        card.className = 'ai-fact';
        const label = document.createElement('span');
        label.textContent = item.label || '快照指标';
        const value = document.createElement('b');
        value.textContent = item.value || '--';
        card.append(label, value);
        target.appendChild(card);
      });
      if (limitations && limitations.length) $('ai-chat-snapshot').title = limitations.join('\n');
    }
    function setAiWorking(working) {
      $('ai-chat-messages').setAttribute('aria-busy', working ? 'true' : 'false');
      $('ai-chat-send').disabled = working || !data.available;
      $('ai-chat-stop').classList.toggle('is-visible', working);
      $('ai-chat-stop').disabled = !working;
      $('ai-chat-input').disabled = working || !data.available;
    }
    const AI_TOOL_LABELS = {
      get_portfolio_overview: '组合总览',
      get_projects: 'F1 项目清单',
      list_project_issues: 'F8 问题跟进表',
      list_project_risks: 'F9 风险预警表',
      get_person_workload: '人员负载统计'
    };
    function setAiStatus(answer, text) {
      let status = answer.querySelector('.ai-status');
      if (!text) { if (status) status.remove(); return; }
      if (!status) {
        status = document.createElement('p');
        status.className = 'ai-status';
        const dots = document.createElement('span');
        dots.className = 'ai-status-dots';
        dots.append(document.createElement('i'), document.createElement('i'), document.createElement('i'));
        const label = document.createElement('span');
        label.className = 'ai-status-text';
        status.append(dots, label);
        answer.appendChild(status);
      }
      status.querySelector('.ai-status-text').textContent = text;
    }
    function openAiChat() {
      aiState.lastFocusedElement = document.activeElement;
      $('ai-chat-drawer').classList.add('open');
      $('ai-chat-drawer').setAttribute('aria-hidden', 'false');
      $('close-ai-chat').focus();
    }
    function closeAiChat() {
      if (aiState.controller) aiState.controller.abort();
      $('ai-chat-drawer').classList.remove('open');
      $('ai-chat-drawer').setAttribute('aria-hidden', 'true');
      if (aiState.lastFocusedElement) aiState.lastFocusedElement.focus();
    }
    function clearAiChat() {
      if (aiState.controller) aiState.controller.abort();
      aiState.history = [];
      aiState.conversationId = newConversationId();
      $('ai-chat-messages').replaceChildren();
      appendAiMessage('notice', data.available ? '可询问项目概览、项目代码、阶段计划、成本、问题闭环、风险预警或人员项目范围。' : '当前没有已发布快照，请先刷新驾驶舱后再发起分析。');
      setAiWorking(false);
      $('ai-chat-input').focus();
    }
    function parseAiSseBlock(block, answer) {
      const lines = block.split('\n');
      const eventLine = lines.find(line => line.startsWith('event:'));
      const dataLine = lines.find(line => line.startsWith('data:'));
      if (!eventLine || !dataLine) return;
      let payload;
      try { payload = JSON.parse(dataLine.slice(5).trim()); } catch (_error) { return; }
      const event = eventLine.slice(6).trim();
      if (event === 'facts') renderAiFacts(payload.cards, payload.limitations);
      if (event === 'meta') $('ai-chat-snapshot-time').textContent = payload.dataAsOf || '数据时点待补全';
      if (event === 'tool') setAiStatus(answer, '思考中（正在查阅' + (AI_TOOL_LABELS[payload.name] || '驾驶舱快照') + '…）');
      if (event === 'delta') {
        setAiMarkdown(answer, aiMarkdown(answer) + (payload.text || ''));
        $('ai-chat-messages').scrollTop = $('ai-chat-messages').scrollHeight;
      }
      if (event === 'error') setAiStatus(answer, '');
      if (event === 'error') answer.classList.add('error');
      if (event === 'error') appendAiRenderNotice(answer, payload.message || '本次回答未完整生成。');
      if (event === 'done') setAiStatus(answer, '');
      if (event === 'done') renderAiSource(answer, payload.status);
      return event;
    }
    async function submitAiQuestion(questionOverride) {
      if (aiState.controller || !data.available) return;
      const question = String(questionOverride || $('ai-chat-input').value || '').trim();
      if (!question) { $('ai-chat-input').focus(); return; }
      const userMessage = appendAiMessage('user', question);
      $('ai-chat-input').value = '';
      const answer = appendAiMessage('assistant', '正在基于当前快照分析…');
      const controller = new AbortController();
      aiState.controller = controller;
      setAiWorking(true);
      let completed = false;
      let streamErrored = false;
      try {
        const response = await fetch('/pipeline/ai/stream', {
          method: 'POST', credentials: 'same-origin', signal: controller.signal,
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question, history: aiState.history, conversationId: aiState.conversationId })
        });
        if (!response.ok || !response.body) throw new Error(response.status === 401 ? '登录状态已失效，请重新从钉钉打开驾驶舱。' : 'AI 服务暂不可用，请稍后重试。');
        setAiMarkdown(answer, '');
        setAiStatus(answer, '思考中…');
        const reader = response.body.getReader();
        const decoder = new TextDecoder('utf-8');
        let buffer = '';
        while (true) {
          const result = await reader.read();
          if (result.done) break;
          buffer += decoder.decode(result.value, { stream: true });
          let boundary = buffer.indexOf('\n\n');
          while (boundary !== -1) {
            if (parseAiSseBlock(buffer.slice(0, boundary), answer) === 'error') streamErrored = true;
            buffer = buffer.slice(boundary + 2);
            boundary = buffer.indexOf('\n\n');
          }
        }
        if (buffer.trim() && parseAiSseBlock(buffer, answer) === 'error') streamErrored = true;
        completed = !streamErrored;
      } catch (error) {
        if (error && error.name === 'AbortError') {
          setAiStatus(answer, '');
          answer.classList.add('notice');
          appendAiRenderNotice(answer, '本次回答已停止。');
        } else {
          answer.classList.add('error');
          delete answer.dataset.markdown;
          answer.textContent = error && error.message ? error.message : 'AI 服务暂不可用，请稍后重试。';
        }
      } finally {
        if (completed && aiMarkdown(answer).trim()) {
          aiState.history = aiState.history.concat([
            { role: 'user', content: question },
            { role: 'assistant', content: aiMarkdown(answer).trim() }
          ]).slice(-12);
        }
        aiState.controller = null;
        setAiWorking(false);
      }
    }
