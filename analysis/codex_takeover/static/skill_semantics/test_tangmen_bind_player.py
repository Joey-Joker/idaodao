"""真实切磋拒绝困百骸七杀，且后续伤害不获得旧受方易伤。"""
import copy
import struct
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request as skill_request
from native_player_combat_skills import TANGMEN_BIND, TANGMEN_XINGYU
from native_player_combat_tangmen_bind import QISHA_LEASES


class TangmenBindPlayerTests(unittest.TestCase):
    def setUp(self):
        self.x = x = session.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(careers=(4, 0), resource9=(100, None))
        a = x.a

        def terrain(message):
            if message['type'] == 'npc_height_query':
                q = message['payload']
                self.assertTrue(a.terrain.receive(dict(kind='npc_height_result',
                    request_id=q['request_id'], scene=q['scene'], actor=q['actor'], map_id=q['map_id'],
                    points=[dict(p, ok=True, wire_z=1500, physical_z=3000, z_factor=2) for p in q['points']])))

        def enable():
            profile = copy.deepcopy(a.c.profile)
            profile['_description_semantics_enabled'] = True
            a.c.sync_shenbing_profile(profile)
            a.terrain.bind(terrain)
            a.c.fashion_youyu.publish_current()

        a.call(enable)
        a.call(a.sample)
        x.flush(2)
        select_knack(x, 42703, 14112200, owner=a)
        for owner in (x.a, x.b):
            owner.call(owner.sample)
            owner.call(owner.c.fashion_youyu.publish_current)
        x.flush(2)
        x.duel()
        self.assertTrue(x.service.relations.duels, x.service.relations.members)

    def bind(self):
        x = self.x
        a, b = x.a, x.b
        self.assertTrue(x.service.relations.duels, x.service.relations.members)
        flow = 8401
        body = (struct.pack('>IIHB', 14110001, 14110001, flow, 2)
                + struct.pack('>4i', 0, b.x, b.y, 1500) + struct.pack('>ffQB', 0., 0., 0, 0))
        cursor=a.call(lambda:len(a.events))
        a.request(0x172, body, flow=flow)
        x.advance(.5)
        x.flush(2)
        events=a.call(lambda:copy.deepcopy(a.events[cursor:]))
        self.assertEqual(len([data for event,data in events if event=='career_entry_accepted'
            and data['spell']==14110001 and data['flow']==flow and data['accepted']]),1,events)
        self.assertTrue(x.service.relations.duels,
            (a.call(lambda:a.e.generation),b.call(lambda:b.e.generation),a.events[-15:],b.events[-15:]))
        flow = 8410
        before = a.state()
        generation, cursor = a.call(lambda: (a.e.generation, len(a.events)))
        a.dispatch(skill_request(TANGMEN_BIND, flow, b.e.actor, actor=a.e.actor, direction=0.))
        x.flush(2)
        events = a.call(lambda: copy.deepcopy(a.events[cursor:]))
        rejected = [data for event, data in events if event == 'player_combat_preflight_rejected'
                    and data['spell'] == TANGMEN_BIND]
        self.assertEqual(rejected, [dict(spell=TANGMEN_BIND, reason='困百骸七杀仅允许非玩家目标')], events)
        self.assertFalse([data for event, data in events
            if event in ('career_entry_accepted', 'career_description_cast_committed')
            and data.get('spell', data.get('root')) == TANGMEN_BIND and data['flow'] == flow], events)
        after = a.state()
        self.assertEqual(a.call(lambda: a.e.generation), generation)
        for key in ('entry', 'powers', 'file'):
            self.assertEqual(after[key], before[key], key)
        x.advance(.5)
        x.flush(4)
        jobs=[job for job in x.service.transfers.jobs.values() if job.request.key.startswith('tangmen-bind:')]
        self.assertEqual(jobs,[],events)
        self.assertFalse((b.state()['entry']or{}).get('status',{}).get(QISHA_LEASES,{}))
        self.assertFalse(b.call(lambda:b.e.controlled(b.e.actor)))

    def test_qisha_rejects_player_before_transfer_and_subsequent_damage_has_no_bonus(self):
        self.bind()
        x = self.x
        a, b = x.a, x.b
        from native_player_combat_damage import quote_attack
        seen=[]
        def observe(skill,caster,target,**kwargs):
            plan=quote_attack(skill,caster,target,**kwargs)
            if caster.actor_id==a.e.actor and target.actor_id==b.e.actor:
                seen.append((kwargs['career_modifiers'].damage_factor,target.hp_damage_multiplier,plan))
            return plan
        before=b.state()['hp']
        cursor=a.call(lambda:len(a.events))
        with patch('native_player_combat_damage.quote_attack',side_effect=observe):
            a.dispatch(skill_request(TANGMEN_XINGYU, 8411, b.e.actor, actor=a.e.actor, direction=0.))
            x.advance(.8)
            x.flush(4)
        events=a.call(lambda:copy.deepcopy(a.events[cursor:]))
        self.assertEqual(len([data for event,data in events if event=='career_entry_accepted'
            and data['spell']==TANGMEN_XINGYU and data['flow']==8411 and data['accepted']]),1,events)
        attack, = [job for job in x.service.transfers.jobs.values() if job.request.key.startswith('player:')]
        self.assertTrue(attack.ack.accepted and attack.ack.value['hit'], attack.ack)
        self.assertTrue(seen)
        self.assertTrue(all(source==1. and target==1. for source,target,_ in seen),
            [(source,target)for source,target,_ in seen])
        self.assertEqual(before[0]-b.state()['hp'][0],sum(plan['damage']for _,_,plan in seen))
