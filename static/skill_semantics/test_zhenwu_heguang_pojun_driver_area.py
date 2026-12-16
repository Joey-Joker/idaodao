"""44904 真人驱影使用原前方剑气范围并推进已付款段序。"""
import copy
import unittest
from unittest.mock import patch

from native_player_combat_skills import DRIVER, HEGUANG
from static.skill_semantics import test_player_combat_heguang_driver as fixture
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_player_combat_weiming_driver as driver_fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class HeguangPojunDriverAreaTests(unittest.TestCase):
    def setUp(self):
        self.prepare()

    def prepare(self, empowered=False):
        self.empowered = empowered
        self.x = session.PlayerCombatSessionTests()
        self.x.setUp()
        self.addCleanup(self.x.doCleanups)
        self.helper = fixture.HeguangDriverTests()
        self.helper.x = self.x
        self.extra = []
        from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
        npcs = WujiAreaTests.spawn(self, ((10300, 3000), (11700, 3000), (9800, 3000), (12201, 3000)),
                                  hp=1000000)
        self.npc_inside = (npcs['1'], npcs['2'])
        self.npc_outside = (npcs['3'], npcs['4'])

        def battlefield(x):
            wall, guilds = x.declare_public_war()
            from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests
            self.member_helper = GuixuanPublicWarTests()
            self.member_helper.x = x
            self.member_helper.wall = wall
            self.member_helper.roles = [x.a.role, x.b.role]
            self.addCleanup(self.member_helper.doCleanups)
            rival = self.member_helper.member(x.b.e.actor + 1, x.b, guilds[1], 160)
            outside = self.member_helper.member(x.b.e.actor + 2, x.b, guilds[1], 2201)
            ally = self.member_helper.member(x.b.e.actor + 3, x.a, guilds[0], 120)
            self.extra.extend((rival, outside, ally))
            for owner in self.extra:
                self.helper.set_target_health(owner)
                owner.call(owner.sample)
            x.flush(3, extra=self.extra)

        x = self.x
        select_knack(x, 44904, 18108300)

        def prepare_source():
            profile = copy.deepcopy(x.a.c.profile)
            profile['fight'][37] = 100000
            packets = x.a.c.sync_shenbing_profile(profile)
            x.a.effect.powers.update({9: (70, 100), 10: (0, 3)})
            return packets

        for packet in x.a.call(prepare_source):
            x.a.send(packet)
        self.helper.set_target_health(x.b)
        x.flush(2)
        battlefield(x)
        if empowered:
            from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
            x.a.call(lambda: x.a.effect.powers.update({10: (3, 3)}))
            x.a.dispatch(arm_request(1199, 0, x.a.e.actor))
            x.flush(3, extra=self.extra)
            x.advance(.2, extra=self.extra)  # 原18109001公共调息200ms。
        owners = (x.b, *self.extra)
        positions = {owner: owner.x for owner in owners}
        for owner in owners:
            owner.x += 5000
            owner.call(owner.sample)
            owner.call(lambda owner=owner: owner.c.fashion_youyu.publish_current())
        x.flush(2, extra=self.extra)
        x.a.dispatch(request(HEGUANG, 1200, self.npc_inside[0], actor=x.a.e.actor, direction=0.))
        x.flush(3, extra=self.extra)
        self.assertTrue(x.a.call(lambda: x.a.e.last_result['accepted']), x.a.events[-12:])
        if empowered:
            x.advance(1.7, extra=self.extra)
            x.flush(3, extra=self.extra)
        for owner, position in positions.items():
            owner.x = position
            owner.call(owner.sample)
            owner.call(lambda owner=owner: owner.c.fashion_youyu.publish_current())
        x.flush(2, extra=self.extra)
        yin = x.a.state()['powers'][9][0]
        self.driver_npc_hp_before = {actor: node['hp'][0] for actor, node in x.a.state()['mobs']['mobs'].items()}
        driver_fixture.PlayerWeimingDriverTests.driver(x, flow=1201, target=0)
        self.yin_after_driver_payment = yin - 50
        self.assertEqual(x.a.state()['powers'][9][0], self.yin_after_driver_payment)

    def jobs(self, ordinal=None):
        jobs = [job for job in driver_fixture.PlayerWeimingDriverTests.driver_jobs(self.x)
                if job.request.payload['source']['facts']['root'] == DRIVER
                and job.request.payload['driver']['parent'] == HEGUANG
                and job.request.payload.get('pojun_apply') is not None]
        return jobs if ordinal is None else [job for job in jobs
                if job.request.payload['source']['facts']['ordinal'] == ordinal]

    def contact_jobs(self):
        return [job for job in driver_fixture.PlayerWeimingDriverTests.driver_jobs(self.x)
                if job.request.payload['source']['facts']['root'] == DRIVER
                and job.request.payload['driver']['parent'] == HEGUANG
                and job.request.payload.get('pojun_probe') is True]

    def wait_for(self, predicate, rounds=24):
        for _ in range(rounds):
            if predicate():
                return
            self.x.advance(.2, extra=self.extra)
        self.fail(([(j.request.target.actor, j.status, j.ack and j.ack.error) for j in self.jobs()],
                   self.x.a.events[-12:]))

    def test_forward_rectangle_hits_enemies_scales_damage_grants_yang_and_advances(self):
        x = self.x
        rival, outside, ally = self.extra
        from native_career_mechanic_state import NAMESPACE

        x.a.call(lambda: x.a.effect.powers.update({3: (20, 100)}))

        def assert_yang(ordinal):
            facts = self.jobs(ordinal)[0].request.payload['source']['facts']
            prefix = f'once:heguang_multiplayer_yang:{DRIVER}:{facts["generation"]}:1201:'
            receipts = x.a.call(lambda: x.a.e.state[NAMESPACE]['0']['once'])
            self.assertNotIn(f'once:yang:{DRIVER}:{facts["generation"]}:1201', receipts)
            self.assertCountEqual((value for value in receipts if value.startswith(prefix)),
                                  (prefix + str(index) for index in range(1, ordinal + 1)))
            self.assertEqual(x.a.state()['powers'][10], (min(3, ordinal), 3))

        def assert_scaling(job):
            facts = job.request.payload['source']['facts']
            self.assertEqual(facts['target_player_count'], 2)
            self.assertEqual(facts['target_count'], 4)
            self.assertIn('LOCAL', facts['heguang_player_count_policy'])
            self.assertAlmostEqual(job.request.payload['source']['career']['damage_factor'],
                                   1.3 if self.empowered else 1.1)

        before = {owner.e.actor: owner.state()['hp'] for owner in (x.b, rival, outside, ally)}
        if not self.empowered:
            from native_career_driver_parent import _service
            with patch.object(x.a.store, '_commit', side_effect=OSError('破军驱影 NPC Store 临时失败')):
                x.advance(1.21, extra=self.extra)
                self.wait_for(lambda: bool(x.a.call(lambda: _service(x.a.e).active['pending']['attempts'])))
            self.assertEqual(x.a.call(lambda: _service(x.a.e).active['pending']['attempts']), 1)
            self.assertFalse(self.jobs())
            self.assertEqual(x.a.state()['powers'][3], (20, 100))
            contacts = self.contact_jobs()
            self.assertEqual(len(contacts), 2)
            self.assertTrue(all(job.status == 'settled' and job.ack.value['hit']
                                for job in contacts))
            self.assertEqual({actor: node['hp'][0] for actor, node in x.a.state()['mobs']['mobs'].items()},
                             self.driver_npc_hp_before)
            self.assertEqual(x.a.state()['powers'][9][0], self.yin_after_driver_payment)
        self.wait_for(lambda: len(self.jobs(1)) == 2 and all(job.status == 'settled' for job in self.jobs(1)))
        first = self.jobs(1)
        npc_phase, = [event for name, event in x.a.events if name == 'career_driver_parent_phase_committed'
                      and event['parent'] == HEGUANG and event['flow'] == 1201 and event['ordinal'] == 1]
        self.assertEqual(set(npc_phase['targets']), set(self.npc_inside))
        hp = {actor: node['hp'][0] for actor, node in x.a.state()['mobs']['mobs'].items()}
        for actor in self.npc_inside:
            self.assertLess(hp[actor], self.driver_npc_hp_before[actor])
        for actor in self.npc_outside:
            self.assertEqual(hp[actor], self.driver_npc_hp_before[actor])
        self.assertEqual({job.request.target.actor for job in first}, {x.b.e.actor, rival.e.actor})
        for job in first:
            self.assertEqual(job.status, 'settled')
            self.assertTrue(job.target_committed)
            self.assertTrue(job.ack.accepted, job.ack.error)
            self.assertTrue(job.ack.value['hit'])
            assert_scaling(job)
        for owner in (x.b, rival):
            self.assertLess(owner.state()['hp'][0], before[owner.e.actor][0])
        for owner in (outside, ally):
            self.assertEqual(owner.state()['hp'], before[owner.e.actor])
        self.assertEqual(x.a.state()['powers'][3], (40, 100))
        assert_yang(1)

        from native_zhenwu_mechanics import heguang_driver_count
        count = heguang_driver_count(x.a.c.profile, empowered=self.empowered)
        for ordinal in range(2, count + 1):
            self.wait_for(lambda ordinal=ordinal:
                len(self.jobs(ordinal)) == 2 and all(job.status == 'settled' for job in self.jobs(ordinal)))
            current = self.jobs(ordinal)
            npc_phase, = [event for name, event in x.a.events if name == 'career_driver_parent_phase_committed'
                          and event['parent'] == HEGUANG and event['flow'] == 1201
                          and event['ordinal'] == ordinal]
            self.assertEqual(set(npc_phase['targets']), set(self.npc_inside))
            self.assertEqual({job.request.target.actor for job in current}, {x.b.e.actor, rival.e.actor})
            self.assertTrue(all(job.target_committed and job.ack.accepted and job.ack.value['hit']
                                for job in current))
            for job in current:
                assert_scaling(job)
            self.assertEqual(x.a.state()['powers'][3], (min(100, 20 + 20 * ordinal), 100))
            assert_yang(ordinal)
        self.assertEqual(x.a.state()['powers'][9][0], self.yin_after_driver_payment)

    def test_players_who_evade_the_wave_do_not_increase_its_damage_count(self):
        from dataclasses import replace
        from native_player_combat_damage import quote as original_quote
        from native_player_combat_heguang import pojun_area_multiplier

        x = self.x
        x.a.call(lambda: x.a.effect.powers.update({3: (20, 100)}))
        rivals = {x.b.e.actor, self.extra[0].e.actor}
        observed_counts = []
        source_hp = {actor: node['hp'][0]
                     for actor, node in x.a.state()['mobs']['mobs'].items()}
        player_hp = {owner.e.actor: owner.state()['hp'] for owner in (x.b, self.extra[0])}

        def quote(*args, **kwargs):
            target = args[4]
            if target.actor_id in rivals:
                target = replace(target, stats=replace(target.stats, evasion_rate=1000))
                args = (*args[:4], target, *args[5:])
                with patch('native_dungeon_damage._roll', return_value=.999):
                    return original_quote(*args, **kwargs)
            return original_quote(*args, **kwargs)

        def multiplier(count):
            observed_counts.append(count)
            return pojun_area_multiplier(count)

        with patch('native_player_combat_damage.quote', side_effect=quote), \
                patch('native_player_combat_heguang.pojun_area_multiplier', side_effect=multiplier):
            self.wait_for(lambda: any(name == 'career_driver_parent_phase_committed'
                                      and event['parent'] == HEGUANG and event['flow'] == 1201
                                      and event['ordinal'] == 1 for name, event in x.a.events))

        contacts = self.contact_jobs()
        self.assertEqual(len(contacts), 2)
        self.assertTrue(all(job.status == 'settled' and job.ack.value.get('hit') is False for job in contacts),
                        [(job.status, job.ack and job.ack.accepted,
                          job.ack and job.ack.value.get('hit'), job.ack and job.ack.error)
                         for job in contacts])
        self.assertFalse(self.jobs())
        npc_phase, = [event for name, event in x.a.events if name == 'career_driver_parent_phase_committed'
                      and event['parent'] == HEGUANG and event['flow'] == 1201 and event['ordinal'] == 1]
        self.assertEqual(set(npc_phase['targets']), set(self.npc_inside))
        self.assertEqual(observed_counts[-1], len(npc_phase['targets']) if self.empowered else 0)
        current_hp = {actor: node['hp'][0]
                      for actor, node in x.a.state()['mobs']['mobs'].items()}
        self.assertTrue(all(current_hp[actor] < source_hp[actor] for actor in self.npc_inside))
        self.assertEqual(x.a.state()['powers'][3], (30, 100))
        self.assertEqual({owner.e.actor: owner.state()['hp'] for owner in (x.b, self.extra[0])}, player_hp)

    def test_confirmed_contact_survives_movement_and_target_store_retry(self):
        x=self.x;target=x.b;before=target.state()['hp'][0];moved=False;target_writes=0
        source_commit=x.a.store._commit;target_commit=target.store._commit

        def move_target():
            target.x+=3000
            target.sample()
            target.c.fashion_youyu.publish_current()

        def commit_source(proposed):
            nonlocal moved
            contacts=self.contact_jobs()
            if (not moved and len(contacts)==2
                and all(job.status=='settled' and job.ack.accepted and job.ack.value['hit'] for job in contacts)):
                target.call(move_target)
                moved=True
            return source_commit(proposed)

        def commit_target(proposed):
            nonlocal target_writes
            target_writes+=1
            if target_writes==1:
                raise OSError('破军驱影目标Store首次写入失败')
            return target_commit(proposed)

        with patch.object(x.a.store,'_commit',side_effect=commit_source), \
                patch.object(target.store,'_commit',side_effect=commit_target):
            x.advance(1.21,extra=self.extra)
            self.wait_for(lambda: moved and any(job.request.target.actor==target.e.actor
                and job.status=='settled' for job in self.jobs(1)))

            applied,=[job for job in self.jobs(1) if job.request.target.actor==target.e.actor]
            contact,=[job for job in self.contact_jobs() if job.request.target.actor==target.e.actor]
            self.assertEqual(applied.request.payload['pojun_apply'],contact.request.token)
            self.assertTrue(applied.target_committed and applied.ack.accepted and applied.ack.value['hit'])
            self.assertGreaterEqual(target_writes,2)
            self.assertLess(target.state()['hp'][0],before)
            from native_player_combat_heguang_driver_area import contains
            position=target.call(lambda:tuple(target.c.fashion_youyu.tx.context()['position']))
            self.assertFalse(contains(applied.request.payload['driver']['heguang_player_geometry'],position))

            from native_zhenwu_mechanics import heguang_driver_count
            count=heguang_driver_count(x.a.c.profile,empowered=self.empowered)
            for ordinal in range(2,count+1):
                self.wait_for(lambda ordinal=ordinal:any(name=='career_driver_parent_phase_committed'
                    and event['parent']==HEGUANG and event['flow']==1201 and event['ordinal']==ordinal
                    for name,event in x.a.events))

    def test_confirmed_contact_survives_movement_before_npc_quote(self):
        from native_player_combat_heguang_driver_area import collect, contains

        x = self.x
        target = x.b
        before = target.state()['hp'][0]
        moved = False

        def move_target(geometry):
            target.x += 3000
            target.sample()
            target.c.fashion_youyu.publish_current()
            self.assertFalse(contains(geometry, target.c.fashion_youyu.tx.context()['position']))

        def collect_then_move(service, active, job):
            nonlocal moved
            peers = collect(service, active, job)
            if not moved and peers and job['ordinal'] == 1:
                self.assertIn(target.e.actor, {peer.lease.actor for peer in peers})
                target.call(lambda: move_target(active['heguang_pojun_geometry']))
                moved = True
            return peers

        with patch('native_player_combat_heguang_driver_area.collect', side_effect=collect_then_move):
            self.wait_for(lambda: moved and any(job.status == 'settled' for job in self.jobs(1)
                                                if job.request.target.actor == self.extra[0].e.actor))
            self.wait_for(lambda: all(job.status == 'settled' for job in self.jobs(1)))

        self.assertEqual({job.request.target.actor for job in self.jobs(1)},
                         {target.e.actor, self.extra[0].e.actor})
        for job in self.jobs(1):
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
            self.assertEqual(job.request.payload['source']['facts']['target_player_count'], 2)
        self.assertLess(target.state()['hp'][0], before)


