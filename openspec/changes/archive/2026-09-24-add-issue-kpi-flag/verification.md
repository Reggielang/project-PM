# 验证记录

无迁移，无数据改动。存量 50 条的 `inPerf` 保持为空。

## 测试

```bash
cd 05-驾驶舱/board && python <scratchpad>/runpytest.py tests/ -q
580 passed, 1 warning in 4.32s

cd 05-驾驶舱/board && node tests/bridge.test.js
300 passed, 0 failed
```

改动前基线 577 / 297。新增 3 条 pytest + 3 条 node。

（pytest 要走临时外壳，原因见上一个 change 的 verification.md：site-packages 里 19 个
`entry_points.txt` 被 DLP 加密。与本次改动无关。）

## 覆盖到的

| 用例 | 盯的是什么 |
|---|---|
| `test_the_performance_flag_is_writable_like_any_other_issue_column` | 改成「是」放行 |
| `test_the_performance_flag_only_takes_yes_or_no` | 写「待定」422，理由点名这一列 |
| `test_clearing_the_performance_flag_is_allowed` | 能改回空——空是「还没定」，得改得回去 |
| 问题台账多出「纳入绩效考核」一列 | 列存在、空值渲染成「未定」且**不含「否」** |
| 按「纳入绩效考核」筛 | 勾「否」只出明确填了否的那条，空的不算；不勾 = 不过滤 |
| 这个筛选的选项写死是/否 | 不从数据里采（存量全空，采样会得到空下拉） |
| 清除筛选一次清六个键 | 原有用例改成六个，漏一个那个筛选就清不掉 |

## 自我攻击

这次不碰数据写入/删除/迁移/金额/鉴权，按规矩不需要逐条证伪。唯一值得记的判断是
「空 ≠ 否」：如果后来决定要回填，那一刻起就分不出「历史上没人定」和「当时定了否」，
所以回填前要先确认没人依赖这个区分。

## 没做的

| 任务 | 为什么 |
|---|---|
| 4.1 / 4.2 发版后验收 | 要发版后在页面上做 |
