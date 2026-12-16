"""破穴指诀的原状态、提交时点和受方实际效果。"""
import unittest
from dataclasses import replace
from unittest.mock import patch

from native_buff_protocol import build_buff_add, build_buff_remove
from native_dungeon_damage import player_from_profile
from native_skill_cooldowns import binding
from native_taibai_mechanics import POXUE, WUHEN
from static.skill_semantics import test_taibai_current_description as private
from static.skill_semantics import test_taibai_current_area as public
from static.skill_semantics import test_taibai_local_debuff_lifetime as lifetime
from static.skill_semantics import test_taibai_shared_debuffs as shared
from static.skill_semantics.test_longshou_party_combat import skill_request


def statuses(state, actor):
    return {int(k): v for k, v in state['buffs'].get(str(actor), {}).items()
            if k in ('160030', '160031', '161090', '1005')}


def add(actor, buff, source, serial):
    return build_buff_add(actor, buff, source, serial, {160030: 3000, 160031: 15000, 161090: 4000}[buff],
                          statuses=((12, 1),) if buff == 161090 else ())


class PoxueNpcStates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private.CurrentDescriptionTests.setUpClass()
        public.CurrentAreaTests.setUpClass()

    def test_poxue_seal_slow_save_starts_four_seconds_at_hit_commit(self):
        g = private.CurrentDescriptionTests()
        self.addCleanup(g.doCleanups)
        f, e = g.ready()
        self.assertTrue(e.handles(16109001))
        self.assertFalse(e.handles(16109002))
        actor = f.r.boss['actor']
        g.cast(f, e, WUHEN, 8751)
        g.pump(f, .4)
        base = f.r._npc()
        target = replace(base, stats=replace(base.stats, block_rate=.55))
        hp = f.r.boss['hp'][0]
        start = f.clock()
        commit = f.store._commit

        def slow(draft):
            if draft.travel['instance']['hp'][str(actor)][0] < hp:
                f.clock.advance(4.5)
            commit(draft)

        with patch.object(f.store, '_commit', side_effect=slow):
            packets = g.cast(f, e, POXUE, 8752)
        self.assertEqual(f.clock(), start+4.5)
        self.assertEqual(f.r.cooldowns[binding(POXUE)['cd_id']], start+12)
        self.assertEqual(f.effect.powers[9], (5, 5))
        rows = statuses(e.state, actor)
        self.assertEqual(set(rows), {161090})
        row = rows[161090]
        self.assertEqual(packets.count(add(actor, 161090, e.actor, row['serial'])), 1)
        self.assertEqual(row['until'], f.clock()+4)
        self.assertEqual(f.r.boss['career_control_until'], row['until'])
        self.assertGreaterEqual(f.r.boss['next_attack'], row['until'])
        self.assertEqual(e.modify_combatant(target).stats.block_rate, 0)
        f.clock.now = row['until']-.001
        self.assertTrue(e.controlled(actor))
        self.assertEqual(f.r._attack(tuple(f.f.terrain.point)), [])
        f.clock.now = row['until']
        self.assertFalse(e.controlled(actor))
        self.assertEqual(e.modify_combatant(target).stats.block_rate, .55)
        replies = f.r.accepted(f.skills.poll_replies())
        self.assertEqual(replies.count(build_buff_remove(actor, 161090, row['serial'])), 1)

    def test_poxue_failed_seal_retry_keeps_paid_sword_and_publishes_once(self):
        g = private.CurrentDescriptionTests()
        self.addCleanup(g.doCleanups)
        f, e = g.ready()
        actor = f.r.boss['actor']
        g.cast(f, e, WUHEN, 8753)
        g.pump(f, .4)
        hp = f.r.boss['hp']
        commit = f.store._commit

        def fail(draft):
            if draft.travel['instance']['hp'][str(actor)][0] < hp[0]:
                raise OSError('破穴封穴命中暂缓')
            commit(draft)

        with patch.object(f.store, '_commit', side_effect=fail):
            paid = g.cast(f, e, POXUE, 8754)
        self.assertEqual(f.r.boss['hp'], hp)
        self.assertFalse(statuses(e.state, actor))
        self.assertFalse(e.controlled(actor))
        self.assertEqual(f.effect.powers[9], (5, 5))
        f.clock.advance(.26)
        sent = f.r.accepted(f.skills.poll_replies())
        mark = statuses(e.state, actor)[161090]
        packet = add(actor, 161090, e.actor, mark['serial'])
        self.assertNotIn(packet, paid)
        self.assertEqual(sent.count(packet), 1)
        self.assertEqual(mark['until'], f.clock()+4)
        self.assertNotIn(packet, f.route(POXUE, 8754))
        self.assertEqual(len(g.hits(f, POXUE)), 1)
        self.assertEqual(statuses(e.state, actor)[161090], mark)

    def test_poxue_public_default_debuff_is_only_on_selected_target(self):
        g = public.CurrentAreaTests()
        self.addCleanup(g.doCleanups)
        f, w, e, _ = g.ready()
        raw = g.request(f, w, e, POXUE, 8755)
        self.assertFalse(g.hits(f, POXUE))
        sent = w.accepted(raw)
        actor = f.f.target()
        rows = statuses(e.state, actor)
        self.assertEqual(set(rows), {160030})
        mark = rows[160030]
        self.assertEqual(sent.count(add(actor, 160030, e.actor, mark['serial'])), 1)
        self.assertEqual(mark['until'], f.f.clock()+3)
        self.assertFalse(e.controlled(actor))
        other, = set(w.state['mobs']) - {actor}
        self.assertFalse(statuses(e.state, other))
        self.assertNotIn(add(actor, 160030, e.actor, mark['serial']), w.accepted(raw))
        self.assertEqual(len(g.hits(f, POXUE)), 1)
        self.assertEqual(statuses(e.state, actor), rows)


