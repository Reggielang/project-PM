import { describe, expect, it } from 'vitest';
import { defaultReportMonth, reportCsv, reportDoc, reportModel } from './monthlyReport';
import { detailLines } from './ai';
import { snapshot } from '../test/fixtures';

function fixture() {
  const source = structuredClone(snapshot);
  source.data.projects = [{ code: 'P1', name: '合成,项目', dept: '一室', owner: '张三', pw: 100, totB: 0, totS: 20, yrB: null, yrS: 0 }];
  source.data.goals = [{ code: 'P1', name: '<script>原文</script>', dept: '一室', owner: '张三', goal: '目标', inKpi: '是', planLast: '2026-09-30', fin: '2026-11-01', ontime: '逾期' },
    { code: 'P1', goal: '目标', inKpi: '是', planLast: '2026-11-30', fin: '' }];
  source.data.achieve = [{ goal: '目标', big: '制剂', planN: 2 }];
  source.data.issues = [{ code: 'P1', prio: '高', desc: '首行,说明\n第二行', status: '进行中', prog: 0 }];
  source.data.meta = { yearBudget: 0, spendAll: 20, namedBudget: 0, otherBudget: 0 };
  return source;
}

const now = new Date('2026-11-06T08:00:00Z');
describe('月报与原Word/CSV格式', () => {
  it('报告月份按北京时间当前月，跨年正确且独立于财务月份', () => {
    expect(defaultReportMonth(new Date('2026-12-31T16:00:00Z'))).toBe('2027-01');
    const model = reportModel(fixture(), '2026-11', now);
    expect(model.data.finThis).toHaveLength(1); expect(model.data.dueThis).toHaveLength(1);
    expect(model.financeMonth).toBe('2026-09'); expect(model.title).toContain('2026-11');
  });
  it.each(['', '2026-13', '0000-01', '2026-12'])('空、非法或未来月份不能生成 %s', (month) => {
    expect(() => reportModel(fixture(), month, now)).toThrow('月份');
  });
  it('Word保持HTML型.doc结构和样式，业务原文转义且月份与预览一致', () => {
    const document = reportDoc(reportModel(fixture(), '2026-11', now));
    expect(document.filename).toBe('月度工作报告_2026-11.doc');
    expect(document.mime).toBe('application/msword');
    expect(document.content).toContain('font-size:11pt');
    expect(document.content).toContain('研发项目月度工作报告（2026-11）');
    expect(document.content).toContain('财务数据截止：2026-09');
    expect(document.content).toContain('&lt;script&gt;原文&lt;/script&gt;');
    expect(document.content).not.toContain('<script>原文</script>');
    expect(document.content).toContain('按当前记录生成，非历史快照');
  });
  it('CSV保持各段和列序，保留0、引号和换行，不输出NaN或undefined', () => {
    const document = reportCsv(reportModel(fixture(), '2026-11', now));
    expect(document.filename).toBe('月度报告数据明细_2026-11.csv');
    expect(document.content).toContain('报告月份,2026-11');
    expect(document.content).toContain('三、本月(2026-11)实际完成 1 项');
    expect(document.content).toContain('八、成本（财务数据截止：2026-09）');
    expect(document.content).toContain('"首行,说明\n第二行"');
    expect(document.content).toContain('"合成,项目"');
    expect(document.content).not.toMatch(/NaN|undefined|Infinity/);
  });
});

