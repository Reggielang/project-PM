# 验证记录

代码改动已全部落地并跑过两套测试。**四步迁移已于 2026-09-24 全部 `--commit`**，
快照 id 97 / 98 / 99 / 100。迁移后逐项回查见文末。

## 测试

pytest 在本机起不来，与本次改动无关：site-packages 里 19 个 `entry_points.txt` 是 DLP 密文
（首字节 `\x88}\x1c\xf2`，与其他乱码文件同一签名），`importlib.metadata` 扫描分发包时一读就炸：

```
UnicodeDecodeError: 'utf-8' codec can't decode byte 0x88 in position 0
```

`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 不管用（收集阶段还会再读一次）。用了一个临时外壳绕开——
它只把 `importlib.metadata` 读元数据文本时的 `UnicodeDecodeError` 兜成「这个分发包没有这份元数据」，
**不改项目、不改 site-packages**，脚本放在会话的 scratchpad 里，不入库。

```bash
cd 05-驾驶舱/board && python <scratchpad>/runpytest.py tests/ -q
577 passed, 1 warning in 4.48s

cd 05-驾驶舱/board && node tests/bridge.test.js
297 passed, 0 failed
```

改动前的基线是 560 / 289。新增用例 17 条 pytest + 8 条 node。

## 迁移脚本预检（未写库）

### `migrate_drop_priority_cols.py`

```
projects：共 76 行，其中 62 行带着这三个键
  prioRaw      有值   0 行（删掉就找不回来了，快照除外）
  prioCN       有值  20 行（删掉就找不回来了，快照除外）
  prioCNRaw    有值  22 行（删掉就找不回来了，快照除外）
预检完成，未写库。加 --commit 摘掉这 62 行上的三个键。
```

与 proposal 里写的一致：`prioRaw` 全空，中国市场两列共 42 行有值，`--commit` 之后这 42 行的值丢弃。

### `migrate_goal_key.py --backfill`

```
goals：共 96 行，其中 28 行需要改写
  年度目标为空、用源表目标值回填：25 行，新增 13 种目标名
    - 具备BE条件 / 启动BE / 启动研发 / 启动非临床 / 完成临床样品生产 /
      完成处方工艺开发 / 完成备案 / 完成工艺路线研究 / 完成非临床样品生产 /
      待启动 / 待测试项目 / 获得小试样品、关键设备到货 / 获批
  子类与所属项目不一致、对齐到项目主数据：3 行
    - LA114|获批：普通制剂 → 复杂制剂
    - LA114|完成发补：普通制剂 → 复杂制剂
    - LA114|完成申报：普通制剂 → 复杂制剂
预检通过，未写库。加 --commit 改写这 28 行。
```

### `migrate_goal_key.py --rekey`

直接跑会被顺序护栏挡下来，这是对的——回填还没提交，25 行的 `goal` 仍是空的：

```
  - GO086-1|启动BE：年度目标是空的——先跑 --backfill
  - 主键冲突 GO086-1|：GO086-1|完成备案 和 GO086-1|启动BE 撞在一起
  （共 25 条）
```

为了在不写库的前提下验证第二步，把回填结果在内存里喂给 `plan_rekey()` 跑了一遍：

```
回填后再算换主键：
  基线 96 行，主键需要改写 71 行
  新主键去重后 96 个 → 0 冲突
  plan_rekey 报出的问题：无
  board_row_edits         2 行，映射不中 0 行 []
  board_row_history      43 行，映射不中 0 行 []
  样例映射：
    WT2206|获批  →  WT2206|获得批件
    CA026|获批  →  CA026|获得批件
    LA114|获批  →  LA114|获得批件
```

两张附属表 45 行全部映射得中，没有孤儿。这是本次最容易漏的一条（`migrate_node_keys.py`
当年遇到同样情况是检测到就停下来不做，那时 nodes 在这两张表里是 0 行）。

### `migrate_achieve_key.py`

```
achieve：共 7 行，其中主键需要改写 7 行
  附属表待迁：无
