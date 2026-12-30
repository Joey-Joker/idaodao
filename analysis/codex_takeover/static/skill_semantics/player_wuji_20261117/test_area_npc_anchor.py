"""无迹NPC主目标单体结算，不向附近真人或NPC扩散。"""
import unittest
from static.skill_semantics.player_wuji_20261117.test_area import WujiAreaTests
from static.world_mobs.test_world_mob_runtime import request


class WujiNpcAnchorTests(unittest.TestCase):
    def setUp(self):
        self.a=WujiAreaTests();self.a.setUp();self.addCleanup(self.a.doCleanups);self.x=self.a.x;self.w=self.a.w

    def ready(self,duel=True,*,extra=()):
        x=self.x
        positions=((x.a.x+200,3000),(x.a.x+300,3000))
        self.targets=self.a.spawn(positions,hp=1000000);target=self.targets['1']
        if duel:x.duel()
        x.a.dispatch(request(18105001,1450,target,actor=x.a.e.actor))
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(18105001,1450)]['charged']),x.a.events[-10:])
        for _ in range(15):
            x.ground();x.flush(extra=extra);x.advance(.1,extra=extra)
            if x.a.call(lambda:any(p['root']==18105001 and p.get('done')for p in x.a.e.issued.values())):break
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(18105001,1450)]['charged']))
        x.a.dispatch(request(18102001,1451,target,actor=x.a.e.actor))
        for _ in range(12):
            x.ground();x.flush(extra=extra);x.advance(.1,extra=extra)
            if x.a.call(lambda:x.a.e.state['status']['career_controls'].get(str(target),{}).get('control')=='knockup'):break
        self.assertEqual(x.a.call(lambda:x.a.e.state['status']['career_controls'][str(target)]['control']),'knockup')
        self.assertNotIn('player_knockup',x.b.call(lambda:x.casts.snapshots[x.b.c.player_combat.lease.token].context))
        return target

    def finish_npc(self,*,extra=()):
        x=self.x
        for _ in range(20):
            x.ground();x.flush(extra=extra);x.advance(.1,extra=extra)
            if x.a.call(lambda:any(p['root']==18114001 and p['ordinal']==2 and p.get('done')for p in x.a.e.issued.values())):return
        self.fail(x.a.events[-8:])

    def check_selected_npc(self, target, *, extra=()):
        x=self.x;before=x.a.state();hp={owner.e.actor:owner.state()['hp'] for owner in (x.b,*extra)}
        raw=request(18114001,1452,target,actor=x.a.e.actor);x.a.dispatch(raw)
        self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-8:])
        self.assertEqual(x.a.state()['powers'][9],before['powers'][9])
        self.finish_npc(extra=extra);x.flush(3,extra=extra)
        after=x.a.state()
        self.assertLess(after['mobs']['mobs'][target]['hp'][0],before['mobs']['mobs'][target]['hp'][0])
        for actor in self.targets.values():
            if actor!=target:self.assertEqual(after['mobs']['mobs'][actor]['hp'],before['mobs']['mobs'][actor]['hp'])
        for owner in (x.b,*extra):self.assertEqual(owner.state()['hp'],hp[owner.e.actor])
        self.assertFalse(self.w.jobs())
        hits=[data for name,data in x.a.events if name=='world_mob_hit' and data['spell']==18114001]
        self.assertEqual([hit['actor'] for hit in hits],[target]);self.assertGreater(hits[0]['damage'],0)
        self.assertEqual(after['powers'][9][0],before['powers'][9][0]+10)
        self.assertFalse(x.a.call(lambda:any(grant.root==18114001 for grant in x.service.relations.grants.values())))
        saved=x.a.state()['powers'],x.a.state()['mobs'],[owner.state()['hp'] for owner in (x.b,*extra)]
        x.a.dispatch(raw);x.flush(3,extra=extra)
        self.assertEqual((x.a.state()['powers'],x.a.state()['mobs'],[owner.state()['hp'] for owner in (x.b,*extra)]),saved)
        self.assertFalse(self.w.jobs())

    def test_qisha_npc_primary_hits_only_selected_npc_and_never_authorizes_duel_peer(self):
        target=self.ready();self.check_selected_npc(target)

    def test_public_war_qisha_npc_primary_does_not_authorize_nearby_enemy_player(self):
        self.x.declare_public_war();target=self.ready(duel=False);self.check_selected_npc(target)

    def test_xiaoye_qisha_npc_primary_preserves_nearby_enemy_ally_and_other_npc(self):
        from static.skill_semantics.test_player_combat_dafa import DafaTests
        enemy,ally=extra=DafaTests.xiaoye_enemies(self.w)
        target=self.ready(duel=False,extra=extra);self.check_selected_npc(target,extra=extra)

    def test_grounded_npc_cannot_borrow_nearby_players_actual_knockup(self):
        x=self.x;targets=self.a.spawn(hp=1000000);self.w.ready();target=targets['1']
        before=x.a.state();hp=x.b.state()['hp']
        self.assertIn('player_knockup',x.b.call(lambda:x.casts.snapshots[x.b.c.player_combat.lease.token].context))
        self.assertNotIn(str(target),before['entry']['status'].get('career_controls',{}))
        x.a.dispatch(request(18114001,1452,target,actor=x.a.e.actor));x.flush(2)
        self.assertFalse(x.a.call(lambda:x.a.c.world_mobs.casts.get((18114001,1452),{}).get('charged',False)))
        self.assertFalse(self.w.jobs());after=x.a.state()
        self.assertEqual(after['mobs'],before['mobs']);self.assertEqual(after['powers'][9],before['powers'][9])
        self.assertEqual(after['cooldowns'],before['cooldowns']);self.assertEqual(x.b.state()['hp'],hp)


if __name__=='__main__':unittest.main()
