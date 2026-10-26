/* 驾驶舱桥接层 · 导入这条路上的全部拦截。
 *
 * 底单类型选错、缺列、文件读不出表头，先挡下来再说；合并一律「按主键增改」，
 * 绝不整表替换；月度支出按「每月导当月投入、服务端加和」的口径落库。
 *
 * 共享状态与工具都在 bridge-core.js 的 window.__PMB__ 上；本文件只把自己的
 * 启动函数挂回 PMB.init，由 core 按固定顺序调用——顺序是承重的。
 */
(function (PMB) {
  'use strict';

  var notify = PMB.notify;

  /* ---------- 10. 月度支出：每月导当月投入，服务端加和 ---------- */

  /* 口径 2026-09-18 改定。原来是这样的：月度底单存累计数（年度累计 / 项目累计），
     页面每次加载跑 applyMonthly() 取当月那一行盖到项目上——**只改内存不落库**。
     直接查底单表、走接口、AI 读到的都还是上一轮的数，和页面对不上。

     现在：底单每行 = 某项目某月的**当月投入**；年度支出、项目累计支出由服务端加和
     （data/spend.py），导入时就写回 projects。前端不再算，只负责别把旧口径的文件导进来。 */

  var MONTHLY_TYPE = '月度累计支出底单';
  var LEGACY_MONTHLY_COLS = ['年度累计支出(万元)', '项目累计支出(万元)'];
  var COST_TYPE = '成本底单';

  function monthsInCsv(text) {
    /* 只看月份那一列，够判断这次导入会盖掉哪几个月。 */
    if (!window.parseCSV) return [];
    var rows = window.parseCSV(String(text || ''));
    if (rows.length < 2) return [];
    var at = rows[0].map(window.normHdr).indexOf(window.normHdr('月份(YYYY-MM)'));
    if (at < 0) return [];
    var seen = {};
    rows.slice(1).forEach(function (row) {
      var ym = String(row[at] == null ? '' : row[at]).trim();
      if (ym) seen[ym] = (seen[ym] || 0) + 1;
    });
    return Object.keys(seen).sort().map(function (ym) { return { ym: ym, rows: seen[ym] }; });
  }

  function overwriteWarning(type, text) {
    /* 月度底单按 项目代码 + 月份 覆盖。导 9 月不会碰 8 月，但把月份填错、
       或者拿旧模板重导，就会静默盖掉那个月已有的数——年度支出是各月加起来的，
       盖错一个月，总数就少一截，页面上看不出来。 */
    if (type !== MONTHLY_TYPE) return null;
    var coming = monthsInCsv(text);
    if (!coming.length) return null;
    var have = {};
    ((window.D || {}).monthly || []).forEach(function (row) {
      if (row.ym) have[row.ym] = (have[row.ym] || 0) + 1;
    });
    var hit = coming.filter(function (item) { return have[item.ym]; });
    if (!hit.length) return null;
    return hit.map(function (item) {
      return item.ym + '（库里 ' + have[item.ym] + ' 行，文件里 ' + item.rows + ' 行）';
    });
  }

  function retypeMonthlyColumns() {
    var cfg = (window.IMPMAP || {})[MONTHLY_TYPE];
    if (!cfg) return;
    /* 重建而不是改键：这个对象的键序就是导出的列序。 */
    cfg.m = { '项目代码': 'code', '月份(YYYY-MM)': 'ym', '本月投入(万元)': 'amt' };
    if (window.NUMF) window.NUMF.amt = 1;      // 不登记就会当字符串存进去
  }

  function retireCostLedger() {
    /* 成本底单页面上没有任何地方读它（只有数据中心统计行数），值全是从项目主数据
       现算的。下架入口，库里 201 行保留不动——里面的期初已经搬进项目主数据了。 */
    if (window.IMPMAP) delete window.IMPMAP[COST_TYPE];
  }

  function stopClientSideMonthly() {
    /* 加和搬到服务端之后，这个函数再跑就是拿旧口径的字段去盖服务端算好的值。
       月度行现在没有 cum/tcum，它其实什么也盖不动，但留着会让人以为前端还在算。 */
    window.applyMonthly = function () {};
  }

  function legacyMonthlyFile(header) {
    /* 老文件给的是累计数。按当月投入加和的话，一份 1-8 月累计会被当成「8 月一个月花的」，
       年度支出直接翻好几倍——静默、且差一个量级，必须挡死。

       不看用户选了哪张底单：2026-09-17 那次事故就是把月度文件导进了项目主数据，
       所以按文件自身的特征判。项目主数据也有「项目累计支出(万元)」这一列，因此要两列
       都在、而且总列数很少才算命中——21 列的项目主数据文件不会被误伤。 */
    if (header.length > 6) return '';
    var seen = {};
    header.forEach(function (col) { seen[col] = 1; });
    var hit = LEGACY_MONTHLY_COLS.filter(function (col) { return seen[window.normHdr(col)]; });
    if (hit.length < LEGACY_MONTHLY_COLS.length) return '';
    return '这份文件是<b>累计口径</b>的老格式月度支出（有「' + esc(hit.join('」「')) + '」列）。' +
      '<div class="ph2">现在要的是什么</div><div class="plist">' +
      '每月导一次<b>当月投入</b>：项目代码 ｜ 月份(YYYY-MM) ｜ 本月投入(万元)<br>' +
      '年度支出和项目累计支出由服务端把各月加起来，不用再给累计数。</div>' +
      '<div class="hint" style="margin-top:12px">直接导进去的话，一份「1-8月累计」会被当成' +
      '「8月一个月花的」，年度支出会翻好几倍，而且不会报错。' +
      '在「' + esc(MONTHLY_TYPE) + '」上点「下载全量数据」就能看到新格式。</div>';
  }

  /* ---------- 9. 导入前校验：底单类型选错就挡下来 ---------- */

  /* 2026-09-17 出过一次事故：把「月度累计支出底单」导进了「项目主数据底单」，
     projects 的 75 行被 217 行月度数据整表覆盖。看板原本只在「一列都对不上」时才拦，
     部分匹配就照导——那次 4 列里对上了 2 列（项目代码、项目累计支出），于是放行了。
     这里按「这份 CSV 最像哪张底单」判定：别的底单明显更像，就不让导。 */

  function csvHeader(text) {
    var first = String(text || '').split(/\r?\n/)[0] || '';
    if (!window.parseCSV) return [];
    var rows = window.parseCSV(first);
    return (rows && rows[0]) ? rows[0].map(window.normHdr) : [];
  }

  /* 这一列在这份文件的表头里有没有。认现用名，也认历史名（列名改过之后，
     此前导出的文件还得能回导）——判定「更像哪张底单」和「缺了哪几列」都要一致地认，
     只在一处认的话，老文件会被判成「更像别的底单」而拦下来。 */
  function headerHas(seen, type, col) {
    var names = window.impNames ? window.impNames(type, col) : [col];
    return names.some(function (n) { return !!seen[window.normHdr(n)]; });
  }

  function matchCounts(header) {
    /* 每张底单有多少列在这份 CSV 里出现了。列名用看板自己的 normHdr 归一。 */
    var seen = {};
    header.forEach(function (h) { seen[h] = 1; });
    var out = [];
    Object.keys(window.IMPMAP || {}).forEach(function (type) {
      var cols = Object.keys(window.IMPMAP[type].m);
      var hit = cols.filter(function (c) { return headerHas(seen, type, c); });
      out.push({ type: type, hit: hit.length, total: cols.length, missing: cols.filter(function (c) {
        return !headerHas(seen, type, c);
      }) });
    });
    return out;
  }

  /* 导入前的第一道闸：这份内容是不是「文本」。

     2026-09-18 出过一次：用户把 Excel 填好的 CSV 导进来，界面弹「表头不匹配，未导入」，
     列名看着又都对。真实原因是本机装了加密软件（深信服 DLP），Excel 保存 .csv / .xlsx
     时会自动加密，浏览器读到的是密文——按 utf-8 解码后满地是替换符和控制字符，表头当然
     认不出来。原来的提示把原因指向「选错底单类型」，把人往错的方向引。

     实测样本（board_files 的留档原文）：
       正常 CSV         控制字符 0%、首行替换符 0%
       DLP 密文 .csv    控制字符 99%                   ← 二进制，不是文本
       DLP 密文 .xlsx   控制字符 14%
       GBK 按 utf-8 读  控制字符 0%、首行替换符 50%    ← 编码不对，是另一种原因
     两种都读不出表头，但原因和解决办法完全不同，所以分开报。 */
  var REPLACEMENT_RATIO = 0.05;   // 首行里 U+FFFD 占比超过它 = 根本不是 utf-8
  var CONTROL_RATIO = 0.05;       // 裸控制字符占比超过它 = 根本不是文本

  function unreadableFile(text) {
    var head = String(text || '').slice(0, 2000);
    if (!head) return '';
    var control = 0, i;
    for (i = 0; i < head.length; i++) {
      var c = head.charCodeAt(i);
      if (c === 0 || c < 9 || (c > 13 && c < 32)) control += 1;
    }
    if (control / head.length > CONTROL_RATIO) {
      return '<div class="hint">这份内容读出来不是文本，是一堆二进制，认不出表头。</div>' +
        '<div class="ph2">最常见的原因：文件被加密了</div><div class="plist">' +
        '本机装了加密软件，<b>Excel 保存 .csv / .xlsx 时会自动加密</b>。' +
        '文件在 Excel 里看着正常，浏览器打开它读到的却是密文。<br>' +
        '（浏览器自己下载的文件不会被加密，所以「下载模板 → 直接导入」通常没事。）</div>' +
        '<div class="ph2">怎么办</div><div class="plist">' +
        '① 在 Excel 里全选 → 复制，粘到导入框的文本框里，<b>不要点「选择文件」</b>。<br>' +
        '② 或者找 IT 把 .csv 从这条加密策略里去掉。</div>';
    }
    /* 编码只看首行：中文列名都在首行，GBK 存的中文按 utf-8 读整片变成替换符。
       整份文件一起算会漏——底单里大部分是项目代码和数字（纯 ASCII），
       实测 2000 字符里只占 1.8%，而首行是 50%。要认得出表头，看的就是首行。 */
    var line = head.split(/\r?\n/)[0];
    var replacement = 0;
    for (i = 0; i < line.length; i++) {
      if (line.charCodeAt(i) === 0xfffd) replacement += 1;
    }
    if (line.length && replacement / line.length > REPLACEMENT_RATIO) {
      return '<div class="hint">这份内容不是 UTF-8 编码，读出来全是乱码，认不出表头。</div>' +
        '<div class="ph2">最常见的原因</div><div class="plist">' +
        'Excel「另存为 CSV」默认存成 ANSI / GBK，而导入只认 UTF-8。</div>' +
        '<div class="ph2">怎么办</div><div class="plist">' +
        '① 另存时选「CSV UTF-8(逗号分隔)」。<br>' +
        '② 或者直接在 Excel 里全选 → 复制，粘到导入框的文本框里。</div>';
    }
    return '';
  }

  function importBlocker(type, text) {
    /* 返回一段说明表示「挡下」，返回空串表示放行。 */
    var header = csvHeader(text);
    if (!header.length) return '';
    var counts = matchCounts(header);
    var mine = counts.filter(function (c) { return c.type === type; })[0];
    if (!mine) return '';
    var better = counts.filter(function (c) { return c.hit > mine.hit; })
      .sort(function (a, b) { return (b.hit - a.hit) || (b.hit / b.total - a.hit / a.total); });
    if (!better.length) return '';
    /* 只在「别的底单严格更像」时才拦。打平不拦——只改几列的部分导入很常见，
       那种 CSV 同时像好几张表，该由人来定。 */
    var best = better[0];
    return '你选的是「' + type + '」，但这份 CSV 的表头更像「' + best.type + '」。' +
      '<div class="ph2">列名匹配情况</div><div class="plist">' +
      '「' + esc(type) + '」对上 ' + mine.hit + ' / ' + mine.total + ' 列<br>' +
      '「' + esc(best.type) + '」对上 ' + best.hit + ' / ' + best.total + ' 列</div>' +
      '<div class="ph2">这份 CSV 的表头</div><div class="plist">' + esc(header.join(' ｜ ')) + '</div>';
  }

  function missingWarning(type, text) {
    /* 类型没选错，但缺列。缺的那列不会报错，只是静默不生效——
       事故那次的 月份(YYYY-MM) 被改成了 月份(2026-08)，导入「成功」却一行都没应用。 */
    var header = csvHeader(text);
    if (!header.length) return null;
    var mine = matchCounts(header).filter(function (c) { return c.type === type; })[0];
    return (mine && mine.missing.length && mine.hit) ? mine : null;
  }

  /* 导入一律「按主键增改」，绝不整表替换。

     看板原来的规则是 `if (cfg.id && missing.length) 合并 else 整表替换`——
     两个条件都满足才合并，而 9 张底单里只有项目主数据有主键，所以其余 8 张
     **永远整表替换**：下次只导 3 行，剩下 211 行就没了。而且触发合并的是
     「列不全」不是「行少」，项目主数据导 3 行 21 列照样清空另外 72 个项目。

     主键取自实测的唯一性（括号里是 唯一值/总行数）：
       projects code(75/75)       depts   dept(6/6)          monthly code+ym(214)
       goals    code+goal(96)     tasks   code+ms+work(134)  people  工号(148)
       issues   code+cat+desc(66) risks   code+type+desc(31)
     nodes 没有唯一键，但它本来就不在 IMPMAP 里，不可导入。 */
  var MERGE_KEYS = {
    engineering_worklist: ['id'],
    it_projects: ['id'],
    projects: ['code'],
    goals: ['code', 'goal'],
    tasks: ['code', 'ms', 'work'],
    depts: ['dept'],
    people: ['no'],
    issues: ['code', 'cat', 'desc'],
    risks: ['code', 'type', 'desc'],
    monthly: ['code', 'ym'],
    achieve: ['goal', 'big']
  };

  function rowKeyOfImport(dataset, row) {
    if ((dataset === 'it_projects' || dataset === 'engineering_worklist') && !row.id) return null;
    var fields = MERGE_KEYS[dataset];
    if (!fields) return null;
    return fields.map(function (f) {
      return String(row[f] == null ? '' : row[f]).trim();
    }).join('|');
  }

  function mergeImported(dataset, before, incoming) {
    /* 文件里有的行按主键覆盖，文件里没有的行原样留着。
       空值不覆盖已有值——跟看板项目主数据那条合并路径同一口径，
       代价是没法用导入把某一格清空（要清空请在页面上改）。 */
    var out = before.slice();
    var at = {};
    out.forEach(function (row, i) {
      var k = rowKeyOfImport(dataset, row);
      if (k !== null && at[k] === undefined) at[k] = i;
    });
    var updated = 0, added = 0;
    incoming.forEach(function (row) {
      var k = rowKeyOfImport(dataset, row);
      var i = k === null ? undefined : at[k];
      if (i === undefined) {
        if (k !== null) at[k] = out.length;
        out.push(row);
        added += 1;
      } else {
        var merged = Object.assign({}, out[i]);
        Object.keys(row).forEach(function (f) {
          var v = row[f];
          if (v !== '' && v !== null && !(Array.isArray(v) && !v.length)) merged[f] = v;
        });
        out[i] = merged;
        updated += 1;
      }
    });
    return { rows: out, updated: updated, added: added };
  }

  function willBoardMerge(type, text) {
    /* 看板自己会合并的那条路径（只有项目主数据 + 缺列时成立），交给它，别插手。 */
    var cfg = (window.IMPMAP || {})[type];
    if (!cfg || !cfg.id) return false;
    var header = csvHeader(text);
    if (!header.length) return false;
    var seen = {};
    header.forEach(function (h) { seen[h] = 1; });
    return Object.keys(cfg.m).some(function (col) { return !headerHas(seen, type, col); });
  }

  function guardImport() {
    var nativeImport = window.doImport;
    if (!nativeImport) return;
    window.doImport = function () {
      var type = (document.getElementById('impType') || {}).value;
      var box = document.getElementById('impText');
      var text = box ? (box.value || '').trim() : '';
      /* 还没读到内容（选了文件但没读完）就先放行：看板读完文件会再调一次 doImport，
         那一次这里就能拿到正文了。 */
      if (!text || !type || !window.IMPMAP) return nativeImport.apply(this, arguments);

      /* 放在所有校验之前。加密或编码不对的内容，表头必然一列都对不上，后面那些检查
         只会报「表头不匹配」，把人往「选错底单类型」上引——真正的原因一个字都不提。 */
      var unreadable = unreadableFile(text);
      if (unreadable) {
        window.modal('这个文件读不出表头，未导入', unreadable);
        return;
      }

      var stale = legacyMonthlyFile(csvHeader(text));
      if (stale) {
        window.modal('底单格式已经变了，未导入', stale);
        return;
      }

      var overwrite = overwriteWarning(type, text);
      if (overwrite && !window.confirm('这份文件会覆盖已有月份的数据：\n' + overwrite.join('\n') +
        '\n\n年度支出是各月加起来的，盖掉一个月，总数就少一截。\n确定继续吗？')) return;

      var blocked = importBlocker(type, text);
      if (blocked) {
        window.modal('底单类型不对，已阻止导入', '<div class="hint">' + blocked + '</div>' +
          '<div class="hint" style="margin-top:12px">整表导入会覆盖整张底单。' +
          '请在上方「底单类型」里改选正确的那一张，再点导入。</div>');
        return;
      }

      var miss = missingWarning(type, text);
      if (miss) {
        /* 缺列不拦死，但必须让人看见：缺的列导进去是空的，对应功能会静默失效。 */
        var ok = window.confirm('这份 CSV 缺少「' + type + '」的 ' + miss.missing.length + ' 列：\n' +
          miss.missing.join('、') + '\n\n缺的列导入后是空值，不会报错但相关功能不生效。\n确定继续导入吗？');
        if (!ok) return;
      }

      /* 表头一列都对不上时，看板自己会弹「表头不匹配，未导入」并中止。这里必须跟着停：
         否则下面照样合并 + persist —— 把没变的行原样重写一遍、还往留档表塞一条认不出来
         的原文，界面上先弹「未导入」再弹「已合并 N 行」，自相矛盾。 */
      var mine = matchCounts(csvHeader(text)).filter(function (c) { return c.type === type; })[0];
      if (!mine || !mine.hit) {
        var skipped = nativeImport.apply(this, arguments);
        /* 看板刚把这份原文记进了 PMB.lastImport，但它一行都没导入。留着它，
           下一次成功导入的留档里会附上这一次的乱码。 */
        PMB.lastImport = null;
        return skipped;
      }

      var cfg = window.IMPMAP[type];
      var dataset = cfg && cfg.key;
      if (!dataset || !MERGE_KEYS[dataset] || willBoardMerge(type, text)) {
        /* 没登记主键、或看板自己就会合并的，走原路。 */
        return nativeImport.apply(this, arguments);
      }

      /* 接管整表替换那条路：先把现有行留一份，让看板照常解析，
         再按主键把解析结果并回去，最后重新落盘一次。

         **看板自己那一次 persist 必须扣住。** 它推的是「文件里那几行」，不是合并后的结果；
         两次都发出去就是两个并发 PUT 抢着落库——服务端 replace_dataset 是「先删光再插」的
         单事务，谁后提交谁说话，另一发的结果连痕迹都不留。实测 2026-09-18 15:50 那次：
         快照 68 行、合并也算出 68 行、屏幕上先弹「已保存 68 行」，但先发的那一发（50 行）
         后提交，18 行业务数据被删掉，库里只剩 50，界面上紧接着又弹一条「已保存 50 行」。 */
      var beforeRef = (window.D || {})[dataset];
      var before = JSON.parse(JSON.stringify(beforeRef || []));
      var result;
      /* 看板那句「已导入 X：N 行」说的是文件里读到几行，这条路里它不是最终结果，
         真实行数由下面那条合并消息给。两句一起弹，屏幕上就是两个对不上的数。 */
      var nativeToast = window.toast;
      if (nativeToast) {
        window.toast = function (message) {
          if (String(message).indexOf('已导入 ') !== 0) return nativeToast.apply(this, arguments);
        };
      }
      PMB.holdOverride = true;
      try {
        result = nativeImport.apply(this, arguments);
      } finally {
        PMB.holdOverride = false;
        if (nativeToast) window.toast = nativeToast;
      }
      /* 看板在前面拦下并原样返回了（没权限、表头不匹配……），一行都没动：
         既不用补推，也不能报「已合并」。 */
      if ((window.D || {})[dataset] === beforeRef) return result;

      var incoming = (window.D || {})[dataset] || [];
      if (dataset === 'engineering_worklist') {
        // 服务端在同一事务中合并，原样提交文件行以保留重复/未知ID校验。
        if (window.persist) window.persist(dataset);
        window.D[dataset] = beforeRef;
        if (window.render) window.render();
        notify('工程部工作清单：正在校验并保存 ' + incoming.length + ' 行，成功后刷新。');
        return result;
      }
      var merged = mergeImported(dataset, before, incoming);
      /* 源文件是 Excel 另存出来的，月份还带着 26-Aug 这种写法。落库前统一一次，
         否则下次打开又得靠载入时那次归一兜着，库里始终是脏的。 */
      if (dataset === 'issues') merged.rows.forEach(PMB.normIssue);
      var kept = merged.rows.length - merged.updated - merged.added;
      window.D[dataset] = merged.rows;
      if (window.persist) window.persist(dataset);
      if (window.render) window.render();
      /* before 是空的（库里原本就没数据）时 kept 必然是 0，消息照样成立，不用分支。 */
      notify('「' + type + '」：文件里 ' + incoming.length + ' 行，更新 ' + merged.updated +
        ' 行、新增 ' + merged.added + ' 行；库里原有 ' + kept + ' 行不在这份文件里，原样保留。' +
        '合并后共 ' + merged.rows.length + ' 行，正在保存到服务器…');
      return result;
    };
  }

  PMB.init.guardImport = guardImport;
  PMB.init.retypeMonthlyColumns = retypeMonthlyColumns;
  PMB.init.retireCostLedger = retireCostLedger;
  PMB.init.stopClientSideMonthly = stopClientSideMonthly;
})(window.__PMB__);
