import unittest


class F7RecipientSyncTests(unittest.TestCase):
    def test_build_plan_includes_export_route_and_marks_owner_mismatch(self):
        from scripts.sync_f7_recipient_routes import build_plan

        f1 = [
            {
                "inst_id": "f1-1",
                "data": {
                    "textfield_zKZ8Xu3y": "AC051",
                    "employeeField_msypobk8": ["负责人甲"],
                    "employeeField_msypobk8_id": ["owner-1"],
                },
            }
        ]
        recipients = [
            {
                "inst_id": "recipient-1",
                "data": {
                    "radioField_mt6s9n3x": "导出F7",
                    "selectField_mt6s9n3w": "AC051",
                    "employeeField_mt6o071d": ["旧负责人"],
                    "employeeField_mt6o071d_id": ["old-owner"],
                },
            }
        ]

        plan = build_plan(f1, recipients)

        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0]["status"], "READY")
        self.assertEqual(plan[0]["target_project_code"], "AC051")
        self.assertEqual(plan[0]["target_recipient_user_ids"], ["owner-1"])

    def test_build_plan_matches_legacy_parenthetical_project_label(self):
        from scripts.sync_f7_recipient_routes import build_plan

        f1 = [
            {
                "inst_id": "f1-1",
                "data": {
                    "textfield_zKZ8Xu3y": "GO086",
                    "employeeField_msypobk8": ["负责人甲"],
                    "employeeField_msypobk8_id": ["owner-1"],
                },
            }
        ]
        recipients = [
            {
                "inst_id": "recipient-1",
                "data": {
                    "radioField_mt6s9n3x": "导出F7",
                    "selectField_mt6s9n3w": "GO086（中美英加）",
                    "selectField_mt6s9n3w_id": "GO086（中美英加）",
                    "employeeField_mt6o071d": ["负责人甲"],
                    "employeeField_mt6o071d_id": ["owner-1"],
                },
            }
        ]

        plan = build_plan(f1, recipients)

        self.assertEqual(plan[0]["status"], "READY")
        self.assertEqual(plan[0]["target_project_code"], "GO086")

    def test_apply_plan_writes_user_ids_not_display_names_or_id_pair(self):
        from scripts.sync_f7_recipient_routes import apply_plan

        class FakeClient:
            def __init__(self):
                self.update = None

            def put(self, form_uuid, instance_id, update):
                self.update = update
                return 200, "{}"

            def fetch_inst(self, form_uuid, instance_id):
                return {
                    "formData": {
                        "radioField_mt6s9n3x": "导出F7",
                        "radioField_mt6s9n3x_id": "导出F7",
                        "selectField_mt6s9n3w": "SE322",
                        "selectField_mt6s9n3w_id": "SE322",
                        "employeeField_mt6o071d": ["李瑞如(15746778252119766)"],
                        "employeeField_mt6o071d_id": ["15746778252119766"],
                        "textField_other": "must-preserve",
                    }
                }

        client = FakeClient()
        plan = [
            {
                "status": "READY",
                "recipient_instance_id": "recipient-1",
                "project_code": "SE322",
                "current_data": {
                    "radioField_mt6s9n3x": "导出F7",
                    "radioField_mt6s9n3x_id": "导出F7",
                    "selectField_mt6s9n3w": "SE322",
                    "selectField_mt6s9n3w_id": "SE322",
                    "employeeField_mt6o071d": ["旧负责人(旧id)"],
                    "employeeField_mt6o071d_id": ["old-owner"],
                    "textField_other": "must-preserve",
                },
                "target_project_code": "SE322",
                "target_recipient_names": ["李瑞如"],
                "target_recipient_user_ids": ["15746778252119766"],
            }
        ]

        apply_plan(client, plan, delay_seconds=0)

        self.assertEqual(client.update["radioField_mt6s9n3x"], "导出F7")
        self.assertEqual(client.update["selectField_mt6s9n3w"], "SE322")
        self.assertEqual(client.update["employeeField_mt6o071d"], ["15746778252119766"])
        self.assertNotIn("employeeField_mt6o071d_id", client.update)
        self.assertEqual(client.update["textField_other"], "must-preserve")


if __name__ == "__main__":
    unittest.main()
