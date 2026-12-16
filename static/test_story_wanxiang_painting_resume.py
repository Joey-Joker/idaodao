"""丹青隐弈对白走位中断：正式 Session、临时角色与隔离 Store。"""
import copy
import json
from pathlib import Path
import struct
import unittest

from native_purchase_store import PurchaseStore
from static import test_story_wanxiang_painting as existing
import story_wanxiang_painting as painting


class PaintingResumeTests(unittest.TestCase):
    def setUp(self):
        case = self.case = existing.WanxiangPaintingTests()
        self.addCleanup(case.doCleanups)
        case.game = existing.opening.OpeningTests()
        case.addCleanup(case.game.doCleanups)
        case.game.setUp()
        case.world,case.dungeon,case.terrain,case.clock = case.game.late_story_fixture(17959,6,1152)
        skills = case.game.session.active[0]
        skills.clock = skills.entry_skills.clock = case.clock
        self.original_fight = copy.deepcopy(case.game.session.profile['fight'])
        self.assertTrue(Path(case.game.store.path).is_relative_to(case.game.fixture.root))
        case.game.late_story_load(10097)
        state = copy.deepcopy(case.game.store.state)
        state.story_opening['wanxiang'].update(quest=painting.QUEST,bits=painting.BOOK)
        case.game.store._commit(state)
        case.primary = {k:v for k,v in state.story_opening.items() if k!='wanxiang'}
        case.wallets = state.wallets.copy()

    def saved_unchanged(self, before):
        store = self.case.game.store
        cold = PurchaseStore(store.path,store.actor,store.policies).state
        for name in ('story_opening','wallets','receipts','items','actor_experience'):
            self.assertEqual(getattr(cold,name),getattr(before,name),name)
            self.assertEqual(getattr(cold,name),getattr(store.state,name),name)
        self.assertEqual(cold.travel['instance']['phase'],'active')
        self.assertEqual(self.case.game.session.profile['fight'],self.original_fight)

    def betrayal_walk(self):
        case = self.case
        case.enter()
        actor,_ = case.talk(5)
        case.choose(actor,painting.BOOK_FUNCTIONS[0],0)
        event = case.event
        cue = event.cue(798008,case.world.points['6']['actor'])
        for _ in range(4):
            packets = case.poll()
            if cue in packets:
                break
        else:
            self.fail('未到达原798008对白及90006走位')
        self.assertEqual(event.step,painting.BETRAYAL)
        self.assertTrue(event.lines)
        self.assertGreater(event.next_line,case.clock())
        track,started = event.walks[6]
        self.assertEqual(track.routes,{'6':painting.STAGE['tracks']['90006']})
        self.assertLess(case.clock()-started,track.times['6'][-1])
        return event

    def transient(self,event):
        return dict(queued=len(event.lines),deadline=event.next_line,walks=sorted(event.walks))

    def test_walk_death_native_revive_replays_dialogue_and_keeps_combat_required(self):
        case = self.case
        event = self.betrayal_walk()
        before = copy.deepcopy(case.game.store.state)
        instance = case.dungeon.context['id']
        old_deadline = event.next_line
        state = copy.deepcopy(before)
        state.powers[0] = 0,state.powers[0][1]
        case.game.store._commit(state)
        death_packets = case.poll()
        dead = self.transient(event)
        cleanup = [event.cue(c) for c in (796331,789308)]
        deadline = case.dungeon.dead_at
        self.assertEqual(deadline,case.clock()+5)
        repeat = case.poll()
        self.assertFalse(any(p in repeat for p in cleanup))
        case.clock.now = deadline-.001
        case.poll()
        self.assertEqual(case.game.store.state.powers[0][0],0)
        case.clock.now = deadline
        revived_packets = case.poll()
        self.assertIn(0x53d,map(existing.op,revived_packets))
        self.assertGreater(case.game.store.state.powers[0][0],0)
        self.assertIsNone(case.dungeon.dead_at)
        self.assertIs(case.event,event)
        self.assertEqual(case.dungeon.context['id'],instance)
        revived = self.transient(event)
        self.saved_unchanged(before)
        observed = dict(death=dead,revived=revived,cleanup=all(p in death_packets for p in cleanup),
                        same_event=True,phase=event.step,old_deadline=old_deadline,revived_at=case.clock())
        print('PAINTING_NATIVE_REVIVE '+json.dumps(observed,ensure_ascii=False),flush=True)
        self.assertEqual(revived,dict(queued=0,deadline=0,walks=[]),'自然复起后残留对白/走位')
        self.assertEqual(dead,dict(queued=0,deadline=0,walks=[]))
        self.assertTrue(observed['cleanup'])
        self.assertIn(event.cue(797995),case.poll())
        restarted_at = case.clock()
        self.assertIn(event.cue(798008,case.world.points['6']['actor']),case.poll())
        self.assertGreaterEqual(event.next_line,restarted_at+8)
        self.assertIn(6,event.walks)
        self.assertEqual(event.walks[6][1],restarted_at)
        case.clock.now = event.next_line-.001
        self.assertNotIn(event.cue(797818),case.poll())
        self.assertEqual(event.step,painting.BETRAYAL)
        self.saved_unchanged(before)
        case.clock.now = event.next_line
        self.assertIn(event.cue(797818),case.poll())
        case.advance_to(painting.FIRST_FIGHT)
        node = case.enemy()
        self.assertEqual((node['row']['boss_id'],node['row']['template_id'],node['hp']),(7,10140437,(1200000,1200000)))
        combat = copy.deepcopy(case.game.store.state)
        case.clock.now += 600
        case.poll()
        case.game.submit(9200,-1)
        case.game.submit(painting.QUEST,-1)
        with self.assertRaisesRegex(ValueError,'实际致命'):
            event.defeated(copy.deepcopy(combat.story_opening['wanxiang']),7)
        forged = copy.deepcopy(combat)
        forged.travel['instance']['hp'][str(node['actor'])][0] = 0
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            event.prepare_death(forged,node)
        self.assertEqual(event.step,painting.FIRST_FIGHT)
        self.assertEqual(node['hp'],(1200000,1200000))
        self.assertNotIn(node['actor'],case.dungeon.context['dead'])
        self.saved_unchanged(combat)
        print('PAINTING_COMBAT_GATE '+json.dumps(dict(phase=event.step,hp=node['hp'],casts=case.dungeon.context['casts'],
              early_parent_and_child_submit_rejected=True,forged_death_rejected=True,rewards_unchanged=True)),flush=True)

    def test_formal_leave_clears_old_walk_without_advancing_saved_checkpoint(self):
        case = self.case
        event = self.betrayal_walk()
        before = copy.deepcopy(case.game.store.state)
        packets = case.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(event.cue(796331),packets)
        self.assertIn(event.cue(789308),packets)
        self.assertIn(0x3fd,map(existing.op,packets))
        observed = self.transient(event)
        print('PAINTING_FORMAL_LEAVE '+json.dumps(observed),flush=True)
        self.assertEqual(observed,dict(queued=0,deadline=0,walks=[]))
        case.game.late_story_load(10097)
        case.enter(painting.BETRAYAL)
        self.assertIsNot(case.event,event)
        self.saved_unchanged(before)
        self.assertIn(case.event.cue(797995),case.poll())
    def test_chase_native_revive_rebuilds_independent_track_and_leave_reentry(self):
        case = self.case
        state = copy.deepcopy(case.game.store.state)
        state.story_opening['wanxiang']['bits'] = painting.CHASE
        case.game.store._commit(state)
        case.enter(painting.CHASE)
        area = painting.STAGE['areas']['300006']
        case.stand(area)
        event = case.event
        old_track,old_started = event.mo_walk,event.mo_started
        self.assertEqual(old_track.routes,{'11':painting.STAGE['tracks']['90008']})
        duration = old_track.times['11'][-1]
        self.assertGreater(duration,0)
        case.clock.now += duration/2
        case.poll()
        self.assertEqual(event.step,painting.CHASE)
        before = copy.deepcopy(case.game.store.state)
        instance = case.dungeon.context['id']
        state = copy.deepcopy(before)
        state.powers[0] = 0,state.powers[0][1]
        case.game.store._commit(state)
        packets = case.poll()
        for code in (796331,789308):
            self.assertIn(event.cue(code),packets)
        deadline = case.dungeon.dead_at
        self.assertEqual(deadline,case.clock()+5)
        case.clock.now = deadline-.001
        case.poll()
        self.assertEqual(case.game.store.state.powers[0][0],0)
        self.assertEqual(event.step,painting.CHASE)
        case.clock.now = deadline
        packets = case.poll()
        self.assertIn(0x53d,map(existing.op,packets))
        self.assertGreater(case.game.store.state.powers[0][0],0)
        self.assertIsNone(case.dungeon.dead_at)
        self.assertIs(case.event,event)
        self.assertEqual(case.dungeon.context['id'],instance)
        self.saved_unchanged(before)
        retained_after_revive = event.mo_walk is old_track
        case.poll()
        observed = dict(phase_after_alive_poll=event.step,retained_after_revive=retained_after_revive,
                        old_started=old_started,restarted_at=event.mo_started,revived_at=case.clock(),
                        original_route_seconds=duration,queued=len(event.lines))
        print('PAINTING_CHASE_NATIVE_REVIVE '+json.dumps(observed),flush=True)
        self.assertEqual(event.step,painting.CHASE,'死亡等待沿用旧90008计时，首个存活poll直接跳过追逐')
        self.assertFalse(retained_after_revive)
        self.assertIsNot(event.mo_walk,old_track)
        self.assertEqual(event.mo_started,case.clock())
        self.assertEqual(event.mo_walk.routes,old_track.routes)
        self.saved_unchanged(before)
        restarted = event.mo_walk
        packets = case.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(event.cue(789308),packets)
        self.assertIn(0x3fd,map(existing.op,packets))
        self.assertIsNone(event.mo_walk)
        case.game.late_story_load(10097)
        case.enter(painting.CHASE)
        case.poll()
        event = case.event
        self.assertIsNot(event.mo_walk,restarted)
        self.assertEqual(event.mo_walk.routes,old_track.routes)
        self.assertEqual(event.mo_walk.times['11'][-1],duration)
        self.saved_unchanged(before)
        case.clock.now = event.mo_started+duration-.001
        case.poll()
        self.assertEqual(event.step,painting.CHASE)
        case.clock.now = event.mo_started+duration+.001
        case.stand(area,layer_bias=1)
        self.assertEqual(event.step,painting.CHASE)
        case.stand(area,offset=area['radius']+1)
        self.assertEqual(event.step,painting.CHASE)
        case.stand(area)
        self.assertEqual(event.step,painting.MO_DAO)
        expected = copy.deepcopy(before)
        expected.story_opening['wanxiang']['bits'] = painting.MO_DAO
        self.saved_unchanged(expected)
        end = painting.STAGE['tracks']['90008'][-1]
        packets = case.stand(dict(zip(('x','y','z','layer'),end[:4])))
        self.assertIn(event.cue(799433,case.world.points['11']['actor']),packets)
        self.assertEqual(event.step,painting.MO_DAO)
        self.assertGreaterEqual(event.next_line,case.clock()+6)
        self.saved_unchanged(expected)
        print('PAINTING_CHASE_REENTRY '+json.dumps(dict(phase=event.step,route_seconds=duration,
              early_time_wrong_layer_and_outside_rejected=True,mo_dialogue_rebuilt=True,rewards_unchanged=True)),flush=True)

    def test_second_fight_counterdeath_revive_reload_and_original_success_gate(self):
        case = self.case
        state = copy.deepcopy(case.game.store.state)
        state.story_opening['wanxiang']['bits'] = painting.SECOND_FIGHT
        case.game.store._commit(state)
        case.enter(painting.SECOND_FIGHT)
        event = case.event
        node = case.enemy()
        self.assertEqual((node['row']['boss_id'],node['row']['template_id'],node['hp']),(9,10140442,(3200000,3200000)))
        before = copy.deepcopy(case.game.store.state)
        case.terrain.pos = node['physical'][0]-35,*node['physical'][1:]
        case.dungeon.rng.seed(31)
        case.attack(node,49001)
        self.assertTrue(node['aggro'])
        self.assertGreater(node['hp'][0],0)
        self.assertLess(node['hp'][0],3200000)
        wounded = node['hp'][0]
        self.assertEqual(event.step,painting.SECOND_FIGHT)
        self.saved_unchanged(before)
        damage = int(painting.DATA['npcs']['10140442']['attributes']['nWAIGONG_ATK_MIN'])
        self.assertEqual(damage,330)
        state = copy.deepcopy(case.game.store.state)
        state.powers[0] = damage+1,state.powers[0][1]
        case.game.store._commit(state)
        case.poll()
        case.clock.now += 2.501
        packets = case.poll()
        self.assertIn(0x15f,map(existing.op,packets))
        self.assertEqual(case.game.store.state.powers[0][0],1)
        case.clock.now += 2.501
        packets = case.poll()
        self.assertIn(0x15f,map(existing.op,packets))
        self.assertEqual(case.game.store.state.powers[0][0],0)
        deadline = case.dungeon.dead_at
        self.assertEqual(deadline,case.clock()+5)
        self.assertEqual(event.step,painting.SECOND_FIGHT)
        self.assertNotIn(node['actor'],case.dungeon.context['dead'])
        instance = case.dungeon.context['id']
        case.clock.now = deadline-.001
        case.poll()
        self.assertEqual(case.game.store.state.powers[0][0],0)
        case.clock.now = deadline
        packets = case.poll()
        self.assertIn(0x53d,map(existing.op,packets))
        self.assertGreater(case.game.store.state.powers[0][0],0)
        self.assertIsNone(case.dungeon.dead_at)
        self.assertIs(case.event,event)
        self.assertEqual(case.dungeon.context['id'],instance)
        self.assertEqual(node['hp'],(wounded,3200000))
        self.assertEqual(self.transient(event),dict(queued=0,deadline=0,walks=[]))
        self.assertIsNone(event.mo_walk)
        self.saved_unchanged(before)
        case.reload(painting.SECOND_FIGHT)
        reloaded = case.enemy()
        self.assertIsNot(reloaded,node)
        self.assertEqual(reloaded['hp'],(wounded,3200000))
        self.assertEqual((reloaded['row']['boss_id'],reloaded['row']['template_id']),(9,10140442))
        self.assertEqual(case.dungeon.context['id'],instance)
        self.saved_unchanged(before)
        event = case.event
        packets = case.game.send(0x4e2f,struct.pack('>i',0))
        self.assertIn(event.cue(789308),packets)
        self.assertIn(0x3fd,map(existing.op,packets))
        case.game.late_story_load(10097)
        case.enter(painting.SECOND_FIGHT)
        node = case.enemy()
        self.assertEqual(node['hp'],(3200000,3200000))
        self.assertEqual(case.dungeon.context['casts'],[])
        self.assertEqual(case.dungeon.context['dead'],[])
        self.assertEqual((node['row']['boss_id'],node['row']['template_id']),(9,10140442))
        case.clock.now += 600
        case.poll()
        case.game.submit(9200,-1)
        case.game.submit(painting.QUEST,-1)
        event = case.event
        with self.assertRaisesRegex(ValueError,'实际致命'):
            event.defeated(copy.deepcopy(case.game.store.state.story_opening['wanxiang']),9)
        proposal = copy.deepcopy(case.game.store.state)
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            event.prepare_death(proposal,node)
        proposal.travel['instance']['hp'][str(node['actor'])][0] = 0
        with self.assertRaisesRegex(ValueError,'致命技能伤害'):
            event.prepare_death(proposal,node)
        self.assertEqual(event.step,painting.SECOND_FIGHT)
        self.assertEqual(node['hp'],(3200000,3200000))
        self.assertNotIn(node['actor'],case.dungeon.context['dead'])
        self.saved_unchanged(before)
        print('PAINTING_SECOND_FIGHT_NATIVE_REVIVE '+json.dumps(dict(phase=event.step,original_hp=3200000,
              wounded_hp=wounded,counter_damage=damage,native_revive=True,reload_preserved_wound=True,
              reentry_hp=node['hp'],early_parent_and_child_submit_rejected=True,
              forged_death_rejected=True,rewards_unchanged=True)),flush=True)


if __name__ == '__main__':
    unittest.main()
