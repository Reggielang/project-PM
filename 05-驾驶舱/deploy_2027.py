#!/usr/bin/env python3
"""在 Linux 服务器执行 python3 05-驾驶舱/deploy_2027.py。仅首次切换到 2027 验收版。"""
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tarfile
import time

HERE = Path(__file__).resolve().parent
BOARD = HERE if (HERE / 'docker-compose.yml').exists() else Path.cwd() / '05-驾驶舱'
ENV = BOARD.parent / ".env"
BASE = Path.home() / "pm-private" / "0010eca5"
ACTIVE = BASE / "active"
ARCHIVE = "rd-2027-git-0010eca5.tar.gz"
ARCHIVE_SHA = "13bcfb6814d2f0744c22ced9b7415c3c7a64a9e31be414c0bf233cebe5ca31d2"
WEB = "board-web"
DB = "mysql-dev"
COMPOSE = ["docker", "compose", "--env-file", str(ENV), "-f", str(BOARD / "docker-compose.yml")]
IDENTITY = """from db import engine
with engine.get_conn() as conn, conn.cursor() as cur:
    cur.execute("SELECT CONCAT(@@server_uuid,CHAR(47),DATABASE()) AS ident")
    print(cur.fetchone()["ident"])"""
SERVICE_CHECK = """import urllib.request as u
with u.urlopen('http://127.0.0.1:8000/readyz', timeout=5) as r:
    raise SystemExit(r.status != 200)"""


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def output(*args, **kwargs):
    return subprocess.check_output(args, **kwargs).decode("utf-8").strip()


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def confirm(word):
    print("请先关闭外部入口，暂停定时任务和其他写入端。脚本只停驾驶舱。")
    require(input(f"确认以上内容并继续，请输入「{word}」：").strip() == word, "已取消，未停服。")


