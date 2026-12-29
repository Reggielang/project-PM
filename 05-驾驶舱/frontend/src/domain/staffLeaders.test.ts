import { describe, expect, it } from 'vitest';
import { outputLeaders } from './staff';

describe('年度个人和科室产出第一',()=>{
  it('未完成、缺分母或空列表不选第一行',()=>{
    expect(outputLeaders([null,0,0],n=>n)).toEqual([]);
    expect(outputLeaders([],()=>0)).toEqual([]);
  });
  it('比较实际完成数及未舍入的人均值，正值同分并列',()=>{
    expect(outputLeaders([0,2,3,3],n=>n)).toEqual([3,3]);
    expect(outputLeaders([1/3,2/6,0.331,null],n=>n)).toEqual([1/3,2/6]);
  });
});
