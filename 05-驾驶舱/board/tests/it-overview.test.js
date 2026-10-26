/* IT总览：运行 node tests/it-overview.test.js，读取真实桥接模块。 */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const box = {window: {__PMB__: {}}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/bridge-it-overview.js'), 'utf8'), box);
const overview = box.window.__PMB__.itOverview;
let passed = 0;
function test(name, fn) { fn(); passed++; console.log('✓ ' + name); }
const row = (id, progressPct, dueText = '2026-10-22', extra = {}) =>
  Object.assign({id, projectName: id, progressPct, dueText, currentStage: '系统测试', requestDept: '研发'}, extra);

test('空进度不当0，平均只用有效样本', () => {
  const m = overview.calculate([row('A', 100), row('B', 50), row('C', null)], '2026-10-23');
  assert.equal(m.total, 3); assert.equal(m.averageProgress, 75); assert.equal(m.validProgress, 2);
  assert.equal(m.statuses.completed, 1); assert.equal(m.statuses.late, 1); assert.equal(m.statuses.missing, 1);
});
test('零进度逾期只归滞后，当天到期不逾期', () => {
  const m = overview.calculate([row('A', 0), row('B', 50, '2026-10-23')], '2026-10-23');
  assert.equal(m.statuses.late, 1); assert.equal(m.statuses.running, 1); assert.equal(m.statuses.notStarted, 0);
  assert.equal(m.averageLate, 1);
});
test('月份和无效日期不被补造，空集不出现NaN', () => {
  const m = overview.calculate([row('A', 20, '11月'), row('B', 0, '2026-02-30')], '2026-10-23');
  assert.equal(m.dateMissing, 2); assert.equal(m.lateCount, 0);
  assert.equal(overview.calculate([], '2026-10-23').averageProgress, null);
});


test('22种历史阶段确定归并，原行不被更改', () => {
  const groups = [
    ['需求沟通','系统调研阶段','方案确定','需求调研和确认阶段'],
    ['系统实施阶段','系统开发','软件系统开发','供应商进场，项目实施','进场施工'],
    ['OQ性能确认','系统验证','系统测试','外部结算模块数据验证'],
    ['测试运行','上线运行'],
    ['系统验收','验收完成','项目验收','完成验收','验收阶段','已上线待验收',
     '系统验收（应领导及业务部门要求需增加开发完成二维码功能再验收）']
  ];
  groups.forEach((values,i) => values.forEach(v => assert.equal(overview.stageOf(v), overview.stages[i])));
  assert.equal(overview.stageOf('未知文字'), '阶段待确认');
  const input = [row('B', 50), row('A', 100)]; const before = JSON.stringify(input);
  overview.calculate(input, '2026-10-23'); assert.equal(JSON.stringify(input), before);
});
test('部门按滞后数/总数排序，组合名不拆分，合计可核对', () => {
  const m = overview.calculate([row('A', 100, '2026-10-20', {requestDept:' 甲 '}),
    row('B', 20, '2026-10-20', {requestDept:'生产/质量'}),row('C', null, '待定',{requestDept:''})], '2026-10-23');
  assert.equal(m.departments[0].name,'生产/质量');
  assert.equal(m.departments.reduce((n,d)=>n+d.total,0),m.total);
  assert.equal(m.stages.reduce((n,d)=>n+d.count,0),m.total);
});
test('辅助原因只用于滞后，双命中不重复，普通任务文字不编原因', () => {
  const m=overview.calculate([row('A',20,'2026-10-20',{currentDone:'需求变更',remarks:'等待供应商'}),
    row('B',30,'2026-10-20',{nextPlan:'下月继续开发'}),row('C',100,'2026-10-20',{remarks:'接口问题'})], '2026-10-23');
  assert.equal(m.rows.find(r=>r.id==='A').reason.category,'需求与方案');
  assert.equal(m.rows.find(r=>r.id==='A').reason.matches.length,2);
  assert.equal(m.rows.find(r=>r.id==='B').reason.category,'未填写原因');
  assert.equal(m.rows.find(r=>r.id==='C').reason,null);
  assert.equal(m.reasons.reduce((n,r)=>n+r.count,0),m.lateCount);
});
test('严重风险的0/7/8天边界，暂停不冒充正常交付', () => {
  const m=overview.calculate([row('today',20,'2026-10-23',{priority:'高'}),
    row('seven',20,'2026-10-30',{priority:'高'}),row('eight',20,'2026-10-31',{priority:'高'}),
    row('paused',20,'2026-10-20',{projectStatus:'项目暂停'}),row('done',100,'2026-10-20')], '2026-10-23');
  assert.equal(m.rows.find(r=>r.id==='today').riskLevel,0);
  assert.equal(m.rows.find(r=>r.id==='seven').riskLevel,0);
  assert.equal(m.rows.find(r=>r.id==='eight').riskLevel,3);
  assert.equal(m.rows.some(r=>r.id==='paused'),false,'暂停项目不得留在正常主集合');
  assert.equal(m.paused[0].isLate,false);
  assert.equal(m.paused[0].reason,null);
  assert.equal(m.paused[0].risks.length,0);
  assert.equal(m.rows.find(r=>r.id==='done').riskLevel,3);
});
test('无效数值不当零，多条风险只按项目计数', () => {
  const m=overview.calculate([row('A',null,'待定',{requestDept:'',currentStage:''}),
    row('B',true),row('C','50'),row('D',Infinity),row('E',-1)], '2026-10-23');
  assert.equal(m.statuses.missing,5); assert.equal(m.risks.length,5);
  assert.equal(m.rows.find(r=>r.id==='A').risks.length,4);
});


test('卡片/状态/部门图共享同一结果，原文转义', () => {
  const m=overview.calculate([row('A',100),row('B',50,'11月',{requestDept:'<script>bad</script>'}),row('C',null)],'2026-10-23');
  const html=overview.html(m);
  assert.ok(html.includes('data-it-metric="total">3'));
  assert.ok(html.includes('75.0%') && html.includes('按 2 个有效项目计算'));
  assert.ok(html.includes('进度待补齐 1') && html.includes('2026-10-23'));
  assert.ok(!html.includes('<script>bad</script>') && html.includes('&lt;script&gt;'));
});
test('空数据卡片和状态可读，无NaN或Infinity', () => {
  const html=overview.html(overview.calculate([],'2026-10-23'));
  assert.ok(html.includes('暂无项目')); assert.ok(!/NaN|Infinity/.test(html));
});


test('全景直接显示每个项目原进度、状态和滞后天数，原因保留证据', () => {
  const m=overview.calculate([row('A',20,'2026-10-20',{projectName:'同名项目',remarks:'等待供应商<script>bad</script>'}),
    row('B',null,'11月',{projectName:'同名项目',projectStatus:'项目暂停'})],'2026-10-23');
  const html=overview.html(m);
  ['生命周期阶段分布','滞后原因分析','项目进度全景','风险提示','项目明细','辅助判断','未填写原因','项目暂停','20%','滞后 3 天'].forEach(t=>assert.ok(html.includes(t),t));
  assert.ok(html.includes('data-it-project="A"') && html.includes('data-it-project="B"'));
  assert.ok(html.includes('等待供应商&lt;script&gt;bad&lt;/script&gt;'));
  assert.ok(!html.includes('<script>bad</script>'));
  assert.ok(html.includes('7 个自然日'));
});

function ids(items) { return Array.from(items, item => item.id); }
function panelOf(html, heading) {
  const panel = Array.from(html.matchAll(/<section\b[^>]*>[\s\S]*?<\/section>/g), hit => hit[0])
    .find(part => new RegExp('<h2[^>]*>[^<]*' + heading).test(part));
  assert.ok(panel, '应展示分组：' + heading);
  return panel;
}
function titleOf(panel) {
  const title = /class="[^"]*\bito-progress\b[^"]*"[^>]*\btitle="([^"]*)"/.exec(panel);
  assert.ok(title, '项目进度条应保留原生title');
  return title[1].replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>').replace(/&amp;/g, '&');
}

