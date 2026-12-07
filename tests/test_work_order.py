import json
from pathlib import Path
import re
import unittest

from scripts.validate_work_order import RISK_TIERS, WORK_ORDER_ID, validate_work_order

REPO_ROOT = Path(__file__).resolve().parents[1]


class WorkOrderValidationTests(unittest.TestCase):
    def test_example_is_valid(self) -> None:
        root = Path(__file__).resolve().parents[1]
        data = json.loads((root / "examples/tactical-dungeon/work-order.json").read_text(encoding="utf-8"))
        self.assertEqual([], validate_work_order(data))

    def test_scope_overlap_and_missing_fields_fail(self) -> None:
        data = {
            "work_order_id": "bad",
            "request_summary": "",
            "interpreted_goal": {},
            "source_of_truth": [],
            "in_scope": ["combat"],
            "out_of_scope": ["Combat"],
            "acceptance_criteria": [],
            "verification": [],
            "risk_tier": "high",
            "rollback": {},
        }
        errors = validate_work_order(data)
        self.assertGreaterEqual(len(errors), 8)
        self.assertTrue(any("overlap" in error for error in errors))
        self.assertTrue(any("forbidden_changes" in error for error in errors))

    def test_schema_and_validator_agree(self) -> None:
        schema = json.loads((REPO_ROOT / "schemas/work-order.schema.json").read_text(encoding="utf-8"))
        properties = schema["properties"]
        self.assertEqual(set(properties["risk_tier"]["enum"]), RISK_TIERS)
        for sample in ("WO-2026-0001", "WO-26-1", "wo-2026-0001", "WO-2026-00011"):
            self.assertEqual(bool(re.match(properties["work_order_id"]["pattern"], sample)), bool(WORK_ORDER_ID.match(sample)))
        example = json.loads((REPO_ROOT / "examples/tactical-dungeon/work-order.json").read_text(encoding="utf-8"))
        low_risk = dict(example, risk_tier="low")
        self.assertEqual([], validate_work_order(low_risk))
        not_enforced = set()
        for field in schema["required"]:
            data = dict(low_risk)
            data.pop(field)
            if not any(error.startswith(field) for error in validate_work_order(data)):
                not_enforced.add(field)
        # Known gap, to be reconciled by plan item 2-4: the schema always requires affected_systems,
        # the validator asks for it only at medium or high risk.
        self.assertEqual({"affected_systems"}, not_enforced)
        for parent in ("interpreted_goal", "rollback"):
            for child in properties[parent]["required"]:
                data = json.loads(json.dumps(low_risk))
                del data[parent][child]
                self.assertTrue(any(f"{parent}.{child}" in error for error in validate_work_order(data)), child)


if __name__ == "__main__":
    unittest.main()