class EmpoweredHeguangPojunDriverAreaTests(HeguangPojunDriverAreaTests):
    def setUp(self):
        self.prepare(empowered=True)

    def test_empowered_scaling_replays_to_actual_npc_hits(self):
        x = self.x
        from native_player_combat_heguang import pojun_area_multiplier
        from native_shenbing_hit import quote_player as original_quote
        observed_counts = []

        def quote(*args, **kwargs):
            target = args[3]
            if target.kind == 'npc':
                from dataclasses import replace
                target = replace(target, stats=replace(target.stats, evasion_rate=1000))
                args = (*args[:3], target, *args[4:])
                with patch('native_dungeon_damage._roll', return_value=.999):
                    return original_quote(*args, **kwargs)
            return original_quote(*args, **kwargs)

        def multiplier(count):
            observed_counts.append(count)
            return pojun_area_multiplier(count)

        with patch('native_shenbing_hit.quote_player', side_effect=quote), \
                patch('native_player_combat_heguang.pojun_area_multiplier', side_effect=multiplier):
            x.advance(1.21, extra=self.extra)
            x.flush(3, extra=self.extra)

        committed = [event for name, event in x.a.events if name == 'career_driver_parent_phase_committed'
                     and event['parent'] == HEGUANG and event['flow'] == 1201 and event['ordinal'] == 1]
        self.assertEqual(len(committed), 1, (x.a.events[-20:], self.jobs()))
        committed, = committed
        self.assertEqual(set(committed['targets']), set(self.npc_inside))
        self.assertEqual(committed['damage'], 0)
        self.assertEqual(observed_counts[-1], 2)


if __name__ == '__main__':
    unittest.main()
