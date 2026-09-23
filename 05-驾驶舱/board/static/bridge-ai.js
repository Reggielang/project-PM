/* 驾驶舱桥接层 · AI 分析面板与 AI 助手抽屉。
 *
 * 面板只读服务端缓存的结论，按「重新分析」才真调模型；抽屉是 SSE 流式问答。
 * 两条路的 prompt 都走看板的可见范围函数取数，不直接读 D.projects。
 *
 * 共享状态与工具都在 bridge-core.js 的 window.__PMB__ 上；本文件只把自己的
 * 启动函数挂回 PMB.init，由 core 按固定顺序调用——顺序是承重的。
 */
(function (PMB) {
  'use strict';

  var BOOT = PMB.BOOT;
  var notify = PMB.notify;
  var num = PMB.num;

  /* ---------- 4. AI 分析：服务端代调，前端只拿结论 ---------- */

  /* 看板原本在浏览器里直连模型服务，这条路走不通：模型服务不返回 CORS 头，
     浏览器 fetch 会被直接拦掉，所以面板永远只显示规则引擎的兜底文本。
     这里把 callLocalAI 改成走服务端代理，并让面板打开即自动分析。

     还顺手补了 prompt：看板原来六个页签发的是同一段口径摘要，模型除了页签名没有任何
     本页数据，只能泛泛而谈。现在把该页规则引擎算出的要点一并带上，见 buildPrompt。 */

  var AI_PANELS = ['overview', 'progress', 'cost', 'staff', 'issues', 'risk'];
  var AI_LABELS = {
    overview: '项目总览', progress: '项目进度', cost: '成本分析',
    staff: '人员效率', issues: '问题闭环', risk: '风险预警'
  };
  var AI_STATE = {};      // key -> 'running' | 'failed'；有结论时以 AICACHE 为准
  var AI_AT = {};         // key -> 分析时间（服务端给的 ISO 串）；结论会跨数据变动复用，得让人看出新旧
  var lastAsOf = null;    // 截止月一变，上面两张表就得重来
  var AI_RULE = {};       // key -> { html, text }：本页的规则引擎结论，text 当 prompt 的数据段
  var AI_FACTS_LIMIT = 4000;
  var activeAIKey = null;
  var forceNextAI = false;

  function shortTime(iso) {
    /* 结论会一直用到下次「重新分析」，不标时间就看不出它是哪天算的。 */
    if (!iso) return '';
    var when = new Date(iso);
    if (isNaN(when.getTime())) return '';
    var pad = function (n) { return (n < 10 ? '0' : '') + n; };
    return pad(when.getMonth() + 1) + '-' + pad(when.getDate()) + ' ' +
      pad(when.getHours()) + ':' + pad(when.getMinutes());
  }

  function cleanAI(text) {
    /* 模型会输出 markdown 加粗与标题，看板只做转义 + 换行，** 会原样显示。 */
    return String(text == null ? '' : text)
      .replace(/\*\*(.+?)\*\*/g, '$1')
      .replace(/^\s{0,3}#{1,6}\s*/gm, '')
      .trim();
  }

  /* 看板给六个页签各配了一个「规则引擎」生成器，`aiBox(key, gen)` 的 gen 就是它。
     它算出来的正是这一页按真实数据得出的要点——项目号、科室、人名、各项比率都在里面——
     而且格式就是我们要的（一句话判断 + 【标签】分条动作）。所以：
       · 拿它当 prompt 的数据段，模型才有颗粒度可讲，不然六个页签只有一句口径摘要，只能泛泛而谈；
       · 模型不可用时拿原样的 html 兜底，面板不至于开天窗。 */
  function captureRule(key, gen) {
    if (typeof gen !== 'function') return;
    try {
      var html = gen();
      AI_RULE[key] = { html: html, text: factsText(html) };
    } catch (error) {
      AI_RULE[key] = null;
    }
  }

  function factsText(html) {
    /* 面板要的是 HTML，模型要的是纯文本。去掉标签，但保留分条：<li> 换成「· 」开头的一行。 */
    var text = String(html == null ? '' : html)
      .replace(/<li>/g, '\n· ')
      .replace(/<[^>]*>/g, '')
      .replace(/\n{3,}/g, '\n\n')
      .trim();
    return text.length > AI_FACTS_LIMIT ? text.slice(0, AI_FACTS_LIMIT) + '\n（要点过长，以上已截断）' : text;
  }

  /* 要点是规则引擎的结论，名单被 slice 过（「9 个项目：a、b、c、d、e」只列 5 个），
     模型会把列出的当成全部。所以除了要点，再给一份原始明细，让它有名单可点名。
     明细只取字段、拼行，不做任何聚合——聚合是规则引擎的事，这里再算一遍就是两套口径。 */
  /* 明细段上限。服务端 MAX_PROMPT_CHARS = 8000，超了整个请求 422 而不是截断。
     2026-09-23 从 5000 提到 6000：项目明细加了「立项总预算」「项目累计支出」两列之后，
     按真实 76 个项目实测全长 5,952 字，卡在 5000 会截掉 14 个项目——而这一段存在的
     理由就是「让模型点得出名字」，截掉的那些它一个都点不出来。
     提到 6000 之后总长约 7,231，离服务端 8000 还有余量。
     要点段长的页面仍可能截几行：明细拿的是 min(本上限, 剩余额度)，那是安全退化。 */
  var AI_DETAIL_LIMIT = 6000;
  var AI_PROMPT_LIMIT = 7600;    // 总长兜底，留给服务端校验一点余量

  function clip(text, n) {
    var s = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    return s.length > n ? s.slice(0, n) + '…' : s;
  }


  /* 明细一律走看板的可见范围函数，不能直接读 D.projects：
     科室主任、项目负责人的可见集合是 visProjects() 过滤出来的，读原始数组等于把全所数据
     塞给不该看的人。visIssues()/visRisks() 同理（内部还会按可见项目号再过滤一层）。 */
  function liveCr(project) {
    /* 完成度必须现算，不能读 projects.cr。

       那一列是首次装载时的快照，页面上根本不用它——表格和详情走的都是
       projStat(code)（按当前 goals 现算）。只有这份 AI 提示词还在读存量值，于是
       模型看到的完成率和人看到的是两个数：2026-09-18 实测 76 个项目里有 12 个对不上，
       CA214 库里存 100、现算 0，FD242-A 反过来。项目删除会连带删年度目标，只会更歪。 */
    if (typeof window.projStat === 'function') {
      var stat = window.projStat(project.code);
      if (stat && stat.cr != null) return stat.cr;
      return stat ? null : project.cr;
    }
    return project.cr;
  }

  /* 按项目范围过滤的底单一律走看板的可见范围函数，**取不到就给空**，绝不回退到原始数组。
     回退等于「函数没加载出来时把全所数据塞进 prompt」——2026-09-22 实测到这条：
     新加的纠偏 / 进度计划 / 关键节点三段还没配可见范围函数时，科室主任的对话上下文里
     出现了别的科室的项目号。少给数据是遗漏，多给是越权，两者不对等。 */
  function pick(fn) {
    try {
      return (typeof window[fn] === 'function' ? window[fn]() : null) || [];
    } catch (error) {
      return [];
    }
  }

  function detailLines(key) {
    var D = window.D || {}, S = window.S || {};
    if (key === 'issues') {
      /* 提出月必须给：页面上能按年/月筛，模型看不到这一列就答不了「9 月提出的问题」。 */
      return ['项目号|类别|优先级|责任人|责任科室|状态|提出月|目标闭环月|完成进度%|问题描述'].concat(
        pick('visIssues').map(function (r) {
          return [r.code || '全所', r.cat || '-', r.prio || '-', r.resp || '-', r.respDept || '-',
            r.status || '未闭环', r.raiseYm || '-', r.targetYm || '-', num(r.prog, 0),
            clip(r.desc, 45)].join('|');
        }));
    }
    if (key === 'nodes') {
      /* 关键节点：2026-09 起是一张正式底单，265 行覆盖 38 个项目。
         它比年度目标细一级，「这个项目卡在哪一步」只有这里答得了。 */
      return ['项目号|序号|关键节点|计划开始|计划完成|状态|节点预算|节点累计支出'].concat(
        pick('visNodes').map(function (n) {
          return [n.code, n.seq, clip(n.node, 24), n.st || '-', n.en || '-', n.status || '-',
            num(n.bud, 1), num(n.spend, 1)].join('|');
        }));
    }
    if (key === 'deviation') {
      /* 纠偏措施：一个项目一行，「今年为什么偏了、怎么纠、纠到哪一步」。
         措施正文几百字，这里只给到能点名的程度，细节让模型去问。 */
      return ['项目号|延迟时间|原因大类|优化责任部门|措施责任人|预计完成|落实进度%|落实情况'].concat(
        pick('visDeviation').map(function (d) {
          return [d.code, d.delay || '-', d.cause || '-', d.actDept || '-', d.actOwner || '-',
            d.actDue || d.actDueRaw || '-', num(d.actPct, 0), clip(d.actProg, 40)].join('|');
        }));
    }
    if (key === 'tasks') {
      /* 进度计划：里程碑级，134 行。年度目标只说「获批」，这里说的是「第几项发补、
         原计划哪天、推迟原因是什么」——追责到具体动作要靠它。 */
      return ['项目号|里程碑|工作内容|责任人|原计划完成|最新计划完成|完成时间|是否按期|状态|推迟原因'].concat(
        pick('visTasks').map(function (t) {
          return [t.code, t.ms || '-', clip(t.work, 24), t.owner || '-', t.plan || '-',
            t.latest || '-', t.fin || '-', t.ontime || '-', t.status || '-',
            clip(t.reason, 30)].join('|');
        }));
    }
    if (key === 'risk') {
      return ['项目号|风险类型|等级|概率%|影响|责任人|科室|处置状态|说明'].concat(
        pick('visRisks').map(function (r) {
          return [r.code || '—', r.type || '-', r.level || '-', num(r.prob, 0), num(r.impact, 0),
            r.owner || '-', r.dept || '-', r.status || '未处理', clip(r.desc, 30)].join('|');
        }));
    }
    if (key === 'goals') {
      /* 只给对话抽屉用；六个分析面板没有「年度目标」这一页。 */
      return ['项目号|项目名称|优先度|科室|负责人|年度目标|计划完成日|实际完成日|是否按期|状态|计入考核'].concat(
        pick('visGoals').map(function (g) {
          /* 优先度在项目主数据上，按项目号现取——年度目标行上没有这一列。 */
          var p = (typeof window.projOf === 'function' && window.projOf(g.code)) || {};
          return [g.code, g.name || '-', p.prio == null ? '未排序' : p.prio,
            g.dept || '-', g.owner || '-', g.goal || '-',
            g.planLast || '-', g.fin || '-', g.ontime || '-', g.status || '-', g.inKpi || '-'].join('|');
        }));
    }
    if (key === 'depts') {
      /* 只有科室与主任，不含人员名册。给对话上下文的保底档用：
         主任名单是「谁该为这个科室的事负责」的唯一来源，定长 6 行，
         而它原本混在 staff 段里排最后，额度不够就跟着人员名册一起被丢掉。 */
      var only = (D.depts || []).filter(function (d) { return d.inEff; });
      if (S.role === '科室主任' && S.dept) {
        only = only.filter(function (d) { return d.dept === S.dept; });
      }
      return ['科室|人数|主任'].concat(only.map(function (d) {
        return [d.dept, d.n, d.director || '-'].join('|');
      }));
    }
    if (key === 'staff') {
      /* 科室表的口径抄的是看板人员页：只算 inEff 的科室；科室主任只看本科室。 */
      var deps = (D.depts || []).filter(function (d) { return d.inEff; });
      var ppl = D.people || [];
      if (S.role === '科室主任' && S.dept) {
        deps = deps.filter(function (d) { return d.dept === S.dept; });
        ppl = ppl.filter(function (x) { return x.dept === S.dept; });
      }
      return ['【科室】科室|人数|主任'].concat(deps.map(function (d) {
        return [d.dept, d.n, d.director || '-'].join('|');
      })).concat(['【人员】姓名|科室|岗位|计入人效分母']).concat(ppl.map(function (x) {
        return [x.name, x.dept || '-', x.pos || '-', x.inEff ? '是' : '否'].join('|');
      }));
    }
    /* 优先度、排序类别、大类子类、申报市场是 2026-09 补进主数据的。不给的话，
       「先看哪几个项目」「制剂里哪些超支」这类问题模型只能凭项目号猜。 */
    /* 立项总预算与项目累计支出要跟着使用率一起给。只给比率的代价是实测出来的：
       2026-09-23 有人问「哪些项目立项预算超支了、分别超了多少」，模型报了
       SU083-A 1141.1%，然后自己说「数据里没有各项目的立项预算金额，因此无法给出
       超支的绝对金额」。它答不出金额，更要紧的是**判断不了这个比率成不成立**——
       那个项目的立项总预算 122.8 万比它的期初结转 1289 万还小，分子是跨年累计，
       这根本不是超支 11 倍，是分母的口径不对。给了两个金额，模型自己就能说出这句话。 */
    return ['项目号|项目名称|科室|负责人|阶段|优先度|排序类别|大类|子类|申报市场|目标完成率%|立项总预算|项目累计支出|立项预算使用率%|年度预算使用率%'].concat(
      pick('visProjects').map(function (p) {
        var yr = (p.yrB && p.yrS != null) ? num(p.yrS / p.yrB * 100, 1) : '-';
        return [p.code, p.name || '-', p.dept || '未定', p.owner || '未定', p.stage || '未定',
          p.prio == null ? '未排序' : p.prio, p.prioCat || '-', p.big || '-', p.sub || '-',
          p.mkt || '-', num(liveCr(p), 1), num(p.totB, 2), num(p.totS, 2),
          num(p.totR, 1), yr].join('|');
      }));
  }

  function clipLines(lines, limit) {
    /* 按整行截断，不切半行——半行会让模型把残缺的项目号当成真的。 */
    var out = [], used = 0, i;
    for (i = 0; i < lines.length; i++) {
      if (out.length && used + lines[i].length + 1 > limit) break;
      out.push(lines[i]);
      used += lines[i].length + 1;
    }
    if (i < lines.length) out.push('（明细共 ' + (lines.length - 1) + ' 行，此处到第 ' + (out.length - 1) + ' 行为止）');
    return out.join('\n');
  }

  function detailText(key, budget) {
    var lines;
    try {
      lines = detailLines(key);
    } catch (error) {
      return '';    // 明细是加分项，取不到就不带，别把整条 prompt 拖垮
    }
    if (!lines || lines.length < 2) return '';
    var limit = Math.min(AI_DETAIL_LIMIT, budget || AI_DETAIL_LIMIT);
    if (limit < 500) return '';     // 余量太小就不给明细，宁可少给也别挤掉输出要求
    return clipLines(lines, limit);
  }

  var AI_INSTRUCTIONS = [
    '【输出要求】',
    '1. 第一句先给整体判断，一句话说清现状与主要矛盾；随后用 4–6 条管理动作展开。',
    '2. 每条单独一行，以【标签】开头，标签 2–4 个字，如【超支】【督办】【预警】【治本】【数据】。',
    '3. 每条必须点名具体的项目号 / 科室 / 责任人，写清动作与责任方（谁、什么时候、做什么）；',
    '   责任方写岗位或科室（所长、PMO、化学研究一室、财务），不要写成「登录人」或 Admin 这类系统角色。',
    '4. 数字直接用上面数据里的原值，不要自己重算，更不要编造数据里没有的项目或人名。',
    '5. 要点段里「N 个……：a、b、c」的名单是节选，数量一律以「N 个」为准，不要按名单长度改写数量；',
    '   需要完整名单或某个项目 / 人的细节，去明细段查，不要凭印象补。',
    '6. 不要复述我给你的数据。判断要往前一步：分轻重缓急、指出根因、给出可执行动作。',
    '7. 明细段是用来点名的，不是用来抄的：只挑与判断直接相关的项目号 / 人名，不要罗列。',
    '8. 数据不足以支撑判断时，直接说明缺哪项数据、该由谁补，不要绕过去谈别的。',
    '9. 输出纯文本，一行一条，不要 markdown（** # - 这类符号都不要），不要表格。'
  ].join('\n');

  function buildPrompt(key, boardPrompt) {
    var rule = AI_RULE[key];
    if (!rule || !rule.text) return boardPrompt;   // 拿不到本页要点就退回看板原来那版 prompt
    var label = AI_LABELS[key] || key;
    var lines = ['你是制药企业研发项目管理专家。下面是一位管理者在自己可见范围内看到的真实看板数据。', '', '【本期口径】'];
    try {
      if (window.aiFacts) lines.push(window.aiFacts());
    } catch (error) {
      /* 口径摘要是加分项，拿不到就不带 */
    }
    lines.push('', '【「' + label + '」页要点】', rule.text);

    /* 服务端 MAX_PROMPT_CHARS = 8000，超了返回 422 而不是截断——整个面板直接失败。
       所以明细按剩余额度给：先留出已有段落和输出要求的位置，剩下的才是它的。 */
    var used = lines.join('\n').length + AI_INSTRUCTIONS.length + 40;
    var detail = detailText(key, AI_PROMPT_LIMIT - used);
    if (detail) {
      lines.push('', '【明细】当前账号可见范围内的全部原始记录，供点名用（要点段的口径优先于明细）。', detail);
    }
    lines.push('', AI_INSTRUCTIONS);
    return lines.join('\n');
  }

  function requestAI(prompt) {
    var force = forceNextAI;
    var key = activeAIKey;
    forceNextAI = false;
    activeAIKey = null;
    if (key) AI_STATE[key] = 'running';

    return fetch('/api/ai/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({
        prompt: buildPrompt(key, String(prompt || '')),
        refresh: force,
        /* 缓存键用「页签 + 截止月 + 可见范围」在服务端算，跟数据无关：
           进页面读上次的结论，不重新调模型；点「重新分析」才带 refresh=true 重算。 */
        page: key || null,
        asOf: (window.S || {}).asOf || null
      })
    }).then(function (response) {
      if (!response.ok) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          throw new Error(payload.detail || ('HTTP ' + response.status));
        });
      }
      return response.json();
    }).then(function (result) {
      var content = cleanAI(result.content);
      if (!content) throw new Error('AI 没有返回内容');
      if (key) {
        delete AI_STATE[key];    // 有结论就以 AICACHE 为准，别再拦住重算
        AI_AT[key] = result.at || '';
      }
      return content;
    }).catch(function (error) {
      /* 记成失败，避免服务不可用时每次 render 都重打一遍。手动「重新分析」仍可重试。 */
      if (key) AI_STATE[key] = 'failed';
      /* 看板的 runAI 只在成功时 render，失败不刷，面板会一直停在「分析中…」；
         这里补一次，失败提示（或规则引擎兜底）才会露出来。 */
      repaint();
      throw error;
    });
  }

  function boardHTML(text) {
    /* 看板的 runAI 写 AICACHE 时是 esc() + <br>；读缓存这条路绕过了 runAI，
       得按同一口径格式化，否则换行会塌成一段、模型输出里的尖括号还会当标签渲染。 */
    var safe = window.esc ? window.esc(text) : String(text);
    return String(safe).replace(/\n/g, '<br>');
  }

  var repaintPending = false;

  function repaint() {
    /* 看板 render() 的第一行是 `REG = {}`，而弹窗里每颗按钮的 onclick 都是 `fire('rNNN')`
       ——从 REG 取回调。所以弹窗开着的时候 render 一次，弹窗上的「保存」「撤销本条修改」
       就全成了哑巴：fire 取不到回调，静默什么都不做，连 toast 都没有。
       读缓存是后台动作，不该把用户正在填的表单打废：先记账，等弹窗关了再画。 */
    var mask = document.getElementById('mask');
    if (mask && mask.classList.contains('on')) { repaintPending = true; return; }
    repaintPending = false;
    if (window.render) window.render();
  }

  function guardModalRepaint() {
    var nativeClose = window.closeModal;
    if (!nativeClose) return;
    window.closeModal = function () {
      var result = nativeClose.apply(this, arguments);
      if (repaintPending) repaint();
      return result;
    };
  }

  function loadCached(key) {
    /* 只读上次的结论，不调模型。看板每次 render 都会走 aiBox（切页面、改筛选都算一次），
       在这儿发起分析就等于「切一次页面算一次」。要不要重算交给用户点「重新分析」。 */
    AI_STATE[key] = 'loading';
    var query = '?page=' + encodeURIComponent(key) + '&asOf=' + encodeURIComponent((window.S || {}).asOf || '');
    fetch('/api/ai/analysis' + query, { credentials: 'same-origin' })
      .then(function (response) {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.json();
      })
      .then(function (result) {
        if (result && result.content) {
          (window.AICACHE || (window.AICACHE = {}))[key] = boardHTML(cleanAI(result.content));
          AI_AT[key] = result.at || '';
          delete AI_STATE[key];
        } else {
          AI_STATE[key] = 'none';      // 这一页还没人分析过
        }
      })
      .catch(function () {
        AI_STATE[key] = 'none';        // 读缓存失败按「还没有结论」处理，面板照样给规则引擎兜底
      })
      .then(repaint);
  }

  function aiBox(key, gen) {
    /* 每次渲染都重取一次，筛选条件变了要点跟着变；gen 是纯计算，代价可忽略。 */
    captureRule(key, gen);

    /* 换了截止月就是另一份结论（缓存键里带 asOf）。看板切月时会清空 AICACHE，
       这两张表在桥接层，得跟着一起清，否则新月份永远停在旧状态上。 */
    var asOf = (window.S || {}).asOf || '';
    if (asOf !== lastAsOf) {
      lastAsOf = asOf;
      AI_STATE = {};
      AI_AT = {};
    }

    var cache = window.AICACHE || {};
    var content = cache[key];
    var state = AI_STATE[key];
    var rule = AI_RULE[key];
    if (!content && !state) loadCached(key);

    var pill, body;
    if (content) {
      pill = 'AI 分析';
      body = content;
    } else if (state === 'running') {
      pill = '分析中…';
      body = '正在按本页数据调用 AI，约需数秒…';
    } else if (state === 'failed') {
      pill = rule ? '规则引擎' : 'AI 不可用';
      body = rule
        ? rule.html + '<div class="sm muted" style="margin-top:6px">AI 分析暂不可用，以上是规则引擎按同一份数据给出的结论；可点右侧「重新分析」重试。</div>'
        : 'AI 分析暂时不可用，可点右侧「重新分析」重试。';
    } else if (state === 'none') {
      pill = rule ? '规则引擎' : '待分析';
      body = (rule ? rule.html : '') +
        '<div class="sm muted" style="margin-top:6px">本页还没有 AI 结论' +
        (rule ? '，以上是规则引擎按当前数据给出的结论' : '') +
        '；点右侧「重新分析」生成。</div>';
    } else {
      pill = '读取中…';
      body = '正在读取上次的分析结论…';
    }

    var stamp = content ? shortTime(AI_AT[key]) : '';
    return '<div class="ai"><h4>🔎 AI 分析结论 <span class="pill">' + pill + '</span>' +
      (stamp ? '<span class="sm muted" style="margin-left:8px;font-weight:400">分析于 ' + stamp + '</span>' : '') +
      '<span class="sp"></span>' +
      '<button class="btn gh" style="padding:3px 9px;font-size:11px" onclick="__aiReanalyze(\'' + key + '\')">重新分析</button></h4>' +
      '<div class="body">' + body + '</div></div>';
  }

  function startAI(key, force) {
    /* 只有「重新分析」按钮会走到这里；渲染路径一律只读缓存。 */
    if (AI_PANELS.indexOf(key) < 0 || AI_STATE[key] === 'running') return;
    AI_STATE[key] = 'running';
    activeAIKey = key;
    forceNextAI = !!force;
    if (window.render) window.render();   // 先把「分析中…」画出来，别让人以为按钮没反应
    window.runAI(key);      // 看板原函数：拼 prompt、写 AICACHE、重新渲染、记日志
  }

  function applyAI() {
    /* 「AI设置」按钮原来是让人填模型地址的，配置改到后端之后这个入口没意义了。
       但它的位置（页头右上角）正好，所以不摘掉，改造成对话抽屉的入口。
       它在 boot() 里按函数值绑过 onclick，所以要直接改 onclick，不能只换 window.aiSettings。 */
    var button = document.getElementById('btnAI');
    if (button) {
      button.textContent = '🤖 AI 助手';
      button.onclick = openChat;
      button.title = '就当前可见范围内的看板数据提问';
    }

    /* runAI 保持看板原样——prompt 拼装与「AI分析」日志都靠它，只换掉它调用的 callLocalAI。 */
    window.aiSettings = function () { notify('AI 服务由后端统一配置，无需在此设置。'); };
    window.callLocalAI = requestAI;
    window.aiBox = aiBox;
    /* 唯一触发真正分析的入口。渲染、切页面、切筛选都只读缓存，不调模型。 */
    window.__aiReanalyze = function (key) { startAI(key, true); };
  }

  /* ---------- 5. AI 对话抽屉 ---------- */

  /* 分析面板是「系统替你看六页数据」，对话是「你自己问」。两者共用同一份可见数据，
     但走不同接口：面板读缓存，对话每次都实时调模型（同一个问题不会问第二遍，缓存没意义）。
     答案边生成边显示——一段完整回答十几秒，等全好再显示会让人以为卡死。 */

  var CHAT_CONTEXT_LIMIT = 58000;    // 服务端 MAX_CONTEXT_CHARS = 60000，留点余量
  var CHAT_HISTORY_TURNS = 10;       // 服务端上限 12 条，这里按「轮」算，一轮两条
  /* 身份类数据先保底，不参与后面的额度竞争。

     2026-09-23 踩到的：有人问「哪些项目立项预算超支了」，模型在建议里点名了
     「化学研究三室（牛坡）、化学研究四室（徐彬）、化学研究一室（李彬）」——
     牛坡、李彬这两个名字上下文里根本没有，徐彬是某个项目的负责人不是科室主任。
     原因是主任名单在 staff 段里，而 staff 排在最后，额度不够就整段跳过，
     模型手上没有名单，于是从项目行的负责人里凑了几个。

     只保底科室表（定长 6 行）。人员名册留在竞争档——它是变长的，
     保底它会把项目明细挤掉，那是更严重的损失。 */
  var CHAT_PINNED = [
    { key: 'depts', title: '科室与主任名单' }
  ];
  /* 顺序 = 给额度的优先顺序：额度不够时后面的段会被整段跳过，所以把「问得最多的」
     放前面。项目主数据 + 年度目标是骨架，纠偏和关键节点回答「为什么偏、卡在哪一步」。 */
  var CHAT_SECTIONS = [
    { key: 'cost', title: '项目主数据（含优先度、类型、申报市场、预算使用率）' },
    { key: 'goals', title: '年度目标' },
    { key: 'issues', title: '问题闭环' },
    { key: 'deviation', title: '偏离分析与纠偏措施' },
    { key: 'tasks', title: '进度计划（里程碑级）' },
    { key: 'nodes', title: '关键节点' },
    { key: 'risk', title: '风险预警' },
    { key: 'staff', title: '科室编制与人员名册' }
  ];
  var CHAT_EXAMPLES = [
    '优先度前十的项目里，哪几个进度滞后了',
    '哪些项目立项预算超支了？分别超了多少',
    '今年偏离计划的项目，纠偏措施落实到哪一步了',
    '有哪些问题已经过了目标闭环月还没闭环'
  ];

  var chat = { open: false, controller: null, history: [], lastFocus: null };

  function chatContext() {
    /* 明细一律走 detailLines —— 它读的是 visProjects()/visIssues() 这些可见范围函数，
       而且 D 已经套过编辑覆盖层和月度累计，跟用户屏幕上的数字是同一份。
       在这儿另算一遍聚合就是两套口径，模型说的数会和面板对不上。 */
    var parts = [];
    try {
      if (window.aiFacts) parts.push('【口径】（汇总数字以这一段为准）\n' + window.aiFacts());
    } catch (error) { /* 口径摘要取不到就不带，明细照给 */ }

    var budget = CHAT_CONTEXT_LIMIT - parts.join('\n\n').length;
    /* 保底档：先扣额度再进竞争。这里不设 budget < 500 的下限判断——
       它们是定长的小表，扣完还不够装明细的话，那也轮不到明细了。 */
    CHAT_PINNED.forEach(function (section) {
      var pinned;
      try {
        pinned = detailLines(section.key);
      } catch (error) {
        return;
      }
      if (!pinned || pinned.length < 2) return;
      var body = clipLines(pinned, budget);
      parts.push('【' + section.title + '】' + String.fromCharCode(10) + body);
      budget -= body.length + section.title.length + 6;
    });

    CHAT_SECTIONS.forEach(function (section) {
      if (budget < 500) return;
      var lines;
      try {
        lines = detailLines(section.key);
      } catch (error) {
        return;
      }
      if (!lines || lines.length < 2) return;
      var text = clipLines(lines, budget);
      parts.push('【' + section.title + '】\n' + text);
      budget -= text.length + section.title.length + 6;
    });
    return parts.join('\n\n');
  }

  /* ---- markdown → DOM ---- */

  /* 模型会输出小标题、要点、加粗和表格。面板那边是纯文本渲染所以直接剥掉标记，
     抽屉这边自己控制渲染，值得认真画。一律用 createElement/textContent 拼，
     不碰 innerHTML —— 正文里带尖括号的原始数据不该有机会变成标签。 */
  function mdInline(target, source) {
    var text = String(source == null ? '' : source);
    var pattern = /(\*\*[^*\n]+?\*\*|`[^`\n]+?`)/g;
    var cursor = 0, match;
    while ((match = pattern.exec(text))) {
      if (match.index > cursor) target.appendChild(document.createTextNode(text.slice(cursor, match.index)));
      var token = match[0];
      var bold = token.slice(0, 2) === '**';
      var node = document.createElement(bold ? 'strong' : 'code');
      node.textContent = bold ? token.slice(2, -2) : token.slice(1, -1);
      target.appendChild(node);
      cursor = match.index + token.length;
    }
    if (cursor < text.length) target.appendChild(document.createTextNode(text.slice(cursor)));
  }

  function mdCells(line) {
    return String(line || '').trim().replace(/^\|/, '').replace(/\|$/, '').split('|')
      .map(function (cell) { return cell.trim(); });
  }

  function mdIsSeparator(line) {
    if (!line || line.indexOf('|') < 0) return false;
    var cells = mdCells(line);
    return cells.length > 0 && cells.every(function (cell) { return /^:?-{3,}:?$/.test(cell); });
  }

  function mdTable(target, headerLine, rows) {
    var wrap = document.createElement('div');
    wrap.className = 'cx-table';
    var table = document.createElement('table');
    var head = document.createElement('tr');
    var headers = mdCells(headerLine);
    headers.forEach(function (cell) {
      var th = document.createElement('th');
      mdInline(th, cell);
      head.appendChild(th);
    });
    var thead = document.createElement('thead');
    thead.appendChild(head);
    var tbody = document.createElement('tbody');
    rows.forEach(function (row) {
      var tr = document.createElement('tr');
      mdCells(row).slice(0, headers.length).forEach(function (cell) {
        var td = document.createElement('td');
        mdInline(td, cell);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(thead);
    table.appendChild(tbody);
    wrap.appendChild(table);
    target.appendChild(wrap);
  }

  function renderMarkdown(target, markdown) {
    var lines = String(markdown == null ? '' : markdown).replace(/\r/g, '').split('\n');
    while (target.firstChild) target.removeChild(target.firstChild);
    var i = 0;
    while (i < lines.length) {
      var line = lines[i];
      if (!line.trim()) { i += 1; continue; }

      var heading = line.match(/^\s*(#{1,4})\s+(.+?)\s*$/);
      if (heading) {
        var h = document.createElement(heading[1].length >= 3 ? 'h5' : 'h4');
        mdInline(h, heading[2]);
        target.appendChild(h);
        i += 1;
        continue;
      }

      if (line.indexOf('|') >= 0 && mdIsSeparator(lines[i + 1])) {
        var header = line, rows = [];
        i += 2;
        while (i < lines.length && lines[i].trim() && lines[i].indexOf('|') >= 0) rows.push(lines[i++]);
        mdTable(target, header, rows);
        continue;
      }

      if (/^\s*([-*+]|\d+[.、])\s+/.test(line)) {
        var ordered = /^\s*\d+[.、]\s+/.test(line);
        var list = document.createElement(ordered ? 'ol' : 'ul');
        while (i < lines.length) {
          /* 这里的消费条件必须和上面的进入条件等价：流式渲染时缓冲区会停在只有「- 」
             还没正文的一瞬，(.+) 匹配不上就 break，i 没推进，外层 while 原地死循环。 */
          var item = lines[i].match(/^\s*(?:[-*+]|\d+[.、])\s+(.*)$/);
          if (!item) break;
          var li = document.createElement('li');
          mdInline(li, item[1]);
          list.appendChild(li);
          i += 1;
        }
        target.appendChild(list);
        continue;
      }

      var paragraph = document.createElement('p');
      var first = true;
      while (i < lines.length && lines[i].trim() &&
             !/^\s*(#{1,4}\s|[-*+]\s|\d+[.、]\s)/.test(lines[i]) &&
             !(lines[i].indexOf('|') >= 0 && mdIsSeparator(lines[i + 1]))) {
        if (!first) paragraph.appendChild(document.createTextNode(' '));
        mdInline(paragraph, lines[i].trim());
        first = false;
        i += 1;
      }
      if (first) { i += 1; continue; }   // 一行都没吃进去就别死循环
      target.appendChild(paragraph);
    }
  }

  /* ---- 抽屉 ---- */

  var CHAT_CSS = [
    '#cxMask{position:fixed;inset:0;background:rgba(20,40,60,.35);z-index:70;display:none}',
    '#cxMask.on{display:block}',
    '#cx{position:fixed;top:0;right:0;bottom:0;width:min(520px,94vw);background:#fff;z-index:71;',
    '    display:none;flex-direction:column;box-shadow:-8px 0 30px rgba(0,0,0,.18)}',
    '#cx.on{display:flex}',
    '#cx .cx-head{padding:12px 16px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px}',
    '#cx .cx-head h3{margin:0;font-size:14.5px;color:var(--blue)}',
    '#cx .cx-head p{margin:2px 0 0;font-size:11px;color:var(--mut)}',
    '#cx .cx-x{margin-left:auto;cursor:pointer;border:0;background:none;color:var(--mut);font-size:20px;line-height:1}',
    '#cx .cx-eg{padding:9px 16px;border-bottom:1px solid var(--line);display:flex;flex-wrap:wrap;gap:6px;background:var(--bg)}',
    '#cx .cx-eg button{border:1px solid var(--line);background:#fff;color:var(--blue2);border-radius:12px;',
    '    padding:3px 10px;font-size:11px;cursor:pointer}',
    '#cx .cx-eg button:hover{background:var(--xlblue)}',
    '#cx .cx-msgs{flex:1;overflow:auto;padding:14px 16px;display:flex;flex-direction:column;gap:10px}',
    '#cx .cx-m{font-size:12.5px;line-height:1.65;border-radius:8px;padding:9px 12px;max-width:100%;word-break:break-word}',
    '#cx .cx-m.user{background:var(--blue2);color:#fff;align-self:flex-end;max-width:85%;white-space:pre-wrap}',
    '#cx .cx-m.bot{background:var(--xlblue);border:1px solid #cfe2f5;color:var(--txt)}',
    '#cx .cx-m.note{background:#fff;border:1px dashed var(--line);color:var(--mut);font-size:11.5px}',
    '#cx .cx-m.err{background:#fbe6e5;border:1px solid #f0c8c6;color:#a93b37}',
    '#cx .cx-m p{margin:0 0 6px} #cx .cx-m p:last-child{margin-bottom:0}',
    '#cx .cx-m h4,#cx .cx-m h5{margin:8px 0 4px;font-size:12.5px;color:var(--blue)}',
    '#cx .cx-m ul,#cx .cx-m ol{margin:4px 0;padding-left:20px} #cx .cx-m li{margin:2px 0}',
    '#cx .cx-m code{background:rgba(31,92,153,.1);border-radius:3px;padding:0 4px;font-size:11.5px}',
    '#cx .cx-table{overflow-x:auto;margin:6px 0}',
    '#cx .cx-table table{font-size:11.5px;background:#fff;border:1px solid var(--line)}',
    '#cx .cx-table th{position:static;padding:4px 8px;cursor:default;white-space:nowrap}',
    '#cx .cx-table td{padding:4px 8px}',
    '#cx .cx-dots i{display:inline-block;width:5px;height:5px;margin-right:3px;border-radius:50%;',
    '    background:var(--blue3);animation:cxb 1s infinite alternate}',
    '#cx .cx-dots i:nth-child(2){animation-delay:.2s} #cx .cx-dots i:nth-child(3){animation-delay:.4s}',
    '@keyframes cxb{from{opacity:.25}to{opacity:1}}',
    '#cx .cx-foot{border-top:1px solid var(--line);padding:10px 16px}',
    '#cx textarea{width:100%;box-sizing:border-box;border:1px solid var(--line);border-radius:6px;',
    '    padding:8px 10px;font-size:12.5px;font-family:inherit;resize:vertical;min-height:58px}',
    '#cx .cx-act{display:flex;align-items:center;gap:8px;margin-top:8px}',
    '#cx .cx-act .sm{margin-left:auto;color:var(--mut);font-size:11px}',
    '#cx .cx-stop{display:none} #cx.busy .cx-stop{display:inline-block}',
    '#cx.busy .cx-send{display:none}'
  ].join('\n');

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function buildChat() {
    var style = el('style');
    style.textContent = CHAT_CSS;
    document.head.appendChild(style);

    var mask = el('div');
    mask.id = 'cxMask';
    mask.onclick = closeChat;

    var box = el('aside');
    box.id = 'cx';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-label', 'AI 助手');

    var head = el('div', 'cx-head');
    var title = el('div');
    title.appendChild(el('h3', null, '🤖 AI 助手'));
    title.appendChild(el('p', null, '只读当前可见范围内的看板数据；结论仅供参考，不写回底单。'));
    var close = el('button', 'cx-x', '×');
    close.type = 'button';
    close.title = '关闭';
    close.onclick = closeChat;
    head.appendChild(title);
    head.appendChild(close);

    var examples = el('div', 'cx-eg');
    CHAT_EXAMPLES.forEach(function (question) {
      var item = el('button', null, question);
      item.type = 'button';
      item.onclick = function () { sendChat(question); };
      examples.appendChild(item);
    });

    var messages = el('div', 'cx-msgs');
    messages.id = 'cxMsgs';

    var foot = el('div', 'cx-foot');
    var input = el('textarea');
    input.id = 'cxInput';
    input.maxLength = 1000;
    input.placeholder = '问点什么…（Enter 发送，Shift+Enter 换行）';
    input.onkeydown = function (event) {
      if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendChat(); }
    };
    var actions = el('div', 'cx-act');
    var send = el('button', 'btn cx-send', '发送');
    send.type = 'button';
    send.onclick = function () { sendChat(); };
    var stop = el('button', 'btn gh cx-stop', '停止生成');
    stop.type = 'button';
    stop.onclick = function () { if (chat.controller) chat.controller.abort(); };
    var clear = el('button', 'btn gh', '清空');
    clear.type = 'button';
    clear.onclick = clearChat;
    actions.appendChild(send);
    actions.appendChild(stop);
    actions.appendChild(clear);
    actions.appendChild(el('span', 'sm', '最多 1000 字'));
    foot.appendChild(input);
    foot.appendChild(actions);

    box.appendChild(head);
    box.appendChild(examples);
    box.appendChild(messages);
    box.appendChild(foot);
    document.body.appendChild(mask);
    document.body.appendChild(box);

    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && chat.open) closeChat();
    });
    clearChat();
  }

  function chatMsg(kind, text) {
    var node = el('div', 'cx-m ' + kind);
    if (text != null) node.textContent = text;
    var list = document.getElementById('cxMsgs');
    list.appendChild(node);
    list.scrollTop = list.scrollHeight;
    return node;
  }

  function chatBusy(busy) {
    document.getElementById('cx').classList.toggle('busy', !!busy);
    document.getElementById('cxInput').disabled = !!busy;
  }

  function openChat() {
    chat.lastFocus = document.activeElement;
    chat.open = true;
    document.getElementById('cxMask').classList.add('on');
    document.getElementById('cx').classList.add('on');
    document.getElementById('cxInput').focus();
  }

  function closeChat() {
    /* 关抽屉就把没写完的流掐掉：留着它跑完既费额度，回来也没人看。 */
    if (chat.controller) chat.controller.abort();
    chat.open = false;
    document.getElementById('cxMask').classList.remove('on');
    document.getElementById('cx').classList.remove('on');
    if (chat.lastFocus && chat.lastFocus.focus) chat.lastFocus.focus();
  }

  function clearChat() {
    if (chat.controller) chat.controller.abort();
    chat.history = [];
    var list = document.getElementById('cxMsgs');
    while (list.firstChild) list.removeChild(list.firstChild);
    chatMsg('note', '可以问项目进度、预算超支、年度目标、问题闭环、风险和人员编制。' +
      '我只看得到你当前可见范围内的数据（' + (BOOT.displayName || '当前账号') + '·' + (BOOT.role || '—') + '）。');
    chatBusy(false);
  }

  function chatDelta(answer, payload) {
    answer.dataset.md = (answer.dataset.md || '') + (payload.text || '');
    renderMarkdown(answer, answer.dataset.md);
    var list = document.getElementById('cxMsgs');
    list.scrollTop = list.scrollHeight;
  }

  function chatEvent(block, answer) {
    /* SSE 一块是「event: x\ndata: {...}」，两个换行分块。 */
    var lines = block.split('\n');
    var name = '', data = '';
    lines.forEach(function (line) {
      if (line.indexOf('event:') === 0) name = line.slice(6).trim();
      else if (line.indexOf('data:') === 0) data = line.slice(5).trim();
    });
    if (!name || !data) return '';
    var payload;
    try { payload = JSON.parse(data); } catch (error) { return ''; }
    if (name === 'delta') chatDelta(answer, payload);
    if (name === 'error') {
      answer.classList.remove('bot');
      answer.classList.add('err');
      if (!answer.dataset.md) answer.textContent = payload.message || 'AI 服务暂不可用。';
      else renderMarkdown(answer, answer.dataset.md + '\n\n（本次回答未完整生成：' + (payload.message || '未知错误') + '）');
    }
    return name;
  }

  function sendChat(override) {
    if (chat.controller) return;      // 上一条还在跑，别并发打模型
    var input = document.getElementById('cxInput');
    var question = String(override || input.value || '').trim();
    if (!question) { input.focus(); return; }
    if (!override) input.value = '';
    if (!chat.open) openChat();

    chatMsg('user', question);
    var answer = chatMsg('bot');
    var dots = el('span', 'cx-dots');
    dots.appendChild(el('i'));
    dots.appendChild(el('i'));
    dots.appendChild(el('i'));
    answer.appendChild(dots);
    answer.appendChild(document.createTextNode(' 正在读当前看板数据…'));

    var controller = new AbortController();
    chat.controller = controller;
    chatBusy(true);
    var failed = false;

    fetch('/api/ai/chat', {
      method: 'POST',
      credentials: 'same-origin',
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question: question,
        context: chatContext(),
        history: chat.history,
        page: (window.S || {}).page || null,
        asOf: (window.S || {}).asOf || null
      })
    }).then(function (response) {
      if (!response.ok || !response.body) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          throw new Error(payload.detail || (response.status === 401
            ? '登录状态已失效，请重新从钉钉打开驾驶舱。' : 'AI 服务暂不可用（HTTP ' + response.status + '）。'));
        });
      }
      /* 只清累计文本，不动「正在读当前看板数据…」那行占位：首块实测要等两三秒
         （19500 字上下文），提前清掉会空着一个气泡，看着像卡住了。
         第一块 delta 到达时 renderMarkdown 会把占位一起换掉。 */
      answer.dataset.md = '';
      var reader = response.body.getReader();
      var decoder = new TextDecoder('utf-8');
      var buffer = '';
      function pump() {
        return reader.read().then(function (result) {
          if (result.done) {
            if (buffer.trim() && chatEvent(buffer, answer) === 'error') failed = true;
            return;
          }
          buffer += decoder.decode(result.value, { stream: true });
          var cut = buffer.indexOf('\n\n');
          while (cut !== -1) {
            if (chatEvent(buffer.slice(0, cut), answer) === 'error') failed = true;
            buffer = buffer.slice(cut + 2);
            cut = buffer.indexOf('\n\n');
          }
          return pump();
        });
      }
      return pump();
    }).catch(function (error) {
      failed = true;
      if (error && error.name === 'AbortError') {
        answer.classList.remove('bot');
        answer.classList.add('note');
        if (!answer.dataset.md) answer.textContent = '本次回答已停止。';
        else renderMarkdown(answer, answer.dataset.md + '\n\n（已停止生成）');
        return;
      }
      answer.classList.remove('bot');
      answer.classList.add('err');
      answer.textContent = error && error.message ? error.message : 'AI 服务暂不可用，请稍后重试。';
    }).then(function () {
      var text = String(answer.dataset.md || '').trim();
      /* 只有完整回答才进历史：把半截的答案带进下一轮，模型会顺着错的往下说。 */
      if (!failed && text) {
        chat.history = chat.history
          .concat([{ role: 'user', content: question }, { role: 'assistant', content: text }])
          .slice(-CHAT_HISTORY_TURNS * 2);
      }
      chat.controller = null;
      chatBusy(false);
      if (chat.open) document.getElementById('cxInput').focus();
    });
  }

  PMB.aiBox = aiBox;
  /* 测试接缝：模型看到的是什么，得能不调模型就断言。面板那条路要先跑一遍
     「渲染 → 重新分析 → 读请求体」才看得到明细，对话那条路更绕；
     而「关键节点有没有进 prompt」「八张表的顺序对不对」是该逐条守住的事。 */
  PMB.detailLinesForTest = detailLines;
  PMB.chatSectionsForTest = CHAT_SECTIONS;

  PMB.init.applyAI = applyAI;
  PMB.init.buildChat = buildChat;
  PMB.init.guardModalRepaint = guardModalRepaint;
})(window.__PMB__);