def main(action):
    import fcntl
    os.umask(0o077)
    os.chdir(BOARD)
    try:
        BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
        BASE.chmod(0o700)
        # 上线和回退锁定同一工作目录，不在 Git 中创建锁文件。
        lock = os.open(".", os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("已有上线或回退任务在执行。")
        require(ENV.is_file(), "仓库根目录缺少 .env")
        action()
    except (Exception, KeyboardInterrupt) as exc:
        print("操作停止。", str(exc) or type(exc).__name__, file=sys.stderr)
        if ACTIVE.exists():
            print("请保留现场。检查记录后可执行 python3 05-驾驶舱/rollback_2027.py。", file=sys.stderr)
        sys.exit(1)


def package(folder):
    path = next((p for p in (BASE / ARCHIVE, Path.home() / ARCHIVE) if p.is_file()), None)
    require(path, f"缺少验收数据包。请先将 {ARCHIVE} 上传至当前账号家目录。")
    path.chmod(0o600)
    with path.open("rb") as src:
        require(hashlib.sha256(src.read()).hexdigest() == ARCHIVE_SHA, "数据包校验失败，停止上线。")
        src.seek(0)
        with tarfile.open(fileobj=src, mode="r:gz") as tar:
            # 仅读指定 JSON，归档里的 shell 和 Python 文件不执行。
            expected = json.load(tar.extractfile("server/git-files.json"))["expected"]
            mapping = json.load(tar.extractfile("server/2026归属待确认.json"))
            (folder / "data.json").write_bytes(tar.extractfile("server/rd-2027-data.json").read())
    paths = ["board", "frontend", "Dockerfile", ".dockerignore", "docker-compose.yml",
             "requirements.txt", "backup_mysql.sh"]
    require(not output("git", "status", "--porcelain", "--untracked-files=all", "--", "."),
            "驾驶舱目录有未提交修改，请先核对。")
    tree = output("git", "-c", "core.quotepath=false", "ls-tree", "-r", "HEAD", "--", *paths)
    actual = {BOARD.name + "/" + line.split("\t")[1]: line.split()[2] for line in tree.splitlines()}
    # 同时接受已单独验证的历史多范围角色修复及其回归用例，其他文件仍须逐项一致。
    for name, blob in (("board/db/access.py", "909ec8d66c9d27a733c57c407e7218d18db6ff96"),
                       ("board/tests/test_page_access.py", "2300db76fb5495f7bcc7d963da687dfd0e0dcb77")):
        key = BOARD.name + "/" + name
        if actual.get(key) == blob:
            expected[key] = blob
    require(actual == {k: v for k, v in expected.items()
                       if k.split("/")[0] == BOARD.name and k.split("/")[1] in paths},
            "驾驶舱代码与 0010eca5 验收版不一致，未构建。")
    shutil.copyfile(__file__, folder / "deploy_2027.py")
    return mapping


def database():
    """仅由候选镜像内部调用。每次先核对库，再复用原有事务和指纹校验。"""
    import config
    from db import engine, rd, years
    from data.rd import digest
    from scripts import rd_release as release
    actor, target, mode, token = sys.argv[1:]
    with engine.get_conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT CONCAT(@@server_uuid,CHAR(47),DATABASE()) AS ident")
        require(cur.fetchone()["ident"] == target, "数据库实例或库名不符。")
        require(config.BOARD_AUTH_ENABLED, "禁止关闭鉴权上线。")
        if mode in ("snapshot", "edit", "remove-edit", "restore-edit"):
            engine._lock_finance(cur)
            cur.execute("SELECT * FROM board_row_edits ORDER BY id FOR UPDATE")
            edits = cur.fetchall()
            if mode != "snapshot":
                old_edit = json.loads((HERE / "edit.json").read_bytes()) if mode != "edit" else None
                if mode == "edit" and not edits:
                    print("null")
                    return
                if mode == "restore-edit":
                    require(not edits, "已有其他遗留编辑，不能恢复。")
                    item = old_edit
                else:
                    require(len(edits) == 1, "有其他遗留编辑，请核对。")
                    item = edits[0]
                    item["edited_at"] = str(item["edited_at"])
                require(item["dataset"] == "goals" and item["row_key"] == "NE284|递交申报",
                        "未知的遗留编辑。")
                row, _ = rd.get(cur, item["dataset"], item["row_key"])
                patch = engine._decode(item["patch"])
                require(set(patch) == {"fin","ontime","status","planLast"} and
                        all(k in row and row[k] == v for k, v in patch.items()), "遗留编辑和底单不一致。")
                if mode == "edit":
                    print(json.dumps(item, ensure_ascii=False))
                    return
                require(item == old_edit, "遗留编辑已被改动。")
                if mode == "remove-edit":
                    cur.execute("DELETE FROM board_row_edits WHERE id=%s AND dataset=%s AND row_key=%s",
                                (item["id"], item["dataset"], item["row_key"]))
                else:
                    cur.execute("INSERT INTO board_row_edits(id,dataset,row_key,patch,edited_by,edited_by_name,edited_at)"
                                " VALUES(%(id)s,%(dataset)s,%(row_key)s,%(patch)s,%(edited_by)s,%(edited_by_name)s,%(edited_at)s)", item)
                require(cur.rowcount == 1, "遗留编辑数量不符。")
                conn.commit()
                print("true")
                return
            cur.execute("SELECT user_id,board_person_name,role,permissions,allowed_pages,version,updated_by "
                        "FROM board_access_grants ORDER BY user_id")
            grants = cur.fetchall()
            cur.execute("SELECT role,permissions,allowed_pages,issue_categories,version,updated_by "
                        "FROM board_role_policies ORDER BY role")
            acl = digest([grants, cur.fetchall()])
            inventory = release.inventory(cur)
            backups = [rd.get(cur, "rd_backup", "initial"), rd.get(cur, "rd_release_backup", release.BATCH)]
            print(json.dumps(dict(data=release.signature(inventory), permissions=acl, backups=digest(backups), edits=digest(edits))))
            return
    if mode == "year":
        mapping = HERE / "assignments.json"
        result = years.initialize(2026, json.loads(mapping.read_bytes()) if mapping.exists() else {},
                                  actor, token or None)
    elif mode == "year-back":
        result = years.rollback(token, actor)
    else:
        require(mode in ("batch", "batch-back"), "未知操作")
        result = release.run(json.loads((HERE / "data.json").read_bytes()), actor, token or None,
                             rollback=mode == "batch-back")
    print(json.dumps(result, ensure_ascii=False))


def mysql(container, sql):
    return output("docker", "exec", container, "sh", "-ec",
                  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -h127.0.0.1 -uroot -NB project -e "$1"',
                  "mysql", sql, stderr=subprocess.PIPE)


def pipeline(source, dest, **kwargs):
    with subprocess.Popen(source, stdout=subprocess.PIPE) as proc:
        try:
            subprocess.run(dest, stdin=proc.stdout, check=True, **kwargs)
        finally:
            proc.stdout.close()
        require(proc.wait() == 0, "备份或解压失败。")


class Release:
    def __init__(self, folder, state):
        self.folder = folder
        self.inputs = folder / "input"
        self.s = state
        self.actor = getpass.getuser()
        self.test = None

    def record(self, phase):
        self.s["phase"] = phase
        save(self.folder / "state.json", self.s)

    def compose(self, version, *args):
        return [*COMPOSE, "-p", self.s["project"], "-f", str(self.folder / (version + ".yml")), *args]

    def running(self):
        return output(*self.compose("new", "ps", "-q", WEB))

    def check(self):
        require(sha(ENV) == self.s["env"] and sha(BOARD / "docker-compose.yml") == self.s["compose"],
                ".env 或 Compose 配置已变更，禁止覆盖。")
        for version in ("old", "new"):
            tag = self.s[version + "_tag"]
            require(output("docker", "image", "inspect", "-f", "{{.Id}}", tag) == self.s[version],
                    f"镜像丢失或已变化 {tag}")
            require((self.folder / (version + ".yml")).read_text() == overlay(tag), "镜像配置已变化。")
        for name, expected in self.s["inputs"].items():
            require(sha(self.inputs / name) == expected, "发布输入文件已变化。")
        require(mysql(DB, "SELECT @@server_uuid") + "/project" == self.s["db"], "备份实例与业务库不一致。")
        cid = self.running()
        if cid:
            require(output("docker", "inspect", "-f", "{{.Image}}", cid) in (self.s["new"], self.s["old"])
                    and output("docker", "exec", cid, "python", "-c", IDENTITY) == self.s["db"],
                    "运行服务已更换镜像或数据库。")

    def call(self, mode, token=""):
        mount = ["-v", f"{self.inputs}:/input:ro"]
        cmd = ["python", "-B", "-c", "import sys; sys.path.append('/input'); "
               "from deploy_2027 import database; database()", self.actor]
        if self.test:
            cid, pw, ident = self.test
            args = ["docker", "run", "--rm", "--network", "container:" + cid, *mount,
                    "-e", "PM_MYSQL_HOST=127.0.0.1", "-e", "PM_MYSQL_DB=project",
                    "-e", "PM_MYSQL_USER=root", "-e", "PM_MYSQL_PASS", self.s["new"]]
            env = dict(os.environ, PM_MYSQL_PASS=pw)
        else:
            ident = self.s["db"]
            args = self.compose("new", "run", "--rm", "-T", "--no-deps", *mount, WEB)
            env = os.environ
        return json.loads(output(*args, *cmd, ident, mode, token, env=env))

    def stop(self):
        subprocess.run(self.compose("new", "stop", WEB), check=True)
        require(not self.running(), "驾驶舱未停止。")

    def ready(self, version):
        cid = self.running()
        require(cid and output("docker", "inspect", "-f", "{{.Image}}", cid) == self.s[version],
                "运行镜像不符。")
        for _ in range(30):
            if not subprocess.run(["docker", "exec", cid, "python", "-c", SERVICE_CHECK],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
                require(output("docker", "exec", cid, "python", "-c", IDENTITY) == self.s["db"],
                        "运行服务连接了其他库。")
                return
            time.sleep(2)
        raise RuntimeError("驾驶舱 /readyz 检查失败。")

    def up(self, version):
        subprocess.run(self.compose(version, "up", "-d", "--no-deps", "--no-build",
                                    "--pull", "never", "--force-recreate", WEB), check=True)
        self.ready(version)

    def backup(self):
        log = output("bash", "./backup_mysql.sh")
        full = Path(log.split("备份完成：")[-1])
        require(full.is_file() and full.is_absolute(), "未取得全库备份。")
        print(log)
        dump = self.folder / "project-before.sql.gz"
        with dump.open("xb") as stream:
            pipeline(["docker", "exec", DB, "sh", "-ec",
                      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysqldump -uroot --single-transaction '
                      '--quick --routines --events --triggers --hex-blob --set-gtid-purged=OFF project'],
                     ["gzip", "-c"], stdout=stream)
        subprocess.run(["gzip", "-t", full, dump], check=True)
        self.s["full"] = str(full)
        (self.folder / "backups.sha256").write_text(output("sha256sum", full, dump) + "\n")
        return dump

    def preview(self, known):
        plan = self.call("year")
        if plan.get("status") == "already_initialized":
            print("保留已有年度初始化。")
            validate_batch(self.call("batch"), "preview")
            return
        save(self.folder / "year-preview.json", plan)
        if plan["differences"] and not stale_summary(plan):
            raise RuntimeError(f"有 {len(plan['differences'])} 项财务差异，请核对 {self.folder}/year-preview.json")
        if stale_summary(plan):
            print("旧汇总 16856.1 万，沿用线上项目合计 16936.1 万和全所 17746.5 万。不改旧金额。")
        if plan["errors"]:
            mapping = {}
            print("以下旧目标需确认归属 2026 年。")
            for message in plan["errors"]:
                print(" ", message)
                key, sep, planned = message.partition(" 请确认归属，计划年 ")
                require(sep and known.get(key) == 2026 and planned in ("", "2027"),
                        "出现验收范围外的年度归属问题，请核对预检文件。")
                mapping[key] = 2026
            save(self.inputs / "assignments.json", mapping)
            plan = self.call("year")
        require(not plan["errors"] and (not plan["differences"] or stale_summary(plan)) and len(plan["finance"]) == 79
                and all(y == 2026 for _, y in plan["goals"]), "2026 归属或财务核对失败。")
        print(f"2026 年 {len(plan['goals'])} 条目标，预算合计 {plan['total']}，"
              f"已分项目 {plan['named']}，基数截止 {plan['cutoff'] or '未设置'}。")
        self.s["year_token"] = plan["token"]

    def rehearse(self, dump, known):
        image = output("docker", "inspect", "-f", "{{.Image}}", DB)
        pw = secrets.token_hex(24)
        cid = output("docker", "run", "-d", "--rm", "--network", "none", "-e", "MYSQL_ROOT_PASSWORD",
                     "-e", "MYSQL_DATABASE=project", image, "--event-scheduler=OFF",
                     env=dict(os.environ, MYSQL_ROOT_PASSWORD=pw))
        try:
            for _ in range(90):
                try:
                    ident = mysql(cid, "SELECT @@server_uuid") + "/project"
                    break
                except subprocess.CalledProcessError:
                    time.sleep(2)
            else:
                raise RuntimeError("临时 MySQL 未就绪。")
            require(ident != self.s["db"], "禁止向原库演练恢复。")
            pipeline(["gzip", "-dc", dump], ["docker", "exec", "-i", cid, "sh", "-ec",
                      'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot project'])
            self.test = cid, pw, ident
            require(self.call("snapshot") == self.s["before"], "恢复库与原库底单或权限不一致。")
            self.clean_edit()
            self.preview(known)
            self.apply()
            self.undo(self.s["imported"])
        finally:
            self.test = None
            subprocess.run(["docker", "stop", cid], check=True)

    def checkpoint(self, step):
        current = self.call("snapshot")
        if self.test:
            self.s[step] = current
        else:
            require(current == self.s[step], "正式库与演练结果不符，请保持维护。")

    def clean_edit(self):
        if "edit.json" in self.s["inputs"]:
            require(self.call("remove-edit"), "撤下重复编辑失败。")
        self.checkpoint("clean")

    def apply(self):
        if not self.test:
            self.clean_edit()
        if "year_token" in self.s:
            plan = self.call("year")
            require((not plan["differences"] or stale_summary(plan)) and not plan["errors"] and plan["token"] == self.s["year_token"],
                    "2026 预检已失效。")
            result = self.call("year", plan["token"])
            require(result["status"] == "initialized", "年度初始化未完成。")
            if self.test:
                self.s["year_fp"] = result["fingerprint"]
            require(result["fingerprint"] == self.s["year_fp"], "年度指纹不符。")
        self.checkpoint("initialized")
        batch = self.call("batch")
        validate_batch(batch, "preview")
        if self.test:
            self.s["batch"] = batch
            print("预检通过，新增问题", 40 - batch["skippedIssues"], "条。")
        require(self.s["batch"] == batch, "批次预检已失效。")
        done = self.call("batch", batch["token"])
        validate_batch(done, "imported")
        require(done["counts"] == batch["counts"], "导入条数异常。")
        self.checkpoint("imported")
        require(self.s["imported"]["data"] == done["fingerprint"], "导入指纹不符。")

    def undo(self, current):
        if current == self.s["imported"]:
            fp = current["data"]
            n = sum(self.s["batch"]["counts"].values())
            require(self.call("batch-back") == dict(status="rollback_preview", token=fp, count=n),
                    "批次回退预检不通过。")
            require(self.call("batch-back", fp) == dict(status="restored", removed=n),
                    "批次回退数量不符。")
            current = self.call("snapshot")
            require(current == self.s["initialized"], "撤销 2027 后核对失败。")
        if "year_fp" in self.s and current == self.s["initialized"]:
            require(self.call("year-back", self.s["year_fp"]) == dict(status="restored"),
                    "年度回退失败。")
            # 初始化回退会递增原行版本，保留历史，不能拿旧版本号判断回退失败。
            self.checkpoint("restored")
            current = self.s["restored"]
        if current in (self.s["clean"], self.s.get("restored")):
            if "edit.json" in self.s["inputs"]:
                require(self.call("restore-edit"), "恢复原编辑失败。")
            final = self.call("snapshot")
            require(final == dict(current, edits=self.s["before"]["edits"]), "恢复原编辑核对失败。")
            if self.test:
                self.s["final"] = final
        else:
            require(current in (self.s["before"], self.s.get("final")), "数据已变化，禁止自动回退。")


def stale_summary(plan):
    # 只接受本次核对过的历史汇总差额。沿用线上 derive_totals，保留原始金额。
    return (plan["total"] == 17746.5 and plan["named"] == 16936.1 and
            plan["differences"] == [dict(field="namedBudget", stored=16856.1, calculated=16936.1)])


def validate_batch(obj, status):
    require(obj.get("status") == status, "已存在同名批次或操作状态不符，停止重复导入。")
    skip = obj["skippedIssues"]
    counts = dict(projects=25, goals=127, rd_budget=87, rd_staff_base=4, rd_ledger=1)
    require(0 <= skip <= 40, "问题去重数量异常。")
    if skip < 40:
        counts["issues"] = 40 - skip
    require(obj["counts"] == counts and obj["draftYuan"] == "251510163.26", "导入数量或预算金额不符。")


def overlay(image):
    return f"services:\n  board-web:\n    image: {image}\n"


def deploy():
    require(not ACTIVE.exists(), "已有上线记录，请勿重复部署。")
    stamp = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    folder = BASE / ("run-" + stamp)
    r = Release(folder, {})
    r.inputs.mkdir(parents=True)
    print("本次记录", folder)
    known = package(r.inputs)
    cid = output(*COMPOSE, "ps", "-q", WEB)
    require(cid and "\n" not in cid, "需要一个正在运行的原驾驶舱容器。")
    s = r.s
    s["project"] = output("docker", "inspect", "-f", '{{index .Config.Labels "com.docker.compose.project"}}', cid)
    s["old"] = output("docker", "inspect", "-f", "{{.Image}}", cid)
    s["db"] = output("docker", "exec", cid, "python", "-c", IDENTITY)
    s["commit"] = output("git", "rev-parse", "HEAD")
    s["env"] = sha(ENV)
    s["compose"] = sha(BOARD / "docker-compose.yml")
    shutil.copyfile(ENV, folder / "env.before")
    for version in ("old", "new"):
        tag = f"pm-board-2027:{version}-{stamp}"
        s[version + "_tag"] = tag
        (folder / (version + ".yml")).write_text(overlay(tag))
    r.ready("old")
    print("1/5 旧服务继续运行，构建验收版", s["commit"][:10], flush=True)
    subprocess.run(r.compose("new", "build", WEB), check=True)
    s["new"] = output("docker", "image", "inspect", "-f", "{{.Id}}", s["new_tag"])
    print("2/5 核对旧目标、预算和数据库。")
    subprocess.run(["docker", "image", "tag", s["old"], s["old_tag"]], check=True)
    s["inputs"] = {p.name: sha(p) for p in r.inputs.iterdir()}
    r.check()
    s["before"] = r.call("snapshot")
    edit = r.call("edit")
    if edit:
        print("NE284 递交申报的 4 个字段已写入底单，仅备份并撤下重复编辑，回退时原样恢复。")
        save(r.inputs / "edit.json", edit)
        s["inputs"]["edit.json"] = sha(r.inputs / "edit.json")
    print("3/5 服务继续运行，备份并在隔离库演练上线和回退。", flush=True)
    dump = r.backup()
    r.rehearse(dump, known)
    s["inputs"] = {p.name: sha(p) for p in r.inputs.iterdir()}
    r.check()
    r.record("rehearsed")
    print("演练通过。2027 年共 104 个项目、127 条目标、87 份填报中预算、73 条工作量。")
    confirm("上线")
    require(r.running() == cid and s["before"] == r.call("snapshot"), "确认期间服务或数据已变化。")
    r.check()
    r.record("stopping")
    save(ACTIVE, folder.name)
    try:
        r.stop()
        require(not r.running() and r.call("snapshot") == s["before"], "演练期间现场已变化。")
        print("4/5 演练通过，执行年度切换与导入。", flush=True)
        r.record("applying")
        r.apply()
        print("5/5 切换镜像，核对 /readyz、业务数据和权限。", flush=True)
        r.up("new")
        require(r.call("batch") == dict(status="already_imported", unchanged=True), "上线后数据已变化。")
        r.checkpoint("imported")
        r.record("live")
    except (Exception, KeyboardInterrupt):
        if s["phase"] == "stopping":
            # 正式写入尚未开始，不重建原容器。
            subprocess.run(["docker", "start", cid], check=True)
            r.ready("old")
            r.record("cancelled")
            ACTIVE.unlink()
            print("尚未写入正式库，旧服务已恢复。")
        raise
    print("上线成功。请选 2027 年验收后再开放入口。新增菜单沿用权限管理，未自动授权。")


if __name__ == "__main__":
    main(deploy)
