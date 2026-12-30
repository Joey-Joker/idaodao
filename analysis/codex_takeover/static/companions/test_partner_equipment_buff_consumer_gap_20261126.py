"""Bounded read-only evidence for the unresolved equipment-to-Buff edge."""

import hashlib
import sys
import unittest
from pathlib import Path


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import partner_buff_persist_consumer_20261126 as evidence


HISTORICAL_PRODUCTION = (HERE.parent.parent / "backups/companion_goal_five_20261126"
                         / "agent_equipment_effects/partner_equipment_effects.py")
PRODUCTION_SHA256 = (
    "7ba6efd68fad262ca93b345c4282815b6997f420e363523c068068bf801c8a27"
)

KNOWN_BUFF_EDGES = (
    "call 0x1a337b0",
    "call 0x1a33e80",
    "call 0x1b1e320",
    "call 0x2f8f340",
    "call 0x2f8dc00",
)

C50_CANDIDATES = {
    0x2BB6380: (
        "mov eax, dword ptr [r14 + 0xc50]",
        "cmp eax, dword ptr [r14 + 0xc54]",
    ),
    0x2B83E80: (
        "mov r10, qword ptr [r9 + 0xc50]",
        "mov rcx, qword ptr [r9 + 0xc58]",
    ),
    0x2AB7B80: (
        "mov rax, qword ptr [r14 + 0xc48]",
        "mov r8, qword ptr [r14 + 0xc50]",
    ),
    0x244BBB0: (
        "mov rbx, qword ptr [rax + 0xc50]",
    ),
    0x16DD931: (
        "mov rax, qword ptr [rcx + 0xc50]",
    ),
    0x25620D0: (
        "mov rcx, qword ptr [rsi + 0xc50]",
        "mov rax, qword ptr [rsi + 0xc48]",
    ),
}


class PartnerEquipmentBuffConsumerGapTests(unittest.TestCase):
    def setUp(self):
        self.native = evidence.Native()

    def tearDown(self):
        self.native.close()

    def test_production_module_is_unchanged(self):
        # 保留原取证测试ID和SHA；约束历史输入，不冻结已获授权修改的生产文件。
        self.assertEqual(
            hashlib.sha256(HISTORICAL_PRODUCTION.read_bytes()).hexdigest(),
            PRODUCTION_SHA256,
        )

    def test_known_direct_buff_edges_are_absent_from_c50_candidates(self):
        for va, expected in C50_CANDIDATES.items():
            with self.subTest(function=hex(va)):
                instructions = self.native.function(va)["instructions"]
                for line in expected:
                    self.assertTrue(any(line in instruction for instruction in instructions), line)
                self.assertFalse(
                    any(edge in line for line in instructions for edge in KNOWN_BUFF_EDGES),
                    hex(va),
                )

    def test_c50_candidate_storage_shapes_remain_distinct(self):
        bodies = {
            va: self.native.function(va)["instructions"]
            for va in C50_CANDIDATES
        }
        for va, line in (
            (0x2BB6380, "mov eax, dword ptr [r14 + 0xc50]"),
            (0x2BB6380, "cmp eax, dword ptr [r14 + 0xc54]"),
            (0x2AB7B80, "mov rax, qword ptr [r14 + 0xc48]"),
            (0x2AB7B80, "mov r8, qword ptr [r14 + 0xc50]"),
            (0x25620D0, "mov rcx, qword ptr [rsi + 0xc50]"),
            (0x25620D0, "mov rax, qword ptr [rsi + 0xc48]"),
            (0x16DD931, "call rax"),
        ):
            self.assertTrue(any(line in instruction for instruction in bodies[va]), line)

    def test_saved_code_has_no_direct_caller_of_persist_consumer(self):
        refs = evidence.references(
            self.native,
            {0x1A33E80: "PersistFunc consumer"},
            rip=False,
        )
        self.assertEqual([], refs)


if __name__ == "__main__":
    unittest.main()
