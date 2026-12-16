"""本地历史纯模块验收；只用内存草稿/JSON往返，不启动宿主或读取角色存档。"""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))

from yulingong_catalog import campaign_nodes, resources
import yulingong_final as final
import yulingong_history as history
from yulingong_state import local_initial


def draft():
    return NS(travel={'yulingong': {'cleared_nodes': [], 'local': local_initial()}},
              wallets={'native_money_27': 1000}, items=['untouched'])


def challenge(value, route_id=1, node_id=1, *, training=False):
    run = dict(level=route_id, node_id=node_id, training=training)
    if resources()['route_levels'].get(str(route_id)) == 11:
        run['final'] = final.snapshot({}, route_id, node_id)
    value.travel['instance'] = dict(id=12345, phase='complete', yulingong=run)


def win(value, route_id=1, node_id=1, *, now=100, score=None):
    challenge(value, route_id, node_id)
    return history.record_victory(value, now=now, final_score=score)


class YulingongHistoryTests(unittest.TestCase):
    def test_initial_and_empty_read_only_projections_are_fresh(self):
        a, b = history.initial(), history.initial()
        a['first_pass']['1'] = {'route_id': 1, 'at': 100}
        self.assertEqual(b['first_pass'], {})
        for value in (NS(travel={}), draft()):
            before = copy.deepcopy(value)
            panel = history.panel_snapshot(value)
            self.assertTrue(panel['local_rules'])
            self.assertEqual((panel['highest_level'], panel['highest_master_node_id']), (0, 0))
            for key in ('first_pass', 'final_best', 'seasons', 'rankings', 'world_first_pass'):
                self.assertEqual(panel[key], [])
            panel['rankings'].append({'fake': 1})
            self.assertEqual(history.panel_snapshot(value)['rankings'], [])
            self.assertEqual(value, before)
        self.assertIsNone(history.validate_history(b))

    def test_first_formal_clear_preserves_exact_epoch_and_repeat_is_noop(self):
        value = draft()
        result = win(value, now=0)
        self.assertTrue(result['changed'])
        record = value.travel['yulingong']['local']['history']
        self.assertEqual(record['first_pass'], {'1': {'route_id': 1, 'at': 0}})
        self.assertEqual(record['seasons'], {})
        before = copy.deepcopy(value)
        self.assertFalse(history.record_victory(value, now=100)['changed'])
        self.assertEqual(value, before)
        history.validate_history(record)

    def test_training_never_initializes_or_changes_history_even_for_final(self):
        value = draft()
        for route_id, node_id in ((1, 1), (11, 3501)):
            challenge(value, route_id, node_id, training=True)
            before = copy.deepcopy(value)
            self.assertFalse(history.record_victory(value, now=100)['changed'])
            self.assertEqual(value, before)
            self.assertNotIn('history', value.travel['yulingong']['local'])
        win(value)
        challenge(value, training=True)
        before = copy.deepcopy(value)
        self.assertFalse(history.record_victory(value, now=200)['changed'])
        self.assertEqual(value, before)

    def test_ordinary_node_does_not_claim_that_its_route_is_completed(self):
        value = draft()
        node_id = campaign_nodes(10)[0][0]
        result = win(value, 10, node_id)
        self.assertEqual((result['highest_level'], result['highest_master_node_id']), (0, 0))
        self.assertEqual(value.travel['yulingong']['local']['history']['first_pass'][str(node_id)]['at'], 100)

    def test_master_progress_is_monotonic_and_uses_level_not_route_id(self):
        value = draft()
        for route_id in (1, 3, 2):
            win(value, route_id, campaign_nodes(route_id)[1])
        panel = history.panel_snapshot(value)
        self.assertEqual((panel['highest_level'], panel['highest_master_node_id']),
                         (3, campaign_nodes(3)[1]))
        win(value, 110, campaign_nodes(110)[1], score=0)
        win(value, 11, campaign_nodes(11)[1], score=0)
        panel = history.panel_snapshot(value)
        self.assertEqual(panel['highest_level'], 11)
        self.assertNotEqual(panel['highest_level'], 110)
        self.assertEqual(panel['highest_master_node_id'], campaign_nodes(110)[1])
        history.validate_history(value.travel['yulingong']['local']['history'])

    def test_all_catalog_route_masters_are_accepted_with_real_identity(self):
        for route, level in resources()['route_levels'].items():
            route_id = int(route)
            with self.subTest(route=route_id):
                value = draft()
                master = campaign_nodes(route_id)[1]
                result = win(value, route_id, master, score=0 if level == 11 else None)
                self.assertEqual((result['highest_level'], result['highest_master_node_id']),
                                 (level, master))
                history.validate_history(value.travel['yulingong']['local']['history'])

    def test_legacy_clear_date_stays_unknown_and_query_does_not_backfill(self):
        master = campaign_nodes(2)[1]
        value = NS(travel={'yulingong': {'cleared_nodes': [1, master]}})
        before = copy.deepcopy(value)
        panel = history.panel_snapshot(value)
        self.assertEqual((panel['highest_level'], panel['highest_master_node_id']), (2, master))
        self.assertEqual(panel['unrecorded_cleared_nodes'], [1, master])
        self.assertEqual(value, before)
        win(value, now=200)
        saved = value.travel['yulingong']['local']['history']
        self.assertIsNone(saved['first_pass']['1']['at'])
        self.assertEqual(saved['highest_level'], 2)
        self.assertEqual(history.panel_snapshot(value)['unrecorded_cleared_nodes'], [master])
        history.validate_history(saved)
        self.assertFalse(history.record_victory(value, now=300)['changed'])
        self.assertIsNone(saved['first_pass']['1']['at'])

    def test_final_uses_host_score_and_preserves_first_best_on_tie_or_lower(self):
        value = draft()
        for score, now in ((0, 10), (50, 20), (50, 30), (40, 40)):
            win(value, 11, 3501, now=now, score=score)
        saved = value.travel['yulingong']['local']['history']
        self.assertEqual(saved['first_pass']['3501']['at'], 10)
        self.assertEqual(saved['final_best'], {'11:3501': {'score': 50, 'at': 20}})
        self.assertFalse(history.record_victory(value, now=50, final_score=50)['changed'])
        history.validate_history(saved)

    def test_final_score_can_come_directly_from_existing_final_module(self):
        value = draft()
        challenge(value, 11, 3501)
        run = value.travel['instance']['yulingong']['final']
        run['boss_value'] = 100
        local = value.travel['yulingong']['local']
        scored = final.record_victory(local, run)
        history.record_victory(value, now=123, final_score=scored['score'])
        self.assertEqual(local['history']['final_best']['11:3501'], {'score': 100, 'at': 123})
        self.assertEqual(local['final']['11:3501']['highest_score'], 100)

    def test_read_only_final_projection_uses_canonical_saved_best_without_faking_time(self):
        value = draft()
        local = value.travel['yulingong']['local']
        run = final.snapshot(local, 11, 3501)
        run['boss_value'] = 100
        final.record_victory(local, run)
        before = copy.deepcopy(value)
        panel = history.panel_snapshot(value)
        self.assertEqual(panel['final_best'],
                         [{'route_id': 11, 'node_id': 3501, 'score': 100, 'at': None}])
        self.assertEqual(value, before)
        self.assertNotIn('history', local)
        win(value, 11, 3501, now=200, score=50)
        panel = history.panel_snapshot(value)
        self.assertEqual(panel['final_best'][0]['score'], 100)
        self.assertIsNone(panel['final_best'][0]['at'])
        self.assertEqual(local['history']['final_best']['11:3501']['score'], 50)

    def test_seasons_preserve_prior_records_and_never_invent_season_identity(self):
        value = draft()
        local = value.travel['yulingong']['local']
        local['season'] = {'id': 6}
        win(value, 2, campaign_nodes(2)[1])
        local['season']['id'] = 7
        win(value, 1, campaign_nodes(1)[1])
        saved = local['history']
        self.assertEqual(saved['seasons'], {
            '6': {'highest_level': 2, 'highest_master_node_id': campaign_nodes(2)[1]},
            '7': {'highest_level': 1, 'highest_master_node_id': campaign_nodes(1)[1]}})
        self.assertEqual(saved['highest_level'], 2)
        history.validate_history(saved)
        local['cycles'] = {}
        value.travel['yulingong']['cleared_nodes'] = []
        before = copy.deepcopy(saved)
        win(value, 1, 1, now=400)
        self.assertEqual(local['history']['seasons'], before['seasons'])
        self.assertEqual(local['history']['highest_level'], 2)

    def test_snapshot_is_detached_json_and_record_only_changes_history(self):
        value = draft()
        challenge(value)
        before = copy.deepcopy(value)
        history.record_victory(value, now=100)
        saved = value.travel['yulingong']['local'].pop('history')
        self.assertEqual(value, before)
        value.travel['yulingong']['local']['history'] = saved
        panel = history.panel_snapshot(value)
        self.assertEqual(json.loads(json.dumps(panel)), panel)
        panel['first_pass'][0]['at'] = 999
        panel['unrecorded_cleared_nodes'].append(999)
        self.assertEqual(saved['first_pass']['1']['at'], 100)
        serialized = json.loads(json.dumps(saved))
        self.assertIsNone(history.validate_history(serialized))
        self.assertEqual(serialized, saved)

    def test_invalid_business_inputs_raise_before_any_draft_mutation(self):
        for route_id, node_id in ((True, 1), ('1', 1), (999, 1), (1, True),
                                  (1, '1'), (1, 0), (1, 3501)):
            with self.subTest(route=route_id, node=node_id):
                value = draft()
                value.travel['instance'] = {'yulingong': dict(
                    level=route_id, node_id=node_id, training=False)}
                before = copy.deepcopy(value)
                with self.assertRaises(ValueError):
                    history.record_victory(value, now=100)
                self.assertEqual(value, before)
        for now in (-1, history.MAX_TIME + 1, True, 1.5, '100', None):
            value = draft()
            challenge(value)
            before = copy.deepcopy(value)
            with self.subTest(now=now), self.assertRaises(ValueError):
                history.record_victory(value, now=now)
            self.assertEqual(value, before)

    def test_final_missing_or_invalid_scores_and_identity_do_not_partially_write(self):
        for score in (None, -1, 501, True, 1.5, '100'):
            value = draft()
            challenge(value, 11, 3501)
            before = copy.deepcopy(value)
            with self.subTest(score=score), self.assertRaises(ValueError):
                history.record_victory(value, now=100, final_score=score)
            self.assertEqual(value, before)
        value = draft()
        challenge(value)
        before = copy.deepcopy(value)
        with self.assertRaises(ValueError):
            history.record_victory(value, now=100, final_score=50)
        self.assertEqual(value, before)
        challenge(value, 11, 3501)
        value.travel['instance']['yulingong']['final']['route_id'] = 102
        before = copy.deepcopy(value)
        with self.assertRaises(ValueError):
            history.record_victory(value, now=100, final_score=50)
        self.assertEqual(value, before)

    def test_persistence_validation_rejects_unknown_shapes_and_noncanonical_ids(self):
        invalid = [None, [], dict(history.initial(), extra=1)]
        for field in ('first_pass', 'final_best', 'seasons'):
            invalid.append(dict(history.initial(), **{field: []}))
        for key in ('01', '0', '-1', '１', 1, True):
            invalid.append(dict(history.initial(), first_pass={key: {'route_id': 1, 'at': 100}}))
            invalid.append(dict(history.initial(), seasons={key: {
                'highest_level': 0, 'highest_master_node_id': 0}}))
        for key in ('11', '011:3501', '11:03501', '1:1', '102:3501', 11):
            invalid.append(dict(history.initial(), final_best={key: {'score': 10, 'at': 100}}))
        for value in invalid:
            before = copy.deepcopy(value)
            with self.subTest(value=value), self.assertRaises(ValueError):
                history.validate_history(value)
            self.assertEqual(value, before)

    def test_persistence_validation_rejects_inconsistent_scores_times_and_summaries(self):
        value = draft()
        win(value, 11, 3501, score=100)
        valid = value.travel['yulingong']['local']['history']
        changes = [
            ('first_pass', {'3501': {'route_id': 11}}),
            ('first_pass', {'3501': {'route_id': 11, 'at': True}}),
            ('first_pass', {'3501': {'route_id': 11, 'at': -1}}),
            ('first_pass', {}),
            ('highest_level', 10),
            ('highest_master_node_id', 1),
            ('highest_level', True),
            ('final_best', {'11:3501': {'score': 501, 'at': 100}}),
            ('final_best', {'11:3501': {'score': True, 'at': 100}}),
            ('final_best', {'11:3501': {'score': 100, 'at': None}}),
            ('seasons', {'6': {'highest_level': 12, 'highest_master_node_id': 3501}}),
        ]
        for key, replacement in changes:
            damaged = dict(copy.deepcopy(valid), **{key: replacement})
            before = copy.deepcopy(damaged)
            with self.subTest(field=key, replacement=replacement), self.assertRaises(ValueError):
                history.validate_history(damaged)
            self.assertEqual(damaged, before)
        empty = dict(history.initial(), highest_master_node_id=campaign_nodes(1)[1])
        with self.assertRaises(ValueError):
            history.validate_history(empty)

    def test_catalog_oserror_propagates_without_history_or_receipt_write(self):
        value = draft()
        challenge(value)
        before = copy.deepcopy(value)
        with patch.object(history, 'resources', side_effect=OSError('catalog unavailable')):
            with self.assertRaisesRegex(OSError, 'catalog unavailable'):
                history.record_victory(value, now=100)
            with self.assertRaisesRegex(OSError, 'catalog unavailable'):
                history.panel_snapshot(value)
        self.assertEqual(value, before)


if __name__ == '__main__':
    unittest.main()
