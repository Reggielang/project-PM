// 上市后成本优化的待补数据页面。
function CostOptimization() {
  const jsx = s.jsx;
  const jsxs = s.jsxs;
  const inputs = [["产品与现有批量", "产品代码、规格、现有批量、单位制造成本及统计口径"], ["各市场销售预测", "按市场和期间记录预测量，作为批量与产能情景的测算依据"], ["工艺与资源投入", "工艺路线、产能约束、变更所需一次性投入及持续性成本"]];
  const outcomes = [["现行方案与备选方案", "比较现行批量、工艺路径与备选策略，记录适用市场和前提。"], ["测算结果", "比较单位成本、年度节约额和投入回收期，记录数据来源与假设。"], ["策略建议", "结合预计收益、实施投入和工艺变更约束，明确建议方案及待验证事项。"]];
  return jsxs("section", {
    className: "panel costOptimization",
    "aria-labelledby": "cost-optimization-title",
    children: [jsxs("div", {
      className: "panelhead",
      children: [jsx("h2", {
        id: "cost-optimization-title",
        children: "上市后成本优化测算"
      }), jsx("span", {
        className: "costStatus",
        children: "待补充数据"
      })]
    }), jsxs("div", {
      className: "costBody",
      children: [jsx("p", {
        className: "costLead",
        children: "以产品现有批量为基线，结合各市场销售预测、工艺条件和投入，对比备选方案并制定成本优化策略。"
      }), jsx("h3", {
        children: "测算所需数据"
      }), jsx("dl", {
        className: "costInputs",
        children: inputs.map(([title, description]) => jsxs("div", {
          children: [jsx("dt", {
            children: title
          }), jsx("dd", {
            children: description
          })]
        }, title))
      }), jsx("h3", {
        children: "拟输出"
      }), jsx("dl", {
        className: "costOutcomes",
        children: outcomes.map(([title, description]) => jsxs("div", {
          children: [jsx("dt", {
            children: title
          }), jsx("dd", {
            children: description
          })]
        }, title))
      })]
    })]
  });
}
