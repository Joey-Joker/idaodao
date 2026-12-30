"""Independent offline review probes. No client access and no real save files.

Prints observed behavior rather than changing the production modules.
"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json, sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from native_item_effects import ItemEffects
from native_wudu_advanced import WuduAdvanced
from wudu_pursuit_protocol import PursuitPlan
from test_wudu_dungeon import WuduDungeonTests, ACTOR
import test_dungeon_runtime as fixture


def observe():
    effect = ItemEffects(ACTOR, powers={9: (3898, 3898)})
    w = WuduAdvanced(ACTOR, clock=lambda: 100.)
    w.bind_power_effect(effect)
    w.bind_feique_planner(lambda target, flow, direction: PursuitPlan(
        b'invalid-wire-packet', ACTOR, 0x2000000000123, flow,
        'isolated-scene', (1, 1, 1, 0), (2, 2, 2, 0), 1., 'isolated-review'))
    out = w.handle_entry(17104001, 1, 0)
    result = dict(invalid_plan_packet={
        'accepted': w.last_result['accepted'],
        'invalid_packet_forwarded': b'invalid-wire-packet' in out,
        'custom0_after': effect.powers[9][0],
        'owned_buffs_after': sorted(w._buffs),
    })

    WuduDungeonTests.setUpClass()
    case = WuduDungeonTests(methodName='test_actual_auto_pursuit_half_resource_once_and_no_target_spoof')
    case.setUp()
    try:
        boss = case.ready(); case.mark()
        w, effect = case.controller()
        raw = fixture.request(17104001, 2, boss['actor'])
        assert case.rt.preflight(0x172, raw) is None
        out = w.handle_entry(17104001, 2, 0, boss['actor'])
        with patch.object(case.rt, '_commit', side_effect=OSError('isolated review failure')) as commit:
            try:
                accepted = case.rt.accepted(out)
            except OSError:
                result['durable_acceptance_failure'] = {
                    'custom0_after': effect.powers[9][0],
                    'owned_buffs_after': sorted(w._buffs),
                    'same_frame_retry_packets': len(w.handle_entry(17104001, 2, 0, boss['actor'])),
                    'all_return_packets_lost_to_exception': True,
                    'mp_cost': 0,
                }
            else:
                commit.assert_not_called()
                result['zero_mp_acceptance_recheck'] = {
                    'durable_commits': commit.call_count,
                    'return_packets': len(accepted),
                    'custom0_after': effect.powers[9][0],
                    'resource_sync_returned': any(int.from_bytes(p[4:8], 'big') == 0xda3 for p in accepted),
                }
        # Isolate a same-scene external death from native NPC's explicit clear.
        proposed = __import__('copy').deepcopy(case.rt.store.state)
        proposed.powers[0] = (0, proposed.powers[0][1])
        case.rt.store._commit(proposed)
        result['external_same_scene_death'] = {
            'mark_count_before_poll': len(case.rt.wudu_tracking.marks),
            'removal_packets': len(case.rt.wudu_tracking.poll()),
            'mark_count_after_poll': len(case.rt.wudu_tracking.marks),
            'scene_unchanged': case.rt.scene == case.c.npcs.scene,
        }
    finally:
        case.doCleanups()
    return result


if __name__ == '__main__':
    print(json.dumps(observe(), ensure_ascii=False, indent=2))
