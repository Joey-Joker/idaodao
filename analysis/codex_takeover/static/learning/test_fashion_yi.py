import copy
import struct
import unittest
from unittest.mock import patch

import test_fashion_spatial_cast as fixture
from fashion_protocol import build_set_wire
from fashion_wear_skills import OUTFIT_MODES, YI_CHANGE, YI_ROOT
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import build_cast_visual_probe


CAREER_EFFECTS = (401719, 401715, 401716, 401717, 401718, 401721,
                  401722, 401720, 401723, 401724, 401725, 401726)


class YiFashionTests(unittest.TestCase):
    sample = fixture.SpatialTests.sample

    def start(self):
        fixture.SpatialTests.start(self, YI_ROOT)

    def cast(self, spell, flow):
        self.sample()
        return self.c.handle_request(0x172, fixture.request(spell, flow, actor=self.owner))

    def equip(self, index):
        body = struct.pack('>BBi', 3, index, 0)
        packet = struct.pack('>IIQQI', 28 + len(body), 0x48a, 0, self.owner, 0x48a) + body
        out = self.c.handle_request(0x48a, packet)
        self.assertTrue(any(p[4:8] == b'\0\0\x04\x8b' and p[12:16] == bytes(4) for p in out))
        return out

    def test_yi_applies_worn_career_result_and_clears_both_entry_paths(self):
        self.start()
        self.cast(YI_ROOT, 1)
        self.assertEqual(self.e.last_result['reason'], 'original_cosmetic_requires_worn_jacket')

        fashion, marker = OUTFIT_MODES[YI_ROOT]
        outfit = copy.deepcopy(self.store.state)
        ids = [0] * 35
        ids[2] = fashion
        outfit.fashion_owned[fashion] = 0
        outfit.fashion_sets[1] = build_set_wire(ids).hex()
        self.store._commit(outfit)
        self.mall._restore()
        self.equip(1)
        self.assertIn(fashion, self.c.profile['_literal_fashion_equipped'])

        authority = self.e.authority

        def fail(action, proposal):
            if action == 'commit':
                raise OSError('test write failed')
            return authority(action, proposal)

        before = copy.deepcopy(self.e.state)
        with patch.object(self.e, 'authority', side_effect=fail):
            rejected = self.cast(YI_ROOT, 2)
        self.assertFalse(self.e.last_result['accepted'])
        self.assertFalse(any(fixture.fixture.op(p) == 0x161 for p in rejected))
        self.assertEqual(self.e.state, before)

        accepted = self.cast(YI_ROOT, 2)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        active = self.e.state['buffs'][str(self.owner)]
        effect = CAREER_EFFECTS[self.e.profile['id']]
        self.assertEqual(set(map(int, active)), {marker, 401714, effect})
        self.assertEqual(active['401714']['until'], self.now + 2.5)
        for buff, lifetime in ((marker, 0), (401714, 2500), (effect, 0)):
            self.assertIn(build_buff_add(self.owner, buff, self.owner, active[str(buff)]['serial'], lifetime,
                                         run_forever=lifetime == 0), accepted)
        serial = active[str(effect)]['serial']
        phases = self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertIn(build_cast_visual_probe(YI_ROOT, self.owner, 2, routine=0x101, caster_direction=0.), phases)
        self.assertEqual(self.e.state['buffs'][str(self.owner)][str(effect)]['serial'], serial)

        self.cast(YI_CHANGE, 3)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        active = self.e.state['buffs'][str(self.owner)]
        self.assertGreater(active[str(effect)]['serial'], serial)
        captures = tuple((row['id'], row['serial']) for row in active.values())
        cleanup = self.equip(0) + self.c.accepted_combat(self.c.active[0].poll_replies())
        for buff, instance in captures:
            self.assertIn(build_buff_remove(self.owner, buff, instance), cleanup)
        self.assertFalse(self.e.state['buffs'].get(str(self.owner)))

    def test_original_change_selects_each_authored_career_texture(self):
        self.start()
        context = dict(scope=(self.owner, self.c.npcs.map_id, self.c.npcs.scene, self.c.instance_id),
                       literal_book_root=YI_ROOT)
        raw = self.e.row(YI_CHANGE)
        for career, buff in enumerate(CAREER_EFFECTS):
            with self.subTest(career=career), patch.object(self.e, 'profile', dict(self.e.profile, id=career)):
                state, packets = self.e.fresh_state(context['scope']), []
                self.e.operations(raw, 'LogicFunc', state, context, packets)
                result, = state['buffs'][str(self.owner)].values()
                self.assertEqual(result['id'], buff)
                self.assertIn(build_buff_add(self.owner, buff, self.owner, result['serial'], 0,
                                             run_forever=True), packets)
