import type { BusinessRow, UiSnapshot } from '../api/types';
import { exportDate } from '../api/files';
import { pageLabels } from '../app/navigation';
import { achievements, goalLateDays, names, number, portfolio, projectStats, sum } from './business';
import { rowsOf } from './fields';
import { budgetRate, costModel, progressModel, type ProjectFilters } from './projectViews';
import { staffEfficiency } from './staff';

export type AnalysisPage = 'overview' | 'progress' | 'cost' | 'staff' | 'issues' | 'risk';
const value = (input: unknown) => input === null || input === undefined || input === '' ? '—' : String(input);
const pct = (input: number | null) => input === null ? '—' : `${input.toFixed(1)}%`;
const clip = (input: unknown, length: number) => value(input).replace(/\s+/g, ' ').slice(0, length);
const codes = (rows: BusinessRow[], limit = 5) => rows.slice(0, limit).map((row) => row.code).join('、');
const group = (rows: BusinessRow[], key: string) => [...new Set(rows.map((row) => value(row[key])))].map((name) => ({
  name, n: rows.filter((row) => value(row[key]) === name).length,
})).sort((a, b) => b.n - a.n);
const topGroups = (rows: BusinessRow[], key: string) => group(rows, key).slice(0, 3).map((item) => `${item.name}(${item.n}项)`).join('、');

// 调用方只传服务端授权快照；页面筛选继续从这份快照裁剪，不补取其他项目。
export function analysisSource(source: UiSnapshot, page: AnalysisPage, filters: ProjectFilters = {}, issues?: BusinessRow[]): UiSnapshot {
  const cost = costModel(source, filters), progress = progressModel(source, filters);
  if (page === 'issues') return { ...source, data: { ...source.data, issues: issues ?? rowsOf(source, 'issues') } };
  if (page !== 'cost' && page !== 'progress') return source;
  const selected = page === 'cost' ? cost.rows : rowsOf(source, 'projects').filter((project) =>
    cost.rows.some((row) => row.code === project.code));
  const codeSet = new Set(selected.map((row) => row.code));
  const data: UiSnapshot['data'] = { ...source.data, projects: selected };
  for (const key of ['goals', 'tasks', 'nodes', 'deviation', 'risks', 'issues'])
    data[key] = key === 'goals' && page === 'progress' ? progress.goals : rowsOf(source, key).filter((row) => codeSet.has(row.code));
  return { ...source, data };
}

export function aiFacts(source: UiSnapshot) {
  const f = portfolio(source), projects = f.projects, dev = rowsOf(source, 'deviation'), nodes = rowsOf(source, 'nodes'), meta = source.data.meta;
  const issues = rowsOf(source, 'issues'), risks = rowsOf(source, 'risks');
  const ranked = projects.filter((row) => number(row.prio) !== null);
  return [
    `【口径】${source.context.annual ? source.context.annual.year + " 年度，" : ""}财务截止月 ${source.context.defaultMonth}；角色 ${source.context.bootstrap.configuredRole}；可见项目 ${projects.length} 个。年度目标按当前记录实际完成，逾期按北京时间 ${exportDate()} 判断，与财务截止月无关，非历史快照。`,
    `【优先度】已排序 ${ranked.length} 个，未排序 ${projects.length - ranked.length} 个；${topGroups(ranked, 'prioCat')}；名次1最高。`,
    `【纠偏措施】${dev.length} 个项目，措施已完成 ${dev.filter((row) => (number(row.actPct) ?? 0) >= 100).length} 个；原因：${topGroups(dev, 'cause')}。`,
    `【关键节点】${nodes.length} 个，覆盖 ${new Set(nodes.map((row) => row.code)).size} 个项目。`,
    `【年度目标】计划 ${f.planN}，完成 ${f.finN}，按期 ${f.onN}；完成率 ${pct(f.planN ? f.finN / f.planN * 100 : 0)}，按期率 ${pct(f.finN ? f.onN / f.finN * 100 : 0)}。分类：${achievements(source).map((item) => `${item.goal} ${item.finN}/${item.planN ?? '—'}`).join('；')}。`,
    `【绩效】得分 ${f.sc.toFixed(1)} / 满分 ${f.pw.toFixed(1)}。`,
    ...(source.context.bootstrap.scope === 'all' ? [`【成本】年度预算 ${value(meta.yearBudget)}，机动 ${value(meta.otherBudget)}，支出 ${value(meta.spendAll)} 万元（全口径），使用率 ${pct(budgetRate(meta.yearBudget, meta.spendAll))}。`] : []),
    `【人员】${sum(rowsOf(source, 'depts').filter((row) => row.inEff), 'n')} 人计入人效分母。`,
    `【问题】${issues.length} 条，已闭环 ${issues.filter((row) => row.status === '已闭环').length} 条。`,
    `【风险】${risks.length} 条，量化 ${risks.filter((row) => number(row.prob) !== null && number(row.impact) !== null).length} 条。`,
  ].join('\n');
}

