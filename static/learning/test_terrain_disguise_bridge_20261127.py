"""Terrain disguise receive contract; no role, Mall or native process writes."""
import copy
from pathlib import Path
import sys
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
from npc_terrain import TerrainBridge, build_hook, route_bridge_message


class TerrainDisguiseReceiveTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.sent = []
        self.bridge = TerrainBridge(clock=lambda: self.now)
        self.bridge.bind(self.sent.append)
        self.scope = ('disguise-scene', 281475032260659, 10034)
        self.bridge.activate(*self.scope)

    def water(self):
        return dict(known=True, value=False, status_enum=24, reason='dry fixture', nodes=0, bytes=0)

    def battle(self):
        return dict(known=True, value=False, actor_state=0, reason='peace fixture', bytes=298)

    def disguise(self, encoded=0xdb):
        return dict(known=True, value=encoded != 0xdb, encoded_byte=encoded,
                    reason='isolated bridge fixture', bytes=1000)

    def payload(self, **changes):
        result = dict(kind='npc_player_sample', scene=self.scope[0], actor=str(self.scope[1]),
                      map_id=self.scope[2], position=[10, 20, 30, 0],
                      physical_position=[10.5, 20.5, 60.5], z_factor=2)
        result.update(changes)
        return result

    def status(self, disguise, *, battle=False):
        result = dict(water=self.water(), disguise=disguise)
        if battle:
            result['battle'] = self.battle()
        return result

    def current(self):
        return self.bridge.player_sample(*self.scope)

    def test_legacy_absent_water_and_water_battle_shapes_remain_valid(self):
        for changes in ({}, dict(native_status=None), dict(native_status=dict(water=self.water())),
                        dict(native_status=dict(water=self.water(), battle=self.battle()))):
            with self.subTest(changes=changes):
                sample = self.payload(**changes)
                self.assertTrue(self.bridge.receive(sample))
                self.assertEqual(self.current(), sample)

    def test_all_256_encoded_bytes_with_and_without_battle(self):
        for battle in (False, True):
            for encoded in range(256):
                with self.subTest(battle=battle, encoded=encoded):
                    sample = self.payload(native_status=self.status(self.disguise(encoded), battle=battle))
                    self.assertTrue(self.bridge.receive(sample))
                    value = self.current()['native_status']['disguise']
                    self.assertIs(value['value'], encoded != 0xdb)
                    self.assertEqual(value['encoded_byte'], encoded)

    def test_all_encoded_predicate_mismatches_rejected_without_replacing_latest(self):
        good = self.payload(native_status=self.status(self.disguise()))
        self.assertTrue(self.bridge.receive(good))
        for encoded in range(256):
            bad = dict(self.disguise(encoded), value=encoded == 0xdb)
            with self.subTest(encoded=encoded):
                self.assertFalse(self.bridge.receive(self.payload(native_status=self.status(bad))))
                self.assertEqual(self.current(), good)

    def test_known_unknown_known_and_legacy_do_not_retain_previous_disguise(self):
        unknown = dict(known=False, value=None, encoded_byte=None, reason='actor entry unavailable', bytes=0)
        for row in (self.disguise(0), unknown, self.disguise()):
            self.assertTrue(self.bridge.receive(self.payload(native_status=self.status(row))))
            self.assertEqual(self.current()['native_status']['disguise'], row)
        self.assertTrue(self.bridge.receive(self.payload(native_status=dict(water=self.water()))))
        self.assertNotIn('disguise', self.current()['native_status'])

    def test_known_value_encoded_and_known_flag_require_exact_types(self):
        for field, values in (
                ('known', (0, 1, None, 'true')),
                ('value', (0, 1, None, 'false')),
                ('encoded_byte', (False, True, 219.0, '219', None))):
            for value in values:
                with self.subTest(field=field, value=value):
                    row = dict(self.disguise(), **{field: value})
                    self.assertFalse(self.bridge.receive(self.payload(native_status=self.status(row))))

    def test_encoded_byte_range_is_unsigned_byte(self):
        for encoded in (-1, 256, 2**64):
            row = dict(self.disguise(), encoded_byte=encoded, value=True)
            self.assertFalse(self.bridge.receive(self.payload(native_status=self.status(row))))

    def test_unknown_requires_both_value_and_encoded_byte_null(self):
        unknown = dict(known=False, value=None, encoded_byte=None, reason='code guard', bytes=4096)
        self.assertTrue(self.bridge.receive(self.payload(native_status=self.status(unknown))))
        for change in (dict(value=False), dict(value=True), dict(value=0),
                       dict(encoded_byte=0xdb), dict(encoded_byte=0), dict(encoded_byte=False)):
            row = dict(unknown, **change)
            self.assertFalse(self.bridge.receive(self.payload(native_status=self.status(row))))

    def test_disguise_has_exact_required_fields_and_no_unknown_keys(self):
        for key in self.disguise():
            for known in (False, True):
                row = self.disguise() if known else dict(known=False, value=None, encoded_byte=None, reason='unknown', bytes=0)
                del row[key]
                with self.subTest(missing=key, known=known):
                    self.assertFalse(self.bridge.receive(self.payload(native_status=self.status(row))))
        for row in (None, [], False, dict(self.disguise(), server_flag=False)):
            self.assertFalse(self.bridge.receive(self.payload(native_status=self.status(row))))

    def test_reader_byte_budget_and_reason_bounds(self):
        for size in (0, 4096):
            row = dict(self.disguise(), bytes=size, reason='x'*128)
            self.assertTrue(self.bridge.receive(self.payload(native_status=self.status(row))))
        for field, values in (('bytes', (-1, 4097, True, 1.0, None)),
                              ('reason', (None, False, 0, 'x'*129))):
            for value in values:
                row = dict(self.disguise(), **{field: value})
                with self.subTest(field=field, value=value):
                    self.assertFalse(self.bridge.receive(self.payload(native_status=self.status(row))))

    def test_native_status_unknown_keys_and_unowned_shapes_rejected(self):
        for status in ({}, [], False, dict(disguise=self.disguise()), dict(battle=self.battle()),
                       dict(battle=self.battle(), disguise=self.disguise()),
                       dict(water=self.water(), extra={}),
                       dict(self.status(self.disguise(), battle=True), extra={})): 
            with self.subTest(status=status):
                self.assertFalse(self.bridge.receive(self.payload(native_status=status)))

    def test_new_field_does_not_bypass_existing_water_and_battle_validation(self):
        for status in (dict(water=dict(self.water(), value=None), disguise=self.disguise()),
                       dict(water=self.water(), battle=dict(self.battle(), value=True), disguise=self.disguise())):
            self.assertFalse(self.bridge.receive(self.payload(native_status=status)))

    def test_scene_actor_map_and_freshness_still_guard_all_status_fields(self):
        good = self.payload(native_status=self.status(self.disguise()))
        self.assertTrue(self.bridge.receive(good))
        for change in (dict(scene='old'), dict(actor=str(self.scope[1]+1)), dict(actor=self.scope[1]),
                       dict(map_id=self.scope[2]+1), dict(map_id=float(self.scope[2]))):
            self.assertFalse(self.bridge.receive(dict(good, **change)))
        self.assertEqual(self.current(), good)
        self.now += 1
        self.assertIsNotNone(self.current())
        self.now += .001
        self.assertIsNone(self.current())
        self.assertEqual(self.bridge.player_sample(*self.scope, fresh=False), good)
        self.now = 99
        self.assertIsNone(self.bridge.player_sample(*self.scope, fresh=False))

    def test_history_nonce_and_sequence_still_reject_foreign_or_replayed_samples(self):
        history = self.bridge.enable_player_history(*self.scope)
        good = self.payload(native_status=self.status(self.disguise()),
                            history_nonce=self.bridge.history_nonce, source_sequence=1)
        self.assertTrue(self.bridge.receive(good))
        before = tuple(history.rows)
        for changes in (dict(history_nonce='foreign', source_sequence=2), dict(source_sequence=1),
                        dict(source_sequence=True), dict(source_sequence=2**53)):
            self.assertFalse(self.bridge.receive(dict(good, **changes)))
        self.assertEqual(tuple(history.rows), before)
        self.assertTrue(self.bridge.receive(dict(good, source_sequence=2)))

    def test_placement_sequence_replay_and_invalid_disguise_do_not_consume_sequence(self):
        good = self.payload(native_status=self.status(self.disguise()), placement_sequence=10)
        self.assertTrue(self.bridge.receive(good))
        self.assertFalse(self.bridge.receive(good))
        bad = dict(good, placement_sequence=11, native_status=self.status(dict(self.disguise(), encoded_byte=True)))
        self.assertFalse(self.bridge.receive(bad))
        self.assertTrue(self.bridge.receive(dict(good, placement_sequence=11)))

    def test_accepted_sample_and_returned_status_are_deep_copies(self):
        source = self.payload(native_status=self.status(self.disguise()))
        expected = copy.deepcopy(source)
        self.assertTrue(self.bridge.receive(source))
        source['native_status']['disguise']['value'] = True
        got = self.current()
        self.assertEqual(got, expected)
        got['native_status']['disguise']['encoded_byte'] = 0
        self.assertEqual(self.current(), expected)

    def test_owned_bridge_message_route_is_preserved(self):
        payload = self.payload(native_status=self.status(self.disguise()))
        for wrapper in (payload, dict(type='client', payload=payload), dict(type='send', payload=dict(payload, kind='purchase'))):
            self.assertFalse(route_bridge_message(self.bridge, wrapper))
        self.assertTrue(route_bridge_message(self.bridge, dict(type='send', payload=payload)))

    def test_build_hook_loads_actual_disguise_reader_before_terrain_bridge(self):
        reader = (CORE/'static/learning/status_disguise_reader.js').read_text(encoding='utf8')
        bridge = (CORE/'static/npc/terrain_bridge.js').read_text(encoding='utf8')
        hook = build_hook()
        self.assertEqual(hook.count(reader), 1)
        self.assertLess(hook.index(reader), hook.index(bridge))
        self.assertIn('g.__offlineStatusDisguiseReader=api', reader)


if __name__ == '__main__':
    unittest.main(verbosity=2)