it.each(['目标状态', '同项目任务'])('月报按%s识别进行中，预览与导出一致并保留历史遗留分组', (mode) => {
  const source = fixture(); source.context.defaultMonth = '2026-08';
  const goal = { code: 'P1', goal: '历史进行中', inKpi: '是', planLast: '2026-09-30', fin: '', status: mode === '目标状态' ? '进行中' : '滞后', ontime: '逾期' };
  source.data.goals = [goal]; source.data.tasks = mode === '同项目任务' ? [{ code: 'P1', status: '进行中' }] : [];
  const model = reportModel(source, '2026-10', now);
  expect(model.data.carry).toEqual([goal]); expect(model.financeMonth).toBe('2026-08');
  expect(model.sections[0].items[0][1]).toContain('情况：进行中 · 已逾期');
  expect(model.sections[2].items[0][1]).toContain('情况：进行中 · 已逾期');
  expect(reportDoc(model).content).toContain('情况：进行中 · 已逾期');
  expect(reportDoc(model).content).not.toContain('情况：滞后');
  expect(reportCsv(model).content).toContain('2026-09-30,,进行中 · 已逾期');
  expect(goal.status).toBe(mode === '目标状态' ? '进行中' : '滞后');
});
it('无进行中依据时按报告月份判定到期，已完成结果不被进行中任务覆盖', () => {
  const source = fixture(); source.context.defaultMonth = '2026-08'; source.data.tasks = [];
  source.data.goals = [{ code: 'P2', goal: '到期目标', inKpi: '是', planLast: '2026-10-31' }];
  const september = reportModel(source, '2026-09', now);
  expect(september.sections[3].items[0][1]).toContain('情况：进行中（');
  expect(reportCsv(september).content).toContain('2026-10-31,,进行中');
  const november = reportModel(source, '2026-11', now);
  expect(november.sections[0].items[0][1]).toContain('情况：滞后');
  expect(reportCsv(november).content).toContain('2026-10-31,,滞后');
  source.data.goals = [{ code: 'P1', goal: '完成目标', inKpi: '是', planLast: '2026-09-30', fin: '2026-11-01', ontime: '逾期' }];
  source.data.tasks = [{ code: 'P1', status: '进行中' }];
  const complete = reportModel(source, '2026-11', now);
  expect(complete.sections[1].items[0][1]).toContain('情况：滞后完成（2026-11-01）');
  expect(reportDoc(complete).content).toContain('情况：滞后完成');
  expect(reportCsv(complete).content).toContain('2026-09-30,2026-11-01,滞后完成');
});

it('取消目标不进入预览、Word、CSV的工作集合与完成统计', () => {
  const source = fixture();
  source.data.goals = [{ code: 'CANCELLED', goal: '已取消目标', inKpi: '是', status: '已取消', planLast: '2026-09-30', fin: '2026-11-01', ontime: '逾期' }];
  source.data.achieve = [{ goal: '目标', big: '制剂', planN: 0 }];
  const model = reportModel(source, '2026-11', now);
  expect(model.data).toMatchObject({ duePrev: [], dueThis: [], dueNext: [], finThis: [], carry: [] });
  expect(reportDoc(model).content).not.toContain('CANCELLED');
  expect(reportCsv(model).content).not.toContain('CANCELLED');
});


it('历史月报的次月计划不随今天推移变为逾期', () => {
  const source = fixture(); source.data.tasks = [];
  source.data.goals = [{ code: 'P1', goal: '次月计划', inKpi: '是', planLast: '2026-11-01', status: '进行中' }];
  for (const date of [new Date('2026-10-01T04:00:00Z'), new Date('2026-11-23T04:00:00Z')]) {
    const model = reportModel(source, '2026-10', date);
    expect(reportCsv(model).content).toContain('2026-11-01,,进行中');
    expect(reportCsv(model).content).not.toContain('进行中 · 已逾期');
    expect(reportDoc(model).content).toContain('情况：进行中（计划 2026-11-01）');
  }
});

it('报告月使用服务端正式金额，跨年实际与下月计划标注归属年度',()=>{
  const data=fixture();
  const reportGoals=[
    {code:'P1',goal:'上年遗留',year:2025,inKpi:'是',planLast:'2025-12-01',fin:'2026-12-02'},
    {code:'P1',goal:'下年计划',year:2027,inKpi:'是',planLast:'2027-01-02',fin:''},
  ];
  data.context.annual={year:2026,years:[2025,2026,2027],poolVersion:1,annualAsOf:'2026-09',
    cumulativeAsOf:'2026-09',neighbours:[],previous:[],reportGoals};
  const print=(yrB:number)=>{
    data.data.projects=[{code:'P1',name:'甲',yrB,yrS:54,totS:84,totB:184}];
    data.data.meta={yearBudget:350,namedBudget:yrB,otherBudget:350-yrB,spendAll:54};
    const model=reportModel(data,'2026-12',new Date('2027-01-02T00:00:00Z'));
    expect(model.data.finThis.map(g=>g.goal)).toEqual(['上年遗留']);
    expect(model.data.dueNext.map(g=>g.goal)).toEqual(['下年计划']);
    expect(model.financeMonth).toBe('2026-09');
    expect(reportDoc(model).content).toContain('归属 2025 年');
    expect(reportDoc(model).content).toContain('归属 2027 年');
    expect(detailLines(data,'projects')[1].split('|').slice(-3,-1)).toEqual([String(yrB),'54']);
    const file=reportCsv(model).content;
    expect(file).toContain('归属年度');
    expect(file).toContain(','+yrB+',54,');
    return file;
  };
  const archived=print(100);
  const approved=print(120);
  expect(approved).toContain('其他预算(机动),230');
  expect(archived).toContain('其他预算(机动),250');
});
