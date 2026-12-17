// 表头多列筛选。
const TaskColumnFilters = [{
  key: "source",
  label: "来源",
  choices: true,
  values: (t, c) => [t.kind, t.informationSource, c.meeting(t)?.source, c.meeting(t)?.project, t.meetingName, t.meetingDate, [t.year, t.month].filter(Boolean).join(" / ")]
}, {
  key: "priority",
  label: "重要级别",
  choices: true,
  values: t => [t.priority],
  emptyLabel: "未标记"
}, {
  key: "content",
  label: "事项",
  values: t => [t.content, t.title, t.number != null ? "#" + t.number : "", t.starred ? "已标星" : ""]
}, {
  key: "department",
  label: "责任部门",
  choices: true,
  values: t => [t.department]
}, {
  key: "owners",
  label: "责任人",
  choices: true,
  values: t => t.owners || []
}, {
  key: "date",
  label: "预计完成",
  values: t => [t.forecast || t.due || t.dueRaw, t.forecast && t.dueRaw]
}, {
  key: "status",
  label: "状态 / 进度",
  choices: true,
  values: (t, c) => [Va(t, c.asOf), t.progress != null ? t.progress + "%" : "", t.progress == null ? "未填进度" : ""]
}, {
  key: "feedback",
  label: "最新反馈",
  values: t => [t.update, t.feedbackBy, t.feedbackAt && bi(t.feedbackAt)]
}, {
  key: "history",
  label: "更新历史",
  values: t => [...(t.progressHistory || []).flatMap(h => [h.label, h.at && bi(h.at), h.before?.text, h.after?.text]), ...(t.history || []).flatMap(h => [h.label, h.content])]
}, {
  key: "assessment",
  label: "是否纳入绩效考核",
  choices: true,
  values: t => [t.assessment],
  emptyLabel: "未标记"
}, {
  key: "actions",
  label: "操作",
  choices: true,
  values: (_, c) => c.admin ? ["详情", "删除"] : ["详情"]
}];
function taskColumnValues(column, task, context) {
  return column.values(task, context).filter(value => value != null && value !== false && String(value).trim()).map(String);
}
function taskMatchesColumns(task, filters, context) {
  return TaskColumnFilters.every(column => {
    const filter = filters[column.key];
    if (!filter) return true;
    const values = taskColumnValues(column, task, context);
    if (filter.mode === "blank") return !values.length;
    if (filter.mode === "present") return !!values.length;
    if (filter.mode === "equals") return values.some(value => U2(value).trim() === U2(filter.value).trim());
    return Mn(filter.value, values.length ? values : [column.emptyLabel || ""]);
  });
}
function TaskColumnFilterPanel({
  column,
  rows,
  context,
  filter,
  onApply,
  onClose
}) {
  const h = s.jsx,
    j = s.jsxs;
  const [mode, setMode] = ue.useState(filter?.mode || "contains");
  const [value, setValue] = ue.useState(filter?.value || "");
  const input = ue.useRef(null);
  ue.useEffect(() => input.current?.focus(), []);
  const choices = column.choices ? [...new Set(rows.flatMap(row => taskColumnValues(column, row, context)))].sort((a, b) => a.localeCompare(b, "zh-CN", {
    numeric: true
  })) : null;
  const needsValue = mode === "contains" || mode === "equals";
  return j("form", {
    className: "toolbar taskColumnFilterPanel",
    "aria-label": "筛选" + column.label,
    onKeyDown: event => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    },
    onSubmit: event => {
      event.preventDefault();
      const val = value.trim();
      onApply(needsValue && !val ? undefined : {
        mode,
        value: needsValue ? val : ""
      });
    },
    children: [h("strong", {
      children: "筛选：" + column.label
    }), j("select", {
      "aria-label": "筛选条件",
      value: mode,
      onChange: event => {
        setMode(event.target.value);
        setValue("");
      },
      children: [h("option", {
        value: "contains",
        children: "包含关键词"
      }), h("option", {
        value: "equals",
        children: "等于"
      }), h("option", {
        value: "blank",
        children: column.emptyLabel || "为空"
      }), h("option", {
        value: "present",
        children: "非空"
      })]
    }), needsValue && (choices?.length && mode === "equals" ? j("select", {
      ref: input,
      "aria-label": "筛选值",
      value,
      onChange: event => setValue(event.target.value),
      children: [h("option", {
        value: "",
        children: "选择值"
      }), value && !choices.includes(value) && h("option", {
        value,
        children: value
      }), ...choices.map(choice => h("option", {
        value: choice,
        children: choice
      }, choice))]
    }) : h("input", {
      ref: input,
      "aria-label": "筛选值",
      type: "search",
      value,
      onChange: event => setValue(event.target.value),
      placeholder: "输入" + column.label + "关键词"
    })), h("button", {
      type: "submit",
      className: "btn small primary",
      children: "应用筛选"
    }), filter && h("button", {
      type: "button",
      className: "btn small",
      onClick: () => onApply(undefined),
      children: "清除本列"
    }), h("button", {
      type: "button",
      className: "btn small",
      onClick: onClose,
      children: "关闭"
    })]
  });
}
