export const labels = {
  overview: '项目总览', progress: '项目进度', meetings: '会议事项跟进', daily: '日常事项跟进',
  construction: '工程建设项目', zeyu: '泽宇项目进度', launch: '国内上市筹备', optimization: '上市后成本优化',
};
export type Page = keyof typeof labels;
export function centerMenu(pages: string[]) {
  return (Object.keys(labels) as Page[]).filter(key => pages.includes(key)).map(key => ({ key, label: labels[key] }));
}
