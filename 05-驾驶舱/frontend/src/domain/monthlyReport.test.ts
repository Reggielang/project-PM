import { describe, expect, it } from 'vitest';
import { defaultReportMonth, reportCsv, reportDoc, reportModel } from './monthlyReport';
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
