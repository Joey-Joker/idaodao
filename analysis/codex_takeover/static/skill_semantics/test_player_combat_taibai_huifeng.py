import unittest
from unittest.mock import patch

from native_taibai_mechanics import HUIFENG,FEIYAN
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import request


class HuifengPlayerTests(unittest.TestCase):
    def exercise(self, *, players, monsters=False, fail_last=False, qisha=False, duel=False):
        x=fixture.PlayerCombatSessionTests()
        x.setUp(role_level=200,careers=(1,0))
        self.addCleanup(x.doCleanups)
        knack, group = (36103,16108200) if qisha else (36104,16108300)
        select_knack(x,knack,group)
        extras=[]
        roles=[dict(x.b.role,actor_id=x.b.e.actor+i,name=f'回风敌手{i}') for i in range(1,players)]
        fixture.save_roles(x.f.root/'offline_roles.json',[x.a.role,x.b.role,*roles])
        for i,role in enumerate(roles,1):
            peer=fixture.ConnectionOwner(x,role,x.a.x+100+30*i)
            self.addCleanup(peer.close)
            extras.append(peer)
        if duel:
            x.duel()
        else:
            wall,guilds=x.declare_public_war()
        for i,peer in enumerate(extras,1):
            token=str(i)*64
            peer.call(lambda: setattr(peer.store,'wall_clock',lambda:wall[0]))
            peer.call(lambda:peer.c.social.join_alliance(peer.e.actor,5))
            x.b.call(lambda:x.b.c.social.invite_to_family(peer.e.actor,token))
            peer.call(lambda:peer.c.social.answer_family_invitation(x.b.e.actor,guilds[1],True,token))
        x.flush(3,extra=extras)
        mob_ids=()
        if monsters:
            from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
            area=WujiAreaTests()
            area.x=x
            mob_ids=tuple(area.spawn(((x.a.x+250,3000),(x.a.x+300,3000)),hp=50000).values())
            old_mobs=x.a.state()['mobs']['mobs']
        deadline=x.now+30
        def ready():
            x.a.e.profile['fight'][37]=100000
            x.a.c.player_combat.host.rng.seed(0)
            x.a.c.world_mobs.cooldowns[FEIYAN]=deadline
            x.a.c.fashion_youyu.publish_current()
        x.a.call(ready)
        raw=request(HUIFENG,36141,x.b.e.actor,actor=x.a.e.actor,direction=0.)
        peers=(x.b,*extras)
        before=[p.state()['hp'] for p in peers]
        x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda:x.a.e.last_result.get('accepted')),x.a.call(lambda:x.a.e.last_result))
        def finish():
            for _ in range(24):
                x.advance(.15,extra=extras)
                if x.a.state()['cooldowns'].get(FEIYAN)!=deadline:break
                if not fail_last and all(p.state()['hp'][0]<hp[0] for p,hp in zip(peers,before)):break
            x.flush(7,extra=extras)
        if fail_last:
            with patch.object(peers[-1].store,'_commit',side_effect=OSError('回风受击写盘失败')):
                if qisha:
                    x.advance(.9,extra=extras)
                    x.flush(8,extra=extras)
                    pending,=[j for j in x.service.transfers.jobs.values()
                              if j.request.key.startswith('taibai-huifeng:') and j.request.target.actor==peers[-1].e.actor]
                    self.assertFalse(pending.target_committed)
                    self.assertEqual(x.a.state()['cooldowns'][FEIYAN],deadline)
                    current=x.a.state()['mobs']['mobs']
                    for actor in mob_ids:
                        self.assertLess(current[actor]['hp'][0],old_mobs[actor]['hp'][0])
                    x.advance(pending.request.deadline-x.now+.01,extra=extras)
                    x.flush(10,extra=extras)
                else:finish()
            self.assertEqual(peers[-1].state()['hp'],before[-1])
        else:finish()
        connected={j.request.target.actor for j in x.service.transfers.jobs.values()
                   if j.request.key.startswith('taibai-huifeng:') and j.target_committed and j.ack.value['hit']}
        self.assertEqual(connected,{p.e.actor for p in (peers[:-1] if fail_last else peers)},x.a.events[-4:])
        if qisha:
            jobs=[j for j in x.service.transfers.jobs.values() if j.request.key.startswith('taibai-huifeng:')]
            self.assertEqual(len(jobs),players)
            for job in jobs:
                if job.target_committed:
                    self.assertEqual(job.ack.value['source_modifiers']['damage_factor'],1.)
            expected=deadline-(1 if monsters and not connected else 0)
        else:
            expected=deadline-(min(5,len(connected)) if len(connected)>=2 else 0)
        self.assertEqual(x.a.state()['cooldowns'][FEIYAN],expected)
        if monsters:
            after=x.a.state()['mobs']['mobs']
            for actor in mob_ids:self.assertLess(after[actor]['hp'][0],old_mobs[actor]['hp'][0])
        hp=[p.state()['hp'] for p in peers]
        x.a.dispatch(raw)
        x.flush(4,extra=extras)
        self.assertEqual(x.a.state()['cooldowns'][FEIYAN],expected)
        self.assertEqual([p.state()['hp'] for p in peers],hp)

    def test_two_enemy_players_reduce_feiyan_once(self):
        self.exercise(players=2)

    def test_one_player_and_two_monsters_keep_feiyan_deadline(self):
        self.exercise(players=1,monsters=True)

    def test_second_recipient_expiry_keeps_feiyan_deadline(self):
        self.exercise(players=2,fail_last=True)

    def test_six_players_cap_reduction_at_five_seconds(self):
        self.exercise(players=6)

    def test_qisha_two_players_and_two_npcs_keep_deadline(self):
        self.exercise(players=2,monsters=True,qisha=True)

    def test_qisha_single_player_keeps_deadline_and_ordinary_damage(self):
        self.exercise(players=1,qisha=True)

    def test_qisha_duel_with_two_npcs_keeps_deadline_and_ordinary_player_damage(self):
        self.exercise(players=1,monsters=True,qisha=True,duel=True)

    def test_qisha_only_npcs_hit_after_player_write_expires_reduce_one_second(self):
        self.exercise(players=1,monsters=True,fail_last=True,qisha=True)