test('正常主统计排除暂停终止，区域全部与三个集合可核对', () => {
  const input = [
    row('normalDone',100,'2026-10-02',{site:'成都',priority:'高'}),
    row('normalHalf',50,'2026-10-02',{site:'成都',priority:'低'}),
    row('paused',90,'2026-10-02',{site:'成都',priority:'高',projectStatus:'项目暂停',
      requestDept:'暂停专属部门',currentStage:'验收',currentDone:'等待供应商'}),
    row('terminated',20,'2026-10-02',{site:'成都',priority:'高',projectStatus:'项目终止',
      requestDept:'终止专属部门',currentStage:'需求与方案',remarks:'需求变更'})
  ];
  const before = structuredClone(input);
  const m = overview.calculate(input,'2026-10-26','成都');
  assert.equal(m.scopedTotal,4);
  assert.equal(m.total,2);
  assert.equal(m.completed,1);
  assert.equal(m.validProgress,2);
  assert.equal(m.averageProgress,75);
  assert.equal(m.highPriority,1);
  assert.equal(m.highLate,0);
  assert.equal(m.lateCount,1);
  assert.equal(m.averageLate,24);
  assert.equal(m.maxLate,24);
  assert.deepEqual(ids(m.rows),['normalHalf','normalDone']);
  assert.deepEqual(ids(m.paused),['paused']);
  assert.deepEqual(ids(m.terminated),['terminated']);
  assert.deepEqual(ids(m.allRows).sort(),input.map(item=>item.id).sort());
  assert.equal(Object.values(m.statuses).reduce((sum,n)=>sum+n,0),2);
  assert.equal(m.departments.reduce((sum,item)=>sum+item.total,0),2);
  assert.equal(m.stages.reduce((sum,item)=>sum+item.count,0),2);
  assert.equal(m.departments.some(item=>/专属部门/.test(item.name)),false);
  assert.equal(m.reasons.reduce((sum,item)=>sum+item.count,0),1);
  assert.equal(m.reasons.find(item=>item.name==='供应商与资源').count,0);
  assert.equal(m.reasons.find(item=>item.name==='需求与方案').count,0);
  assert.equal(m.reasons.find(item=>item.name==='未填写原因').count,1);
  assert.deepEqual(input,before,'只读聚合不更改输入记录与原始字段');
  const html = overview.html(m);
  assert.ok(html.includes('data-it-metric="total">2'));
  assert.ok(html.includes('50.0%'),'完成和滞后占比都应以两条正常记录为分母');
  assert.ok(html.includes('75.0%') && html.includes('按 2 个有效项目计算'));
  assert.ok(html.includes('正常') && html.includes('暂停') && html.includes('终止'));
});

