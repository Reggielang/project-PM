export interface Bootstrap {
  userId: string;
  displayName: string;
  role: string;
  configuredRole: string;
  scope: 'all' | 'dept' | 'own' | 'none';
  dept: string | null;
  person: string | null;
  directoryStatus: string;
  permissions: string[];
  allPermissions: string[];
  allowedPages: string[];
  allPages: string[];
  canManagePermissions: boolean;
  issueAllProjects: boolean;
  flags: {
    viewAll: boolean; viewDept: boolean; viewOwn: boolean; edit: boolean;
    direct: boolean; exportMonthly: boolean; projectAdmin: boolean; viewLog: boolean;
  };
}

export type BusinessRow = Record<string, unknown>;
export interface FieldRule {
  kind: string;
  values?: (string | number)[];
  multi?: boolean;
  min?: number;
  max?: number;
}
export interface IssueDepartments {
  paths: string[][];
  aliases: Record<string, string>;
}
export interface AnnualContext {
  year: number;
  years: number[];
  previous: BusinessRow[];
  reportGoals?: BusinessRow[];
  neighbours: { year: number; asOf: string; goals: BusinessRow[]; finance: Record<string,{yrB: number | null; yrS: number | null}> }[];
  poolVersion: number;
  annualAsOf: string;
  cumulativeAsOf: string;
}
export interface UiContext {
  annual?: AnnualContext;
  issueDepartments?: IssueDepartments;
  bootstrap: Bootstrap;
  rowKeys: Record<string, string[]>;
  rowVersions: Record<string, number[]>;
  datasetTokens: Record<string, string>;
  editableFields: Record<string, string[]>;
  fieldRules: Record<string, FieldRule>;
  allowedDatasets: string[];
  writableDatasets: string[];
  importableDatasets: string[];
  createFields: Record<string, string[]>;
  requiredFields: Record<string, string[]>;
  deletableDatasets: string[];
  cascadeDeleteDatasets: string[];
  roleLockedNote: Record<string, string>;
  derivedFromProject: Record<string, string[]>;
  spendSources: Record<string, unknown>;
  financeAsOf: string;
  defaultMonth: string;
  edits: Record<string, Record<string, unknown>>;
  state: Record<string, unknown>;
  log: BusinessRow[];
  directives: BusinessRow[];
}
export interface UiSnapshot {
  data: { meta: Record<string, unknown>; [dataset: string]: unknown };
  context: UiContext;
}
export interface RowChange {
  dataset: string;
  rowKey: string;
  version: number;
  patch: BusinessRow;
}
