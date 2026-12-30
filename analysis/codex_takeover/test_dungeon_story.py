"""Verification tests for 65-dungeon right-side objective tracker (0x138B/0x1391/0x139F) and voiced story cues (0x138D)."""
import os
import struct
import unittest
from types import SimpleNamespace

import native_dungeon_story as story
from native_dungeon_runtime import actor_id


def _packet_mids(packets):
    mids = []
    for p in packets:
        if len(p) >= 12 and not p.startswith(b'NOTICE:'):
            mids.append(struct.unpack_from('>I', p, 4)[0])
    return mids


class _FakeDungeonRuntime:
    def __init__(self, map_id, rows, *, instance=777, created=1700000000, actor=0x0001000000000001):
        self.instance = instance
        self.rows = rows
        self.index = 0
        self.boss = None
        self.context = {
            'id': instance,
            'map_id': map_id,
            'created': created,
            'phase': 'active',
            'dead': [],
        }
        self.mall = SimpleNamespace(actor=actor)
        self.events = []
        self.notices = []

    def emit(self, kind, **kw):
        """Matches real LocalServer._serve_connection.<locals>.emit(kind, **fields) signature."""
        self.events.append((kind, kw))

    def _notice(self, text):
        self.notices.append(text)
        return [b'NOTICE:' + text.encode('utf-8')]


