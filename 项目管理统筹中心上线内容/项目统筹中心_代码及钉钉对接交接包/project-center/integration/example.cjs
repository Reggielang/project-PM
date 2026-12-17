// 仅使用虚构样例。先在根目录执行 node build.cjs。
const {buildWeeklyRows} = require('../dist/weekly-reminders.cjs');
const tasks = [
  {
    id:'EX-01', kind:'生产月例会', content:'核对联调清单', owners:['示例甲','示例乙'],
    department:'示例部门', priority:'1', state:'进行中', due:'2026-12-20', forecast:'2026-12-18'
  },
  {
    id:'EX-02', kind:'日常事项', informationSource:'邮件', content:'确认演示时间', owners:[],
    department:'', priority:'2', state:'待反馈', due:'2026-12-06'
  }
];
console.log(JSON.stringify(buildWeeklyRows(tasks, '2026-12-14'), null, 2));
