"""裂蒲牢七杀长提示：真实DEFAULT、临时Store与明确的原材料边界。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
from static.skill_semantics.audit_description_forms import route, pump
from native_knack_effects import expand_groups
import native_conglong_mechanics as mechanics

PULAO = 11121001
GROUP = 11111023
MARK = '_current_conglong_pulao_qisha'
LONG_TIP = ('七杀：裂蒲牢可以消耗100龙芒发动一次重击，命中非玩家目标伤害增加300%，'
            '并将玄武天绝技能招式变为短刀刺击，降低玄武天绝技能调息时间和增加其龙芒回复效率。'
            '降低20秒调息时间，且裂蒲牢·七杀只能对非玩家目标造成伤害，并且移除技能控制效果。')


class ConglongPulaoQishaLongtipTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.fixture.RuntimeTests.setUpClass()
        cls.profiles = fixture.load_profiles(130)

    def ready(self, resource=100, *, selected=True):
        profile = copy.deepcopy(self.profiles[10])
        profile['_description_semantics_enabled'] = True
        profile['_knack_deco_groups'] = [GROUP] if selected else []
        profile['deco_ids'] = expand_groups(profile['_knack_deco_groups'])
        # LOCAL必中夹具；不更改生产命中公式。
        profile['fight'][37] = 100000
        f = fixture.RouteCase(profile)
        self.addCleanup(f.close)
        f.effect.powers[9] = (resource, 100)
        return f, f.r, f.skills.entry_skills

    def default(self, f, root=PULAO, skill=PULAO):
        entry = f.skills.entry_skills
        for _ in range(240):
            for raw in f.skills.poll_replies():
                phase = entry.authorize(raw)
                if phase and phase['kind'] == 'default':
                    self.assertEqual((phase['root'], phase['skill']), (root, skill))
                    return raw
                f.r.accepted([raw])
            f.clock.advance(.02)
        self.fail(('原裂蒲牢DEFAULT未签发', entry.last_result, f.events[-12:]))

    def observe_quotes(self, captured):
        import native_career_image_damage as damage
        original = damage.quote_player

        def quote(*args, **kwargs):
            result = original(*args, **kwargs)
            captured.append((kwargs['career_modifiers'],
                             copy.deepcopy(kwargs['context']), copy.deepcopy(result)))
            return result

        return patch.object(damage, 'quote_player', side_effect=quote)

    def pure_context(self, **changes):
        context = dict(scope=(281475032260659, 10001, '61103', 0),
                       powers={0: (500, 1000), 9: (100, 100)}, now=100.,
                       root=PULAO, phase=PULAO, flow=1, generation=1, ordinal=1,
                       event_id='cast', accepted=True, target=(2 << 48) + 991,
                       target_generation=1, target_alive=True, target_is_enemy=True,
                       target_is_player=False, target_count=1, player_target_count=0)
        context.update(changes)
        return context

    def test_original_physical_binding_longtip_and_uncaptured_xuan_boundary(self):
        import native_knack_semantics as knack
        data = json.loads((ROOT / 'static/knack/deco_groups.json').read_bytes())
        definition = data['definitions'][str(GROUP)]
        catalog = json.loads((ROOT / 'static/knack/catalog.json').read_bytes())
        binding = next(row for row in catalog['tables']['KnackCfgTable']
                       if row.get('iSkillDecoID') == GROUP)
        self.assertEqual((binding['iKnackID'], binding['eCareer']), (61103, 10))
        self.assertEqual(definition['level_group_ids'], [str(PULAO)])
        self.assertEqual(definition['level_group_tip_ids'], [str(PULAO)])
        copies = []
        for source in definition['sources']:
            blob = (ROOT / 'static/shenbing' / source['slice']).read_bytes()
            begin = source['slice_offset']
            raw = blob[begin:begin + source['row_length']]
            self.assertEqual(hashlib.sha256(raw).hexdigest(), source['row_sha256'])
            self.assertEqual(struct.unpack_from('<ii', raw), (GROUP, GROUP))
            tail = knack.decode_tail(raw, source['prefix_length'],
                                     split_resource=source['source_resource'])
            self.assertEqual(tail['tips'], LONG_TIP)
            self.assertEqual(tail['cd_length'], 0.)
            for function in ('NeedsCostExtraFunc', 'NeedsStatusFunc', 'PreCastFunc', 'LogicFunc'):
                self.assertTrue(tail['functions'][function]['null'])
                self.assertEqual(tail['functions'][function]['frames'], [])
            copies.append(raw)
        self.assertEqual(len(copies), 2)
        self.assertEqual(copies[0], copies[1])
        careers = json.loads((ROOT / 'static/careers/career_skill_profiles.json').read_bytes())
        career = next(row for row in careers['careers'] if row['career_id'] == 10)
        rows = {row['skill_id']: row['definition'] for row in career['principal_skills']}
        self.assertEqual(rows[PULAO]['behaviorID'], 11121501)
        self.assertNotEqual(rows[PULAO]['preCastFunction'], '0x0')
        self.assertEqual(rows[11118001]['subSkills']['values'],
                         [11118101, 11118201, 11118301, 11118411])
        from native_conglong_description_source import xuan_stab_row
        row = xuan_stab_row()
        self.assertEqual((row['id'], row['behaviorID'], row['cdLength']), (11118501, 11118601, 8000))
        self.assertEqual((row['selection']['distanceMax'], row['selection']['heightMax']), (400, 300))

    def test_xuan_stab_hit_awards_and_cooldowns_commit_once(self):
        root, stab = mechanics.XUAN, mechanics.XUAN_QISHA
        f, r, e = self.ready(20)
        r.cooldowns[mechanics.FEIHONG] = f.clock() + 40
        route(f, root, 61150)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(e.pending['plan']['ack_spell'], stab)
        self.assertEqual([(s['skill'], s['behavior']) for s in e.pending['plan']['stages']], [(stab, 11118601)])
        self.assertEqual(f.effect.powers[9], (20, 100))
        self.assertEqual(r.cooldowns[root], 108.)
        raw = self.default(f, root, stab)
        before = copy.deepcopy((r.boss, r.cooldowns, r.rng.getstate(), f.effect.powers, e.state))
        with patch.object(r.store, '_commit', side_effect=OSError('玄武短刺命中写盘失败')) as writer:
            self.assertEqual(r.accepted([raw]), [])
        self.assertTrue(writer.called)
        self.assertEqual((r.boss, r.cooldowns, r.rng.getstate(), f.effect.powers, e.state), before)
        f.clock.advance(.26)
        self.assertIn(raw, f.skills.poll_replies())
        r.accepted([raw])
        self.assertLess(r.boss['hp'][0], before[0]['hp'][0])
        self.assertEqual(f.effect.powers[9], (30, 100))
        self.assertEqual(r.cooldowns[mechanics.FEIHONG], 138.)
        after = copy.deepcopy((r.boss, r.cooldowns, r.rng.getstate(), f.effect.powers, e.state))
        r.accepted([raw])
        self.assertEqual((r.boss, r.cooldowns, r.rng.getstate(), f.effect.powers, e.state), after)
        pump(f)
        f.clock.advance(107.95-f.clock())
        generation=e.generation
        early=route(f, root, 61151)
        self.assertTrue(any(p[4:8]==(0x17d).to_bytes(4,'big') for p in early))
        self.assertEqual(e.generation,generation)
        f.clock.advance(.06)
        route(f, root, 61152)
        self.assertEqual((e.last_result['accepted'],e.last_result['flow']),(True,61152))

    def test_xuan_stab_click_requires_selected_form_and_original_target_reach(self):
        from native_career_daquying_request import dispatch
        from static.skill_semantics.test_player_combat_session import skill_request
        from skill_support import build_cast_failure
        from types import SimpleNamespace
        root, stab = mechanics.XUAN, mechanics.XUAN_QISHA
        for selected in (False, True):
            f, r, e = self.ready(20, selected=selected)
            coordinator = SimpleNamespace(active=f.c.active, profile=e.profile, scene_ready=True)
            def cast(flow):
                raw = skill_request(stab, flow, r.boss['actor'], actor=e.actor)
                def normal(mid, packet):
                    pre = r.preflight(mid, packet)
                    return pre if pre is not None else r.accepted(f.skills.handle_request(mid, packet) or [])
                return dispatch(coordinator, 0x172, raw, normal)
            self.assertFalse(e.handles(stab))
            if not selected:
                self.assertEqual(cast(61153), [build_cast_failure(stab, 61153)])
                self.assertNotIn(root, r.cooldowns)
                continue
            x,y,z,layer = f.f.terrain.point
            f.f.terrain.point = (x+301,y,z,layer)
            self.assertIn(build_cast_failure(stab, 61154), cast(61154))
            self.assertNotIn(root, r.cooldowns)
            f.f.terrain.point = (x+300,y,z,layer)
            packets = cast(61155)
            self.assertTrue(e.last_result['accepted'], e.last_result)
            self.assertTrue(any(p[4:8] == (0x15f).to_bytes(4,'big') and p[12:16] == stab.to_bytes(4,'big') for p in packets))
            self.assertEqual(cast(61155), [])
            pump(f)
            self.assertEqual(f.effect.powers[9], (30,100))

    def test_xuan_stab_original_drinking_gate_at_twenty_percent(self):
        from native_shenbing_passives import original_drinking_quote, PassiveRejected
        from shenbing_state import default_progress
        args = dict(root_skill=mechanics.XUAN, resolved_skill=mechanics.XUAN_QISHA,
                    learned_skills=[mechanics.XUAN], target=123, owned_decorators=[GROUP])
        for hp, effects in ((21, []), (20, ['CritRatio', 'TotalDamage'])):
            quote = original_drinking_quote(default_progress(), **args, target_hp=(hp,100))
            self.assertEqual([op['arguments'][0] for op in quote['precast_operations']], effects)
        args['owned_decorators'] = []
        with self.assertRaisesRegex(PassiveRejected,'foreign_drinking_descendant'):
            original_drinking_quote(default_progress(), **args, target_hp=(20,100))

    def test_real_entry_99_longmang_rejects_without_store_or_phase(self):
        f, r, e = self.ready(99)
        before = copy.deepcopy((r.boss, r.cooldowns, e.state,
                                e.generation, e.serial, e.pending, f.effect.powers))
        disk = r.store.path.read_bytes()
        with patch.object(r.store, '_commit', wraps=r.store._commit) as writer:
            route(f, PULAO, 61131)
        self.assertFalse(e.last_result.get('accepted'), e.last_result)
        self.assertIn('Insufficient mechanic resource 9', e.last_result['reason'])
        writer.assert_not_called()
        self.assertEqual((r.boss, r.cooldowns, e.state, e.generation,
                          e.serial, e.pending, f.effect.powers), before)
        self.assertFalse(any(cast['accepted'] or cast['charged'] for cast in r.casts.values()))
        self.assertEqual(r.store.path.read_bytes(), disk)
        self.assertFalse(any(event == 'dungeon_player_hit' for event, _ in f.events))

    def test_real_default_100_longmang_npc_fourfold_without_instant_stack(self):
        from native_skill_cooldowns import binding, build_skill_cooldown
        baseline, _, base_entry = self.ready(0, selected=False)
        ordinary = route(baseline, PULAO, 61132)
        self.assertTrue(base_entry.last_result.get('accepted'), base_entry.last_result)
        self.assertIn(build_skill_cooldown(binding(PULAO), total_ms=68000), ordinary)
        original = copy.deepcopy(base_entry.pending['plan']['stages'])
        f, r, e = self.ready()
        started = f.clock()
        replies = route(f, PULAO, 61133)
        self.assertTrue(e.last_result.get('accepted'), e.last_result)
        self.assertEqual(r.cooldowns[PULAO], started+48)
        self.assertIn(build_skill_cooldown(binding(PULAO), total_ms=48000), replies)
        self.assertEqual(f.effect.powers[9], (0, 100))
        stages = e.pending['plan']['stages']
        self.assertEqual([(s['skill'], s['behavior'], s['delay'], s['hold']) for s in stages],
                         [(s['skill'], s['behavior'], s['delay'], s['hold']) for s in original])
        self.assertTrue(all(s['row'][MARK]['resource_cost'] == 100 for s in stages))
        self.assertTrue(all('_current_conglong_instant' not in s['row'] for s in stages))
        self.assertTrue(all(s.get('career_damage_multiplier', 1) == 1 for s in stages))
        raw = self.default(f)
        hp = r.boss['hp'][0]
        paid_power = f.effect.powers[9]
        captured = []
        with self.observe_quotes(captured):
            r.accepted([raw])
        self.assertEqual(len(captured), 1)
        modifier, facts, result = captured[0]
        self.assertEqual(modifier.damage_factor, 4.)
        self.assertIs(facts['target_is_player'], False)
        self.assertEqual(facts['conglong_pulao_qisha_cast']['resource_cost'], 100)
        self.assertGreater(result['damage'], 0)
        self.assertEqual(r.boss['hp'][0], hp - result['damage'])
        self.assertEqual(f.effect.powers[9], paid_power)
        saved = copy.deepcopy((r.boss, e.state, r.rng.getstate(), f.effect.powers))
        r.accepted([raw])
        self.assertEqual((r.boss, e.state, r.rng.getstate(), f.effect.powers), saved)
        f.effect.powers[9] = (100, 100)
        f.clock.now = started+47.999
        from skill_support import build_cast_failure
        self.assertIn(build_cast_failure(PULAO, 61180), route(f, PULAO, 61180))
        self.assertEqual(f.effect.powers[9], (100, 100))
        f.clock.now = started+48
        self.assertIn(build_skill_cooldown(binding(PULAO), total_ms=48000), route(f, PULAO, 61181))
        self.assertEqual(f.effect.powers[9], (0, 100))

    def test_paid_fourfold_survives_slow_default_after_transient_receipt_expiry(self):
        f, r, e = self.ready()
        route(f, PULAO, 61134)
        self.assertTrue(e.last_result.get('accepted'), e.last_result)
        paid_at = f.clock()
        f.clock.advance(3.)
        raw = self.default(f)
        self.assertGreater(f.clock() - paid_at, 2.)
        paid_power = f.effect.powers[9]
        captured = []
        with self.observe_quotes(captured):
            r.accepted([raw])
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0][0].damage_factor, 4.)
        self.assertGreater(captured[0][2]['damage'], 0)
        self.assertEqual(f.effect.powers[9], paid_power)

    def test_entry_store_failure_then_same_request_retry_charges_once(self):
        f, r, e = self.ready()
        before = copy.deepcopy((r.boss, r.casts, r.cooldowns, e.state,
                                e.generation, e.serial, e.pending, f.effect.powers))
        disk = r.store.path.read_bytes()
        with patch.object(r.store, '_commit', side_effect=OSError('61103 entry IO')) as writer:
            route(f, PULAO, 61135)
        self.assertTrue(writer.called)
        self.assertFalse(e.last_result.get('accepted'), e.last_result)
        self.assertIn('61103 entry IO', e.last_result['reason'])
        self.assertEqual((r.boss, r.casts, r.cooldowns, e.state, e.generation,
                          e.serial, e.pending, f.effect.powers), before)
        self.assertEqual(r.store.path.read_bytes(), disk)
        route(f, PULAO, 61135)
        self.assertTrue(e.last_result.get('accepted'), e.last_result)
        self.assertEqual(f.effect.powers[9], (0, 100))
        generation = e.generation
        route(f, PULAO, 61135)
        self.assertEqual(e.generation, generation)
        self.assertEqual(f.effect.powers[9], (0, 100))
        pump(f)
        hits = [v for event, v in f.events if event == 'dungeon_player_hit']
        self.assertEqual(len(hits), 1)
        self.assertGreater(hits[0]['damage'], 0)

    def test_default_store_failure_preserves_hp_rng_then_original_packet_retry_once(self):
        f, r, e = self.ready()
        route(f, PULAO, 61136)
        self.assertTrue(e.last_result.get('accepted'), e.last_result)
        raw = self.default(f)
        before = copy.deepcopy((r.boss, e.state, r.rng.getstate(), f.effect.powers))
        disk = r.store.path.read_bytes()
        with patch.object(r.store, '_commit', side_effect=OSError('61103 DEFAULT IO')) as writer:
            self.assertEqual(r.accepted([raw]), [])
        self.assertTrue(writer.called)
        self.assertEqual((r.boss, e.state, r.rng.getstate(), f.effect.powers), before)
        self.assertEqual(r.store.path.read_bytes(), disk)
        f.clock.advance(.26)
        self.assertIn(raw, f.skills.poll_replies())
        paid_power = f.effect.powers[9]
        captured = []
        with self.observe_quotes(captured):
            r.accepted([raw])
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0][0].damage_factor, 4.)
        self.assertLess(r.boss['hp'][0], before[0]['hp'][0])
        self.assertEqual(f.effect.powers[9], paid_power)
        saved = copy.deepcopy((r.boss, e.state, r.rng.getstate(), f.effect.powers))
        r.accepted([raw])
        self.assertEqual((r.boss, e.state, r.rng.getstate(), f.effect.powers), saved)

    def test_real_player_request_rejected_without_hp_or_resource_change(self):
        from static.skill_semantics import test_player_combat_session as players
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
        x = players.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(10, 0), resource9=(100, None))
        select_knack(x, 61103, GROUP, owner=x.a)

        def enable():
            profile = copy.deepcopy(x.a.c.profile)
            profile['_description_semantics_enabled'] = True
            return x.a.c.sync_shenbing_profile(profile)

        for packet in x.a.call(enable):
            x.a.send(packet)
        x.duel()
        source, target = x.a.state(), x.b.state()
        generation = x.a.call(lambda: x.a.e.generation)
        raw = players.skill_request(PULAO, 61137, x.b.e.actor, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(2)
        after, receiver = x.a.state(), x.b.state()
        self.assertEqual((after['hp'], after['powers'], after['file']),
                         (source['hp'], source['powers'], source['file']))
        self.assertEqual((receiver['hp'], receiver['powers'], receiver['file']),
                         (target['hp'], target['powers'], target['file']))
        self.assertEqual(x.a.call(lambda: x.a.e.generation), generation)
        self.assertNotIn((PULAO, 61137), x.a.call(lambda: dict(x.a.c.world_mobs.casts)))
        # 当前真人relation在到达Entry前即拒绝此根；下一项独立覆盖七杀本身的玩家门槛。

    def test_paid_receipt_rejects_player_unknown_target_and_unpaid_damage(self):
        profile = dict(id=10, skills=[PULAO], _knack_deco_groups=[GROUP], deco_ids=[GROUP])
        context = self.pure_context()
        cast = mechanics.evaluate('cast', profile, {}, context)
        state = cast.install({})
        paid = dict(context, powers={0: (500, 1000), 9: (0, 100)}, event_id='before')
        for player in (True, None):
            with self.subTest(target_is_player=player):
                proposal = mechanics.evaluate('before_damage', profile, state, dict(paid, target_is_player=player))
                self.assertEqual(proposal.modifiers['damage_multiplier'], 0)
                self.assertEqual(proposal.modifiers['determination_multiplier'], 0)
                with self.assertRaisesRegex(ValueError, 'selected living nonplayer enemy'):
                    mechanics.evaluate('cast', profile, {}, dict(context, target_is_player=player))
        unpaid = mechanics.evaluate('before_damage', profile, {}, dict(context, event_id='unpaid'))
        self.assertEqual(unpaid.modifiers['damage_multiplier'], 0)

    def test_original_fee_accounted_once_and_unselected_instant_preserved(self):
        profile = dict(id=10, skills=[PULAO], _knack_deco_groups=[GROUP], deco_ids=[GROUP])
        context = self.pure_context(powers={0: (500, 1000), 9: (70, 100)}, paid_costs={9: 30})
        cast = mechanics.evaluate('cast', profile, {}, context)
        self.assertEqual(cast.power_changes()[9], (0, 100))
        self.assertNotIn('cast_time_multiplier', cast.modifiers)
        state = cast.install({})
        key = f'{PULAO}:1:1'
        state['career_semantics']['10']['statuses']['instant:' + key] = dict(
            receipt=key, source=PULAO, until=102.)
        hit = mechanics.evaluate('before_damage', profile, state, dict(context, event_id='hit'))
        self.assertEqual(hit.modifiers['damage_multiplier'], 4)
        plain = dict(profile, _knack_deco_groups=[], deco_ids=[])
        context = self.pure_context(request_instant=True)
        instant = mechanics.evaluate('cast', plain, {}, context)
        self.assertEqual(instant.power_changes()[9], (70, 100))
        hit = mechanics.evaluate('before_damage', plain, instant.install({}), dict(context, event_id='hit'))
        self.assertEqual(hit.modifiers['damage_multiplier'], 1.5)


if __name__ == '__main__':
    unittest.main()
