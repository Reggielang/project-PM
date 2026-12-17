import type { ComponentType, Context } from 'react';
type Model = Record<string,any>;
export const Access:Context<boolean>;
export const EngineeringPage:ComponentType<Model>;
export function applyChange(data:Model,action:string,change:Model):Model;
export const EngData:{validate:(board:Model)=>Model};
