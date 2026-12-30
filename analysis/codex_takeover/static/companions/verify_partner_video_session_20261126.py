from pathlib import Path
import copy
import hashlib
import json
import struct
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path[:0] = [str(CORE), str(CORE / "static"), str(HERE),
               str(HERE.parent / "mall"), str(HERE.parent / "skills")]
import test_partner_promotion_display_20261125 as display
import static.test_career_session_integration as integration
import partner_promotion_quests as promotion
import quest_protocol
from emulate_empty_actor import CPU, OUTPUT
from native_purchase_store import PurchaseStore

OUT = HERE / "partner_video_session_20261126.json"


def native_request(quest, actor, sequence):
    cpu = CPU(b"")
    destination, length = OUTPUT + 0x10000, OUTPUT + 0x20000
    mid = quest_protocol.COMMIT_REQ
    for offset, value, size in ((0, 0, 4), (4, mid, 4), (8, 0, 4),
                                (12, sequence, 4), (16, actor, 8), (24, mid, 4),
                                (28, quest, 4), (32, 0, 1), (41, 0, 4)):
        cpu.write(OUTPUT + offset, value, size)
    cpu.reg.update(rcx=OUTPUT, rdx=destination, r8=128, r9=length)
    code, _ = cpu.run(0x3cf19f0)
    if code != 0:
        raise ValueError(f"Saved native request encoder failed: {code}")
    wire = cpu.bytes(destination, cpu.read(length, 8))
    if len(wire) != 37 or wire[28:] != struct.pack(">IBI", quest, 0, 0):
        raise ValueError("Saved native commit request shape differs")
    if not any(call[1] == "0x3a8b0d0" for call in cpu.calls):
        raise ValueError("Saved native quest encoder was not called")
    return wire


def result(packets, quest):
    reply = next(p for p in packets if integration.op(p) == quest_protocol.COMMIT_RSP)
    if int.from_bytes(reply[12:16], "big") != quest:
        raise ValueError("Quest response identity differs")
    return int.from_bytes(reply[16:20], "big", signed=True)


def main():
    fixture = display.PartnerPromotionDisplayTests()
    fixture.setUp()
    records = []
    try:
        store = fixture.prepare(mask=1, watched=0, materials=0)
        actor = fixture.session.role["actor_id"]
        for index, (partner, (_, quest_ids, _)) in enumerate(promotion.PROMOTIONS.items(), 1):
            quest = quest_ids[1]
            request = native_request(quest, actor, index)
            state, saved = copy.deepcopy(store.state), store.path.read_bytes()
            invalid = integration.partner_request(quest_protocol.COMMIT_REQ, actor,
                                                  struct.pack(">IBII", quest, 0, 103, 0))
            rejected = fixture.session.handle_request(quest_protocol.COMMIT_REQ, invalid)
            fixture.assertEqual(result(rejected, quest), -1)
            fixture.assertEqual(store.state, state)
            fixture.assertEqual(store.path.read_bytes(), saved)
            with patch("native_inventory_store.atomic_replace", side_effect=OSError("video fixture disk full")):
                rejected = fixture.session.handle_request(quest_protocol.COMMIT_REQ, request)
            fixture.assertEqual(result(rejected, quest), -1)
            fixture.assertEqual(store.state, state)
            fixture.assertEqual(store.path.read_bytes(), saved)
            before_money = store.state.wallets["bound_silver"]
            accepted = fixture.session.handle_request(quest_protocol.COMMIT_REQ, request)
            fixture.assertEqual(result(accepted, quest), 0)
            row = store.state.partners["promotion_quests"][str(partner)]
            fixture.assertEqual((row["video_watched"], row["reward_mask"]), (1, 3))
            rows, committed = fixture.snapshot(accepted)
            fixture.assertIn(quest, committed)
            fixture.assertIn(quest_ids[2], rows)
            after_money = store.state.wallets["bound_silver"]
            fixture.assertEqual(after_money - before_money, 2_000_000)
            saved = store.path.read_bytes()
            repeated = fixture.session.handle_request(quest_protocol.COMMIT_REQ, request)
            fixture.assertEqual(result(repeated, quest), -1)
            fixture.assertEqual(store.path.read_bytes(), saved)
            fixture.assertEqual(store.state.wallets["bound_silver"], after_money)
            records.append(dict(partner_id=partner, quest_id=quest, wire=request.hex(),
                                actor=actor, entry_kind=0, reward_mask=0,
                                malformed_video_payload_rejected=True, disk_failure_rolled_back=True,
                                identical_request_retry_succeeded=True,
                                replay_did_not_grant_again=True, next_quest=quest_ids[2]))
        cold = PurchaseStore(store.path, store.actor, store.policies)
        fixture.assertEqual(cold.state.partners, store.state.partners)
        fixture.assertEqual(cold.state.wallets["bound_silver"], 12_000_000)
        rows, committed = display.read_snapshot(fixture.session.calendar.force_quick.snapshot(cold.state))
        fixture.assertEqual(set(rows), {ids[2] for _, ids, _ in promotion.PROMOTIONS.values()})
        fixture.assertTrue({ids[1] for _, ids, _ in promotion.PROMOTIONS.values()} <= committed)
        relogin = fixture.fresh()
        fixture.login(relogin)
        role = next(r for r in relogin.roles.roles if r["actor_id"] == actor)
        role["level"] = 107
        fixture.select(relogin, role)
        restored = relogin.active[2].store
        fixture.assertEqual(restored.state.partners, store.state.partners)
        fixture.assertEqual(restored.state.wallets["bound_silver"], 12_000_000)
        restored_rows, restored_committed = display.read_snapshot(
            relogin.calendar.force_quick.snapshot(restored.state))
        fixture.assertEqual(restored_rows.keys(), rows.keys())
        fixture.assertEqual(restored_committed, committed)
        report = dict(method="Saved native x64 request encoder interpreted in Python, then real isolated CareerSession route",
                      cases=records, cold_reload_matches=True, fresh_session_relogin_matches=True,
                      sources=[dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                               for path in (Path(__file__), CORE / "partner_promotion_quests.py",
                                            CORE / "quest_protocol.py", CORE / "career_session.py")],
                      limits=["Entry kind zero is an explicit test input; native role-state selection is not inferred.",
                              "Readiness is a temporary save fixture; no live video playback or server capture occurred.",
                              "This validates the video-click commit layout/path, not third-stage original event completion.",
                              "No production code/save/service/game/GM/Ghidra changed or started."])
        OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    finally:
        fixture.tearDown()
    print(json.dumps(dict(partners=len(records), cold_reload_matches=True, fresh_session_relogin_matches=True,
                          artifact=str(OUT)), ensure_ascii=False))


if __name__ == "__main__":
    main()
