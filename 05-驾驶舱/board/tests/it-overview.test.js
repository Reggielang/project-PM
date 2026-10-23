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
  assert.equal(m.rows.find(r=>r.id==='paused').riskLevel,2);
  assert.equal(m.rows.find(r=>r.id==='paused').isLate,true);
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
console.log(passed + ' passed, 0 failed');