export function aiRule(source: UiSnapshot, page: AnalysisPage, staffDepartments: string[] = [], staffStages: string[] = []) {
  const f = portfolio(source), ach = achievements(source), cost = costModel(source, {}), progress = progressModel(source, {});
  const rate = f.planN ? f.finN / f.planN * 100 : 0, onRate = f.finN ? f.onN / f.finN * 100 : 0;
  const expected = Number(source.context.defaultMonth.slice(5, 7)) / 12 * 100;
  const today = exportDate(), year = Number(today.slice(0, 4));
  const progressTime = (Date.parse(today) - Date.UTC(year, 0, 1)) / (Date.UTC(year + 1, 0, 1) - Date.UTC(year, 0, 1)) * 100;
  const sorted = ach.filter((row) => row.rate !== null).sort((a, b) => a.rate! - b.rate!);
  const worst = sorted[0], best = sorted.at(-1), out: string[] = [];
  if (page === 'overview') {
    out.push(`截至 ${today}，年度 ${f.planN} 项目标完成 ${f.finN} 项（${pct(rate)}），时间进度已过 ${pct(progressTime)}，${rate >= progressTime ? '进度快于时间。' : `进度落后时间约 ${pct(progressTime - rate)}。`}`);
    if (worst) out.push(`最需关注：${worst.goal} 完成 ${worst.finN}/${worst.planN}（${pct(worst.rate)}），未完成 ${worst.unfinN} 项。`);
    if (best) out.push(`表现最好：${best.goal} 完成率 ${pct(best.rate)}。`);
    if (onRate < 80) out.push(`按期完成率仅 ${pct(onRate)}，${f.finN - f.onN} 项为滞后完成——计划准确性需复盘。`);
    if (f.overdue.length) out.push(`${f.overdue.length} 项计划日已过但仍未完成，是本月必须处置的例外项。`);
    if (source.context.bootstrap.scope === 'all') {
      const used = budgetRate(source.data.meta.yearBudget, source.data.meta.spendAll);
      out.push(`年度预算已使用 ${pct(used)}（全口径 ${value(source.data.meta.spendAll)}/${value(source.data.meta.yearBudget)} 万元），${used === null ? '预算资料不足，不能判断节奏' : used > expected + 10 ? '支出快于时间进度' : used < expected - 15 ? '支出明显慢于时间进度，注意年底集中支付风险' : '与时间进度基本匹配'}。`);
    }
    if (f.pw) out.push(`年度绩效得分 ${f.sc.toFixed(1)} / ${f.pw.toFixed(1)} 分（${pct(f.sc / f.pw * 100)}）。`);
  } else if (page === 'progress') {
    const lagRate = progress.goals.length ? progress.lag.length / progress.goals.length * 100 : 0;
    out.push(`按期完成率 ${pct(onRate)}，滞后率 ${pct(lagRate)}（${progress.lag.length}/${progress.goals.length} 项）。`);
    if (worst && worst.rate! < 50) out.push(`【收口】${worst.goal} 仅完成 ${worst.finN}/${worst.planN}，建议按剩余 ${worst.unfinN} 项逐项倒排到月，明确卡点责任人与解除时间。`);
    if (progress.lag.length) out.push(`【督办】滞后集中在 ${topGroups(progress.lag, 'dept')}，建议由所长按科室约谈并出具纠偏计划。`);
    const deep = progress.lag.filter((row) => (goalLateDays(row) ?? 0) > 60);
    if (deep.length) out.push(`【升级】${deep.length} 项滞后超 60 天（${codes(deep, 3)}），已非进度问题而是资源/技术卡点，建议升级为月例会决议并纳入问题闭环。`);
    if (onRate < 80) out.push('【治本】滞后完成占比偏高，说明原始计划偏乐观。建议冻结「原计划完成」为基线，变更需 PMO 发起、所长批准。');
    const lagCodes = new Set(progress.lag.map(row => row.code));
    const high = f.projects.filter(p => lagCodes.has(p.code) && Number(p.prio) > 0 && Number(p.prio) <= 10)
      .sort((a,b)=>Number(a.prio)-Number(b.prio));
    if (high.length) out.push(`【排序】滞后项目里有 ${high.length} 个属立项管理部优先度前十：${high.slice(0,5).map((row) => `${row.code}(#${f.projects.find((project) => project.code === row.code)?.prio})`).join('、')}，资源冲突时优先保这几个。`);
    const dev = rowsOf(source, 'deviation'), slow = dev.filter((row) => (number(row.actPct) ?? 0) < 50);
    if (dev.length) out.push(`【纠偏】${dev.length} 个项目已做偏离分析，其中 ${slow.length} 个的纠偏措施落实不足一半：${slow.slice(0,5).map((row) => `${row.code}(${row.cause || '未归类'})`).join('、')}，按原因大类归堆比逐项催更省力。`);
    out.push('【细化】当前只到「年度目标」颗粒度，按关键节点建任务级计划后，完成度会更平滑、卡点定位更准。');
  } else if (page === 'cost') {
    const withB = cost.rows.filter((row) => row.totR !== null), good = withB.filter((row) => row.totR! <= 60).sort((a, b) => a.totR! - b.totR!);
    out.push(`纳入统计 ${cost.rows.length} 个项目，其中 ${withB.length} 个有立项预算可算使用率。`);
    if (cost.over.length) out.push(`【超支】${cost.over.length} 个项目立项预算使用率超 100%：${cost.over.slice(0,6).map((row) => `${row.code}(${pct(row.totR)})`).join('、')}。建议：① 核对是否属立项时未预见的范围变更；② 属变更的走预算追加审批并更新立项报告；③ 属执行超支的暂停非关键支出。`);
    if (cost.yOver.length) out.push(`【年度超支】${cost.yOver.length} 个项目年度预算使用率超 100%：${codes(cost.yOver)}，需从机动预算调剂或追加。`);
    if (cost.high.length) out.push(`【预警】${cost.high.length} 个项目使用率 80–100%，接近上限，建议提前评估是否追加。`);
    if (good.length) out.push(`【较优】成本控制较好：${good.slice(0,5).map((row) => `${row.code}(${pct(row.totR)})`).join('、')}，可提炼其物料与批量控制经验复用。`);
    if (source.context.bootstrap.scope === 'all') {
      const used = budgetRate(source.data.meta.yearBudget, source.data.meta.spendAll);
      out.push(`【年度】预算使用率 ${pct(used)}，时间进度 ${pct(expected)}，${used === null ? '预算资料不足' : used > expected + 10 ? '支出偏快，关注四季度缺口' : used < expected - 15 ? '支出偏慢，警惕年底集中支付' : '节奏基本匹配'}；机动预算 ${value(source.data.meta.otherBudget)} 万元（占 ${pct(budgetRate(source.data.meta.yearBudget,source.data.meta.otherBudget))}）建议明确分配规则。`);
    }
    const high = cost.over.filter((row) => number(row.prio) !== null && Number(row.prio) <= 10);
    if (high.length) out.push(`【取舍】超支项目里 ${high.length} 个属优先度前十（${high.slice(0,5).map((row) => `${row.code}(#${row.prio})`).join('、')}），这几个倾向追加而非压缩；其余超支项目建议先复核是否仍要按原范围做下去。`);
    if (cost.rows.length > withB.length) out.push(`【数据】${cost.rows.length - withB.length} 个项目无立项总预算，其使用率无法计算——补齐后覆盖面才完整。`);
  } else if (page === 'staff') {
    const model = staffEfficiency(source, staffDepartments, staffStages), depts = [...model.departments].sort((a, b) => (b.gEff ?? 0) - (a.gEff ?? 0));
    const best = depts[0], worst = depts.at(-1), top = [...model.people].sort((a, b) => b.done - a.done).slice(0, 3), heavy = [...model.people].sort((a, b) => b.n - a.n).slice(0, 3);
    if (top.length) out.push(`个人产出最高：${top.map((row) => `${row.name}(完成${row.done}项)`).join('、')}。`);
    if (best) out.push(`【标杆】${best.dept} 人效比最高（每人完成 ${(best.gEff ?? 0).toFixed(2)} 项，${best.n} 人承担 ${best.projN} 个项目），建议提炼其任务分配与并行管理方式。`);
    if (worst && best?.dept !== worst.dept) out.push(`【优化】${worst.dept} 人效比最低（每人 ${(worst.gEff ?? 0).toFixed(2)} 项，完成率 ${pct(number(worst.rate))}）。先区分是「任务确实更难」还是「排产/资源等待」：前者调整考核权重，后者由 PMO 解除外部依赖后再评估是否需人员调配。`);
    if (heavy.length) out.push(`【负荷】参与项目最多：${heavy.map((row) => `${row.name}(${row.n}个)`).join('、')}，注意关键人依赖，必要时做 backup 安排。`);
    out.push('【阶段投入】「各科室 × 项目阶段」表可看出人力压在哪个阶段。若某科室在「技术转移/发补」阶段项目多而人少，是典型的瓶颈信号，应优先支援。', `【口径】人效比 = 已完成年度目标数 ÷ 科室人数，分母 ${model.effN} 人。目标难度差异大时建议改为按绩效分加权。`);
  } else if (page === 'issues') {
    const rows = rowsOf(source, 'issues'), closed = rows.filter((row) => row.status === '已闭环'), open = rows.filter((row) => row.status !== '已闭环');
    const hi = open.filter((row) => row.prio === '高'), overdue = open.filter((row) => row.targetYm && String(row.targetYm) < source.context.defaultMonth);
    out.push(`共 ${rows.length} 条问题，已闭环 ${closed.length} 条（闭环率 ${pct(rows.length ? closed.length / rows.length * 100 : 0)}）。`);
    if (closed.length / (rows.length || 1) < .2) out.push('【数据】闭环率偏低很可能不是执行问题，而是状态没更新——请各责任人在本页双击问题行回填反馈进度。');
    if (hi.length) out.push(`【督办】${hi.length} 条高优先级未闭环，建议月例会逐条过：${hi.slice(0, 4).map((row) => `${row.code || '全所'}·${clip(row.desc, 22)}`).join('；')}。`);
    if (overdue.length) out.push(`【滞后】${overdue.length} 条已过目标闭环月，需重新确认闭环时间或升级处理。`);
    if (rows.length) out.push(`【集中度】问题集中在 ${topGroups(rows, 'cat').replaceAll('项','条')}，可专项推进而非逐条跟踪。`);
    const people = open.flatMap((row) => names(row.resp).map((name) => ({ name })));
    if (people.length) out.push(`【负荷】未闭环最多的责任人：${topGroups(people, 'name').replaceAll('项','条')}，避免责任过度集中导致闭环变慢。`);
  } else {
    const rows = rowsOf(source, 'risks'), scored = rows.filter((row) => number(row.prob) !== null && number(row.impact) !== null), hi = rows.filter((row) => row.level === '高');
    out.push(`共 ${rows.length} 条风险条目，已完成量化评估 ${scored.length} 条。`);
    if (!scored.length) out.push('【前置】等级、发生概率、影响程度和处置状态尚未填写；综合风险值＝概率×影响÷100。建议各项目负责人一周内完成评估。');
    if (rows.length) out.push(`【集中度】风险集中在 ${topGroups(rows, 'type').replaceAll('项','条')}。${rows.some((row) => row.type === '设备交付进度') ? '设备/车间类占比高，属跨部门依赖，建议由 PMO 统一向工程与采购督办。' : ''}`);
    if (hi.length) out.push(`【处置】${hi.length} 条高等级风险需明确处置责任人与解除时限。`);
    out.push('【来源】条目由《项目信息表》状态列的滞后/风险原话自动归集，风险类型为关键词推荐，请逐条复核后固化。');
  }
  return out.join('\n');
}

export function detailLines(source: UiSnapshot, section: string): string[] {
  const table = (dataset: string, headers: string, fields: string[]) => [headers, ...rowsOf(source, dataset).map((row) => fields.map((field) => clip(row[field], field === 'desc' ? 120 : 100)).join('|'))];
  if (section === 'projects') return ['项目号|名称|科室|负责人|阶段|优先度|排序类别|大类|子类|申报市场|已完成目标|全部目标|完成率%|立项预算|累计支出|立项使用率%|年度预算|年度支出|年度使用率%', ...rowsOf(source, 'projects').map((row) => {
    const stats = projectStats(source, row.code);
    return [row.code, row.name, row.dept, row.owner, row.stage, row.prio, row.prioCat, row.big, row.sub, row.mkt,
      stats.done, stats.total, stats.cr?.toFixed(1), row.totB, row.totS, budgetRate(row.totB, row.totS)?.toFixed(1),
      row.yrB, row.yrS, budgetRate(row.yrB, row.yrS)?.toFixed(1)].map((item) => clip(item, 100)).join('|');
  })];
  if (section === 'goals') return table('goals', '项目号|项目名称|科室|负责人|年度目标|计划完成|实际完成|是否按期|状态|计入考核', ['code', 'name', 'dept', 'owner', 'goal', 'planLast', 'fin', 'ontime', 'status', 'inKpi']);
  if (section === 'issues') return table('issues', '项目号|类别|优先级|责任人|责任科室|状态|提出月|目标闭环月|完成进度%|问题描述', ['code', 'cat', 'prio', 'resp', 'respDept', 'status', 'raiseYm', 'targetYm', 'prog', 'desc']);
  if (section === 'nodes') return table('nodes', '项目号|序号|关键节点|计划开始|计划完成|状态|节点预算|节点累计支出', ['code', 'seq', 'node', 'st', 'en', 'status', 'bud', 'spend']);
  if (section === 'deviation') return table('deviation', '项目号|延迟时间|原因大类|优化责任部门|措施责任人|预计完成|落实进度%|落实情况', ['code', 'delay', 'cause', 'actDept', 'actOwner', 'actDue', 'actPct', 'actProg']);
  if (section === 'tasks') return table('tasks', '项目号|里程碑|工作内容|责任人|原计划完成|最新计划完成|完成时间|是否按期|状态|推迟原因', ['code', 'ms', 'work', 'owner', 'plan', 'latest', 'fin', 'ontime', 'status', 'reason']);
  if (section === 'risk') return table('risks', '项目号|类型|等级|概率%|影响|责任人|科室|处置状态|说明', ['code', 'type', 'level', 'prob', 'impact', 'owner', 'dept', 'status', 'desc']);
  if (section === 'depts') return ['科室|人数|主任', ...rowsOf(source, 'depts').filter((row) => row.inEff).map((row) => [row.dept, row.n, row.director].map(value).join('|'))];
  if (section === 'people') return table('people', '姓名|科室|岗位|计入人效分母', ['name', 'dept', 'pos', 'inEff']);
  return [];
}

function fitLines(lines: string[], budget: number) {
  const out: string[] = [];
  for (const line of lines) {
    const marker = '\n（后续明细因长度限制未提供）';
    if (out.join('\n').length + line.length + 1 + marker.length > budget)
      return out.length ? out.join('\n') + marker : '';
    out.push(line);
  }
  return out.join('\n');
}
const instructions = '【输出要求】\n先用一句话判断整体状况，再给4–6条管理动作，每条单独一行，以【2–4字标签】开头。点名具体项目号、科室或责任人，明确谁、什么时候、做什么；责任方用岗位或科室，不使用登录人、Admin。数字用给定原值，不编造项目或人名。节选名单不能代替总量；从明细查名单。不要复述数据，分轻重缓急、根因和动作；资料不足直接说明缺项和补充责任方。输出纯文本，不要Markdown或表格。';
export function analysisPrompt(source: UiSnapshot, page: AnalysisPage, rule: string) {
  const start = `你是制药企业研发项目管理专家。以下为当前账号可见范围内真实数据。\n${aiFacts(source).slice(0, 4000)}\n【${pageLabels[page]}页要点】\n${rule.slice(0, 4000)}`;
  const section = page === 'overview' || page === 'progress' || page === 'cost' ? 'projects' : page === 'staff' ? 'people' : page;
  const prefix = start.slice(0, 7600 - instructions.length - 80);
  const detail = fitLines(detailLines(source, section), Math.min(6000, 7600 - prefix.length - instructions.length - 40));
  return `${prefix}\n【明细】\n${detail}\n${instructions}`;
}

export function chatContext(source: UiSnapshot, page: string) {
  const identity = source.context.bootstrap;
  const parts = [`【登录身份与范围】${identity.displayName}；${identity.configuredRole}；${identity.scope}；科室${identity.dept || '—'}；负责人${identity.person || '—'}；当前页${pageLabels[page] || page}。\n${aiFacts(source).slice(0, 4000)}`];
  for (const [key, title] of [['depts', '科室与主任名单'], ['people', '人员名册'], ['projects', '项目主数据'], ['goals', '年度目标'],
    ['issues', '问题闭环'], ['deviation', '偏离分析与纠偏措施'], ['tasks', '进度计划'], ['nodes', '关键节点'], ['risk', '风险预警']]) {
    const prefix = `\n\n【${title}】\n`, budget = 58000 - parts.join('').length - prefix.length;
    if (budget < 100) break;
    const lines = detailLines(source, key);
    if (lines.length > 1) { const body = fitLines(lines, budget); if (body) parts.push(prefix + body); }
  }
  return parts.join('');
}

export const cleanAnalysis = (text: string) => text.replace(/\*\*(.+?)\*\*/g, '$1').replace(/^\s{0,3}#{1,6}\s*/gm, '').trim();