test('同样逾期24天时暂停终止不进入滞后、原因和任何风险', () => {
  const m = overview.calculate([
    row('N',65,'2026-10-02',{priority:'高',currentDone:'等待供应商'}),
    row('P',65,'2026-10-02',{projectStatus:'项目暂停',currentDone:'等待供应商'}),
    row('T',null,'待定',{projectStatus:'项目终止',requestDept:'',currentStage:'',remarks:'需求变更'})
  ],'2026-10-26');
  assert.equal(m.lateCount,1);
  assert.equal(m.statuses.late,1);
  assert.equal(m.statuses.missing,0);
  assert.equal(m.dateMissing,0);
  assert.deepEqual(ids(m.risks),['N']);
  assert.equal(m.reasons.find(item=>item.name==='供应商与资源').count,1);
  assert.equal(m.reasons.find(item=>item.name==='需求与方案').count,0);
  [...m.paused,...m.terminated].forEach(item=>{
    assert.equal(item.isLate,false);
    assert.equal(item.reason,null);
    assert.equal(item.risks.length,0);
  });
  const html=overview.html(m);
  const normal=panelOf(html,'项目进度全景'), paused=panelOf(html,'暂停项目'), terminated=panelOf(html,'终止项目');
  assert.ok(normal.includes('data-it-project="N"') && !normal.includes('data-it-project="P"'));
  assert.ok(paused.includes('data-it-project="P"') && paused.includes('65%'));
  assert.ok(terminated.includes('data-it-project="T"') && terminated.includes('未填'));
  [paused,terminated].forEach(panel=>{
    assert.ok(panel.includes('不纳入滞后'));
    assert.ok(!panel.includes('#b92127') && !panel.includes('滞后 24 天'),'独立组不得渲染滞后红色或当前滞后天数');
  });
  const risk=panelOf(html,'风险提示');
  assert.ok(!risk.includes('data-it-project="P"') && !risk.includes('data-it-project="T"'));
  assert.ok(!risk.includes('项目暂停安排待确认') && !risk.includes('项目终止安排待确认'));
});

