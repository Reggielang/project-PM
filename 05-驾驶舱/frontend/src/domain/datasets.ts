// 业务字段与标准导入导出列序承接原登记表；权限和可写范围仍由服务端下发。
export interface DatasetColumn { field: string; title: string }
export interface DatasetDefinition { title: string; columns: DatasetColumn[] }

export const staffDatasets: Record<string, DatasetDefinition> = {
  staff_efficiency_depts: { title: '人效比科室承接情况', columns: [{ field: 'capacityNote', title: '目前可承接新项目情况' }] },
  staff_efficiency_projects: { title: '人效比项目明细', columns: [
    { field: 'sourceStage', title: '项目阶段' }, { field: 'stageFactor', title: '阶段系数' },
    { field: 'difficultyFactor', title: '项目难度系数' }, { field: 'workloadFactor', title: '项目工作量系数' },
    { field: 'formulationPeople', title: '项目人员（制剂/合成/纯化）' }, { field: 'qualityPeople', title: '项目人员（质量）' },
    { field: 'projectTotal', title: '项目总人数' }, { field: 'remark', title: '备注' },
  ] },
};

export const datasets: Record<string, DatasetDefinition> = {
  "projects": {
    "title": "项目主数据底单",
    "columns": [
      {
        "field": "code",
        "title": "项目代码"
      },
      {
        "field": "name",
        "title": "项目名称"
      },
      {
        "field": "big",
        "title": "项目大类"
      },
      {
        "field": "sub",
        "title": "项目子类"
      },
      {
        "field": "dept",
        "title": "牵头科室"
      },
      {
        "field": "owner",
        "title": "负责人"
      },
      {
        "field": "pw",
        "title": "绩效满分(年度目标分)"
      },
      {
        "field": "totB",
        "title": "立项总预算(万元)"
      },
      {
        "field": "totS",
        "title": "项目累计支出(万元)"
      },
      {
        "field": "yrB",
        "title": "年度预算(万元)"
      },
      {
        "field": "yrS",
        "title": "年度支出(万元)"
      },
      {
        "field": "tech",
        "title": "工艺人员"
      },
      {
        "field": "qa",
        "title": "质量人员"
      },
      {
        "field": "pharm",
        "title": "药理人员"
      },
      {
        "field": "stage",
        "title": "项目阶段"
      },
      {
        "field": "mkt",
        "title": "申报市场(推断)"
      },
      {
        "field": "spec",
        "title": "规格(推断)"
      },
      {
        "field": "start",
        "title": "项目启动时间"
      },
      {
        "field": "dur",
        "title": "立项总工期(月)"
      },
      {
        "field": "batch",
        "title": "批量"
      },
      {
        "field": "shop",
        "title": "生产车间"
      },
      {
        "field": "prio",
        "title": "优先度排序"
      },
      {
        "field": "prioCat",
        "title": "排序类别"
      }
    ]
  },
  "goals": {
    "title": "年度目标明细底单",
    "columns": [
      {
        "field": "code",
        "title": "项目代码"
      },
      {
        "field": "name",
        "title": "项目名称"
      },
      {
        "field": "big",
        "title": "项目大类"
      },
      {
        "field": "sub",
        "title": "项目子类"
      },
      {
        "field": "goal",
        "title": "年度目标"
      },
      {
        "field": "planFirst",
        "title": "计划完成(最早)"
      },
      {
        "field": "planLast",
        "title": "计划完成(最晚)"
      },
      {
        "field": "fin",
        "title": "实际完成"
      },
      {
        "field": "ontime",
        "title": "是否按期完成"
      },
      {
        "field": "status",
        "title": "状态"
      },
      {
        "field": "inKpi",
        "title": "是否纳入年度KPI"
      },
      {
        "field": "group",
        "title": "KPI分组"
      },
      {
        "field": "dept",
        "title": "牵头科室"
      },
      {
        "field": "owner",
        "title": "责任人"
      }
    ]
  },
  "tasks": {
    "title": "进度计划底单",
    "columns": [
      {
        "field": "code",
        "title": "项目代码"
      },
      {
        "field": "ms",
        "title": "里程碑(1-6)"
      },
      {
        "field": "work",
        "title": "工作内容"
      },
      {
        "field": "owner",
        "title": "责任人"
      },
      {
        "field": "plan",
        "title": "原计划完成"
      },
      {
        "field": "latest",
        "title": "最新计划完成"
      },
      {
        "field": "fin",
        "title": "完成时间/完成情况"
      },
      {
        "field": "ontime",
        "title": "是否按期完成"
      },
      {
        "field": "status",
        "title": "状态"
      },
      {
        "field": "reason",
        "title": "推迟原因"
      }
    ]
  },
  "nodes": {
    "title": "关键节点底单",
    "columns": [
      {
        "field": "code",
        "title": "项目代码"
      },
      {
        "field": "seq",
        "title": "节点序号"
      },
      {
        "field": "node",
        "title": "关键节点"
      },
      {
        "field": "st",
        "title": "计划开始"
      },
      {
        "field": "stp",
        "title": "计划开始精度"
      },
      {
        "field": "en",
        "title": "计划完成"
      },
      {
        "field": "enp",
        "title": "计划完成精度"
      },
      {
        "field": "status",
        "title": "状态"
      },
      {
        "field": "statusRaw",
        "title": "状态说明"
      },
      {
        "field": "bud",
        "title": "节点预算(万元)"
      },
      {
        "field": "spend",
        "title": "节点累计支出(万元)"
      },
      {
        "field": "owner",
        "title": "责任人"
      },
      {
        "field": "mentor",
        "title": "指导人"
      },
      {
        "field": "raw",
        "title": "起止时间"
      }
    ]
  },
  "achieve": {
    "title": "年度目标达成汇总底单",
    "columns": [
      {
        "field": "goal",
        "title": "年度目标"
      },
      {
        "field": "big",
        "title": "项目大类"
      },
      {
        "field": "group",
        "title": "KPI分组"
      },
      {
        "field": "planN",
        "title": "计划数"
      }
    ]
  },
  "depts": {
    "title": "科室编制底单",
    "columns": [
      {
        "field": "dept",
        "title": "科室"
      },
      {
        "field": "director",
        "title": "主任"
      },
      {
        "field": "n",
        "title": "总人数"
      }
    ]
  },
  "people": {
    "title": "人员名册底单",
    "columns": [
      {
        "field": "no",
        "title": "工号"
      },
      {
        "field": "name",
        "title": "姓名"
      },
      {
        "field": "dept",
        "title": "所属科室"
      },
      {
        "field": "pos",
        "title": "岗位/职级(选填)"
      }
    ]
  },
  "deviation": {
    "title": "纠偏措施底单",
    "columns": [
      {
        "field": "code",
        "title": "项目代码"
      },
      {
        "field": "delay",
        "title": "延迟时间"
      },
      {
        "field": "reason",
        "title": "延迟原因"
      },
      {
        "field": "cause",
        "title": "原因大类"
      },
      {
        "field": "rdAct",
        "title": "研发措施"
      },
      {
        "field": "njAct",
        "title": "内江基地措施"
      },
      {
        "field": "promote",
        "title": "可沉淀/推广事项"
      },
      {
        "field": "actDept",
        "title": "优化责任部门"
      },
      {
        "field": "actOwner",
        "title": "责任人"
      },
      {
        "field": "actDue",
        "title": "预计完成时间"
      },
      {
        "field": "actDueRaw",
        "title": "预计完成时间说明"
      },
      {
        "field": "actProg",
        "title": "进度详情"
      },
      {
        "field": "actPct",
        "title": "完成进度%"
      }
    ]
  },
  "issues": {
    "title": "问题闭环底单",
    "columns": [
      {
        "field": "cat",
        "title": "类别"
      },
      {
        "field": "prio",
        "title": "优先级"
      },
      {
        "field": "code",
        "title": "项目"
      },
      {
        "field": "desc",
        "title": "问题描述"
      },
      {
        "field": "respDept",
        "title": "责任部门"
      },
      {
        "field": "resp",
        "title": "责任人"
      },
      {
        "field": "raiseYm",
        "title": "提出月"
      },
      {
        "field": "targetYm",
        "title": "目标闭环"
      },
      {
        "field": "prog",
        "title": "进度"
      },
      {
        "field": "status",
        "title": "状态"
      },
      {
        "field": "detail",
        "title": "进度详情"
      },
      {
        "field": "inPerf",
        "title": "纳入绩效考核"
      }
    ]
  },
  "risks": {
    "title": "风险预警底单",
    "columns": [
      {
        "field": "type",
        "title": "风险类型"
      },
      {
        "field": "code",
        "title": "项目代码"
      },
      {
        "field": "desc",
        "title": "风险描述"
      },
      {
        "field": "owner",
        "title": "责任人"
      },
      {
        "field": "level",
        "title": "等级"
      },
      {
        "field": "prob",
        "title": "发生概率%"
      },
      {
        "field": "impact",
        "title": "影响程度"
      },
      {
        "field": "status",
        "title": "处置状态"
      },
      {
        "field": "goal",
        "title": "关联年度目标"
      },
      {
        "field": "dept",
        "title": "牵头科室"
      }
    ]
  },
  "monthly": {
    "title": "月度累计支出底单",
    "columns": [
      {
        "field": "code",
        "title": "项目代码"
      },
      {
        "field": "ym",
        "title": "月份(YYYY-MM)"
      },
      {
        "field": "amt",
        "title": "本月投入(万元)"
      }
    ]
  },
  "it_projects": {
    "title": "IT工程底单",
    "columns": [
      {
        "field": "sourceNo",
        "title": "序号"
      },
      {
        "field": "site",
        "title": "所属基地"
      },
      {
        "field": "requestDept",
        "title": "需求部门"
      },
      {
        "field": "projectName",
        "title": "在建项目"
      },
      {
        "field": "priority",
        "title": "综合优先级"
      },
      {
        "field": "completionCriteria",
        "title": "完成标准"
      },
      {
        "field": "dueText",
        "title": "完成时间"
      },
      {
        "field": "itOwner",
        "title": "IT负责人"
      },
      {
        "field": "businessOwner",
        "title": "业务部门负责人"
      },
      {
        "field": "currentStage",
        "title": "当前阶段"
      },
      {
        "field": "projectStatus",
        "title": "项目状态"
      },
      {
        "field": "progressPct",
        "title": "整体进度(%)"
      },
      {
        "field": "currentDone",
        "title": "当月完成"
      },
      {
        "field": "nextPlan",
        "title": "次月计划"
      },
      {
        "field": "remarks",
        "title": "备注"
      },
      {
        "field": "reportYm",
        "title": "汇报月份"
      },
      {
        "field": "id",
        "title": "记录标识"
      }
    ]
  },
  "engineering_worklist": {
    "title": "工程部工作清单",
    "columns": [
      {
        "field": "sourceNo",
        "title": "序号"
      },
      {
        "field": "importance",
        "title": "重要等级"
      },
      {
        "field": "workItem",
        "title": "项目"
      },
      {
        "field": "responsibleDept",
        "title": "负责部门"
      },
      {
        "field": "owner",
        "title": "负责人"
      },
      {
        "field": "dueText",
        "title": "预计完成时间"
      },
      {
        "field": "progressPct",
        "title": "完成比例(%)"
      },
      {
        "field": "progressNote",
        "title": "进度说明"
      },
      {
        "field": "id",
        "title": "记录标识"
      }
    ]
  }
};

