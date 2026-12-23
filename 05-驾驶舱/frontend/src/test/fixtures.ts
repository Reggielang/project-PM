import type { UiSnapshot } from '../api/types';
import fixture from './board-fixture.json';

export const snapshot = fixture as UiSnapshot;
export const bootstrap = snapshot.context.bootstrap;

const departments = ['国内注册部', '国际注册部', '国内注册部一组', '国际注册部一组', '质量部', '项目管理部', '其他科室'];
export const issueDirectory = {
  paths: [['汇宇制药'], ...departments.map((name) => ['汇宇制药', name]), ['汇宇制药', '生产体系', '制剂生产中心']],
  aliases: { ...Object.fromEntries(departments.map((name) => [name, '汇宇制药-' + name])),
    国内注册: '汇宇制药-国内注册部', 国际注册: '汇宇制药-国际注册部', 制剂生产中心: '汇宇制药-生产体系-制剂生产中心' },
};
