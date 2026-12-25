export type InlineRect = { left:number; top:number; bottom:number; right:number; width:number };

// 按视口坐标把编辑浮层放进可视区域：优先在单元格下方，空间不够翻到上方，左右不超出视口。
export function inlinePosition(rect:InlineRect, wantedWidth:number, panelHeight:number, viewportWidth:number, viewportHeight:number){
  const margin=8, gap=4;
  const width=Math.min(Math.max(wantedWidth,rect.width),Math.max(0,viewportWidth-margin*2));
  const left=Math.min(Math.max(rect.left,margin),Math.max(margin,viewportWidth-width-margin));
  const below=rect.bottom+gap;
  const top=below+panelHeight>viewportHeight-margin?Math.max(margin,rect.top-panelHeight-gap):below;
  return {left,top,width};
}
