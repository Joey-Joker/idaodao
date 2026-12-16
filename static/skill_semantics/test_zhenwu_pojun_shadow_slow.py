"""原18108105受方迟缓随实际分身命中提交。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_zhenwu_heguang_pojun_driver_area as area
from static.skill_semantics import test_zhenwu_chongying_pojun_state as state
from static.world_mobs.test_world_mob_runtime import request


class PojunShadowSlowTests(unittest.TestCase):
    def test_ordinary_shadow_hit_installs_original_slow_on_players_and_npcs(self):
        helper = area.HeguangPojunDriverAreaTests()
        helper.setUp()
        self.addCleanup(helper.doCleanups)
        helper.wait_for(lambda: len(helper.jobs(1)) == 2 and all(job.status == 'settled' for job in helper.jobs(1)))
        x = helper.x
        for job in helper.jobs(1):
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
        for owner in (x.b, helper.extra[0]):
            with self.subTest(player=owner.e.actor):
                buff = owner.state()['entry']['buffs'].get(str(owner.e.actor), {}).get('180115')
                self.assertIsNotNone(buff)
                self.assertEqual(buff['source'], x.a.e.actor)
                self.assertGreater(buff['until'], x.now)
                self.assertLessEqual(buff['until'] - x.now, 2.5)
        for actor in helper.npc_inside:
            with self.subTest(npc=actor):
                node = x.a.state()['mobs']['mobs'][actor]
                self.assertGreater(node.get('heguang_slow_until', 0), x.now)
        for owner in helper.extra[1:]:
            self.assertNotIn('180115', owner.state()['entry']['buffs'].get(str(owner.e.actor), {}))
        for actor in helper.npc_outside:
            self.assertNotIn('heguang_slow_until', x.a.state()['mobs']['mobs'][actor])
        deadlines = {owner: owner.state()['entry']['buffs'][str(owner.e.actor)]['180115']['until']
                     for owner in (x.b, helper.extra[0])}
        x.flush(4, extra=helper.extra)
        for owner, deadline in deadlines.items():
            self.assertEqual(owner.state()['entry']['buffs'][str(owner.e.actor)]['180115']['until'], deadline)
        x.advance(max(deadlines.values()) - x.now + .02, extra=helper.extra)
        for owner in deadlines:
            self.assertNotIn('180115', owner.state()['entry']['buffs'].get(str(owner.e.actor), {}))

    def test_shadow_failed_player_store_retries_full_slow_after_successful_slow_save(self):
        helper = area.HeguangPojunDriverAreaTests()
        helper.setUp()
        self.addCleanup(helper.doCleanups)
        x = helper.x
        target = x.b
        original_commit = target.store._commit
        writes = 0
        committed_at = []

        def commit(proposed):
            nonlocal writes
            if proposed.powers[0][0] >= target.store.state.powers[0][0]:
                return original_commit(proposed)
            writes += 1
            self.assertNotIn('180115', target.e.state['buffs'].get(str(target.e.actor), {}))
            if writes == 1:
                raise OSError('破军分身迟缓受方首次写入失败')
            x.now += .8
            result = original_commit(proposed)
            committed_at.append(x.now)
            return result

        before = target.state()['hp'][0]
        with patch.object(target.store, '_commit', side_effect=commit):
            helper.wait_for(lambda: any(j.request.target.actor == target.e.actor and j.status == 'settled'
                                       for j in helper.jobs(1)))
        self.assertGreaterEqual(writes, 2)
        self.assertLess(target.state()['hp'][0], before)
        buff = target.state()['entry']['buffs'][str(target.e.actor)]['180115']
        self.assertAlmostEqual(buff['until'] - committed_at[-1], 2.5)
        x.flush(4, extra=helper.extra)
        self.assertEqual(target.state()['entry']['buffs'][str(target.e.actor)]['180115'], buff)

    def test_automatic_shadow_refreshes_slow_and_replay_does_not_refresh(self):
        helper = state.ChongyingPojunStateTests()
        self.addCleanup(helper.doCleanups)
        x = helper.ready()
        helper.arm(x)
        x.advance(.2)
        raw = request(state.REPLACEMENT, 6952, 0, actor=x.a.e.actor, direction=0.)
        x.a.dispatch(raw)
        x.flush(8)
        self.assertNotIn('180115', x.b.state()['entry']['buffs'].get(str(x.b.e.actor), {}))
        observed = {}
        for _ in range(80):
            x.advance(.2)
            x.flush(2)
            jobs = [j for j in x.service.transfers.jobs.values()
                    if j.request.payload.get('pojun_apply') and j.request.payload['source']['facts']['root'] == 18102001
                    and j.status == 'settled' and j.target_committed]
            if jobs:
                buff = x.b.state()['entry']['buffs'][str(x.b.e.actor)]['180115']
                observed[len(jobs)] = buff['until']
            if len(jobs) == 9:
                break
        self.assertEqual(sorted(observed), list(range(1, 10)))
        self.assertTrue(all(observed[i] < observed[i+1] for i in range(1, 9)))
        x.a.dispatch(raw)
        x.flush(4)
        self.assertEqual(x.b.state()['entry']['buffs'][str(x.b.e.actor)]['180115']['until'], observed[9])

    def test_missed_shadow_does_not_slow_players_or_npcs(self):
        from dataclasses import replace
        from native_player_combat_damage import quote as player_quote
        from native_shenbing_hit import quote_player as npc_quote

        helper = area.HeguangPojunDriverAreaTests()
        helper.setUp()
        self.addCleanup(helper.doCleanups)
        x = helper.x

        def miss_player(*args, **kwargs):
            target = args[4]
            target = replace(target, stats=replace(target.stats, evasion_rate=1000))
            with patch('native_dungeon_damage._roll', return_value=.999):
                return player_quote(*args[:4], target, *args[5:], **kwargs)

        def miss_npc(*args, **kwargs):
            target = args[3]
            target = replace(target, stats=replace(target.stats, evasion_rate=1000))
            with patch('native_dungeon_damage._roll', return_value=.999):
                return npc_quote(*args[:3], target, *args[4:], **kwargs)

        npc_hp = {actor: x.a.state()['mobs']['mobs'][actor]['hp'] for actor in helper.npc_inside}
        player_hp = {owner: owner.state()['hp'] for owner in (x.b, helper.extra[0])}
        with patch('native_player_combat_damage.quote', side_effect=miss_player), \
                patch('native_shenbing_hit.quote_player', side_effect=miss_npc):
            helper.wait_for(lambda: any(name == 'career_driver_parent_phase_committed'
                and event['parent'] == state.HEGUANG and event['flow'] == 1201 for name, event in x.a.events))
        self.assertEqual(len(helper.contact_jobs()), 2)
        self.assertTrue(all(job.ack.accepted and not job.ack.value['hit'] for job in helper.contact_jobs()))
        self.assertFalse(helper.jobs())
        for owner, hp in player_hp.items():
            self.assertEqual(owner.state()['hp'], hp)
            self.assertNotIn('180115', owner.state()['entry']['buffs'].get(str(owner.e.actor), {}))
        for actor, hp in npc_hp.items():
            node = x.a.state()['mobs']['mobs'][actor]
            self.assertEqual(node['hp'], hp)
            self.assertNotIn('heguang_slow_until', node)

    def test_shared_shadow_store_retry_installs_full_slow_and_changes_walking_speed(self):
        from static.skill_semantics import test_longshou_party_combat as shared
        from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack

        x = shared.SharedChongyingHeguangTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        select_knack(x, 44904, 18108300, owner=x.b)
        before, raw = x.heguang(distance=900, prepare_only=True, spell=state.REPLACEMENT)
        x.record(x.b, x.b.dispatch(raw))
        for _ in range(40):
            x.advance(.1)
            job = x.a.call(lambda: x.a.c.shared_npc.encounter.combat_active)
            if job and job['status'] == 'prepared' and any(
                    packet[4:8] == bytes.fromhex('00000161') and int.from_bytes(packet[24:28], 'big') == 180115
                    for packet in job['payload']['control_feedback']):
                break
        else:
            self.fail('自动分身迟缓没有进入共享首领写入')
        before_shadow = x.a.dungeon_state()['boss']
        with patch.object(x.a.store, '_commit', side_effect=OSError('共享分身迟缓首次保存失败')):
            x.record(x.a, x.a.pump())
        self.assertEqual(x.a.dungeon_state()['boss']['hp'], before_shadow['hp'])
        self.assertNotIn('heguang_slow_until', x.a.dungeon_state()['boss'])
        original_commit = x.a.store._commit
        installed_at = []

        def slow_commit(proposed):
            if installed_at:
                return original_commit(proposed)
            x.now += .8
            result = original_commit(proposed)
            installed_at.append(x.now)
            return result

        with patch.object(x.a.store, '_commit', side_effect=slow_commit):
            x.advance(.15)
            x.flush(4)
        boss = x.a.dungeon_state()['boss']
        self.assertLess(boss['hp'][0], before_shadow['hp'][0])
        self.assertAlmostEqual(boss['heguang_slow_until'] - installed_at[0], 2.5)

        def walking_speeds():
            runtime = x.a.c.dungeon
            node = runtime.boss
            px, py, pz, layer = node['physical']
            destination = (px+1500, py, pz, layer)
            with patch.object(runtime, 'retry_height', 0.), patch.object(runtime, 'pending_height', None), \
                    patch.object(runtime, '_height') as take:
                runtime._walk(node, destination, x.a.e, runtime.clock())
                slowed = take.call_args.kwargs['speed']
                runtime._walk(node, destination, x.a.e, boss['heguang_slow_until']+.01)
                normal = take.call_args.kwargs['speed']
            return slowed, normal

        slowed, normal = x.a.call(walking_speeds)
        self.assertEqual(slowed, max(1, int(normal*.4)))
        for member in (x.a, x.b):
            packets = [p for p in x.sent[member.role['actor_id']] if p[4:8] == bytes.fromhex('00000161')
                       and int.from_bytes(p[12:20], 'big') == before['actor'] and int.from_bytes(p[24:28], 'big') == 180115]
            self.assertEqual(len(packets), 1)
            self.assertEqual(int.from_bytes(packets[0][41:45], 'big'), 2500)


if __name__ == '__main__':
    unittest.main()