test('正常为空时暂停终止仍完整显示，主卡片及风险保持空态', () => {
  const m=overview.calculate([
    row('P',65,'2026-10-02',{projectStatus:'项目暂停',site:'内江'}),
    row('T',100,'2026-10-02',{projectStatus:'项目终止',site:'内江'})
  ],'2026-10-26','内江');
  assert.equal(m.scopedTotal,2); assert.equal(m.total,0);
  assert.equal(m.completed,0); assert.equal(m.validProgress,0); assert.equal(m.averageProgress,null);
  assert.equal(m.highPriority,0); assert.equal(m.lateCount,0); assert.equal(m.averageLate,0); assert.equal(m.maxLate,0);
  assert.equal(m.risks.length,0); assert.equal(m.departments.length,0);
  assert.equal(Object.values(m.statuses).reduce((sum,n)=>sum+n,0),0);
  assert.equal(m.stages.reduce((sum,item)=>sum+item.count,0),0);
  const html=overview.html(m);
  assert.ok(html.includes('data-it-metric="total">0'));
  assert.ok(panelOf(html,'暂停项目').includes('data-it-project="P"'));
  assert.ok(panelOf(html,'终止项目').includes('data-it-project="T"'));
  assert.ok(panelOf(html,'项目明细').includes('P') && panelOf(html,'项目明细').includes('T'));
  assert.ok(html.includes('当前未触发提示'));
  assert.ok(!/NaN|Infinity/.test(html));
});

test('区域先精确匹配去空白后的基地，全部保留空值和其他基地', () => {
  const input=[
    row('chengdu',100,'2026-10-02',{site:' 成都 '}),
    row('substring',50,'2026-10-02',{site:'成都研发中心'}),
    row('blank',0,'2026-10-02',{site:''}),
    row('neijiang',25,'2026-10-02',{site:'内江'})
  ];
  const cd=overview.calculate(input,'2026-10-26','成都');
  const nj=overview.calculate(input,'2026-10-26','内江');
  const all=overview.calculate(input,'2026-10-26');
  assert.equal(cd.site,'成都'); assert.equal(nj.site,'内江');
  assert.deepEqual(ids(cd.allRows),['chengdu']);
  assert.deepEqual(ids(nj.allRows),['neijiang']);
  assert.equal(cd.total,1); assert.equal(cd.completed,1); assert.equal(cd.lateCount,0);
  assert.equal(nj.total,1); assert.equal(nj.lateCount,1);
  assert.equal(all.scopedTotal,4); assert.equal(all.total,4);
  assert.deepEqual(ids(all.allRows).sort(),input.map(item=>item.id).sort());
  const none=overview.calculate([input[0]],'2026-10-26','内江');
  assert.equal(none.scopedTotal,0); assert.equal(none.total,0);
  const html=overview.html(none);
  assert.ok(html.includes('暂无项目') && !/NaN|Infinity/.test(html));
});

