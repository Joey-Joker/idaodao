"""未满破军真人范围的几何、授权集合与身份事实。"""
from types import SimpleNamespace
import unittest

import native_player_combat_xueyi_area as area


class XueyiPlayerAreaTests(unittest.TestCase):
    def test_forward_rectangle_edges_and_height_layer(self):
        origin = (1000., 2000., 3000., 0)
        self.assertTrue(area.contains(origin, (1650., 2220., 3300., 0), 0., 650))
        self.assertTrue(area.contains(origin, (1850., 2220., 2700., 0), 0., 850))
        self.assertFalse(area.contains(origin, (1650.01, 2000., 3000., 0), 0., 650))
        self.assertFalse(area.contains(origin, (1000., 2220.01, 3000., 0), 0., 650))
        self.assertFalse(area.contains(origin, (999.99, 2000., 3000., 0), 0., 650))
        self.assertFalse(area.contains(origin, (1500., 2000., 3300.01, 0), 0., 650))
        self.assertFalse(area.contains(origin, (1500., 2000., 3000., 1), 0., 650))

    def test_wuqu_requires_an_enhanced_apply_on_one_confirmed_player(self):
        for enhanced,count,stage,expected in ((True,1,'apply',True),(False,1,'apply',False),
                                              (True,2,'apply',False),(True,1,'contact',False)):
            facts=dict(xueyi_area_enhanced=enhanced,target_count=count,xueyi_area_stage=stage)
            self.assertEqual(area.wuqu_suppression({'_knack_deco_groups':[area.WUQU_GROUP]},facts),expected)
            self.assertFalse(area.wuqu_suppression({'_knack_deco_groups':[area.POJUN_GROUP]},facts))

    def test_pojun_bonus_uses_actual_player_hits_and_caps_at_fifty_percent(self):
        self.assertEqual([area.multiplier(n) for n in (1, 2, 3, 6, 9)],
                         [1., 1.1, 1.2, 1.5, 1.5])
        self.assertEqual(area.damage_factor({'_knack_deco_groups': ()}, 6), 1.)
        self.assertEqual(area.damage_factor({'_knack_deco_groups': (area.POJUN_GROUP,)}, 6), 1.5)
        for invalid in (0, -1, 1.5, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                area.multiplier(invalid)

    def test_apply_facts_count_only_confirmed_contacts(self):
        phase = {'root': area.ROOT, 'skill': area.ROOT, 'flow': 42, 'generation': 8, 'ordinal': 3}
        wave = area.Wave(phase, {}, b'', (1000., 2000., 3000., 0), 0., 850,
                         True, (), (), contacts=((202, object(), None, None, 'c1'),
                                                 (203, object(), None, None, 'c2')),
                         applying=True)
        facts = area.source_facts(SimpleNamespace(xueyi_area=wave,
                                  host=SimpleNamespace(c=SimpleNamespace()), entry=object()), phase,
                                  {'root': area.ROOT, 'phase': area.ROOT, 'ordinal': 3})
        self.assertEqual((facts['target_count'], facts['target_player_count'],
                          facts['player_target_count']), (2, 2, 2))
        self.assertEqual(area.damage_factor({'_knack_deco_groups': (area.POJUN_GROUP,)},
                                            facts['player_target_count']), 1.1)

    def test_combat_opponents_is_the_only_target_source_and_authorization_is_rechecked(self):
        enemy = SimpleNamespace(actor=202, token='enemy-lease')
        ally = SimpleNamespace(actor=303, token='ally-lease')
        point = (1200., 2000., 3000., 0)
        grant = SimpleNamespace(token='grant', target_snapshot=SimpleNamespace(
            context={'powers': {0: (100, 100)}, 'position': point}))

        class Relations:
            grants = {'grant': grant}

            def combat_opponents(self, lease):
                return ((enemy, None, ('enemy-side',)),)

            def authorize(self, lease, actor, *, root, flow):
                self.authorized = (actor, root, flow)
                return grant

        relations = Relations()
        service = SimpleNamespace(manager=SimpleNamespace(relations=relations), lease=object())
        wave = SimpleNamespace(phase={'flow': 42}, origin=(1000., 2000., 3000., 0),
                               direction=0., length=650)
        rows = area._visible_targets(service, wave)
        self.assertEqual(rows, ((enemy.actor, enemy, None, ('enemy-side',)),))
        self.assertEqual(relations.authorized, (enemy.actor, area.ROOT, 42))
        self.assertNotIn(ally, tuple(row[1] for row in rows))
        self.assertEqual(relations.grants, {})

    def test_probe_rejects_changed_source_generation_or_scope(self):
        source_scope = (101, 402002, 'scene-a', 7)
        origin = (1000., 2000., 3000., 0)
        target = SimpleNamespace(actor=202)
        facts = dict(root=area.ROOT, phase=area.LEAVES[0], target=target.actor, flow=42,
                     generation=8, ordinal=1, scope=source_scope, position=origin,
                     target_count=1, target_player_count=1, player_target_count=1,
                     xueyi_area_policy=area.POLICY, xueyi_area_origin=origin,
                     xueyi_area_direction=0., xueyi_area_length=650,
                     xueyi_area_width=area.WIDTH_CM, xueyi_area_height=area.HEIGHT_CM,
                     xueyi_area_enhanced=False, xueyi_area_stage='contact')
        relation = SimpleNamespace(root=area.ROOT, source=object(), target=target, flow=42,
            source_snapshot=SimpleNamespace(generation=8, context={'scope': source_scope}),
            target_snapshot=SimpleNamespace(context={'position': (1200., 2000., 3000., 0)}))
        request = SimpleNamespace(key=area._key(42, 8, 1, target.actor, True),
            payload={'source': {'facts': facts}, 'pojun_probe': True, 'rng': ()})
        service = SimpleNamespace(lease=object())
        area.validate_request(service, relation, request)

        changed_generation = dict(facts, generation=9)
        request.payload['source']['facts'] = changed_generation
        with self.assertRaises(ValueError):
            area.validate_request(service, relation, request)

        changed_scope = dict(facts, scope=(101, 402002, 'scene-b', 7))
        request.payload['source']['facts'] = changed_scope
        with self.assertRaises(ValueError):
            area.validate_request(service, relation, request)


if __name__ == '__main__':
    unittest.main()
