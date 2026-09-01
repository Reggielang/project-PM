import unittest


class ProfessionalSummarySyncTests(unittest.TestCase):
    def _summary(self):
        from scripts.sync_professional_summary import SUMMARY_FIELDS

        return {
            "质量": {"profession": "质量", "names": ["质量甲"], "declared_count": 1, "source_row": 2},
            "工艺": {"profession": "工艺", "names": ["工艺甲"], "declared_count": 1, "source_row": 3},
            "药理": {"profession": "药理", "names": ["药理甲"], "declared_count": 1, "source_row": 4},
        }

    def _f1(self):
        return [
            {
                "data": {
                    "employeeField_mss9egan": ["工艺甲"],
                    "employeeField_mss9egan_id": ["uid-process"],
                    "employeeField_mtbeup5e": ["质量甲"],
                    "employeeField_mtbeup5e_id": ["uid-quality"],
                    "employeeField_mtbeup5f": ["药理甲"],
                    "employeeField_mtbeup5f_id": ["uid-pharma"],
                }
            }
        ]

    def test_build_plan_creates_one_summary_instance_with_user_ids(self):
        from scripts.sync_professional_summary import SUMMARY_FIELDS, build_plan

        plan = build_plan(self._summary(), self._f1(), [])

        self.assertEqual(plan["status"], "CREATE")
        self.assertEqual(plan["target_payload"][SUMMARY_FIELDS["质量"]], ["uid-quality"])
        self.assertEqual(plan["target_payload"][SUMMARY_FIELDS["工艺"]], ["uid-process"])
        self.assertEqual(plan["target_payload"][SUMMARY_FIELDS["药理"]], ["uid-pharma"])

    def test_build_plan_is_idempotent_for_matching_existing_instance(self):
        from scripts.sync_professional_summary import SUMMARY_FIELDS, build_plan

        existing = [{
            "inst_id": "summary-1",
            "data": {
                SUMMARY_FIELDS["质量"]: ["质量甲"],
                SUMMARY_FIELDS["质量"] + "_id": ["uid-quality"],
                SUMMARY_FIELDS["工艺"]: ["工艺甲"],
                SUMMARY_FIELDS["工艺"] + "_id": ["uid-process"],
                SUMMARY_FIELDS["药理"]: ["药理甲"],
                SUMMARY_FIELDS["药理"] + "_id": ["uid-pharma"],
            },
        }]

        plan = build_plan(self._summary(), self._f1(), existing)

        self.assertEqual(plan["status"], "ALREADY_SAME")
        self.assertEqual(plan["target_instance_id"], "summary-1")

    def test_build_plan_accepts_yida_member_reordering(self):
        from scripts.sync_professional_summary import SUMMARY_FIELDS, build_plan

        existing = [{
            "inst_id": "summary-1",
            "data": {
                SUMMARY_FIELDS["质量"] + "_id": ["uid-quality"],
                SUMMARY_FIELDS["工艺"] + "_id": ["uid-process"],
                # 单人字段也覆盖了宜搭可能自动调整成员顺序的回读路径。
                SUMMARY_FIELDS["药理"] + "_id": ["uid-pharma"],
            },
        }]

        plan = build_plan(self._summary(), self._f1(), existing)

        self.assertEqual(plan["status"], "ALREADY_SAME")

    def test_duplicate_target_is_blocked(self):
        from scripts.sync_professional_summary import build_plan

        duplicate = [{"inst_id": "summary-1", "data": {}}, {"inst_id": "summary-2", "data": {}}]
        plan = build_plan(self._summary(), self._f1(), duplicate)

        self.assertEqual(plan["status"], "TARGET_DUPLICATE")

    def test_update_uses_canonical_ids_and_preserves_unknown_fields(self):
        from scripts.sync_professional_summary import SUMMARY_FIELDS, apply_plan

        class FakeClient:
            def __init__(self):
                self.update = None

            def put(self, form_uuid, instance_id, update):
                self.update = update
                return 200, "{}"

            def fetch_inst(self, form_uuid, instance_id):
                return {"formData": {
                    SUMMARY_FIELDS["质量"] + "_id": ["uid-quality"],
                    SUMMARY_FIELDS["工艺"] + "_id": ["uid-process"],
                    SUMMARY_FIELDS["药理"] + "_id": ["uid-pharma"],
                }}

        plan = {
            "status": "UPDATE",
            "target_instance_id": "summary-1",
            "current_data": {
                SUMMARY_FIELDS["质量"]: ["旧质量"],
                SUMMARY_FIELDS["质量"] + "_id": ["old-quality"],
                "textField_other": "preserve",
            },
            "target_payload": {
                SUMMARY_FIELDS["质量"]: ["uid-quality"],
                SUMMARY_FIELDS["工艺"]: ["uid-process"],
                SUMMARY_FIELDS["药理"]: ["uid-pharma"],
            },
        }
        client = FakeClient()
        apply_plan(client, plan, delay_seconds=0)

        self.assertEqual(plan["write_status"], "VERIFIED_UPDATED")
        self.assertEqual(client.update[SUMMARY_FIELDS["质量"]], ["uid-quality"])
        self.assertNotIn(SUMMARY_FIELDS["质量"] + "_id", client.update)
        self.assertEqual(client.update["textField_other"], "preserve")


if __name__ == "__main__":
    unittest.main()