class TestDungeonStoryAndObjectives(unittest.TestCase):
    def setUp(self):
        self._old_env = os.environ.get('TD_PVE_BOSS_AI')
        os.environ['TD_PVE_BOSS_AI'] = '1'

    def tearDown(self):
        if self._old_env is None:
            os.environ.pop('TD_PVE_BOSS_AI', None)
        else:
            os.environ['TD_PVE_BOSS_AI'] = self._old_env

    def test_01_catalog_covers_65_maps_with_valid_event_and_story_ids(self):
        cat = story.story_catalog()
        self.assertIsNotNone(cat)
        self.assertEqual(len(cat['maps']), 65)
        with_panels = sum(1 for m in cat['maps'].values() if m['panel_count'] > 0)
        with_dialogues = sum(1 for m in cat['maps'].values() if m['dialogue_func_count'] > 0)
        self.assertEqual(with_panels, 58)
        self.assertEqual(with_dialogues, 64)

        # Verify key high-tier raid 202572 毫端万象生
        wxs = cat['maps']['202572']
        self.assertEqual(wxs['event_id'], 13271)
        self.assertEqual(wxs['complete_section_id'], 10)
        self.assertEqual(wxs['bosses']['1']['section_id'], 2)
        self.assertEqual(wxs['bosses']['2']['section_id'], 5)
        self.assertEqual(wxs['bosses']['3']['section_id'], 8)
        self.assertTrue(wxs['bosses']['1']['has_path_link'])
        self.assertIsNotNone(wxs['bosses']['1']['intro_func'])
        self.assertIsNotNone(wxs['bosses']['1']['mid_func'])
        self.assertIsNotNone(wxs['bosses']['1']['outro_func'])

    def test_02_full_lifecycle_packets_on_wanxiangsheng(self):
        rows = [
            {'boss_id': 1, 'name': '云中君'},
            {'boss_id': 2, 'name': '孔清瑟'},
            {'boss_id': 3, 'name': '裴瑜'},
        ]
        rt = _FakeDungeonRuntime(202572, rows)

        # 1. Scene enter -> sends 0x138B (full_data), 0x1391 (actor_join), 0x139F (notify_section=2)
        enter_pkts = story.on_scene_loaded(rt)
        mids = _packet_mids(enter_pkts)
        self.assertIn(0x138B, mids)
        self.assertIn(0x1391, mids)
        self.assertIn(0x139F, mids)
        sec_pkt = next(p for p in enter_pkts if not p.startswith(b'NOTICE:') and struct.unpack_from('>I', p, 4)[0] == 0x139F)
        self.assertEqual(struct.unpack_from('>i', sec_pkt, 12)[0], 2)

        # 2. Spawn boss 1 + approach within 40m -> fires 0x138D intro voiced dialogue ONCE
        b1 = {'actor': actor_id(rt.instance, 1), 'row': rows[0], 'hp': (1000, 1000), 'physical': (0.0, 0.0, 0.0, 0), 'aggro': False}
        rt.boss = b1
        story.on_boss_spawned(rt, b1)
        # Too far (60m) -> no intro yet
        self.assertEqual(story.tick_story(rt, b1, (6000.0, 0.0, 0.0, 0), 10.0), [])
        # Close (20m) -> fires 0x138D intro dialogue!
        intro_pkts = story.tick_story(rt, b1, (2000.0, 0.0, 0.0, 0), 11.0)
        self.assertEqual(_packet_mids(intro_pkts), [0x138D])
        # Second tick -> deduplicated!
        self.assertEqual(story.tick_story(rt, b1, (1000.0, 0.0, 0.0, 0), 12.0), [])

        # 3. Enter Phase 2 -> fires 0x138D mid taunt dialogue ONCE
        mid_pkts = story.on_boss_phase(rt, b1, 2)
        self.assertEqual(_packet_mids(mid_pkts), [0x138D])
        self.assertEqual(story.on_boss_phase(rt, b1, 3), [])

        # 4. Defeat boss 1 -> fires 0x138D outro dialogue + advances 0x139F to Boss 2 (section 5)!
        rt.context['dead'].append(b1['actor'])
        defeat1_pkts = story.on_boss_defeated(rt, b1, final=False)
        self.assertIn(0x138D, _packet_mids(defeat1_pkts))
        self.assertIn(0x139F, _packet_mids(defeat1_pkts))
        sec2_pkt = next(p for p in defeat1_pkts if not p.startswith(b'NOTICE:') and struct.unpack_from('>I', p, 4)[0] == 0x139F)
        self.assertEqual(struct.unpack_from('>i', sec2_pkt, 12)[0], 5)
        # Idempotent: calling on_boss_defeated again on the same boss emits nothing!
        self.assertEqual(story.on_boss_defeated(rt, b1, final=False, notify_next=True), [])

        # 5. Defeat final boss 3 -> fires outro + advances 0x139F to complete section 10!
        rt.index = 2
        b3 = {'actor': actor_id(rt.instance, 3), 'row': rows[2], 'hp': (0, 1000), 'physical': (0.0, 0.0, 0.0, 0)}
        rt.context['dead'].append(b3['actor'])
        rt.context['phase'] = 'complete'
        defeat3_pkts = story.on_boss_defeated(rt, b3, final=True)
        self.assertIn(0x138D, _packet_mids(defeat3_pkts))
        sec_done = next(p for p in defeat3_pkts if not p.startswith(b'NOTICE:') and struct.unpack_from('>I', p, 4)[0] == 0x139F)
        self.assertEqual(struct.unpack_from('>i', sec_done, 12)[0], 10)

        # 6. Leave dungeon -> emits 0x1392 (actor_leave) cleanly!
        leave_pkts = story.on_leave(rt)
        self.assertEqual(_packet_mids(leave_pkts), [0x1392])
        self.assertEqual(story.on_leave(rt), [])

        # Verify all 3 dialogue events used non-colliding dialogue_kind kwarg
        dialogues = [kw.get('dialogue_kind') for ev, kw in rt.events if ev == 'dungeon_story_dialogue']
        self.assertEqual(dialogues, ['intro', 'mid', 'outro', 'outro'])

    def test_04_sync_progress_catches_modern_career_and_peacock_kills(self):
        rows = [
            {'boss_id': 1, 'name': '云中君', 'position': {'x': 202300, 'y': 177000}},
            {'boss_id': 2, 'name': '孔清瑟', 'position': {'x': 185000, 'y': 162000}},
            {'boss_id': 3, 'name': '裴瑜', 'position': {'x': 170000, 'y': 150000}},
        ]
        rt = _FakeDungeonRuntime(202572, rows)
        story.on_scene_loaded(rt)
        self.assertEqual(rt._story_section, 2)

        # Simulate modern career skill / Peacock kill that bypasses native_dungeon_runtime:1819:
        # sets boss hp to 0 and adds actor to context['dead'] without calling on_boss_defeated.
        b1 = {'actor': actor_id(rt.instance, 1), 'row': rows[0], 'hp': (0, 1500000), 'physical': (202300.0, 177000.0, 0.0, 0)}
        rt.boss = b1
        rt.context['dead'].append(b1['actor'])

        pkts = story.sync_progress(rt)
        mids = _packet_mids(pkts)
        self.assertIn(0x138D, mids)  # Outro voiced dialogue
        self.assertIn(0x139F, mids)  # Panel switched to Boss 2!
        sec_pkt = next(p for p in pkts if not p.startswith(b'NOTICE:') and struct.unpack_from('>I', p, 4)[0] == 0x139F)
        self.assertEqual(struct.unpack_from('>i', sec_pkt, 12)[0], 5)
        self.assertTrue(any('下一位：孔清瑟' in n for n in rt.notices))
        # Subsequent poll ticks emit nothing (no duplicates!)
        self.assertEqual(story.sync_progress(rt), [])
        rt.boss = None
        rt.index = 1
        self.assertEqual(story.sync_progress(rt), [])

        # Simulate Boss 2 killed via mechanic that despawns boss before poll_replies runs
        rt.context['dead'].append(actor_id(rt.instance, 2))
        rt.index = 2
        pkts2 = story.sync_progress(rt)
        self.assertIn(0x138D, _packet_mids(pkts2))
        self.assertIn(0x139F, _packet_mids(pkts2))
        sec_pkt3 = next(p for p in pkts2 if not p.startswith(b'NOTICE:') and struct.unpack_from('>I', p, 4)[0] == 0x139F)
        self.assertEqual(struct.unpack_from('>i', sec_pkt3, 12)[0], 8)
        self.assertTrue(any('下一位：裴瑜' in n for n in rt.notices))
        self.assertEqual(story.sync_progress(rt), [])

        # Simulate Boss 3 killed -> advances to complete section 10!
        rt.context['dead'].append(actor_id(rt.instance, 3))
        rt.context['phase'] = 'complete'
        pkts3 = story.sync_progress(rt)
        self.assertIn(0x138D, _packet_mids(pkts3))
        self.assertIn(0x139F, _packet_mids(pkts3))
        sec_done = next(p for p in pkts3 if not p.startswith(b'NOTICE:') and struct.unpack_from('>I', p, 4)[0] == 0x139F)
        self.assertEqual(struct.unpack_from('>i', sec_done, 12)[0], 10)
        self.assertEqual(story.sync_progress(rt), [])

    def test_05_reenter_partially_cleared_dungeon_starts_on_next_boss_without_replaying_old_outro(self):
        rows = [
            {'boss_id': 1, 'name': '云中君'},
            {'boss_id': 2, 'name': '孔清瑟'},
            {'boss_id': 3, 'name': '裴瑜'},
        ]
        rt = _FakeDungeonRuntime(202572, rows)
        rt.context['dead'].append(actor_id(rt.instance, 1))
        rt.index = 1
        enter_pkts = story.on_scene_loaded(rt)
        sec_pkt = next(p for p in enter_pkts if not p.startswith(b'NOTICE:') and struct.unpack_from('>I', p, 4)[0] == 0x139F)
        self.assertEqual(struct.unpack_from('>i', sec_pkt, 12)[0], 5)
        # sync_progress must NOT replay Boss 1's outro or re-emit notices
        self.assertEqual(story.sync_progress(rt), [])

    def test_03_event_int_progress_slots_and_non_dungeon_isolation(self):
        # 10906 普通龙首山 uses slot 6 for 谢晋!
        rows = [{'boss_id': 1, 'name': '奔雷锤 谢晋'}, {'boss_id': 2, 'name': '快刀 许季鹰'}]
        rt = _FakeDungeonRuntime(10906, rows)
        rt.context['dead'].append(actor_id(rt.instance, 1))
        mstory = story.map_story(rt)
        counts = story._event_counts(rt, mstory)
        self.assertEqual(counts[5], 1)  # slot 6 -> index 5 marked 1/1!

        # Non-dungeon modes (Tianbofu, Shensi, Yulingong, Heart Sword) must NOT be touched!
        for ctx in (
            {'id': 1, 'map_id': 754000, 'phase': 'active', 'dead': []},
            {'id': 1, 'map_id': 10906, 'phase': 'active', 'dead': [], 'shensi': {'level': 1}},
            {'id': 1, 'map_id': 10906, 'phase': 'active', 'dead': [], 'yulingong': {'level': 1}},
            {'id': 1, 'map_id': 10190, 'phase': 'active', 'dead': [], 'heart_sword': {}},
        ):
            r2 = _FakeDungeonRuntime(ctx['map_id'], rows)
            r2.context = ctx
            self.assertFalse(story.is_regular_dungeon(r2))
            self.assertEqual(story.on_scene_loaded(r2), [])


if __name__ == '__main__':
    unittest.main()