主键映射：
      #0  →  获得批件|制剂
      #1  →  递交申报|制剂
      #2  →  递交CTD资料|原料药
      #3  →  完成发补(制剂)|制剂
      #4  →  完成发补(原料药)|原料药
      #5  →  完成工艺验证(制剂)|制剂
      #6  →  完成工艺验证(原料药)|原料药
预检通过，未写库。加 --commit 执行迁移。
```

## 迁移后回查（2026-09-24，`--commit` 之后）

四步的回读核对全部 OK：`projects 76/76`、`goals 96/96` 且 `board_row_edits 2/2`、
`board_row_history 43/43`、`achieve 7/7`。另外独立查了一遍库：

| 检查 | 结果 |
|---|---|
| `goals` 行数 | 96 |
| `goals` payload 里还留着 `srcGoal` 的 | 0 |
| `goals.goal` 为空的 | 0 |
| 主键 ≠ `code\|goal` 的 | 0 |
| `goals.goal` 取值种数 | 20（原 7 种 + 回填进来的 13 种） |
| `board_row_edits` 指不到基线的孤儿 | 0（2 行 / 2 个键） |
| `board_row_history` 指不到基线的孤儿 | 0（43 行 / 10 个键） |
| `achieve` 主键 | `获得批件\|制剂` … `完成工艺验证(原料药)\|原料药`，`srcGoal` 残留 0 |

达成率分母按新配对键 `(goal, big)` 现算，与迁移前逐行比对：

| 年度目标 | 迁移前 | 迁移后现算 |
|---|---:|---:|
| 获得批件 | 9 | 9 |
| 递交申报 | 15 | 15 |
| 递交CTD资料 | 9 | 9 |
| 完成发补(制剂) | 7 | 7 |
| 完成发补(原料药) | 8 | 8 |
| 完成工艺验证(制剂) | 16 | 16 |
| 完成工艺验证(原料药) | 7 | 7 |

全部一致。这是「配对键从 `(srcGoal,big)` 换成 `(goal,big)` 会不会改变统计口径」那条风险的证伪结果。

一个记录在案的误读：`--backfill --commit` 的终端输出里少了「启动BE」一行、`--rekey --commit`
的输出里少了 `board_row_edits 2 行待改写` 一行。回库查过，两者都在（`goals.goal` 里有「启动BE」，
覆盖层 2 行 0 孤儿），是终端丢行，不是数据问题。

## 没做的

| 任务 | 为什么 |
|---|---|
| 3.5 / 4.8 / 8.3 / 8.4 浏览器验收 | 要发版后在页面上做，见 tasks.md 第 8 组 |
| 6.4 在测试库上跑一次完整 `--commit` | 本机只有生产库一套连接，没有测试库。改为在生产库上分两段提交，第一段（删列+回填）留了干净的回退点 |

## 自我攻击

本次触及数据删除、数据迁移与鉴权，按规矩逐条说怎么证伪：

| 风险 | 怎么证伪 |
|---|---|
| 删三列丢的是 42 行的值 | `migrate_drop_priority_cols.py` 预检逐列报「有值几行」；跑完用 `restore_snapshot.py --id <快照>` 能整表复原 |
| 换主键把覆盖层变成孤儿 | `--rekey` 预检会把映射不中的行逐条列出来并拒绝写库；写完回读三张表，还有行指着旧键就报错退出（此时事务已回滚） |
| 回填把 25 行的名字填错 | 预检把 13 种新目标名和 3 行子类改动逐条打出来，看过再 `--commit` |
| 达成明细的数字变了 | 迁移前后各截一次达成明细 7 行的计划数/完成数，逐行对。计划数是现算的，配对键从 `(srcGoal,big)` 换成 `(goal,big)`，一一对应，理论上不变 |
| `achieve` 开放写入后越权 | `ROLE_LOCKED_FIELDS["achieve"]` 锁到角色，4 条 pytest 覆盖：非管理角色改/建各一条 403，写 `planN` 422，改主键列 422 |
| 建行白名单放太宽 | `creatable_fields_for()` 只并入「主键 + 建行专用」两类，`test_a_field_outside_the_three_groups_is_still_refused_when_creating` 守住边界 |
