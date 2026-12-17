const test = require('node:test');
const assert = require('node:assert/strict');
const {buildWeeklyRows,weeklyTaskRisk} = require('../dist/weekly-reminders.cjs');
const date = '2026-12-14';
const base = {id:'A',kind:'生产月例会',owners:['示例甲'],priority:'2',state:'进行中',due:'2026-12-17',content:'跟进样例'};
test('自然日分级覆盖全部边界及一级事项上调', () => {
  for(const [days,normal,important] of [
    [16,null,null],[15,0,1],[8,0,1],[7,1,2],[4,1,2],[3,2,2],[0,2,2],[-1,2,3],[-7,2,3],[-8,3,3]
  ]) {
    assert.equal(weeklyTaskRisk(days,'2')?.level ?? null,normal);
    assert.equal(weeklyTaskRisk(days,'1')?.level ?? null,important);
  }
});
test('日期优先级、无效日期回退、终态排除和超窗排除', () => {
  const input = [
    {forecast:'2026-12-19'}, {forecast:'无',due:'2026-12-16'}, {due:'待定',dueRaw:'2026年12月20日'},
    {state:'已完成'}, {state:'已关闭'}, {state:'延期完成'}, {due:'2026-02-30'}, {due:'2026-12-30'}
  ].map((row,i) => ({...base,...row,id:String(i)}));
  const rows = buildWeeklyRows(input,date);
  assert.deepEqual(rows.map(r=>[r.事项ID,r.剩余天数]),[['1',2],['0',5],['2',6]]);
});
test('多人分别列出和去重，严重风险升级，空责任人转项管', () => {
  const rows=buildWeeklyRows([
    {...base,owners:['示例甲','示例甲','示例乙'],due:'2026-12-06'},
    {...base,id:'B',kind:'日常事项',informationSource:'邮件',owners:[],due:'2026-12-14'}
  ],date);
  assert.equal(rows.length,3);
  assert.equal(rows[0].提醒对象,'责任人及项目管理部');
  assert.equal(rows[1].责任人,'示例乙');
  assert.equal(rows[2].来源,'邮件');
  assert.equal(rows[2].提醒对象,'项目管理部（待补责任人）');
  assert.equal(rows[2].到期情况,'今天到期');
});
test('同周改期去重键保持一致、跨周和跨年重新计算', () => {
  const row=(d,task=base)=>buildWeeklyRows([task],d)[0];
  assert.equal(row(date).周发送去重键,'2026-12-14|A|示例甲');
  assert.equal(row('2026-12-20',{...base,forecast:'2026-12-25'}).周发送去重键,row(date).周发送去重键);
  assert.notEqual(row('2026-12-21').周发送去重键,row(date).周发送去重键);
  assert.equal(row('2027-01-01').周起始日,'2026-12-28');
});
test('拦截错误参数，避免生成有歧义的清单', () => {
  assert.throws(()=>buildWeeklyRows([base,base],date),/ID/);
  assert.throws(()=>buildWeeklyRows([{...base,owners:'示例甲'}],date),/owners/);
  assert.throws(()=>buildWeeklyRows([base],'2026-02-30'),/日期/);
  assert.deepEqual(buildWeeklyRows([],date),[]);
});
