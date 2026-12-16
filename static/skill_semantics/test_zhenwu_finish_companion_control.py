"""同批次离渊阵末失效不能撤销随后产生的独立控制。"""
import copy
import unittest

import native_career_effects as effects
from native_career_target_registry import bind
from native_entry_runtime import _snapshot
from static.skill_semantics import test_zhenwu_liyuan_finish_deadline as fixture


def actions(actor, deadline):
    return [dict(kind='control', source_root=18106001, target=actor,
                 feature='liyuan.finish', control='knockup', seconds=2, delivery_until=deadline),
            dict(kind='control', source_root=18105001, target=actor,
                 feature='daosheng.driver', control='knockup', seconds=2)]


class FinishCompanionControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.LiyuanFinishDeadlineTests.setUpClass()
        cls.profiles = fixture.LiyuanFinishDeadlineTests.profiles

    ready = fixture.LiyuanFinishDeadlineTests.ready
    cast = fixture.LiyuanFinishDeadlineTests.cast
    prepare = fixture.LiyuanFinishDeadlineTests.prepare

    def test_local_expired_finish_keeps_later_control_in_same_batch(self):
        owner, entry, actor, area, tag, lease = self.prepare(True)
        owner.clock.now = area['until'] + .75
        context = _snapshot(owner, dict(spell=18106001, flow=6745, target=0, observe_only=True))
        context.update(root=18106001, now=entry.clock(), flow=6745)
        proposal = effects.prepare(entry, actions(actor, area['until'] + 1),
            entry.fresh_state(context['scope']), context, registry=bind(owner, entry, context))
        effects.validate(proposal)
        owner.store._commit(copy.deepcopy(owner.store.state))
        owner.clock.now += .5
        packets = effects.install(proposal)
        self.assertEqual(entry.state['status']['career_controls'][str(actor)]['source'], 18105001)
        self.assertEqual(owner.boss['career_control_until'], area['until'] + 2.75)
        self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
        self.assertEqual(entry.state['buffs'][str(actor)]['1004']['career_effect_source'], 18105001)
        self.assertEqual(sum(int.from_bytes(p[4:8], 'big') == 0x161 for p in packets), 1)

    def test_shared_expired_finish_keeps_later_control_in_same_batch(self):
        from static.skill_semantics.test_longshou_party_combat import SharedLiyuanTests
        from native_longshou_party_combat import apply_npc_patch
        h = SharedLiyuanTests()
        self.addCleanup(h.doCleanups)
        h.setUp()
        actor = h.cast_liyuan(6746)
        h.steps(4)
        area = h.b.call(lambda: copy.deepcopy(h.b.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        h.now = area['until'] + .75
        for owner in (h.a, h.b):
            owner.call(owner.sample)

        def quote():
            entry = h.b.e
            owner = h.b.c.dungeon
            context = _snapshot(owner, dict(spell=18106001, flow=6746, target=0, observe_only=True))
            context.update(root=18106001, now=h.now, flow=6746)
            proposal = effects.prepare(entry, actions(actor, h.now + .25),
                entry.fresh_state(context['scope']), context, registry=bind(owner, entry, context))
            target_patch, = proposal.targets
            before = target_patch.target.before
            node = dict(copy.deepcopy(before), **copy.deepcopy(target_patch.changes))
            after, stop = apply_npc_patch(before, before, node, h.now + .5)
            return before, after, stop

        before, after, stop = h.b.call(quote)
        self.assertEqual(after['career_control_until'], h.now + 2)
        self.assertEqual(after['career_airborne_until'], h.now + 2)
        self.assertEqual(after['career_longzhu_until'], before['career_longzhu_until'])
        self.assertIsNotNone(stop)


if __name__ == '__main__':
    unittest.main()
