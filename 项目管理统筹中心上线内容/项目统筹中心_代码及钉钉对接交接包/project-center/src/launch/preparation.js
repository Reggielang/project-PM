// 上市筹备字段、筛选、颜色、编辑和工作簿。
function launchGreenStyles(entries) {
  const xml = Pu(entries["xl/styles.xml"] || new Uint8Array());
  const theme = Pu(entries["xl/theme/theme1.xml"] || new Uint8Array());
  const colors = Ua(theme, "clrScheme")[0]?.body || "";
  const themeKeys = ["lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"];
  const greenIndexes = new Map([[3, "00FF00"], [11, "00FF00"], [17, "008000"], [42, "CCFFCC"], [50, "99CC00"], [57, "339966"], [58, "003300"]]);
  const indexed = Ua(Ua(xml, "indexedColors")[0]?.body || "", "rgbColor");
  const fills = Ua(Ua(xml, "fills")[0]?.body || "", "fill").map(fill => {
    const pattern = Ua(fill.body, "patternFill")[0];
    if (pattern?.a.patternType !== "solid") return false;
    const color = Ua(pattern.body, "fgColor")[0]?.a || {};
    const themeKey = themeKeys[Number(color.theme)];
    const themeColor = themeKey ? Ua(colors, themeKey)[0]?.body || "" : "";
    const hex = color.rgb || indexed[Number(color.indexed)]?.a.rgb || greenIndexes.get(Number(color.indexed)) || Ua(themeColor, "srgbClr")[0]?.a.val || Ua(themeColor, "sysClr")[0]?.a.lastClr || "";
    if (!/^(?:[\da-f]{2})?[\da-f]{6}$/i.test(hex)) return false;
    const [red, green, blue] = hex.slice(-6).match(/../g).map(value => parseInt(value, 16));
    return green >= 42 && green > red + 14 && green > blue + 12;
  });
  const numFmts = new Map(Ua(Ua(xml, "numFmts")[0]?.body || "", "numFmt").map(fmt => [+fmt.a.numFmtId, (fmt.a.formatCode || "").replace(/"[^"]*"|\\.|\[[^\]]*\]/g, "")]));
  return Ua(Ua(xml, "cellXfs")[0]?.body || "", "xf").map(style => ({
    green: fills[Number(style.a.fillId)] || false,
    date: [14, 15, 16, 17, 22, 27, 28, 29, 30, 31, 34, 35, 36, 50, 51, 52, 53, 54, 55, 56, 57, 58].includes(+style.a.numFmtId) || /[yd]|m{3,}/i.test(numFmts.get(+style.a.numFmtId) || "")
  }));
}
function launchReadWorkbook(bytes) {
  const book = mr(bytes);
  const style = launchGreenStyles(book.entries);
  return book.sheets.filter(sheet => sheet.rows.some(row => row.values.some(value => Bt(value)))).map(sheet => {
    const tags = new Map(Ua(sheet.xml, "row").flatMap(row => Ua(row.body, "c").map(cell => [cell.a.r, style[Number(cell.a.s || 0)]])));
    const expanded = Hu(sheet);
    const anchors = new Map();
    for (const range of sheet.merges.map(B2)) {
      if ((range.last - range.first + 1) * (range.right - range.left + 1) > 10000) continue;
      for (let row = range.first; row <= range.last; row++) {
        for (let col = range.left; col <= range.right; col++) anchors.set(Pn(col + 1) + row, range.anchor);
      }
    }
    return {
      name: sheet.name,
      rows: sheet.rows.map(row => ({
        number: row.row,
        cells: row.values.map((value, col) => {
          const ref = Pn(col + 1) + row.row;
          const fmt = tags.get(ref);
          const text = fmt?.date && typeof value === "number" ? Nl(value, book.date1904) || Bt(value) : Bt(value);
          return {
            text: text.replace(/\r\n?/g, "\n"),
            green: fmt?.green || tags.get(anchors.get(ref))?.green || false,
            anchor: anchors.get(ref) || ref
          };
        })
      })),
      expanded,
      anchors,
      conditional: Ua(sheet.xml, "conditionalFormatting").length > 0
    };
  }).map(launchWithExtraColumns);
}
function launchFieldRank(label) {
  label = Hn(label).replace(/\*/g, "");
  if (/^(项目|产品|品种)(编号|编码|代码)$/.test(label)) return 4;
  if (/^(项目|产品|品种)(名称|名)$/.test(label)) return 3;
  if (/^(项目|产品|品种|药品名称|项目代号)$/.test(label)) return 2;
  return 0;
}
function launchHeader(sheet) {
  const candidates = sheet.rows.filter(row => row.cells.filter(cell => cell?.text).length > 1).slice(0, 50);
  return candidates.find(row => row.cells.some(cell => launchFieldRank(cell?.text)))?.number || candidates[0]?.number || sheet.rows[0]?.number || 1;
}
const launchPreparationLabel = "是否启动上市筹备";
function launchWithExtraColumns(sheet) {
  const headerNumber = launchHeader(sheet);
  const header = sheet.rows.find(row => row.number === headerNumber);
  if (!header) return sheet;
  const cells = header.cells.slice();
  let next = sheet.rows.reduce((width, row) => Math.max(width, row.cells.length), 0);
  // Keep original addresses and allocate sales forecasts before any newer fields.
  const extraColumns = {};
  for (const [key, label] of [["salesColumn", "销售预测"], ["preparationColumn", launchPreparationLabel]]) {
    if (cells.some(cell => Hn(cell?.text) === label)) continue;
    extraColumns[key] = next;
    cells[next] = {
      text: label,
      green: false,
      anchor: Pn(next + 1) + headerNumber
    };
    next++;
  }
  return {
    ...sheet,
    ...extraColumns,
    rows: sheet.rows.map(row => row === header ? {
      ...row,
      cells
    } : row)
  };
}
function launchSheetView(sheet, headerNumber, requestedColumn) {
  const header = sheet.rows.find(row => row.number === headerNumber);
  const rows = sheet.rows.filter(row => row.number > headerNumber && (row.sourceRecord || row.cells.some(cell => cell?.text)));
  const used = new Set();
  for (const row of [header, ...rows]) {
    row?.cells.forEach((cell, col) => {
      if (cell.text || cell.green) used.add(col);
    });
  }
  const columns = [...used].sort((a, b) => a - b).map(index => ({
    index,
    label: header?.cells[index]?.text || Pn(index + 1) + " 列"
  }));
  if (sheet.salesColumn !== undefined) {
    const sales = columns.findIndex(col => col.index === sheet.salesColumn);
    const market = columns.findIndex(col => launchIsMarketColumn(col.label));
    if (sales > market + 1 && market >= 0) columns.splice(market + 1, 0, columns.splice(sales, 1)[0]);
  }
  if (sheet.preparationColumn !== undefined) {
    const preparation = columns.findIndex(col => col.index === sheet.preparationColumn);
    const market = columns.findIndex(col => launchIsMarketColumn(col.label));
    if (preparation > market && market >= 0) columns.splice(market, 0, columns.splice(preparation, 1)[0]);
  }
  const grouping = columns.some(col => col.index === requestedColumn) ? requestedColumn : requestedColumn === -1 ? -1 : [...columns].sort((a, b) => launchFieldRank(b.label) - launchFieldRank(a.label)).find(col => launchFieldRank(col.label))?.index ?? -1;
  const expanded = new Map(sheet.expanded.map(row => [row.row, row.values]));
  const projects = new Map();
  for (const row of rows) {
    const label = grouping < 0 ? "整张清单" : Bt(expanded.get(row.number)?.[grouping]) || "未填写项目";
    if (!projects.has(label)) projects.set(label, []);
    projects.get(label).push(row);
  }
  return {
    columns,
    grouping,
    projects,
    rows
  };
}
function launchMarks(rows) {
  return new Set(rows.flatMap(row => row.cells.flatMap(cell => cell?.green && cell.text ? [cell.anchor] : []))).size;
}
const launchFillOptions = [["white", "白色"], ["gray", "灰色"], ["none", "无填充"], ["green", "绿色"], ["yellow", "黄色"], ["red", "红色"], ["blue", "蓝色"], ["purple", "紫色"], ["original", "恢复初始填充"]];
function launchIsMarketColumn(label) {
  return /^是否(?:已)?上市$/.test(Hn(label).replace(/\*$/, ""));
}
function launchIsPreparationColumn(label) {
  return Hn(label).replace(/\*$/, "") === launchPreparationLabel;
}
function launchIsListed(row) {
  return /^(是|已上市|yes|true|1)$/i.test(row.cells[row.marketColumn]?.text || "");
}
function launchApplyEdits(sheet, entries, header) {
  if (!sheet) return null;
  const marketColumn = sheet.rows.find(row => row.number === header)?.cells.findIndex(cell => launchIsMarketColumn(cell?.text)) ?? -1;
  const knownRows = sheet.rows.filter(row => row.number > header && row.cells.some(cell => cell?.text));
  const read = (row, col) => Object.hasOwn(entries, Pn(col + 1) + row) ? entries[Pn(col + 1) + row] : null;
  const widest = knownRows.reduce((count, row) => Math.max(count, row.cells.length), Math.max(sheet.salesColumn ?? -1, sheet.preparationColumn ?? -1) + 1);
  return {
    ...sheet,
    rows: sheet.rows.map(row => row.number <= header || !row.cells.some(cell => cell?.text) ? row : {
      ...row,
      marketColumn,
      sourceRecord: true,
      cells: Array.from({
        length: widest
      }, (_, col) => {
        const ref = Pn(col + 1) + row.number;
        const raw = row.cells[col] || {
          text: "",
          green: false,
          anchor: sheet.anchors?.get(ref) || ref
        };
        const patch = read(row.number, col);
        const fill = patch?.fill || "original";
        return {
          ...raw,
          text: patch?.text ?? raw.text,
          green: fill === "original" ? raw.green : fill === "green",
          fill
        };
      })
    }),
    expanded: sheet.expanded.map(row => row.row <= header ? row : {
      ...row,
      values: Array.from({
        length: widest
      }, (_, col) => {
        const ref = Pn(col + 1) + row.row;
        const anchor = sheet.anchors?.get(ref);
        const anchorEdit = anchor && Object.hasOwn(entries, anchor) ? entries[anchor] : null;
        return read(row.row, col)?.text ?? anchorEdit?.text ?? row.values[col];
      })
    })
  };
}
function launchTimeBucket(value) {
  const text = (value || "").trim();
  if (/^(?:[-—–/／]+|暂无|待定|未填写|N\/?A)?$/i.test(text)) return "未填写";
  const year = text.match(/^((?:19|20)\d{2})(?:$|[年./\s-])/);
  return year ? year[1] + " 年" : text;
}
function LaunchPreparation({
  book,
  onReplace,
  edits,
  onEdit
}) {
  const [sheets, setSheets] = ue.useState([]);
  const [sheetName, setSheetName] = ue.useState("");
  const [launchTime, setLaunchTime] = ue.useState("");
  const [launchType, setLaunchType] = ue.useState("");
  const [query, setQuery] = ue.useState("");
  const [busy, setBusy] = ue.useState(false);
  const [error, setError] = ue.useState("");
  const [editor, setEditor] = ue.useState(null);
  const [saving, setSaving] = ue.useState(false);
  ue.useEffect(() => {
    try {
      setSheets(book?.base64 ? launchReadWorkbook(Ba(book.base64)) : []);
      setError("");
    } catch (problem) {
      setError(problem.message);
      setSheets([]);
    }
  }, [book?.base64]);
  const upload = async event => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || busy || saving) return;
    setBusy(true);
    setError("");
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      const hasEdits = Object.values(edits || {}).some(sheetEdits => Object.keys(sheetEdits).length > 0);
      if (hasEdits && Hi(bytes) !== book?.base64 && !window.confirm("更换清单会清除旧清单在本系统中的单元格修改。确定更换吗？")) return;
      await onReplace(file.name, bytes);
      setEditor(null);
      setQuery("");
      setSheetName("");
      setLaunchTime("");
      setLaunchType("");
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  };
  const h = s.jsx,
    j = s.jsxs;
  const sheet = sheets.find(item => item.name === sheetName) || sheets[0];
  const header = sheet && launchHeader(sheet);
  const activeEdits = sheet && edits && Object.hasOwn(edits, sheet.name) ? edits[sheet.name] : null;
  const view = ue.useMemo(() => sheet && launchSheetView(launchApplyEdits(sheet, activeEdits || {}, header), header, undefined), [sheet, header, activeEdits]);
  function selectSheet(name) {
    setSheetName(name);
    setEditor(null);
    setQuery("");
    setLaunchTime("");
    setLaunchType("");
  }
  const rows = view?.rows || [];
  const timeColumn = view?.columns.find(col => /^(?:实际)?上市(?:时间|日期|年份)$/.test(Hn(col.label)))?.index;
  const typeColumn = view?.columns.find(col => /^(?:产品|项目)?(?:类别|类型)$/.test(Hn(col.label)))?.index;
  const periods = new Map();
  const types = new Map();
  if (launchTime) periods.set(launchTime, 0);
  if (launchType) types.set(launchType, 0);
  let periodOptionsTotal = 0,
    typeOptionsTotal = 0;
  const keyword = query.trim().toLowerCase();
  const visibleRows = rows.filter(row => {
    const period = launchTimeBucket(row.cells[timeColumn]?.text);
    const type = row.cells[typeColumn]?.text.trim() || "未填写";
    const matchesTime = timeColumn === undefined || !launchTime || period === launchTime;
    const matchesType = typeColumn === undefined || !launchType || type === launchType;
    if (timeColumn !== undefined) {
      periods.set(period, (periods.get(period) || 0) + Number(matchesType));
      periodOptionsTotal += Number(matchesType);
    }
    if (typeColumn !== undefined) {
      types.set(type, (types.get(type) || 0) + Number(matchesTime));
      typeOptionsTotal += Number(matchesTime);
    }
    return matchesTime && matchesType && (!keyword || row.cells.some(cell => cell?.text.toLowerCase().includes(keyword)));
  });
  const sortedPeriods = [...periods].sort(([a], [b]) => a === "未填写" ? 1 : b === "未填写" ? -1 : b.localeCompare(a, "zh-CN", {
    numeric: true
  }));
  const sortedTypes = [...types].sort(([a], [b]) => a === "未填写" ? 1 : b === "未填写" ? -1 : a.localeCompare(b, "zh-CN", {
    numeric: true
  }));
  const launchWidths = (view?.columns || []).map(({
    label
  }) => {
    if (/序列|序号/.test(label)) return 56;
    if (/物料|备注|反馈|销售预测/.test(label)) return 206;
    if (/产品名称/.test(label)) return 180;
    if (/类别|类型/.test(label)) return 70;
    if (/是否启动/.test(label)) return 150;
    return 112;
  });
  const cellProps = (row, col) => {
    const cell = row.cells[col.index];
    const listed = launchIsListed(row);
    const className = listed || cell?.green ? "launchCompleted" : cell?.fill && !["original", "none"].includes(cell.fill) ? "launchFill-" + cell.fill : undefined;
    return {
      className,
      title: listed ? "是否上市为是 · 自动整行标绿" : cell?.green ? "绿色填充 · 已完成" : undefined
    };
  };
  async function saveCell(row, col, patch) {
    if (!onEdit || saving) return;
    setSaving(true);
    setError("");
    try {
      await onEdit({
        sheet: sheet.name,
        header,
        row: row.number,
        col: col.index,
        ...patch
      });
      setEditor(null);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setSaving(false);
    }
  }
  const cellNode = (row, col) => {
    const cell = row.cells[col.index];
    const market = launchIsMarketColumn(col.label);
    const binary = market || launchIsPreparationColumn(col.label);
    const props = cellProps(row, col);
    const editing = editor?.row === row.number && editor.col === col.index && editor.sheet === sheet?.name;
    const openEditor = () => setEditor({
      sheet: sheet.name,
      row: row.number,
      col: col.index,
      text: cell?.text || "",
      fill: cell?.fill || "original"
    });
    const current = market && launchIsListed(row) ? "是" : cell?.text || "";
    const valueSelect = binary && onEdit && h("select", {
      className: "launchListingSelect",
      disabled: saving,
      value: current,
      "aria-label": "第 " + row.number + " 行" + col.label,
      onChange: e => {
        void saveCell(row, col, {
          text: e.target.value
        });
      },
      children: [h("option", {
        value: "",
        children: "未填写"
      }), h("option", {
        value: "是",
        children: "是"
      }), h("option", {
        value: "否",
        children: "否"
      }), current && !["是", "否"].includes(current) && h("option", {
        value: current,
        children: current
      })]
    });
    if (editing && onEdit) return j("td", {
      ...props,
      children: [valueSelect, j("form", {
        className: "launchCellEditor",
        onSubmit: e => {
          e.preventDefault();
          void saveCell(row, col, binary ? {
            fill: editor.fill
          } : {
            text: editor.text,
            fill: editor.fill
          });
        },
        children: [!binary && h("textarea", {
          autoFocus: true,
          disabled: saving,
          rows: /物料|备注|反馈|销售预测/.test(col.label) ? 4 : 2,
          value: editor.text,
          "aria-label": "编辑 " + col.label,
          onChange: e => setEditor({
            ...editor,
            text: e.target.value
          })
        }), j("label", {
          children: ["填充颜色", h("select", {
            value: editor.fill,
            disabled: saving,
            autoFocus: binary,
            onChange: e => setEditor({
              ...editor,
              fill: e.target.value
            }),
            children: launchFillOptions.map(([value, label]) => h("option", {
              value,
              children: label
            }, value))
          })]
        }), j("div", {
          className: "launchEditActions",
          children: [h("button", {
            type: "submit",
            className: "btn primary small",
            disabled: saving,
            children: saving ? "保存中…" : "保存"
          }), h("button", {
            type: "button",
            className: "btn small",
            disabled: saving,
            onClick: () => setEditor(null),
            children: "取消"
          })]
        })]
      })]
    }, col.index);
    return j("td", {
      ...props,
      children: [valueSelect || (onEdit ? h("button", {
        type: "button",
        className: "launchEditValue",
        disabled: saving,
        "aria-label": "编辑第 " + row.number + " 行 " + col.label,
        onClick: openEditor,
        children: cell?.text || "点击填写"
      }) : cell?.text || "—"), binary && onEdit && h("button", {
        type: "button",
        className: "launchFillButton",
        disabled: saving,
        "aria-label": "设置第 " + row.number + " 行" + col.label + "的颜色",
        onClick: openEditor,
        children: "填充"
      })]
    }, col.index);
  };
  return j("section", {
    className: "panel launchPanel",
    "aria-label": "国内上市筹备",
    children: [j("div", {
      className: "panelhead launchHeading",
      children: [h("h2", {
        children: "国内上市筹备清单"
      }), j("label", {
        className: "btn primary launchImport",
        children: [busy ? "正在导入…" : book ? "更新清单" : "导入 Excel", h("input", {
          type: "file",
          accept: ".xlsx",
          onChange: upload,
          disabled: busy || saving,
          "aria-label": book ? "更新上市筹备清单" : "导入上市筹备清单"
        })]
      })]
    }), error && h("p", {
      className: "launchError",
      role: "alert",
      children: error
    }), !sheet ? h("p", {
      className: "launchEmpty",
      children: "暂无清单。请导入可读取的 .xlsx 文件。原表绿色填充会作为完成标记显示。"
    }) : j(s.Fragment, {
      children: [sheets.length > 1 && h("div", {
        className: "tabs launchTabs",
        "aria-label": "工作表",
        children: sheets.map(item => h("button", {
          type: "button",
          className: "tab" + (item === sheet ? " active" : ""),
          onClick: () => selectSheet(item.name),
          children: item.name
        }, item.name))
      }), j("div", {
        className: "toolbar civilToolbar launchToolbar",
        children: [timeColumn !== undefined && j("label", {
          children: ["上市时间 ", h("select", {
            value: launchTime,
            "aria-label": "按上市时间筛选",
            disabled: saving,
            onChange: event => {
              setLaunchTime(event.target.value);
              setEditor(null);
            },
            children: [h("option", {
              value: "",
              children: "全部上市时间（" + periodOptionsTotal + " 条）"
            }), ...sortedPeriods.map(([period, count]) => h("option", {
              value: period,
              children: period + "（" + count + " 条）"
            }, period))]
          })]
        }), typeColumn !== undefined && j("label", {
          children: ["类别 ", h("select", {
            value: launchType,
            "aria-label": "按类别筛选",
            disabled: saving,
            onChange: event => {
              setLaunchType(event.target.value);
              setEditor(null);
            },
            children: [h("option", {
              value: "",
              children: "全部类别（" + typeOptionsTotal + " 条）"
            }), ...sortedTypes.map(([type, count]) => h("option", {
              value: type,
              children: type + "（" + count + " 条）"
            }, type))]
          })]
        }), h("input", {
          type: "search",
          value: query,
          onChange: event => setQuery(event.target.value),
          placeholder: "搜索项目代码、产品、物料或备注",
          "aria-label": "搜索上市筹备清单"
        }), h("span", {
          className: "launchLegend",
          children: "绿色填充 · 已完成"
        })]
      }), sheet.conditional && h("p", {
        className: "launchNote",
        children: "本表包含条件格式。页面以单元格实际填充色为准，依赖条件格式的颜色可先在 Excel 固化后再导入。"
      }), h("p", {
        className: "tablefoot launchSummary",
        role: "status",
        children: "显示 " + visibleRows.length + " / " + rows.length + " 条产品记录"
      }), visibleRows.length ? h("div", {
        className: "tablewrap launchTableWrap",
        children: j("table", {
          className: "dataTable launchTable launchFullTable",
          style: {
            minWidth: launchWidths.reduce((total, width) => total + width, 0)
          },
          children: [h("colgroup", {
            children: launchWidths.map((width, index) => h("col", {
              style: {
                width
              }
            }, index))
          }), h("thead", {
            children: j("tr", {
              children: view.columns.map(col => h("th", {
                scope: "col",
                className: /物料|备注|反馈|销售预测/.test(col.label) ? "launchWideColumn" : undefined,
                children: col.label
              }, col.index))
            })
          }), h("tbody", {
            children: visibleRows.map(row => j("tr", {
              children: view.columns.map(col => cellNode(row, col))
            }, row.number))
          })]
        })
      }) : h("p", {
        className: "launchEmpty",
        children: "没有符合当前筛选条件的产品记录。"
      })]
    })]
  });
}
