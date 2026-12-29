#!/usr/bin/env python3
"""撤销 deploy_2027.py 的本次切换。仅在没有后续业务变更时回退。"""
import json
import subprocess
import sys

sys.dont_write_bytecode = True
from deploy_2027 import ACTIVE, BASE, Release, confirm, main, require


def rollback():
    if not ACTIVE.exists():
        print("当前账号没有待回退的上线记录，未改动服务或数据。")
        return
    folder = BASE / json.loads(ACTIVE.read_bytes())
    state = json.loads((folder / "state.json").read_bytes())
    phase = state["phase"]
    print("本次记录", folder)
    print("上线提交", state["commit"][:10], "原镜像", state["old"][:19], "当前步骤", phase)
    r = Release(folder, state)
    r.check()
    if phase == "stopping":
        # 部署程序尚未进入写库阶段。
        confirm("回退")
        r.up("old")
    else:
        require(phase in ("applying", "live", "restoring", "rolled-back"), "无法识别本次发布记录。")
        # 已上线时只接受完整导入后的原始状态。中途断线则按演练记录判断实际进度。
        expected = [state["imported"]]
        if phase != "live":
            expected += [state["initialized"], state["before"], state["clean"], state["final"]]
            if "restored" in state:
                expected.append(state["restored"])
        current = r.call("snapshot")
        require(current in expected, "底单、授权或回退凭证已变化。已拒绝自动回退，请保留现有数据。")
        subprocess.run(["sha256sum", "--check", "backups.sha256"], cwd=folder, check=True)
        print("只撤销本次导入及本次创建的年度初始化，恢复原镜像。")
        confirm("回退")
        r.check()
        require(current == r.call("snapshot"), "确认期间数据已变化，未停服。")
        r.record("restoring")
        r.stop()
        require(current == r.call("snapshot"), "停服期间发生了新写入，禁止回退。")
        r.undo(current)
        r.up("old")
        after = r.call("snapshot")
        require(after in (state["before"], state["final"]), "回退后数据核对失败。")
    r.record("rolled-back")
    ACTIVE.unlink()
    print("回退成功。原镜像 /readyz 已通过。Git 分支未变，请核对后再开放入口。")


if __name__ == "__main__":
    main(rollback)
