# 部署：cron 怎么配

## 配置项（`.env`，已填）

```
DINGTALK_AGENT_ID=4946145885
PUSH_FALLBACK_USER_IDS=1624255498469989,17237112189248102,17830685584775497
PUSH_BOARD_URL=http://172.16.31.144:8000/
```

用的是 `DINGTALK_SSO_*` 那个应用（全公司通讯录可见）。**宜搭那组 `APP_KEY`/`APP_SECRET`
不能换成它**——实测 SSO 应用打宜搭接口是 403「应用尚未开通所需的权限：[Yida…]」。

## 每周一早上跑

Linux：

```cron
0 9 * * 1  cd /srv/project-PM/05-驾驶舱/board && /usr/bin/python3 scripts/push_issue_reminder.py --commit >> /var/log/board_push.log 2>&1
```

Windows 计划任务：触发器「每周 / 星期一 / 09:00」，操作 `python.exe`，
参数 `scripts\push_issue_reminder.py --commit`，起始位置为 `board` 目录。

## 为什么不是进程内调度器

Web 进程多开会各推一遍；在周一早上重启会漏推或重推。cron 只有一个入口，
而且 Web 重启不影响它。

## 花名册缓存

`.dingtalk_roster.json`（默认在仓库根，已 gitignore）。默认 7 天过期，过期后下次运行
自动重拉（全公司 592 个部门约 3 分钟）。拉取失败而缓存还在时用旧的——
一份过期的花名册远好过把所有人判成「查不到」涌向兜底。

要立刻重拉：加 `--refresh-roster`。

## 出事了怎么办

| 症状 | 看哪儿 |
|---|---|
| 一条都没发 | 日志里有没有「预演结束」——漏了 `--commit` |
| 报「没有配置兜底收件人」 | `PUSH_FALLBACK_USER_IDS` 没读到。脚本刻意拒绝继续，否则兜底那些问题会被静默丢掉 |
| 某人没收到 | `board_push_log` 里查 `week` + `recipient_name`，`ok=0` 的行有 `error` |
| 想补发某人 | 删掉他那条 `ok=1` 的记录再跑；失败行不占去重键，直接重跑就会补 |
| 想空跑看名单 | 去掉 `--commit`，加 `--show-text` 还能看消息正文 |
