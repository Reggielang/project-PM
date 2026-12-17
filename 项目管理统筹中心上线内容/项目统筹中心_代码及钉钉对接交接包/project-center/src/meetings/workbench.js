// 纪要复核、保存、下推和双入口总览。
function saveMinutesWorkbench(data, payload) {
  const {
    meeting,
    tasks
  } = payload;
  if (typeof meeting?.source !== "string" || !meeting.source.trim() || meeting.source.trim().length > 120) throw new Error("请填写会议来源，最多 120 字。");
  const {
    name,
    date,
    project,
    minutes
  } = meeting;
  const source = meeting.source.trim();
  const kind = zn.includes(source) ? source : Ge;
  if (typeof name !== "string" || !name.trim() || name.trim().length > 120) throw new Error("会议名称必填，最多 120 字。");
  if (!date || iA(date) !== date) throw new Error("请填写有效的会议日期。");
  if (typeof project !== "string" || project.trim().length > 120 || source === Ge && !project.trim()) throw new Error("项目专项会议须填写所属项目，最多 120 字。");
  if (typeof minutes !== "string" || !minutes.trim() || minutes.length > 30000) throw new Error("请填写确认后的纪要正文，最多 30,000 字。");
  if (!Array.isArray(tasks)) throw new Error("待办清单格式不正确。");
  const meetings = data.projectMeetings || [];
  const match = meetings.find(row => (row.source || row.kind || Ge) === source && row.name === name.trim() && row.date === date && row.project === project.trim());
  const saved = {
    id: match?.id || crypto.randomUUID(),
    kind,
    source,
    name: name.trim(),
    date,
    project: project.trim(),
    minutes: minutes.trim(),
    fromWorkbench: true
  };
  const existing = [...data.tasks, ...(data.trash || []).filter(row => row.kind === "tasks").map(row => row.record)].filter(row => row.kind === kind && nl(row) === saved.id);
  const seen = new Set(existing.flatMap(row => [ll(row.content), row.meetingSourceKey]));
  let next = {
    ...data,
    projectMeetings: match ? meetings.map(row => row.id === saved.id ? saved : row) : [...meetings, saved]
  };
  const records = [];
  let skipped = 0;
  for (const [index, row] of tasks.entries()) {
    const owners = typeof row.owners === "string" ? [...new Set(row.owners.split(/[、,，;；\n]+/).map(owner => owner.trim()).filter(Boolean))] : [];
    if (!row.content?.trim() || !owners.length) throw new Error("第 " + (index + 1) + " 条待办须填写事项和责任人。");
    if (row.due && iA(row.due) !== row.due) throw new Error("第 " + (index + 1) + " 条待办的预计完成日期无效。");
    const key = ll(row.content);
    if (seen.has(key)) {
      skipped++;
      continue;
    }
    const change = Bi(next, {
      kind,
      meetingId: saved.id,
      meetingName: saved.name,
      meetingDate: date,
      meetingSourceKey: key,
      content: row.content,
      department: row.department || "",
      owners,
      due: row.due || "",
      dueRaw: row.due || "",
      informationSource: [source, saved.name, date].join(" / ")
    });
    next = change.data;
    records.push(change.record);
    seen.add(key);
  }
  next.meta = {
    ...next.meta,
    revision: (next.meta.revision || 0) + 1
  };
  ya(next);
  return {
    meeting: saved,
    records,
    skipped
  };
}
function MinutesWorkbench({
  initialKind,
  archive,
  onSave,
  onView,
  knownOwners = []
}) {
  const h = s.jsx,
    j = s.jsxs;
  const [mode, setMode] = ue.useState("raw");
  const [fields, setFields] = ue.useState(() => ({
    source: zn.includes(initialKind) ? initialKind : zn[0],
    name: "",
    date: "",
    project: ""
  }));
  const [raw, setRaw] = ue.useState("");
  const [importText, setImportText] = ue.useState("");
  const [draft, setDraft] = ue.useState(null);
  const [notice, setNotice] = ue.useState("");
  const [error, setError] = ue.useState("");
  const [busy, setBusy] = ue.useState(false);
  const setField = (key, value) => setFields(old => ({
    ...old,
    [key]: value
  }));
  const changeTask = (i, key, value) => setDraft(old => ({
    ...old,
    tasks: old.tasks.map((row, n) => n === i ? {
      ...row,
      [key]: value
    } : row)
  }));
  function build() {
    setError("");
    setNotice("");
    try {
      if (mode === "raw") {
        if (!fields.name.trim() || !raw.trim()) throw new Error("请填写会议名称并输入会议内容。");
        const body = minutesOrganize(raw, fields.name.trim(), fields.date);
        setDraft({
          minutes: body,
          tasks: minutesExtract(raw, fields.date, knownOwners)
        });
      } else {
        const result = minutesImport(importText, fields.date, knownOwners);
        setFields(old => ({
          ...old,
          ...Object.fromEntries(Object.entries(result.meeting).filter(([, value]) => value !== undefined))
        }));
        setDraft({
          minutes: result.minutes,
          tasks: result.tasks
        });
      }
    } catch (problem) {
      setError(problem.message);
    }
  }
  async function submit() {
    if (!draft || busy) return;
    setError("");
    setNotice("");
    setBusy(true);
    try {
      const tasks = draft.tasks.filter(row => row.selected);
      const result = await onSave({
        meeting: {
          ...fields,
          minutes: draft.minutes
        },
        tasks
      });
      setNotice("已保存纪要，下推 " + result.records.length + " 条待办" + (result.skipped ? "，已跳过 " + result.skipped + " 条重复事项" : "") + "。");
      setDraft(null);
      setRaw("");
      setImportText("");
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }
  const selectMode = value => {
    setMode(value);
    setNotice("");
    setError("");
  };
  const input = (label, key, type = "text") => j("label", {
    children: [label, h("input", {
      type,
      value: fields[key],
      maxLength: 120,
      onChange: e => setField(key, e.target.value)
    })]
  });
  return j("section", {
    className: "panel minutesWorkbench",
    "aria-labelledby": "minutes-workbench-title",
    children: [j("div", {
      className: "minutesHero",
      children: [j("div", {
        children: [h("h2", {
          id: "minutes-workbench-title",
          children: "会议纪要整理"
        }), h("p", {
          children: "录入会议内容或导入聊天整理结果，复核纪要和行动项后下推。"
        })]
      }), j("div", {
        className: "actions",
        children: [h("button", {
          className: "btn primary",
          type: "button",
          disabled: !!draft || busy,
          onClick: () => selectMode("raw"),
          children: "整理会议内容"
        }), h("button", {
          className: "btn",
          type: "button",
          disabled: !!draft || busy,
          onClick: () => selectMode("import"),
          children: "导入 ChatGPT 整理结果"
        })]
      })]
    }), j("div", {
      className: "minutesBody",
      children: [j("fieldset", {
        disabled: busy,
        className: "minutesFields",
        children: [j("label", {
          children: ["会议来源", h("input", {
            value: fields.source,
            list: "minutes-source-options",
            maxLength: 120,
            placeholder: "输入会议来源，或选择常用来源",
            onChange: e => setField("source", e.target.value)
          }), h("datalist", {
            id: "minutes-source-options",
            children: [...new Set([...zn, ...archive.map(row => row.source).filter(Boolean)])].map(source => h("option", {
              value: source
            }, source))
          })]
        }), input("会议名称", "name"), input("会议日期", "date", "date"), !zn.slice(0, 2).includes(fields.source.trim()) && input(fields.source.trim() === Ge ? "所属项目" : "所属项目（选填）", "project")]
      }), !draft && mode === "raw" && j("div", {
        className: "minutesInput",
        children: [j("label", {
          children: ["会议笔记或转写稿", h("textarea", {
            rows: 8,
            maxLength: 28000,
            value: raw,
            onChange: e => setRaw(e.target.value),
            placeholder: "粘贴会议内容。可在行动项后注明「责任人：张三」。"
          })]
        }), h("p", {
          className: "muted",
          children: "本地按会议纪要 Skill 的结构整理，并提取有依据的跟进信息。请复核事项、责任和时间。"
        })]
      }), !draft && mode === "import" && j("div", {
        className: "minutesInput",
        children: [j("label", {
          children: ["粘贴整理结果", h("textarea", {
            rows: 8,
            value: importText,
            onChange: e => setImportText(e.target.value),
            placeholder: "粘贴 ChatGPT 生成的结构化 JSON 或已整理的纪要正文"
          })]
        }), j("label", {
          children: ["或选择 JSON、Markdown、文本文件", h("input", {
            type: "file",
            accept: ".json,.md,.txt",
            onChange: async e => {
              const file = e.target.files?.[0];
              if (!file) return;
              setError("");
              try {
                if (file.size > 500000) throw new Error("导入文件请控制在 500 KB 以内。");
                setImportText(await file.text());
              } catch (problem) {
                setError(problem.message);
              } finally {
                e.target.value = "";
              }
            }
          })]
        }), j("details", {
          children: [h("summary", {
            children: "查看发给 ChatGPT 的导入格式要求"
          }), h("textarea", {
            readOnly: true,
            rows: 4,
            value: MinutesJSONHint,
            "aria-label": "ChatGPT 导入格式要求",
            onFocus: e => e.target.select()
          })]
        })]
      }), !draft && h("button", {
        className: "btn primary",
        type: "button",
        onClick: build,
        children: mode === "raw" ? "生成纪要草稿" : "载入整理结果"
      }), draft && j("div", {
        className: "minutesReview",
        children: [j("div", {
          className: "minutesEditor",
          children: [j("label", {
            children: ["纪要正文（可修改）", h("textarea", {
              rows: 14,
              maxLength: 30000,
              disabled: busy,
              value: draft.minutes,
              onChange: e => setDraft({
                ...draft,
                minutes: e.target.value
              })
            })]
          }), j("section", {
            className: "minutesPreview",
            "aria-label": "纪要格式预览",
            children: [h("h3", {
              children: "纪要预览"
            }), ...minutesPreview(draft.minutes)]
          })]
        }), h("h3", {
          children: "确认跟进事项"
        }), h("p", {
          className: "muted",
          children: "请核对自动提取的跟进事项。原文未明确的信息会标为待确认，补齐责任人并勾选后即可下推。"
        }), !draft.tasks.length && h("p", {
          className: "notice",
          children: "暂未识别到明确的跟进动作。可修改纪要后重新提取，或手动新增事项。"
        }), h("div", {
          className: "minutesRows",
          children: draft.tasks.map((row, i) => j("fieldset", {
            disabled: busy,
            className: "minutesTask",
            children: [j("label", {
              className: "minutesPick",
              children: [h("input", {
                type: "checkbox",
                checked: row.selected,
                onChange: e => changeTask(i, "selected", e.target.checked)
              }), "下推此项"]
            }), j("label", {
              className: "minutesContent",
              children: ["事项", h("textarea", {
                rows: 2,
                value: row.content,
                onChange: e => changeTask(i, "content", e.target.value)
              })]
            }), ...[["department", "责任部门", "text"], ["owners", "责任人", "text"], ["due", "预计完成时间", "date"]].map(([key, title, type]) => j("label", {
              children: [title, h("input", {
                type,
                value: row[key],
                placeholder: type === "text" ? "待确认" : undefined,
                onChange: e => changeTask(i, key, e.target.value)
              }), key === "due" && !row.due && h("small", {
                className: "muted",
                children: row.dueHint ? "原文：" + row.dueHint : "待确认"
              })]
            }, key))]
          }, i))
        }), j("div", {
          className: "actions minutesFooter",
          children: [h("button", {
            type: "button",
            className: "btn",
            disabled: busy,
            onClick: () => {
              setDraft(old => {
                const known = new Set(old.tasks.map(row => ll(row.content.replace(/[。；;]+$/, ""))));
                return {
                  ...old,
                  tasks: [...old.tasks, ...minutesExtract(old.minutes, fields.date, knownOwners).filter(row => ![...known].some(key => key === row.key || row.key.endsWith("。" + key)))]
                };
              });
            },
            children: "从纪要补提取"
          }), h("button", {
            type: "button",
            className: "btn",
            disabled: busy,
            onClick: () => setDraft(old => ({
              ...old,
              tasks: [...old.tasks, {
                ...minutesTask(),
                selected: false
              }]
            })),
            children: "手动新增事项"
          }), h("button", {
            type: "button",
            className: "btn",
            disabled: busy,
            onClick: () => setDraft(null),
            children: "返回输入"
          }), h("button", {
            type: "button",
            className: "btn primary",
            disabled: busy,
            onClick: submit,
            children: busy ? "正在保存…" : draft.tasks.some(row => row.selected) ? "确认纪要并下推 " + draft.tasks.filter(row => row.selected).length + " 条" : "确认并仅保存纪要"
          })]
        })]
      }), error && h("p", {
        className: "notice warn",
        role: "alert",
        children: error
      }), notice && h("p", {
        className: "notice",
        role: "status",
        children: notice
      }), archive.length > 0 && j("details", {
        className: "minutesSaved",
        children: [h("summary", {
          children: "已确认纪要（" + archive.length + "）"
        }), ...[...archive].sort((a, b) => b.date.localeCompare(a.date)).map(record => j("details", {
          children: [h("summary", {
            children: [record.date, record.source || record.kind, record.name].join(" · ")
          }), h("div", {
            className: "minutesPreview",
            children: minutesPreview(record.minutes)
          }), h("button", {
            type: "button",
            className: "btn small",
            onClick: () => onView(record),
            children: "查看对应跟进事项"
          })]
        }, record.id))]
      })]
    })]
  });
}
function MeetingHub({
  meetings,
  tasks,
  asOf,
  onOpen
}) {
  const h = s.jsx,
    j = s.jsxs;
  const meetingTasks = tasks.filter(task => task.kind !== "日常事项");
  const unfinished = meetingTasks.filter(task => !["已完成", "已关闭"].includes(task.state)).length;
  const overdue = meetingTasks.filter(task => Va(task, asOf) === "已延期").length;
  const options = [{
    key: "minutes",
    title: "会议纪要整理",
    icon: ql,
    description: "录入会议内容或导入 ChatGPT 整理结果，复核纪要与行动项后下推。",
    metrics: [["已确认纪要", meetings.filter(record => record.fromWorkbench).length]],
    action: "进入纪要整理"
  }, {
    key: "followup",
    title: "会议事项跟进",
    icon: Su,
    description: "查看研发月例会、生产月例会及项目专项会议事项，跟进责任人反馈和完成情况。",
    metrics: [["会议事项", meetingTasks.length], ["未完成", unfinished], ["已延期", overdue]],
    action: "进入事项跟进"
  }];
  return h("section", {
    className: "meetingHub",
    "aria-label": "会议事项功能入口",
    children: options.map(option => j("button", {
      type: "button",
      className: "meetingHubCard " + option.key,
      onClick: () => onOpen(option.key),
      "aria-label": option.title,
      children: [h("span", {
        className: "meetingHubIcon",
        "aria-hidden": "true",
        children: h(option.icon, {
          size: 23,
          strokeWidth: 1.7
        })
      }), h("span", {
        className: "meetingHubTitle",
        children: option.title
      }), h("span", {
        className: "meetingHubDescription",
        children: option.description
      }), h("span", {
        className: "meetingHubMetrics",
        children: option.metrics.map(([label, value]) => j("span", {
          children: [h("strong", {
            children: value
          }), h("span", {
            children: label
          })]
        }, label))
      }), j("span", {
        className: "meetingHubAction",
        children: [option.action, h(Ta, {
          size: 16,
          "aria-hidden": "true"
        })]
      })]
    }, option.key))
  });
}