class PoxuePlayerStates(unittest.TestCase):
    def hit(self, empowered):
        g = lifetime.PlayerTaibaiDebuffLifetimeTests()
        self.addCleanup(g.doCleanups)
        _, x, raw, at, leases = g.delayed_hit(POXUE, .8, empowered=empowered)
        b = x.b
        actor = b.e.actor
        rows = statuses(b.state()['entry'], actor)
        self.assertEqual(set(rows), {160031, 161090 if empowered else 160030})
        for buff, row in rows.items():
            self.assertEqual((row['source'], row['career_effect_source']), (x.a.e.actor, POXUE))
            packet = add(actor, buff, x.a.e.actor, row['serial'])
            self.assertEqual(x.sent[actor].count(packet), 1)
            self.assertAlmostEqual(row['until'], at+{160030: 3, 160031: 15, 161090: 4}[buff])
        self.assertEqual(rows[160031]['until'], leases[lifetime.defense_tag(actor)]['until'])
        x.a.dispatch(raw)
        x.flush(2)
        self.assertEqual(statuses(b.state()['entry'], actor), rows)
        return x, rows, at

    def test_poxue_player_normal_markers_expire_independently(self):
        from native_taibai_player_poxue_effects import active
        x, rows, at = self.hit(False)
        b = x.b
        actor = b.e.actor
        base = player_from_profile(b.e.profile, actor)
        self.assertGreater(base.stats.external_defense, 0)
        self.assertTrue(b.call(lambda: active(b.e.state, actor, b.e.scope, x.now)))
        x.advance(at+3.01-x.now)
        self.assertFalse(b.call(lambda: active(b.e.state, actor, b.e.scope, x.now)))
        self.assertEqual(set(statuses(b.state()['entry'], actor)), {160031})
        self.assertAlmostEqual(b.call(lambda: b.e.modify_combatant(base)).stats.external_defense,
                               base.stats.external_defense*.9)
        x.advance(at+15.01-x.now)
        self.assertFalse(statuses(b.state()['entry'], actor))
        self.assertEqual(b.call(lambda: b.e.modify_combatant(base)).stats.external_defense,
                         base.stats.external_defense)
        for buff, row in rows.items():
            self.assertEqual(x.sent[actor].count(build_buff_remove(actor, buff, row['serial'])), 1)

    def test_poxue_player_seal_keeps_original_bind_and_skill_exceptions(self):
        from native_player_combat_control import cast_request
        from static.world_mobs.test_world_mob_runtime import request
        from static.movement.test_native_jump_cleanup import frame
        from skill_support import build_cast_failure
        x, rows, at = self.hit(True)
        b = x.b
        actor = b.e.actor
        seal = b.state()['entry']['status']['career_controls'][str(actor)]
        self.assertEqual((seal['buff_serial'], seal['until']), (rows[161090]['serial'], at+4))
        base = player_from_profile(b.e.profile, actor)
        base = replace(base, stats=replace(base.stats, block_rate=.47))
        self.assertEqual(b.call(lambda: b.e.modify_combatant(base)).stats.block_rate, 0)
        blocked = request(18101001, 8758, x.a.e.actor, actor=actor, direction=0.)
        self.assertIn(build_cast_failure(18101001, 8758), b.dispatch(blocked))
        for raw in (frame(1105002, actor, 8759), request(18106001, 8760, 0, actor=actor, direction=0.)):
            self.assertIsNone(b.call(lambda: cast_request(b.c, 0x172, raw)))
        x.advance(at+4.01-x.now)
        self.assertEqual(set(statuses(b.state()['entry'], actor)), {160031})
        self.assertEqual(b.call(lambda: b.e.modify_combatant(base)).stats.block_rate, .47)
        self.assertEqual(x.sent[actor].count(build_buff_remove(actor, 161090, rows[161090]['serial'])), 1)


