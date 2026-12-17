/* 项目统筹中心｜从拆分的浏览器脚本重建本地版，并导出无网络依赖的预警计算模块。 */
const fs = require('node:fs');
const path = require('node:path');
const {Script} = require('node:vm');
const read = (file) => fs.readFileSync(path.join(__dirname, file), 'utf8');
const source = (file) => read('src/' + file);
const order = JSON.parse(source('order.json'));
if (new Set(order).size !== order.length) throw Error('src/order.json 中有重复文件');
const code = '(() => {\n' + order.map(source).join('\n') + '\n})();\n' + source('vendor/notice.js');
const css = source('styles.css');
const template = source('index.template.html');
if (/<\/script\b/i.test(code) || /<\/style\b/i.test(css)) throw Error('请先转义脚本或样式中的 HTML 结束标签');
if (template.split('/*__STYLES__*/').length !== 2 || template.split('/*__JAVASCRIPT__*/').length !== 2)
  throw Error('缺少或重复使用构建占位符');
const html = template.replace('/*__STYLES__*/', () => css).replace('/*__JAVASCRIPT__*/', () => code);
const mod = ['tasks/status.js', 'alerts/select.js', 'alerts/weekly.js'].map(source).join('\n') +
  '\n' + read('integration/export.cjs');
new Script(code, {filename:'browser.js'});
new Script(mod, {filename:'weekly-reminders.cjs'});
const dest = path.join(__dirname, 'dist');
fs.mkdirSync(dest, {recursive:true});
fs.writeFileSync(path.join(dest, 'index.html'), html);
fs.writeFileSync(path.join(dest, 'weekly-reminders.cjs'), mod);
console.log('生成 dist/index.html 和 dist/weekly-reminders.cjs（本地计算，不发送消息）');
