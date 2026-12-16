"""无迹七杀按真实单体结算；临时Store和真实Coordinator。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.player_wuji_20261117.test_main import PlayerWujiTests
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack
from static.world_mobs.test_world_mob_runtime import Catalog
from static.skill_semantics.test_player_combat_weiming_driver import PlayerWeimingDriverTests as Driver


class WujiAreaTests(unittest.TestCase):
    def setUp(self):
        self.w=PlayerWujiTests();self.w.setUp();self.addCleanup(self.w.doCleanups);self.x=self.w.x
        select_knack(self.x,44703,18114200)

    def spawn(self,positions=None,hp=None):
        x=self.x;slot={}
        if positions is None:positions=((x.a.x+200,3000),(x.a.x+300,3000))
        class LocalCatalog(Catalog):
            def map(self,mid):return copy.deepcopy(self.data)if mid==self.data['map_id']else None
        def install():
            w=x.a.c.world_mobs
            if w.xiaoye_scope is not None:
                # 保留两只原枭野首领的编号和属性，以测试地形摆到可审计的距离。
                self.assertEqual(len(w.points),len(positions))
                for number,((key,point),(px,height)) in enumerate(zip(w.points.items(),positions,strict=True),1):
                    slot[key]=str(number)
                    w.points[key]=dict(point,x=px,y=x.a.y)
                    w.heights[key]=dict(physical_z=height,wire_z=height//2)
                return w.poll_replies()
            catalog=LocalCatalog();catalog.data['map_id']=w.map_id
            if hp is not None:
                definition=catalog.data['definitions']['original'];definition['hp']=hp
                definition['attributes']['nMAX_HP']=str(hp)
                definition['original_definition']['attributes']['nMAX_HP']=str(hp)
            original=catalog.data['points'][0]
            catalog.data['points']=[dict(original,point_id=i,x=px,y=x.a.y)for i,(px,z)in enumerate(positions,1)]
            w.catalog=catalog;map_id=w.map_id;w.scene=None
            packets=w.scene_loaded(map_id);packets.extend(w.poll_replies())
            token=w.pending;query=x.a.terrain.waiting[token][1]
            self.assertTrue(x.a.terrain.receive(dict(query,kind='npc_height_result',points=[
                dict(p,ok=True,physical_z=positions[int(p['key'])-1][1],
                     wire_z=int(positions[int(p['key'])-1][1]/2),z_factor=2)for p in query['points']])))
            packets.extend(w.poll_replies());return packets
        for packet in x.a.call(install):x.a.send(packet)
        self.assertEqual(len(x.a.state()['mobs']['mobs']),len(positions))
        return {slot.get(m['point_id'],m['point_id']):a for a,m in x.a.state()['mobs']['mobs'].items()}

    def local(self):
        x=self.x
        for _ in range(20):
            x.ground();x.a.pump()
            pending=x.a.call(lambda:x.a.c.player_combat.wuji_area)
            if pending is not None:
                self.assertFalse(self.w.jobs());self.assertTrue(x.a.call(lambda:x.a.c.player_combat.blocked))
                return pending
            x.now+=.1
            for owner in(x.a,x.b):owner.call(owner.sample)
        self.fail(x.a.events[-8:])

    def check_selected_player(self, *, extra=(), flow=1340):
        x=self.x
        until=x.a.call(lambda:x.a.c.world_mobs.casts[(18105001,1101)]['created']+1.2)
        x.advance(max(0.,until-x.now),extra=extra)
        floating=x.b.call(lambda:x.casts.snapshots[x.b.c.player_combat.lease.token].context)
        self.assertIn('player_knockup',floating)
        hp={owner.e.actor:owner.state()['hp'] for owner in (x.b,*extra)}
        npcs=copy.deepcopy(x.a.state()['mobs']['mobs'])
        yin=x.a.state()['powers'][9][0]
        raw=self.w.cast(flow)
        self.assertEqual(x.a.state()['powers'][9][0],yin)
        for _ in range(16):
            x.ground();x.flush(2,extra=extra);x.advance(.1,extra=extra)
            jobs=self.w.jobs()
            if jobs and all(job.status=='settled' for job in jobs):break
        x.flush(3,extra=extra)
        jobs=self.w.jobs()
        self.assertEqual(len(jobs),1,x.a.events[-10:])
        job,=jobs
        self.assertEqual(job.request.target.actor,x.b.e.actor)
        self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'],job.ack)
        plan=job.ack.value['plan']
        self.assertEqual(plan['skill_id'],18115201);self.assertEqual(len(plan['hits']),1)
        self.assertGreater(plan['damage'],0)
        self.assertEqual(hp[x.b.e.actor][0]-x.b.state()['hp'][0],plan['damage'])
        for owner in extra:self.assertEqual(owner.state()['hp'],hp[owner.e.actor])
        self.assertEqual(x.a.state()['mobs']['mobs'],npcs)
        self.assertEqual(x.a.state()['powers'][9][0],yin+10)
        facts=job.request.payload['source']['facts']
        self.assertEqual((facts['root'],facts['phase'],facts['ordinal']),(18114001,18115201,2))
        self.assertEqual(facts['player_wuji_admission']['target'],x.b.e.actor)
        self.assertEqual(facts['player_wuji_admission']['reason'],'knockup')
        self.assertNotIn('wuji_area_anchor',facts);self.assertNotIn('wuji_area_receipt',facts)
        self.assertEqual(x.a.call(lambda:[phase['skill'] for phase in x.a.e.issued.values() if phase['root']==18114001 and phase['kind']=='default']),[18115101,18115201])
        self.assertFalse([data for name,data in x.a.events if name=='world_mob_hit' and data['spell']==18114001])
        saved=x.a.state()['powers'],x.a.state()['mobs'],[owner.state()['hp'] for owner in (x.b,*extra)]
        x.a.dispatch(raw);x.flush(3,extra=extra)
        self.assertEqual(self.w.jobs(),jobs)
        self.assertEqual((x.a.state()['powers'],x.a.state()['mobs'],[owner.state()['hp'] for owner in (x.b,*extra)]),saved)
        return job

    def rejected(self, flow):
        from static.skill_semantics.player_wuji_20261117.test_boundaries import WujiBoundaries
        x=self.x;hp=x.b.state()['hp'];mobs=x.a.state()['mobs'];cooldowns=x.a.state()['cooldowns']
        WujiBoundaries.rejected(self,flow)
        self.assertEqual(x.b.state()['hp'],hp);self.assertEqual(x.a.state()['mobs'],mobs)
        self.assertEqual(x.a.state()['cooldowns'],cooldowns)

    def test_qisha_selected_airborne_player_hits_only_that_player_and_returns_ten_yin_once(self):
        self.spawn();self.w.ready();self.check_selected_player()

    def test_public_war_qisha_preserves_nearby_enemy_ally_and_npcs(self):
        from static.skill_semantics.test_player_combat_guixuan import GuixuanPublicWarTests
        x=self.x;self.wall,guilds=x.declare_public_war();self.roles=[x.a.role,x.b.role]
        enemy=GuixuanPublicWarTests.member(self,x.b.e.actor+1,x.b,guilds[1],160)
        ally=GuixuanPublicWarTests.member(self,x.b.e.actor+2,x.a,guilds[0],120)
        extra=enemy,ally
        x.flush(4,extra=extra);self.spawn(hp=1000000)
        x.cast(1101);self.assertTrue(x.settle(1101).ack.accepted)
        self.w.d.driver(target=0);self.assertTrue(self.w.d.finish().ack.accepted)
        x.advance(.01,extra=extra)
        for owner in extra:
            self.assertNotIn('player_knockup',owner.call(lambda owner=owner:x.casts.snapshots[owner.c.player_combat.lease.token].context))
        self.check_selected_player(extra=extra)

    def test_xiaoye_qisha_preserves_nearby_enemy_ally_and_npcs_and_scores_only_selected_player(self):
        from static.skill_semantics.test_player_combat_dafa import DafaTests
        x=self.x;enemy,ally=extra=DafaTests.xiaoye_enemies(self.w)
        self.spawn();x.cast(1101);self.assertTrue(x.settle(1101).ack.accepted)
        self.w.d.driver(target=0);self.assertTrue(self.w.d.finish().ack.accepted)
        x.advance(.01,extra=extra)
        for owner in extra:
            self.assertNotIn('player_knockup',owner.call(lambda owner=owner:x.casts.snapshots[owner.c.player_combat.lease.token].context))
        rank=x.a.call(lambda:x.a.c.social.xiaoye_final_rank().factions[0].total)
        job=self.check_selected_player(extra=extra)
        self.assertEqual(x.a.call(lambda:x.a.c.social.xiaoye_final_rank().factions[0].total),rank+job.ack.value['plan']['damage'])

    def test_qisha_retains_original_root_and_hit_distance_height_selection(self):
        x=self.x
        original=x.a.call(lambda:[copy.deepcopy(x.a.e.rows[sid]['selection']) for sid in (18114001,18115201)])
        current=x.a.call(lambda:[x.a.e.row(sid)['selection'] for sid in (18114001,18115201)])
        self.assertEqual(current,original)
        self.assertEqual(current[0]['distanceMax'],1000);self.assertEqual(current[0]['range'],0)

    def test_qisha_grounded_selected_player_rejected_before_payment(self):
        self.spawn();self.x.duel();self.rejected(1341)

    def test_qisha_selected_player_at_1001cm_rejected_before_payment(self):
        x=self.x;self.w.ready();x.b.x=x.a.x+1001
        x.b.call(x.b.sample);x.flush(2);self.rejected(1342)

    def test_qisha_selected_player_outside_original_vertical_distance_rejected_before_payment(self):
        x=self.x;self.w.ready();x.b.call(lambda:x.b.sample(height=1001))
        x.b.call(lambda:x.b.c.fashion_youyu.publish_current())
        self.assertIn('player_knockup',x.b.call(lambda:x.casts.snapshots[x.b.c.player_combat.lease.token].context))
        self.rejected(1343)

    def test_qisha_receiver_store_failure_has_no_early_yin_and_retries_one_single_target_hit(self):
        x=self.x;self.spawn();self.w.ready();yin=x.a.state()['powers'][9][0]
        npcs=copy.deepcopy(x.a.state()['mobs']);raw=self.w.cast(1344)
        for _ in range(20):
            x.ground();x.a.pump()
            if self.w.jobs():break
            x.now+=.1
            for owner in (x.a,x.b):owner.call(owner.sample)
        self.assertEqual(len(self.w.jobs()),1,x.a.events[-10:]);job,=self.w.jobs()
        self.assertEqual(job.request.target.actor,x.b.e.actor)
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        target=x.b.state()
        with patch.object(x.b.store,'_commit',side_effect=OSError('单体无迹受方Store失败')):
            Driver.player_poll(x,x.b)
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        self.assertEqual(x.b.state()['file'],target['file']);self.assertEqual(x.b.state()['hp'],target['hp'])
        self.assertEqual(x.a.state()['powers'][9][0],yin);self.assertEqual(x.a.state()['mobs'],npcs)
        x.now+=.26
        for owner in (x.a,x.b):owner.call(owner.sample)
        Driver.player_poll(x,x.b)
        self.assertTrue(job.target_committed);self.assertEqual(x.a.state()['powers'][9][0],yin)
        Driver.player_poll(x,x.a)
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted and job.ack.value['hit'],job.ack)
        self.assertEqual(target['hp'][0]-x.b.state()['hp'][0],job.ack.value['plan']['damage'])
        self.assertGreater(job.ack.value['plan']['damage'],0)
        self.assertEqual(x.a.state()['powers'][9][0],yin+10);self.assertEqual(x.a.state()['mobs'],npcs)
        saved=x.a.state()['powers'],x.a.state()['mobs'],x.b.state()['hp'],x.b.state()['file']
        Driver.player_poll(x,x.b);Driver.player_poll(x,x.a);x.a.dispatch(raw);x.flush(3)
        self.assertEqual((x.a.state()['powers'],x.a.state()['mobs'],x.b.state()['hp'],x.b.state()['file']),saved)
        self.assertEqual(self.w.jobs(),[job])


if __name__=='__main__':unittest.main()
