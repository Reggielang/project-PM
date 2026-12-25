import { expect, it } from 'vitest';
import { inlinePosition } from './inlinePosition';

const rect = (left:number, top:number, width:number, height=32) => ({ left, top, bottom:top+height, right:left+width, width });

it('空间足够时贴着单元格下方且不窄于单元格', () => {
  expect(inlinePosition(rect(100, 200, 80), 140, 80, 1440, 900)).toEqual({ left:100, top:236, width:140 });
  expect(inlinePosition(rect(100, 200, 340), 170, 80, 1440, 900)).toEqual({ left:100, top:236, width:340 });
});

it('靠右边时向左收进视口', () => {
  expect(inlinePosition(rect(1350, 200, 80), 200, 80, 1440, 900)).toEqual({ left:1232, top:236, width:200 });
});

it('下方放不下时翻到单元格上方', () => {
  expect(inlinePosition(rect(300, 820, 100), 180, 80, 1440, 900)).toEqual({ left:300, top:736, width:180 });
});

it('窄视口里宽度不超过视口', () => {
  expect(inlinePosition(rect(280, 100, 80), 300, 80, 320, 640)).toEqual({ left:12, top:136, width:300 });
});