test('区域切换使指标图表、独立组、风险和所有原文同步收口', () => {
  const input=[
    row('CD-N',30,'2026-10-02',{site:'成都',projectName:'成都哨兵项目',requestDept:'成都哨兵部门',
      currentDone:'成都哨兵完成',nextPlan:'成都哨兵计划',remarks:'成都哨兵备注'}),
    row('CD-P',65,'2026-10-02',{site:'成都',projectStatus:'项目暂停',projectName:'成都哨兵暂停'}),
    row('CD-T',70,'2026-10-02',{site:'成都',projectStatus:'项目终止',projectName:'成都哨兵终止'}),
    row('NJ-N',100,'2026-10-02',{site:'内江',projectName:'内江哨兵项目'}),
    row('NJ-P',10,'2026-10-02',{site:'内江',projectStatus:'项目暂停',projectName:'内江哨兵暂停'}),
    row('NJ-T',20,'2026-10-02',{site:'内江',projectStatus:'项目终止',projectName:'内江哨兵终止'})
  ];
  const nj=overview.calculate(input,'2026-10-26','内江');
  assert.equal(nj.scopedTotal,3); assert.equal(nj.total,1); assert.equal(nj.completed,1);
  assert.equal(nj.lateCount,0); assert.equal(nj.reasons.reduce((sum,item)=>sum+item.count,0),0);
  assert.deepEqual(ids(nj.paused),['NJ-P']); assert.deepEqual(ids(nj.terminated),['NJ-T']);
  const html=overview.html(nj);
  assert.ok(!html.includes('成都哨兵'),'其他区域业务原文不能留在隐藏图形、提示或明细中');
  ['内江哨兵项目','内江哨兵暂停','内江哨兵终止'].forEach(text=>assert.ok(html.includes(text)));
  assert.equal(overview.calculate(input,'2026-10-26').scopedTotal,6,'回到全部可恢复完整范围');
});

test('历史无状态按正常，恢复正常后按原完成日重新判定且不顺延', () => {
  const paused=row('P',65,'2026-10-02',{projectStatus:'项目暂停',currentDone:'保留完成',nextPlan:'保留计划',reportYm:'2026-09'});
  const m1=overview.calculate([paused,row('legacy',100)],'2026-10-26');
  assert.equal(m1.total,1); assert.equal(m1.completed,1);
  assert.equal(m1.rows[0].projectStatus,'正常'); assert.equal(m1.lateCount,0);
  const resumed={...paused,projectStatus:'正常'};
  const m2=overview.calculate([resumed,row('legacy',100)],'2026-10-26');
  assert.equal(m2.scopedTotal,2); assert.equal(m2.total,2); assert.equal(m2.paused.length,0);
  const item=m2.rows.find(item=>item.id==='P');
  assert.equal(item.isLate,true); assert.equal(item.lateDays,24);
  assert.equal(item.row.dueText,'2026-10-02'); assert.equal(item.row.progressPct,65);
  assert.equal(item.row.reportYm,'2026-09'); assert.equal(item.row.currentDone,'保留完成'); assert.equal(item.row.nextPlan,'保留计划');
  assert.equal(paused.projectStatus,'项目暂停','计算不修改传入原记录');
});

test('正常滞后优先，暂停终止仅按优先级与稳定标识排序', () => {
  const m=overview.calculate([
    row('not-late',20,'2026-12-01',{priority:'高'}),
    row('late-short',20,'2026-10-20',{priority:'高'}),
    row('late-long',20,'2026-10-01',{priority:'低'}),
    row('P-low',70,'2026-01-01',{projectStatus:'项目暂停',priority:'低'}),
    row('P-high-B',70,'2026-10-25',{projectStatus:'项目暂停',priority:'高'}),
    row('P-high-A',70,'2026-10-26',{projectStatus:'项目暂停',priority:'高'}),
    row('T-low',70,'2026-01-01',{projectStatus:'项目终止',priority:'低'}),
    row('T-high',70,'2026-10-25',{projectStatus:'项目终止',priority:'高'})
  ],'2026-10-26');
  assert.deepEqual(ids(m.rows),['late-long','late-short','not-late']);
  assert.deepEqual(ids(m.paused),['P-high-A','P-high-B','P-low']);
  assert.deepEqual(ids(m.terminated),['T-high','T-low']);
});

test('同名项目按稳定记录标识独立进入三组和完整明细', () => {
  const m=overview.calculate([
    row('N',80,'2026-12-01',{projectName:'同名项目'}),
    row('P',50,'2026-01-01',{projectName:'同名项目',projectStatus:'项目暂停'}),
    row('T',100,'2026-01-01',{projectName:'同名项目',projectStatus:'项目终止'})
  ],'2026-10-26');
  const html=overview.html(m);
  assert.equal(m.scopedTotal,3); assert.equal(m.total,1);
  [['项目进度全景','N'],['暂停项目','P'],['终止项目','T']].forEach(([heading,id])=>{
    const panel=panelOf(html,heading);
    assert.ok(panel.includes('data-it-project="'+id+'"'));
    assert.equal((panel.match(/data-it-project=/g)||[]).length,1);
  });
  const detail=panelOf(html,'项目明细');
  assert.equal((detail.match(/同名项目/g)||[]).length,3);
  assert.ok(detail.includes('所属基地') && detail.includes('汇报月份'));
});

