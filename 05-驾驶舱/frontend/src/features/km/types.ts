import type { BusinessRow } from '../../api/types';

export interface KmField { key: string; label: string; kind: string; required: boolean; options: string[]; hint: string }
export interface KmModule { key: string; title: string; icon: string; enabled: boolean; anchorField: string; anchorLabel: string;
  summary: string; chain: string[]; chainGate: number; chainGateField: string; draft: boolean; statusField: string; doneStates: string[]; fields: KmField[] }
export interface KmProject { code: string; name: string; dept: string; owner: string; parent: string }
export interface KmMeta { modules: KmModule[]; projects: KmProject[]; counts: Record<string, number>; scope: string; canEdit: boolean }
export interface KmRow extends BusinessRow { rowKey: string }
export interface KmAlert { code: string; module: string; moduleTitle: string; rowKey: string; level: 'bad' | 'warn' | 'gray'; title: string; detail: string;
  reasons?: { level: string; title: string; detail: string }[] }
export interface KmAlerts { alerts: KmAlert[]; counts: Record<string, number> }
export interface Attachment { id: number; filename: string; size: number; mime: string; uploadedBy: string; uploadedAt: string }
export interface FileLocation { code: string; module: string; rowKey: string; sectionKey: string }
