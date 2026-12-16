"""第九轮：核对单次见闻 type70 的成功终态与地图展示边界。"""
from copy import deepcopy
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from achievement_catalog import catalog, event_requirements, single_jianwen_event_maps, story_jianwen_quests
from achievement_events import record_changes
from achievement_progress import Conditions
from achievement_protocol import BATCH_COMPLETE_REQ
from native_achievements import handle_completion
from native_gifts import Gifts
from native_items import NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, State
from native_quick_events import apply_rules, completed_events
from static.test_native_gifts import ROLE, error as gift_error, request as gift_request
from story_opening import EVENT_END, PAID, SCHOOL_PATHS


class NinthJianwenAuditTests(unittest.TestCase):
    def state(self):
        return State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})

    def test_type70_uses_only_authoritative_story_completion_rows(self):
        required_maps = {row['iAchvReqParam1'] for row in event_requirements()[70]}
        quests = story_jianwen_quests()
        implemented_maps = {row['world_map'] for row in quests.values()}

        self.assertEqual(required_maps, {10001, 10002, 10010, 10011, 10013})
        self.assertEqual(len(quests), 8)
        self.assertEqual(implemented_maps, {10002, 10010, 10011, 10013})
        self.assertEqual(required_maps - implemented_maps, {10001})
        self.assertTrue(all(qid in EVENT_END for qid in quests))

    def test_story_commit_done_checkpoint_replays_idempotently(self):
        previous = self.state()
        previous.story_opening = dict(quest=16203, since=1, bits=0)
        proposed = deepcopy(previous)
        proposed.story_opening['bits'] = EVENT_END[16203]

        record_changes(previous, proposed, SimpleNamespace(wall_clock=lambda: 1_900_000_000))
        counters = proposed.achievements['counters']
        self.assertEqual(counters['390'], 3)
        self.assertEqual(counters.get('416', 0), 0)

        record_changes(proposed, proposed, SimpleNamespace(wall_clock=lambda: 1_900_000_000))
        self.assertEqual(proposed.achievements['counters'], counters)

    def test_event_table_has_display_and_prerequisite_metadata_only(self):
        source = (ROOT / 'static/charm/EventConfigTable.xml').read_text(encoding='utf8')
        quests = story_jianwen_quests()
        for event_id in {row['event'] for row in quests.values()}:
            match = re.search(rf'<m_Items[^>]*EventID="{event_id}"[^>]*>', source)
            self.assertIsNotNone(match, event_id)
            line = match.group(0)
            self.assertIn('EEventLoopType="eELT_SINGLE"', line)
            self.assertIn('IsJianWen="FALSE"', line)
            self.assertIn('EEventResourceType="eERT_JIANWEN"', line)
            self.assertIn('AttendConditionScript1=', line)

    def test_plot_table_points_do_not_supply_a_success_receipt(self):
        source = (ROOT / 'static/charm/PlotTable_jianwen.xml').read_text(encoding='utf8')
        data = json.loads((ROOT / 'static/achievements/story_jianwen.json').read_text(encoding='utf8'))
        plot_ids = [plot_id for row in data['rows'].values() for plot_id in row['plots']]
        for plot_id in plot_ids:
            match = re.search(rf'<stPlotRes[^>]*iPlotId="{plot_id}"[^>]*>', source)
            self.assertIsNotNone(match, plot_id)
            line = match.group(0)
            self.assertIn('iMapID=', line)
            self.assertIn('MmapPosX=', line)
            self.assertIn('MmapPosY=', line)
            self.assertIn('eType="EPST_JIANWEN"', line)
            self.assertIn('iEventId=', line)

    def test_cross_region_jianwen_uses_the_map_with_the_completion_description(self):
        worlds = single_jianwen_event_maps()
        self.assertEqual(worlds[14050], 10013)  # 情两难·意气行江湖
        self.assertEqual(worlds[19131], 10011)  # 少年游·绝智以玄同

    def test_qinchuan_gift_dongyue_completions_are_claimable_after_cold_reload(self):
        # 使用已确认的终点。其他地图的过程线索不用于决定完成归属。
        terminals = {19056: 3040, 19057: 3046, 19058: 3049, 19059: 3050, 19060: 3051}
        plots = (ROOT / 'static/charm/PlotTable_jianwen.xml').read_text(encoding='utf8')
        for event_id, plot_id in terminals.items():
            match = re.search(rf'<stPlotRes[^>]*iPlotId="{plot_id}"[^>]*>', plots)
            self.assertIsNotNone(match, plot_id)
            self.assertIn(f'iEventId="{event_id}"', match[0])
            self.assertIn('iMapID="10002"', match[0])
            self.assertIn('bShowEventPrize="TRUE"', match[0])

        now = 1_700_000_000
        role = dict(ROLE, level=150)
        requirement = catalog()['requirements']['389']
        policies = MallCatalog().policies
        gifts_catalog = dict(items={}, unsupported={})
        apply_rules(gifts_catalog)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'role.json'

            def open_store(initial_items=()):
                return PurchaseStore(path, role['actor_id'], policies, initial_items=initial_items,
                                     wall_clock=lambda: now, mono_clock=lambda: 100)

            store = open_store([NormalItem(10517300, 81, 1, 0, flags=1)])
            draft = deepcopy(store.state)
            route = SCHOOL_PATHS[role['career']]
            completed_quests = route[:route.index(2002)]
            self.assertIn(9015, completed_quests)
            past_paid = PAID.intersection(completed_quests)
            draft.story_opening = dict(quest=2002, route=role['career'], since=now, bits=0,
                                       receipt=[f'{qid:032x}.{qid:064x}' for qid in sorted(past_paid)])
            store._commit(draft)
            self.assertEqual(Conditions(store.state, role).value(requirement), 1)

            bag = SimpleNamespace(items={})
            mall = SimpleNamespace(actor=store.actor, store=store, items=SimpleNamespace(bag=bag),
                                   snapshot_packets=lambda: [], money=lambda: b'')

            def restore():
                bag.items = {(item.container, item.position): item for item in mall.store.state.items}

            mall._restore = restore
            restore()
            region = SimpleNamespace(scene_ready=True, travel=SimpleNamespace(deadline=None),
                calendar=SimpleNamespace(force_quick=SimpleNamespace(snapshot=lambda _state: b'')))
            gifts = Gifts(mall, role, 'dongyue-test', lambda *_args, **_kwargs: None,
                          catalog=gifts_catalog, region_context=region)

            def use_gift(template_id):
                item, = (item for item in mall.store.state.items if item.template_id == template_id)
                packet = gift_request(tick=template_id, slot=item.position, actor=mall.actor)
                self.assertEqual(gift_error(gifts.handle_request(0x3E80, packet)), 0, template_id)
                return packet

            for template_id in range(10517300, 10517307):
                use_gift(template_id)
            previous_events = completed_events(store.state.quick_events)
            previous_count = Conditions(store.state, role).value(requirement)
            packet = use_gift(10517307)

            mall.store = open_store()
            restore()
            self.assertEqual(mall.store.state.quick_events['groups']['9']['source'], 10517307)
            quick_done = completed_events(mall.store.state.quick_events)
            self.assertTrue(terminals.keys() <= quick_done - previous_events)
            # 普通剧情和快捷回执都包含「俏佳人·青龙潭救美」。
            self.assertIn(story_jianwen_quests()[9015]['event'], quick_done)
            saved = path.read_bytes()
            self.assertEqual(gift_error(gifts.handle_request(0x3E80, packet)), 0)
            self.assertEqual(path.read_bytes(), saved)
            count = Conditions(mall.store.state, role).value(requirement)
            self.assertEqual(count - previous_count, len(terminals))
            self.assertEqual(count, 17)

            quick_only = deepcopy(mall.store.state)
            quick_only.story_opening = {}
            quick_only.achievements.get('counters', {}).pop('389', None)
            self.assertEqual(Conditions(quick_only, role).value(requirement), 17)

            achievement_ids = (1022, 1023, 1024, 1025)
            body = struct.pack('>5I', len(achievement_ids), *achievement_ids)
            mid = BATCH_COMPLETE_REQ
            claim = struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, mall.actor, mid) + body
            replies = handle_completion(mall, role, lambda *_args, **_kwargs: None,
                                        mid, claim)
            self.assertEqual(struct.unpack_from('>I', replies[0], 12), (len(achievement_ids),))
            rows = struct.iter_unpack('>IiI', replies[0][16:16 + 12 * len(achievement_ids)])
            self.assertEqual(list(rows), [(aid, 0, now) for aid in achievement_ids])
            completed = open_store().state.achievements['completed']
            self.assertEqual({aid: completed.get(str(aid)) for aid in achievement_ids},
                             dict.fromkeys(achievement_ids, now))


if __name__ == '__main__':
    unittest.main()
