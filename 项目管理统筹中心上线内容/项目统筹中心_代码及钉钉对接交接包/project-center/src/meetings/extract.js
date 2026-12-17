// 纪要分段、排序、行动项提取、日期识别、JSON 导入及预览。
const MinutesJSONHint = '请用「会议纪要skill」整理会议材料，并提供可导入项目统筹中心的 UTF-8 JSON。根字段：meeting（source、name、date、project），minutes（带 Markdown 标题与加粗的完整纪要），tasks（content、department、owners、due）。source 填写实际会议来源；date 和 due 仅使用有明确依据的 YYYY-MM-DD；owners 为姓名数组。未知字段留空；只将明确委派的行动列为候选，保留讨论、决定和董事长指示的事实状态。';
function minutesTask(content = "", department = "", owners = "", due = "") {
  return {
    selected: true,
    content,
    department,
    owners,
    due
  };
}
const MinutesDepartments = new RegExp("研发中心|生产中心|技术中心|研究院|研发|生产|经管|仓储物流|欧洲事业部|(?:IT|HR|QA|QC|RD|PRD|TE|GRA|RC|EHS)(?![A-Za-z])|[\\p{Script=Han}]{1,8}(?:部|科室)", "gu");
const MinutesSections = [["background", "会议背景", /^(?:会议背景|讨论背景|背景)$/], ["discussion", "会议讨论事项", /^(?:会议内容|会议讨论事项|讨论事项|讨论内容)$/], ["advance", "优先事项与推进安排", /^(?:优先事项与推进安排|推进安排|行动项|后续安排|后续跟进|待办事项|跟进事项|会议决议|行动计划)$/], ["leader", "领导指示", /^(?:领导指示|总裁指示|丁总指示|总经理指示)$/], ["direction", "董事长指示", /^董事长(?:明确)?指示$/]];
const MinutesNumber = /^(?:\d{1,3}[、．]|\d{1,3}\.(?!\d)|[-•]\s+|[一二三四五六七八九十]+、)\s*/;
const MinutesSubnumber = /^(?:[（(]\d{1,2}[）)]|\d{1,2}[）)])\s*/;
const MinutesFieldNames = "责任人|负责人|跟进人|牵头人|责任部门|负责部门|牵头部门|完成日期|预计完成日期|预计完成时间|预计完成|截止日期|截止时间|截止|完成时间|期限";
const MinutesField = new RegExp("(" + MinutesFieldNames + ")\\s*[:：]\\s*", "g");
function minutesSegments(raw) {
  const blocks = Object.fromEntries(MinutesSections.map(([key]) => [key, []]));
  const metadata = [];
  let current = "discussion";
  let leaderTitle = "领导指示";
  for (const original of raw.split(/\r?\n/)) {
    const line = original.trim().replace(/^#{1,6}\s+/, "").replace(/\*\*/g, "");
    if (!line) continue;
    if (/^(?:会议(?:主题|标题|名称|时间|日期|地点)|参会人员|出席人员|主持人|记录人)\s*[:：]/.test(line)) {
      metadata.push(line);
      continue;
    }
    const clean = line.replace(MinutesNumber, "");
    const split = clean.match(/^([^：:。；]{1,24})\s*[:：。]?\s*(.*)$/);
    const section = split && MinutesSections.find(([,, pattern]) => pattern.test(split[1].trim()));
    if (section) {
      current = section[0];
      if (current === "leader") leaderTitle = split[1].trim();
      if (split[2]) blocks[current].push(split[2]);
      continue;
    }
    if (!blocks[current].includes(line)) blocks[current].push(line);
  }
  return {
    blocks,
    metadata,
    leaderTitle
  };
}
function minutesSubject(text) {
  const explicit = text.match(/^([^：:。；，,]{1,22})[：:。]\s*(.+)$/);
  if (explicit && !MinutesFieldNames.split("|").includes(explicit[1])) return [explicit[1], explicit[2]];
  const known = [[/点击项目|查看.{0,12}项目资料|项目详情|项目总览的详情/, "项目详情展示"], [/^其中.{0,5}项目进度|关键节点明细/, "项目进度与关键节点"], [/联调安排|同步时效|首期字段清单/, "字段与联调安排"], [/驾驶舱.{0,5}对接|对接.{0,8}驾驶舱|首期同步/, "系统对接与同步范围"]].find(([pattern]) => pattern.test(text));
  if (known) return [known[1], text];
  return ["", text];
}
function minutesOrganize(raw, name, date) {
  const {
    blocks,
    metadata,
    leaderTitle
  } = minutesSegments(raw);
  const consumedTitle = /^会议(?:主题|标题|名称)\s*[:：]/;
  const dateLine = metadata.find(line => /^会议(?:日期|时间)\s*[:：]/.test(line));
  const info = [dateLine || date && "会议日期：" + date, ...metadata.filter(line => !consumedTitle.test(line) && !/^会议(?:时间|日期)\s*[:：]/.test(line))].filter(Boolean);
  const numerals = ["一", "二", "三", "四", "五"];
  const action = /(?:^(?:下一步|后续|待办|请|需|由)|(?:负责|牵头|落实|完成时间|预计完成)\s*[:：])/;
  const toAdvance = [];
  blocks.discussion = blocks.discussion.filter(line => {
    const value = line.replace(MinutesNumber, "");
    const pending = /^(?:下一步|后续|待办|请|需)/.test(value) && action.test(value) && !MinutesSubnumber.test(line);
    if (pending) toAdvance.push(line);
    return !pending;
  });
  blocks.advance = [...new Set([...blocks.advance, ...toAdvance])];
  const body = MinutesSections.filter(([key]) => blocks[key].length).map(([key, title], index) => {
    let number = 0,
      subnumber = 0;
    const items = blocks[key].map(line => {
      if (MinutesSubnumber.test(line) && number) return "　" + ++subnumber + "）" + line.replace(MinutesSubnumber, "");
      const text = line.replace(MinutesNumber, "").replace(MinutesSubnumber, "");
      if (key === "direction") return "**" + text + "**";
      if (key === "background") return text;
      if (new RegExp("^(?:补充说明|备注|说明|" + MinutesFieldNames + ")\\s*[：:]").test(text) && number) return "　" + ++subnumber + "）" + text;
      const [subject, detail] = minutesSubject(text);
      subnumber = 0;
      return ++number + ". " + (subject ? "**" + subject + "**。" : "") + detail;
    });
    return "## " + numerals[index] + "、" + (key === "leader" ? leaderTitle : title) + "\n" + items.join("\n");
  });
  return ["# " + name, info.join("\n"), ...body].filter(Boolean).join("\n\n");
}
function minutesDeadline(text, meetingDate) {
  const raw = String(text || "").trim();
  const iso = raw.match(/\d{4}\s*[-./年]\s*\d{1,2}\s*[-./月]\s*\d{1,2}\s*日?/);
  if (iso) return iA(iso[0].replace(/\s/g, ""));
  if (!iA(meetingDate)) return "";
  const date = new Date(meetingDate + "T00:00:00Z");
  const md = raw.match(/(?:^|[^\d])([01]?\d)\s*月\s*([0-3]?\d)\s*(?:日|号|前|$)/);
  if (md) {
    const year = date.getUTCFullYear() + (date.getUTCMonth() === 11 && Number(md[1]) === 1 ? 1 : 0);
    return iA(year + "-" + md[1] + "-" + md[2]);
  }
  const monthEnd = raw.match(/(?:([01]?\d)\s*月|本月|这个月|下月|下个月)(?:底|末)/);
  if (monthEnd) {
    const offset = monthEnd[1] ? Number(monthEnd[1]) - 1 + (date.getUTCMonth() === 11 && Number(monthEnd[1]) === 1 ? 12 : 0) : date.getUTCMonth() + (/下/.test(monthEnd[0]) ? 1 : 0);
    if (monthEnd[1] && Number(monthEnd[1]) < 1 || offset > 12) return "";
    return new Date(Date.UTC(date.getUTCFullYear(), offset + 1, 0)).toISOString().slice(0, 10);
  }
  const week = raw.match(/(?:本|下)(?:周|星期)([一二三四五六日天])/);
  if (week) {
    const target = "一二三四五六日".indexOf(week[1] === "天" ? "日" : week[1]) + 1;
    const today = date.getUTCDay() || 7;
    date.setUTCDate(date.getUTCDate() + target - today + (week[0][0] === "下" ? 7 : 0));
    return date.toISOString().slice(0, 10);
  }
  return "";
}
function minutesUnits(raw) {
  const {
    blocks
  } = minutesSegments(raw);
  const units = [];
  for (const [section, lines] of Object.entries(blocks)) {
    for (const line of lines) {
      const clean = line.replace(MinutesNumber, "").replace(MinutesSubnumber, "").trim();
      const fieldLine = new RegExp("^(?:" + MinutesFieldNames + ")\\s*[:：]").test(clean);
      const prior = units.at(-1);
      if (prior?.section === section && fieldLine) prior.text += "；" + clean;else units.push({
        section,
        text: clean
      });
    }
  }
  return units;
}
function minutesExtract(raw, meetingDate = "", knownOwners = []) {
  const rows = [];
  const strong = /确认|核对|核实|提交|提供|反馈|制定|梳理|整理|完成|推进|协调|评估|测算|安排|跟进|落实|补充|明确|确定|复核|更新|研究|联系|沟通|检查|启动|同步|输出|建立|开展|对接|汇报|组织/;
  const fillOwner = value => {
    const clean = value.replace(/(?:预计|截止|最迟|于)?\s*(?:\d{4}[-./年]\d{1,2}[-./月]\d{1,2}日?|\d{1,2}月(?:\d{1,2}[日号]?|底)|[本下]周[一二三四五六日天]|本月底|下月底).*$/, "").trim();
    const normalized = clean.replace(/\b(IT|HR|QA|QC|RD|PRD|TE|GRA|RC|EHS)(?=[\p{Script=Han}])/gu, "$1 ");
    const parsed = fS(normalized);
    const pureDept = clean.split(/[、，,和及与\s]+/).filter(Boolean).every(word => [...word.matchAll(MinutesDepartments)].some(hit => hit[0] === word));
    const people = [...new Set([...knownOwners.filter(owner => clean.includes(owner)), ...(pureDept ? [] : parsed.owners)])];
    return people.filter(person => !/(?:^大家$|^相关$|^有关$|^各方$|^各位$|^团队$|^部门$|负责人$|同事$|人员$|^双方$)/.test(person));
  };
  for (const {
    section,
    text
  } of minutesUnits(raw)) {
    if (section === "background") continue;
    const fields = {};
    const matches = [...text.matchAll(MinutesField)];
    for (const [index, hit] of matches.entries()) {
      const value = text.slice(hit.index + hit[0].length, matches[index + 1]?.index ?? text.length).replace(/[，,。；;\s]+$/, "").trim();
      fields[hit[1]] = value;
    }
    const suffix = text.match(/\s*(?:-{2,}|—{1,2})\s*([^；。\n]+)$/);
    const body = text.slice(0, Math.min(matches[0]?.index ?? text.length, suffix?.index ?? text.length)).replace(/[；;，,\s]+$/, "");
    if (!body) continue;
    const assigned = body.match(/(?:^|[。；;：:]\s*)(?:请|需(?:要)?|由|安排|交由)\s*([^，。；;：:]{1,35}?)(?:\s*(?:一起|共同|分别|尽快|负责|牵头|配合))*\s*(?=确认|核对|核实|提交|提供|反馈|制定|梳理|整理|完成|推进|协调|评估|测算|安排|跟进|落实|补充|明确|确定|复核|更新|研究|联系|沟通|检查|启动|同步|输出|建立|开展|对接|汇报|组织)/);
    const planned = body.match(/(?:计划|拟|明确)由\s*([^，。；;：:]{1,30}?)(?=\s*(?:协助|配合|牵头|负责|推进|开展|联系|完成|组织))/);
    const ownerPhrase = fields.责任人 || fields.负责人 || fields.跟进人 || fields.牵头人 || suffix?.[1] || assigned?.[1] || planned?.[1] || "";
    const departmentExplicit = fields.责任部门 || fields.负责部门 || fields.牵头部门 || "";
    const direct = body.match(/^([^，。；:：]{2,20}?)\s*(?:负责|牵头)\s*(?!部门|人员)/);
    const assignment = ownerPhrase || direct?.[1] || "";
    const shouldExtract = matches.length > 0 || !!suffix || !!assigned || !!planned || !!direct || ["advance", "direction", "leader"].includes(section) && strong.test(body) && !/(?:尚未确定是否|是否需要|仅供讨论)/.test(body) || /^(?:需(?:要)?|请|下一步|后续|待|必须|应当|计划).{0,30}/.test(body) && strong.test(body);
    if (!shouldExtract) continue;
    const deptHint = assignment.replace(/(?:一起|共同|分别|负责|牵头|尽快).*$/, "");
    const departments = departmentExplicit ? [departmentExplicit] : [...new Set([...deptHint.matchAll(MinutesDepartments)].map(hit => hit[0]))];
    const owners = fillOwner(assignment);
    const followers = Object.entries(fields).filter(([key]) => /完成|截止|期限/.test(key)).map(([, value]) => value);
    const deadlineHint = followers.find(Boolean) || text.match(/(?:截至|最迟|于|在|不晚于)?\s*((?:\d{4}[-./年]\s*)?\d{1,2}\s*月\s*(?:\d{1,2}\s*[日号]|底|末)|\d{4}[-./]\d{1,2}[-./]\d{1,2}|[本下](?:周|星期)[一二三四五六日天]|[本下]月[底末])\s*(?:前|以内|之前)/)?.[1] || "";
    const due = minutesDeadline(deadlineHint, meetingDate);
    const key = ll(body.replace(/[。；;]+$/, ""));
    if (rows.some(row => row.key === key)) continue;
    rows.push({
      ...minutesTask(body, departments.join("、"), owners.join("、"), due),
      selected: owners.length > 0,
      key,
      dueHint: due ? "" : deadlineHint
    });
  }
  return rows;
}
function minutesImport(raw, meetingDate, knownOwners) {
  let text = raw.trim().replace(/^\x60{3}(?:json)?\s*\n/i, "").replace(/\n\s*\x60{3}$/, "");
  if (!text) throw new Error("请粘贴纪要或选择导入文件。");
  if (!text.startsWith("{")) return {
    meeting: {},
    minutes: text,
    tasks: minutesExtract(text, meetingDate, knownOwners)
  };
  let value;
  try {
    value = JSON.parse(text);
  } catch {
    throw new Error("JSON 格式有误，请重新复制完整的整理结果。");
  }
  const {
    meeting = {},
    minutes,
    tasks
  } = value;
  if (!meeting || typeof meeting !== "object" || typeof minutes !== "string" || !minutes.trim() || tasks !== undefined && !Array.isArray(tasks)) throw new Error("整理结果需包含有效的 minutes 正文及 tasks 清单。");
  if (Object.values(meeting).some(x => typeof x !== "string") || meeting.date && iA(meeting.date) !== meeting.date) throw new Error("请检查会议来源和会议日期格式。");
  return {
    meeting: {
      source: meeting.source || meeting.kind,
      name: meeting.name,
      date: meeting.date,
      project: meeting.project
    },
    minutes,
    tasks: tasks === undefined ? minutesExtract(minutes, meeting.date || meetingDate, knownOwners) : tasks.map((row, index) => {
      const owners = Array.isArray(row?.owners) ? row.owners : typeof row?.owners === "string" ? row.owners.split(/[、,，;；\n]+/) : row?.owners == null ? [] : null;
      if (typeof row?.content !== "string" || !row.content.trim() || !owners || owners.some(owner => typeof owner !== "string") || row.due && iA(row.due) !== row.due || row.department != null && typeof row.department !== "string") throw new Error("第 " + (index + 1) + " 条行动项格式有误，请检查事项、责任人或日期。");
      const names = owners.map(owner => owner.trim()).filter(Boolean).join("、");
      return {
        ...minutesTask(row.content, row.department || "", names, row.due || ""),
        selected: !!names
      };
    })
  };
}
function minutesPreview(value) {
  const h = s.jsx;
  return value.split("\n").map((line, index) => {
    const head = line.match(/^#{1,3}\s+(.*)$/);
    const parts = (head ? head[1] : line).split(/(\*\*[^*]+\*\*)/).map((part, i) => part.startsWith("**") ? h("strong", {
      children: part.slice(2, -2)
    }, i) : part);
    return h(head ? "h4" : "p", {
      children: parts.length === 1 && !parts[0] ? " " : parts
    }, index);
  });
}