export const importAliases: Record<string, Record<string, string[]>> = {
  "问题闭环底单": {
    "类别": [
      "问题类别"
    ],
    "优先级": [
      "问题处理优先级"
    ],
    "项目": [
      "项目代码"
    ],
    "提出月": [
      "提出月(YYYY-MM)"
    ],
    "目标闭环": [
      "目标闭环月(YYYY-MM)"
    ],
    "进度": [
      "完成进度%"
    ]
  }
};

export const projectEditorColumns: DatasetColumn[] = [
  {
    "field": "code",
    "title": "项目代码"
  },
  {
    "field": "name",
    "title": "项目名称"
  },
  {
    "field": "big",
    "title": "项目大类"
  },
  {
    "field": "sub",
    "title": "项目子类"
  },
  {
    "field": "dept",
    "title": "牵头科室"
  },
  {
    "field": "owner",
    "title": "负责人"
  },
  {
    "field": "stage",
    "title": "项目阶段"
  },
  {
    "field": "mkt",
    "title": "申报市场"
  },
  {
    "field": "spec",
    "title": "规格"
  },
  {
    "field": "batch",
    "title": "批量"
  },
  {
    "field": "shop",
    "title": "生产车间"
  },
  {
    "field": "start",
    "title": "项目启动时间"
  },
  {
    "field": "dur",
    "title": "立项总工期(月)"
  },
  {
    "field": "totB",
    "title": "立项总预算(万元)"
  },
  {
    "field": "totS",
    "title": "项目累计支出(万元)"
  },
  {
    "field": "yrB",
    "title": "年度预算(万元)"
  },
  {
    "field": "yrS",
    "title": "年度支出(万元)"
  },
  {
    "field": "pw",
    "title": "绩效满分(分)"
  },
  {
    "field": "cat",
    "title": "产品类别"
  },
  {
    "field": "src",
    "title": "项目来源"
  },
  {
    "field": "tech",
    "title": "工艺人员（顿号分隔）"
  },
  {
    "field": "qa",
    "title": "质量人员（顿号分隔）"
  },
  {
    "field": "pharm",
    "title": "药理人员（顿号分隔）"
  }
];
