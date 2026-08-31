"""DingTalk userid-to-department mapping tests."""
import unittest
from unittest.mock import patch

from dingtalk.directory import DingTalkDirectoryClient


class DingTalkDirectoryTests(unittest.TestCase):
    @patch.object(DingTalkDirectoryClient, "_post")
    def test_resolves_research_room_from_parent_path(self, post):
        responses = {
            "/topapi/v2/user/get": {
                "result": {"userid": "user-1", "name": "成员甲", "dept_id_list": ["300"]}
            },
            "/topapi/v2/department/get": {
                "result": {"dept_id": 300, "name": "1室工艺5组", "parent_id": 200}
            },
        }

        def fake_post(path, body):
            if path.endswith("/user/get"):
                return responses[path]
            dept = body["dept_id"]
            if dept == 300:
                return responses[path]
            if dept == 200:
                return {"result": {"dept_id": 200, "name": "化学研究一室", "parent_id": 100}}
            return {"result": {"dept_id": 100, "name": "化学药物研究所", "parent_id": 1}}

        post.side_effect = fake_post
        rows = DingTalkDirectoryClient("app", "secret").resolve({"user-1": "成员甲"})

        self.assertEqual(rows[0]["user_id"], "user-1")
        self.assertEqual(rows[0]["department_name"], "化学研究一室")
        self.assertEqual(rows[0]["lookup_status"], "OK")

    @patch.object(DingTalkDirectoryClient, "_post")
    def test_does_not_infer_a_room_for_parent_only_user(self, post):
        post.side_effect = [
            {"result": {"userid": "user-2", "name": "测试人员", "dept_id_list": ["200"]}},
            {"result": {"dept_id": 200, "name": "化学药物研究所", "parent_id": 1}},
            {"result": {"dept_id": 1, "name": "药物研究院", "parent_id": 0}},
        ]

        rows = DingTalkDirectoryClient("app", "secret").resolve({"user-2": "测试人员"})

        self.assertIsNone(rows[0]["department_name"])
        self.assertEqual(rows[0]["lookup_status"], "NO_LAB_DEPARTMENT")


if __name__ == "__main__":
    unittest.main()