test('三组原生提示保留跨年月度完整原文，属性与明细不会执行HTML', () => {
  const done='报价 "含税" <b>完成</b>\n第二行 '+ '长'.repeat(600);
  const plan="计划 'A&B' <script>bad()</script>\n末行";
  const input=[
    row('N',30,'2026-10-02',{reportYm:'2026-12',currentDone:done,nextPlan:plan}),
    row('P',65,'2026-10-02',{projectStatus:'项目暂停',reportYm:'2026-12',currentDone:done,nextPlan:plan}),
    row('T',100,'2026-10-02',{projectStatus:'项目终止',reportYm:'2026-12',currentDone:done,nextPlan:plan})
  ];
  const html=overview.html(overview.calculate(input,'2026-10-26'));
  ['项目进度全景','暂停项目','终止项目'].forEach(heading=>{
    const title=titleOf(panelOf(html,heading));
    assert.ok(title.includes('2026-12') && title.includes('2027-01'),'月度标签按本行汇报月份跨年递推');
    assert.ok(title.includes('本月完成') && title.includes('次月计划'));
    assert.ok(title.includes(done) && title.includes(plan),'完整保留长文本、单双引号和换行，不截摘要');
  });
  assert.ok(!html.includes('<script>bad()</script>') && !html.includes('<b>完成</b>'));
  assert.ok(html.includes('&lt;script&gt;bad()&lt;/script&gt;') && html.includes('&lt;b&gt;完成&lt;/b&gt;'));
  const detail=panelOf(html,'项目明细');
  assert.ok(detail.includes('2026-12') && detail.includes('2027-01'));
  assert.ok(detail.includes('第二行') && detail.includes('末行'),'触屏从原文明细也能完整读取');
});

test('空或无效汇报月份不被当前日期替代，空白完成计划仍明确标注', () => {
  ['', '2026-00', '2026-13', 'bad-month'].forEach(reportYm=>{
    const html=overview.html(overview.calculate([row('N',50,'待定',{reportYm,currentDone:'',nextPlan:''})],'2026-10-26'));
    const title=titleOf(panelOf(html,'项目进度全景'));
    assert.ok(/月份.*(?:未填|无效)/s.test(title),'提示必须指出月份未填或无效：'+title);
    assert.ok(/本月完成.*未填/s.test(title) && /次月计划.*未填/s.test(title));
    assert.ok(!title.includes('2026-10') && !title.includes('2026-11'),'不得把基准日月份代入未填或无效汇报月份');
    assert.ok(!title.includes('2026-14') && !/NaN|Infinity/.test(html));
  });
});

test('超界和非数值进度归缺失，正常集合日期缺失不造滞后天数', () => {
  const input=[null,undefined,true,'50',Infinity,NaN,-1,101].map((value,i)=>row('bad'+i,value,'待定'));
  input.push(row('zero',0,'2026-10-26'),row('done',100,'2026-01-01'));
  const before=structuredClone(input);
  const m=overview.calculate(input,'2026-10-26');
  assert.equal(m.total,10); assert.equal(m.statuses.missing,8);
  assert.equal(m.statuses.notStarted,1); assert.equal(m.completed,1);
  assert.equal(m.validProgress,2); assert.equal(m.averageProgress,50);
  assert.equal(m.lateCount,0); assert.equal(m.dateMissing,8);
  assert.deepEqual(input,before);
});

test('明细中的存量异常项目状态也只作为文本显示', () => {
  const status='<img src=x onerror=bad()>';
  const html=overview.html(overview.calculate([row('legacy-status',50,'2026-10-20',{projectStatus:status})],'2026-10-26'));
  assert.ok(!html.includes(status));
  assert.ok(html.includes('&lt;img src=x onerror=bad()&gt;'));
});

console.log(passed + ' passed, 0 failed');