class PoxueSharedStates(unittest.TestCase):
    def hit(self, empowered, armored=False):
        g = shared.SharedTaibaiDebuffTests()
        self.addCleanup(g.doCleanups)
        g.setUp()
        g.ready()
        a, b = g.a, g.b
        if empowered:
            g.record(b, b.dispatch(skill_request(WUHEN, 8761, 0, actor=b.e.actor)))
            g.flush(3)
            g.advance(.5)
            self.assertIn('wuhen', b.dungeon_state()['entry']['career_semantics']['1']['statuses'])
        raw = g.prepare_skill_hit(POXUE, 8762)
        job = a.call(lambda: a.c.shared_npc.encounter.combat_active)
        commit = a.store._commit

        def slow(draft):
            commit(draft)
            if job['status'] == 'target_committing':
                g.now += .75
                if armored:
                    a.c.dungeon.boss['superarmor'] = True

        with patch.object(a.store, '_commit', side_effect=slow):
            g.record(a, a.pump())
        self.assertEqual(job['status'], 'committed')
        at = job['target_committed_at']
        g.now += .15
        g.flush(5)
        self.assertEqual(job['status'], 'settled')
        node = a.dungeon_state()['boss']
        current = b.dungeon_state()['entry']
        buff = 161090 if empowered else 160030
        if armored and empowered:
            self.assertNotIn('poxue_seal_received_statuses', node)
            self.assertFalse(statuses(current, g.actor))
            self.assertNotIn(str(g.actor), current['status']['career_controls'])
            self.assertFalse(b.call(lambda: b.e.controlled(g.actor)))
            return
        until = at+(4 if empowered else 3)
        marker = statuses(current, g.actor)[buff]
        self.assertEqual(marker['until'], until)
        if empowered:
            self.assertEqual(node['career_control_until'], until)
            self.assertEqual(current['status']['career_controls'][str(g.actor)]['until'], until)
            self.assertTrue(b.call(lambda: b.e.controlled(g.actor)))
        else:
            self.assertEqual(node['taibai_poxue_until'], until)
            lease, = current['status']['career_target_conditions'].values()
            self.assertEqual(lease['until'], until)
            self.assertEqual((g.speed(a), g.speed(b)), (210, 210))
        packet = add(g.actor, buff, b.e.actor, marker['serial'])
        g.record(b, b.dispatch(raw))
        g.flush(3)
        for owner in (a, b):
            self.assertEqual(g.sent[owner.e.actor].count(packet), 1)
        self.assertEqual(statuses(b.dungeon_state()['entry'], g.actor)[buff], marker)

    def test_poxue_shared_seal_uses_target_commit_despite_late_source(self):
        self.hit(True)

    def test_poxue_shared_debuff_survives_armor_gained_during_save(self):
        self.hit(False, armored=True)

    def test_poxue_shared_armor_prevents_publishing_uncommitted_seal(self):
        self.hit(True, armored=True)
