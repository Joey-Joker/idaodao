"""共享NPC气血下限：命中奖励仍由受方保存和源方回执各结算一次。"""
import copy
import unittest
from unittest.mock import patch

import native_taibai_mechanics as tb
from native_skill_cooldowns import binding
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase
from static.skill_semantics import test_longshou_party_combat as shared
from static.world_mobs.test_world_mob_runtime import request


class SharedTaibaiContactTests(shared.ThreatProtocol, LongshouPartyCase):
    career_pair = (0, 1)

    def ready_floor(self):
        self.enter_pair()
        actor = shared.SharedDriverTests.steady_boss(self)
        def floor():
            r = self.a.c.dungeon
            r.boss['row'] = dict(r.boss['row'], hp_floor=r.boss['hp'][0])
            r.shared_npc.publish()
        self.a.call(floor)
        def source():
            self.b.effect.powers[9] = (0, 5)
            self.b.c.dungeon.cooldowns[tb.HUIFENG] = self.now + 60
        self.b.call(source)
        self.flush(2)
        return actor

    def test_shared_three_floor_inputs_reduce_cd_and_grant_one_sword_without_npc_hp_loss(self):
        actor = self.ready_floor()
        hp = self.a.dungeon_state()['boss']['hp']
        deadline = self.b.call(lambda: self.b.c.dungeon.cooldowns[tb.HUIFENG])
        for ordinal, reduction in enumerate((1, 2, 4), 1):
            self.cast_skill(tb.YUNTAI, 6300 + ordinal, seconds=.9)
            self.assertEqual(self.a.dungeon_state()['boss']['hp'], hp)
            self.assertEqual(self.b.call(lambda: self.b.c.dungeon.cooldowns[tb.HUIFENG]), deadline - reduction)
            self.assertEqual(self.b.dungeon_state()['powers'][9], (int(ordinal == 3), 5))
        receipts = self.a.dungeon_state()['context']['casts']
        shared = [r for r in receipts if r.startswith('shared:phase:16105001:')]
        self.assertEqual(len(shared), 3)
        raw = request(tb.YUNTAI, 6303, actor, actor=self.b.e.actor, direction=3.141592653589793)
        self.record(self.b, self.b.dispatch(raw))
        self.flush(3)
        self.assertEqual(self.a.dungeon_state()['context']['casts'], receipts)
        self.assertEqual(self.b.dungeon_state()['powers'][9], (1, 5))

    def test_shared_floor_target_save_failure_defers_then_retries_one_reward(self):
        self.ready_floor()
        deadline = self.b.call(lambda: self.b.c.dungeon.cooldowns[tb.HUIFENG])
        self.prepare_skill_hit(tb.YUNTAI, 6310)
        job = self.a.call(lambda: self.a.c.shared_npc.encounter.combat_active)
        quotes = job['payload']['quotes']
        self.assertTrue(quotes)
        self.assertTrue(all(q['damage_plan']['damage'] == 0 and any(h['hit'] for h in q['damage_plan']['hits']) for q in quotes))
        before = self.a.dungeon_state()
        with patch.object(self.a.store, '_commit', side_effect=OSError('共享云台受方保存失败')) as write:
            self.record(self.a, self.a.pump())
            write.assert_called_once()
        self.assertEqual(self.a.call(lambda: self.a.c.shared_npc.encounter.combat_active['status']), 'prepared')
        self.assertEqual(self.a.dungeon_state()['file'], before['file'])
        self.assertEqual(self.b.call(lambda: self.b.c.dungeon.cooldowns[tb.HUIFENG]), deadline)
        self.flush(5)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'], before['boss']['hp'])
        self.assertEqual(self.b.call(lambda: self.b.c.dungeon.cooldowns[tb.HUIFENG]), deadline - 1)
        receipts = copy.deepcopy(self.a.dungeon_state()['context']['casts'])
        self.flush(3)
        self.assertEqual(self.a.dungeon_state()['context']['casts'], receipts)
        self.assertIsNone(self.a.call(lambda: self.a.c.shared_npc.encounter.combat_active))

    def test_shared_feiyan_final_dingli_follows_ordinary_hit_after_store_retry(self):
        from native_dungeon_packets import build_unit_powers
        from skill_cast_routines import PREPARE, START
        from static.skill_semantics.test_taibai_feiyan_timing import feiyan_routines

        actor = self.ready_floor()
        source = self.b
        source.call(lambda: source.effect.powers.update({9: (1, 5)}))
        flow = 6313
        raw = request(tb.FEIYAN, flow, actor, actor=source.e.actor, direction=3.141592653589793)
        reply = self.record(source, source.dispatch(raw))
        self.assertEqual(feiyan_routines(reply, source.e.actor, flow), [START|PREPARE])
        self.assertTrue(source.call(lambda: source.c.shared_npc.combat.pending is not None))
        self.flush(5)
        prefix = f'shared:phase:{tb.FEIYAN}:{flow}:'
        state = self.a.dungeon_state()
        self.assertEqual(len([r for r in state['context']['casts'] if r.startswith(prefix)]), 1)
        phase_at = source.call(lambda: source.e.pending['next_at'])
        before = tuple(state['boss']['dingli'])
        offsets = {o: len(self.sent[o.e.actor]) for o in (self.a, self.b)}
        commit = self.a.store._commit
        attempts = []

        def save(draft):
            job = self.a.c.shared_npc.encounter.combat_active
            if job is not None and job['status'] == 'target_committing' and job['payload']['receipt'].startswith(prefix):
                quote, = job['payload']['quotes']
                primary = tuple(quote['damage_plan']['new_dingli'])
                (target, final), = job['payload']['dingli_effects']
                self.assertEqual(target, actor)
                self.assertEqual(final, (primary[0] - 12, primary[1]))
                self.assertEqual(tuple(self.a.c.dungeon.boss['dingli']), before)
                current = (primary, final, self.a.store.path.read_bytes())
                attempts.append(current)
                if len(attempts) == 1:
                    raise OSError('共享飞燕末击保存暂缓')
            return commit(draft)

        with patch.object(self.a.store, '_commit', side_effect=save):
            self.advance(phase_at - self.now + .001)
            self.flush(6)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0], attempts[1])
        final = attempts[1][1]
        after = self.a.dungeon_state()
        self.assertEqual(tuple(after['boss']['dingli']), final)
        receipts = [r for r in after['context']['casts'] if r.startswith(prefix)]
        self.assertEqual(len(set(receipts)), 2)
        self.assertEqual(len(receipts), 2)
        self.assertEqual(source.dungeon_state()['powers'][9], (0, 5))
        packet = build_unit_powers(actor, dingli=final)
        for owner, offset in offsets.items():
            self.assertEqual(self.sent[owner.e.actor][offset:].count(packet), 1)
        self.record(source, source.dispatch(raw))
        self.advance(.3)
        self.flush(3)
        self.assertEqual(self.a.dungeon_state()['context']['casts'], after['context']['casts'])
        self.assertEqual(tuple(self.a.dungeon_state()['boss']['dingli']), final)

    def prepare_canglong_control(self,flow,*,floor=True):
        actor=self.ready_floor()
        def break_dingli():
            r=self.a.c.dungeon
            r.boss['dingli']=(0,100000)
            if not floor:
                r.boss['row']=dict(r.boss['row'])
                del r.boss['row']['hp_floor']
            r.shared_npc.publish()
        self.a.call(break_dingli)
        self.flush(2)
        raw=self.prepare_skill_hit(tb.CANGLONG,flow)
        job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
        self.assertTrue(any(h['hit'] for q in job['payload']['quotes'] for h in q['damage_plan']['hits']))
        return actor,raw,job

    def test_shared_canglong_control_starts_at_receiver_store(self):
        from native_career_motion_owner import _events
        actor,raw,job=self.prepare_canglong_control(6340)
        commit=self.a.store._commit
        committed=[]
        offsets={owner:len(self.sent[owner.role['actor_id']]) for owner in (self.a,self.b)}
        def slow(state):
            commit(state)
            if job['status']=='target_committing':
                self.now+=1.25
                committed.append(self.now)
        with patch.object(self.a.store,'_commit',side_effect=slow):
            self.record(self.a,self.a.pump())
        installed_at,=committed
        source_scope=self.b.call(lambda:(self.b.c.npcs.scene,self.b.e.actor,self.b.c.npcs.map_id))
        self.assertIsNone(self.b.call(lambda:self.b.terrain.player_sample(*source_scope)))
        self.flush(4)
        self.assertEqual(job['status'],'settled')
        after=self.a.dungeon_state()
        node=after['boss']
        self.assertAlmostEqual(node['career_airborne_until'],installed_at+.9)
        self.assertAlmostEqual(node['shangshan_suppression'][str(self.b.e.actor)],installed_at+1)
        self.assertTrue(self.b.call(lambda:self.b.e.controlled(actor)))
        def forward_packets():
            packets=self.sent[self.b.role['actor_id']][offsets[self.b]:]
            return [p for p in packets if shared.op(p)==0x15f and int.from_bytes(p[16:24],'big')==self.b.e.actor
                and p[32]==0 and any(event[0]==31 for event in _events(p))]
        forward,=forward_packets()
        movement,=[event for event in _events(forward) if event[0]==31]
        self.assertEqual(movement[4],2)
        start,end=[tuple(int.from_bytes(movement[5+10*i+j:8+10*i+j],'big') for j in (0,3))
            for i in range(movement[4])]
        self.assertEqual((end[0]-start[0],end[1]-start[1]),(-1700,0))
        for owner,offset in offsets.items():
            packets=self.sent[owner.role['actor_id']][offset:]
            buff_packets=[(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big')) for p in packets
                if shared.op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor
                and int.from_bytes(p[24:28],'big') in (1004,1005)]
            self.assertCountEqual(buff_packets,[(1004,900),(1005,1000)])
        self.record(self.b,self.b.dispatch(raw))
        self.flush(3)
        self.assertEqual(self.a.dungeon_state()['context']['casts'],after['context']['casts'])
        self.assertEqual(forward_packets(),[forward])
        self.advance(1.01)
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))

    def test_shared_canglong_armor_gained_at_store_resists_both_states(self):
        actor,_,job=self.prepare_canglong_control(6341)
        before=self.a.dungeon_state()['boss']
        commit=self.a.store._commit
        def armored(state):
            commit(state)
            if job['status']=='target_committing':self.a.c.dungeon.boss['superarmor']=True
        offsets={owner:len(self.sent[owner.role['actor_id']]) for owner in (self.a,self.b)}
        with patch.object(self.a.store,'_commit',side_effect=armored):
            self.record(self.a,self.a.pump())
        self.flush(4)
        self.assertEqual(job['status'],'settled')
        after=self.a.dungeon_state()['boss']
        self.assertTrue(after['superarmor'])
        for key in ('career_airborne_until','shangshan_suppression'):
            self.assertEqual(after.get(key),before.get(key))
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))
        for owner,offset in offsets.items():
            packets=self.sent[owner.role['actor_id']][offset:]
            self.assertFalse(any(shared.op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor
                and int.from_bytes(p[24:28],'big') in (1004,1005) for p in packets))

    def test_shared_canglong_moved_caster_finishes_hit_without_issuing_old_path(self):
        from native_dungeon_packets import append_damage_feedback

        self.select_knack(16103300)
        actor,raw,job=self.prepare_canglong_control(6342,floor=False)
        target,source=self.a,self.b
        first_phase=source.call(lambda:source.c.shared_npc.combat.pending['packet'])
        (published,)=job['payload']['quotes']
        damage=published['damage_plan']
        self.assertGreater(damage['damage'],0)
        before=target.dungeon_state()['boss']['hp']
        self.record(source,source.at(source.x+500,source.y,source.layer))
        moved_position=source.call(lambda:tuple(source.c.movement.position))
        offsets={owner:len(self.sent[owner.e.actor]) for owner in (target,source)}
        self.now+=1.25
        self.record(target,target.pump())
        self.assertEqual(job['status'],'committed')
        self.assertEqual(target.dungeon_state()['boss']['hp'],damage['new_hp'])
        self.assertGreater(before[0],damage['new_hp'][0])

        self.flush(4)
        self.assertEqual(job['status'],'settled')
        self.assertIsNone(source.call(lambda:source.c.shared_npc.combat.pending))
        self.assertEqual(source.call(lambda:tuple(source.c.movement.position)),moved_position)
        self.assertTrue(source.call(lambda:source.e.issued[first_phase]['done']))
        self.assertIsNone(source.call(lambda:source.e._career_taibai_return.forward))
        state=source.dungeon_state()['entry']['status']
        self.assertNotEqual(state.get('career_motion_issued',{}).get('flow'),6342)
        self.assertFalse(any(row['flow']==6342 for row in state.get('career_motion_owned',{}).values()))
        committed=source.dungeon_state()['entry']['career_semantics']['1']['statuses']
        self.assertEqual(committed['canglong_fenglei']['range_add_cm'],500)
        self.assertEqual(committed['canglong_yuluo']['damage_multiplier'],1.5)
        packet=append_damage_feedback(first_phase,[(actor,damage['damage'],damage['new_hp'][0],
                                                    int(any(h['critical'] for h in damage['hits'])))])
        self.assertEqual(self.sent[source.e.actor][offsets[source]:].count(packet),1)
        for owner,offset in offsets.items():
            controls=[int.from_bytes(p[24:28],'big') for p in self.sent[owner.e.actor][offset:]
                      if shared.op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor
                      and int.from_bytes(p[24:28],'big') in (1004,1005)]
            self.assertCountEqual(controls,[1004,1005])

        prior=target.dungeon_state()['context']['casts']
        self.record(source,source.dispatch(raw))
        self.advance(.81)
        self.flush(3)
        self.assertEqual(target.dungeon_state()['context']['casts'],prior)
        self.assertEqual(self.sent[source.e.actor][offsets[source]:].count(packet),1)
        self.cast_skill(tb.FENGLEI,6343)
        self.assertTrue(any('6343' in receipt for receipt in target.dungeon_state()['context']['casts']))

    def test_shared_canglong_pojun_records_return_after_forward_is_installed(self):
        self.select_knack(16103300)
        _,_,job=self.prepare_canglong_control(6344)
        self.assertIsNone(self.b.call(lambda:self.b.e._career_taibai_return.forward))
        self.flush(5)
        self.assertEqual(job['status'],'settled')
        def committed_forward():
            forward=self.b.e._career_taibai_return.forward
            motion=forward.motion
            return (motion.bridge.service.installed[motion.proposal.token],
                    motion.proposal.receipt in self.b.e.state['status']['career_motion_receipts'])
        self.assertEqual(self.b.call(committed_forward),(True,True))

    def test_shared_canglong_floor_contact_grants_wuqu_reduction_and_source_windows(self):
        self.select_knack(16103100)
        actor = self.ready_floor()
        hp = self.a.dungeon_state()['boss']['hp']
        raw = request(tb.CANGLONG, 6320, actor, actor=self.b.e.actor, direction=3.141592653589793)
        self.record(self.b, self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']))
        key = binding(tb.CANGLONG)['cd_id']
        deadline = self.b.call(lambda: self.b.c.dungeon.cooldowns[key])
        self.advance(.5)
        self.flush(5)
        state = self.b.dungeon_state()
        self.assertEqual(self.a.dungeon_state()['boss']['hp'], hp)
        self.assertEqual(self.b.call(lambda: self.b.c.dungeon.cooldowns[key]), deadline - 2)
        statuses = state['entry']['career_semantics']['1']['statuses']
        self.assertEqual(statuses['canglong_fenglei']['range_add_cm'], 500)
        self.assertEqual(statuses['canglong_yuluo']['damage_multiplier'], 1.5)
        self.record(self.b, self.b.dispatch(raw))
        self.flush(3)
        self.assertEqual(self.b.call(lambda: self.b.c.dungeon.cooldowns[key]), deadline - 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
