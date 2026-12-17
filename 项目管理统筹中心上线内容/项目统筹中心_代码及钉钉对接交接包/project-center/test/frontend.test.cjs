// 从构建结果载入浏览器逻辑，使用内存对象模拟 localStorage。没有外部推送和真实用户写入。
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');
const read = file => fs.readFileSync(path.join(__dirname,'..',file),'utf8');

function loadApp() {
  const html = read('dist/index.html');
  const segment = html.slice(html.indexOf('<script>') + 8,html.lastIndexOf('</script>'));
  const mount = read('src/ui/mount.js').trim();
  assert.equal(segment.split(mount).length,2);
  const storage = new Map();
  const context = {
    atob,btoa,TextDecoder,TextEncoder,Uint8Array,crypto:webcrypto,
    setTimeout(){},clearTimeout(){},window:{innerWidth:1500},
    localStorage:{getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value)}
  };
  const exports = 'globalThis.api = {Cp,l3,minutesOrganize,minutesExtract,minutesImport,TaskColumnFilters,taskMatchesColumns,launchReadWorkbook,launchInitialBook,Ba,bA,xr};';
  vm.runInNewContext(segment.replace(mount,()=>exports),context,{timeout:10000});
  return context.api;
}

test('内置记录可读，工程、泽宇与上市筹备工作簿有可解析的工作表',async()=>{
  const api=loadApp();
  const data=await api.Cp('data');
  for(const key of ['projects','goals','tasks','engineering','deviations']) assert(Array.isArray(data[key]),key);
  assert(data.tasks.length && data.projects.length);
  for(const num of [7,8]) assert(api.xr(api.Ba(api.bA[num].base64),num,{}).length>0);
  assert(api.launchReadWorkbook(api.Ba(api.launchInitialBook.base64)).length>0);
});
test('纪要编号、多人提取、相对日期、复核下推、去重和 JSON 恢复',async()=>{
  const api=loadApp(), day='2026-12-11';
  const input='会议讨论事项：\n3、交付清单：需要确认。\n后续安排：\n1、核对清单。\n责任人：张三、李四\n责任部门：质量部\n预计完成时间：下周五';
  const minutes=api.minutesOrganize(input,'联调演示',day);
  assert.match(minutes,/1\. \*\*交付清单\*\*/);
  const item=api.minutesExtract(input,day).find(t=>t.content==='核对清单。');
  assert(item); assert.equal(item.owners,'张三、李四'); assert.equal(item.due,'2026-12-18');
  const imported=api.minutesImport(JSON.stringify({
    meeting:{source:'自定义来源',name:'联调演示',date:day},minutes,
    tasks:[{content:item.content,owners:['张三','李四'],department:item.department,due:item.due}]
  }),day);
  const original=await api.Cp('data');
  const payload={meeting:{...imported.meeting,project:'',minutes:imported.minutes},tasks:imported.tasks};
  const res=await api.Cp('save-minutes-workbench',payload);
  assert.equal(res.meeting.source,'自定义来源');
  assert.equal(res.records.length,1);
  assert.equal((await api.Cp('save-minutes-workbench',payload)).skipped,1);
  const after=await api.Cp('data');
  assert.equal(after.tasks.length,original.tasks.length+1);
  await api.l3({text:async()=>JSON.stringify(original)});
  assert.equal((await api.Cp('data')).tasks.length,original.tasks.length);
});
test('表头 11 列，按责任人和反馈内容进行交叉筛选',()=>{
  const {TaskColumnFilters,taskMatchesColumns}=loadApp();
  assert.equal(TaskColumnFilters.length,11);
  const task={kind:'生产月例会',owners:['示例甲','示例乙'],update:'清单已核对',progress:75};
  const ctx={meeting:()=>null,asOf:'2026-12-14',admin:true};
  const filters={owners:{mode:'equals',value:'示例乙'},feedback:{mode:'contains',value:'核对'}};
  assert.equal(taskMatchesColumns(task,filters,ctx),true);
  assert.equal(taskMatchesColumns({...task,update:'待处理'},filters,ctx),false);
});
