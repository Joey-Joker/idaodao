"""真实临时角色/动作书链上的原生Battle、延迟阶段与提交竞态。"""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_spatial_cast as fixture
import test_fashion_private_scene as private
from literal_skill_books import context_now,commit_context,material
import fashion_speed_skills


class FashionBattleTests(unittest.TestCase):
    sample=fixture.SpatialTests.sample
    learn=private.PrivateFashionTests.learn
    loaded=private.PrivateFashionTests.loaded
    enter=private.PrivateFashionTests.enter

    def start(self,spell=20201198,room=False,*,gender=0):
        fixture.SpatialTests.start(self,spell,gender=gender)
        if room:
            self.c.travel.clock=lambda:self.now
            self.c.white_egret_summons.clock=lambda:self.now
            self.learn(2460110,50);self.enter()

    def cast(self,spell=20201198,flow=1):
        return self.c.handle_request(0x172,fixture.request(spell,flow,actor=self.owner))

    def tick(self,delta=0):
        self.now+=delta
        return self.c.accepted_combat(self.c.active[0].poll_replies())

    def own(self):
        return self.e.state['buffs'].get(str(self.owner),{})if self.e.state else{}

    def assert_no_effects(self,out):
        self.assertFalse(any(fixture.fixture.op(p)in(0x161,0x162,0xda3,0x187,0x10cf)for p in out))

    def test_public_untargeted_root_uses_native_battle_and_fails_unknown(self):
        for mode in('battle','unknown','peace'):
            with self.subTest(mode=mode):
                self.start();self.sample(battle=mode=='battle',known=mode!='unknown')
                snapshot=self.e.authority('snapshot',dict(spell=20201198,flow=1,target=0))
                self.assertIsNone(snapshot['target'])
                disk=self.store.path.read_bytes();state=copy.deepcopy(self.e.state)
                serial=self.e.serial;rng=self.e.cosmetic_rng.getstate();out=self.cast()
                self.assertEqual(self.e.last_result['accepted'],mode=='peace',self.e.last_result)
                if mode=='peace':self.assertIn('401273',self.own())
                else:
                    self.assertEqual(self.e.state,state);self.assertEqual(self.e.serial,serial)
                    self.assertEqual(self.e.cosmetic_rng.getstate(),rng)
                    self.assertEqual(self.store.path.read_bytes(),disk);self.assert_no_effects(out)

    def test_root_commit_rechecks_latest_sample_outside_frozen_combat_pose(self):
        for room in(False,True):
            for mode in('battle','unknown'):
                with self.subTest(room=room,mode=mode):
                    self.start(room=room);disk=self.store.path.read_bytes();state=copy.deepcopy(self.e.state)
                    serial=self.e.serial;rng=self.e.cosmetic_rng.getstate();authority=self.e.authority
                    def changed(action,proposal):
                        if action=='commit':self.sample(battle=mode=='battle',known=mode!='unknown')
                        return authority(action,proposal)
                    with patch.object(self.e,'authority',side_effect=changed),patch.object(self.store,'_commit',wraps=self.store._commit)as writer:
                        out=self.cast()
                    self.assertFalse(self.e.last_result['accepted'],self.e.last_result)
                    self.assertFalse(writer.called);self.assertEqual(self.store.path.read_bytes(),disk)
                    self.assertEqual(self.e.state,state);self.assertEqual(self.e.serial,serial)
                    self.assertEqual(self.e.cosmetic_rng.getstate(),rng);self.assert_no_effects(out)

    def test_actual_delayed_and_chant_children_read_their_own_current_battle(self):
        for room in(False,True):
            for root in(20201837,20200948):
                for mode in('battle','unknown'):
                    with self.subTest(room=room,root=root,mode=mode):
                        self.start(root,room);self.cast(root)
                        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                        self.tick();self.assertIsNotNone(self.e.pending)
                        due=self.e.pending['next_at'];self.now=max(self.now,due)+.001
                        self.sample(battle=mode=='battle',known=mode!='unknown')
                        out=self.tick();self.assertFalse(self.own());self.assertFalse(self.e.handles(20200949))
                        self.assert_no_effects(out)

    def test_child_commit_race_discards_draft_serial_menu_speed_and_store(self):
        for room in(False,True):
            for root in(20201837,20200948):
                for mode in('battle','unknown'):
                    with self.subTest(room=room,root=root,mode=mode):
                        self.start(root,room);self.cast(root);self.tick()
                        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                        self.now=max(self.now,self.e.pending['next_at'])+.001;self.sample()
                        # 先结算正常轮询，再单独观察实际子阶段的提交边界。
                        ready=self.c.active[0].poll_replies()
                        disk=self.store.path.read_bytes();state=copy.deepcopy(self.e.state)
                        serial=self.e.serial;rng=self.e.cosmetic_rng.getstate();stage=fashion_speed_skills.stage
                        def changed(*args):
                            draft=stage(*args)
                            self.sample(battle=mode=='battle',known=mode!='unknown')
                            return draft
                        with patch.object(fashion_speed_skills,'stage',side_effect=changed)as staged,patch.object(self.store,'_commit',wraps=self.store._commit)as writer:
                            out=self.c.accepted_combat(ready)
                        self.assertTrue(staged.called);self.assertFalse(writer.called)
                        self.assertIsNone(self.e.pending);self.assertEqual(self.e.state,state)
                        self.assertEqual(self.e.serial,serial);self.assertEqual(self.e.cosmetic_rng.getstate(),rng)
                        self.assertEqual(self.store.path.read_bytes(),disk);self.assert_no_effects(out)
                        self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in out))

    def test_same_root_default_does_not_add_a_new_battle_requirement(self):
        self.start();self.cast();self.assertTrue(self.e.last_result['accepted'])
        self.sample(known=False);out=self.tick()
        self.assertIn('401273',self.own())
        self.assertTrue(any(fixture.fixture.op(p)==0x15f for p in out))

    def test_prologue_child_without_original_battle_gate_still_runs(self):
        for mode in('battle','unknown'):
            with self.subTest(mode=mode):
                self.start(20201402);self.cast(20201402);self.tick()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                self.now=self.e.pending['next_at']+.001
                self.sample(battle=mode=='battle',known=mode!='unknown');out=self.tick()
                self.assertIn('401646',self.own());self.assertTrue(self.e.handles(20201405))
                self.assertTrue(any(fixture.fixture.op(p)==0x161 for p in out))

    def test_juling_rest_chants_by_body_then_grants_the_original_exit(self):
        from fashion_juling_rest import ROOT,POSTURE
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add,build_buff_remove
        from static.world_mobs.world_mob_packets import accepted_identity

        leave=20200814
        for gender,spell,hold,fashions,buff in (
            (0,20200944,0,[],401047),
            (1,20200945,.7,[4710],401043),
            (2,20200946,.7,[4709,4710,4711,4712,4713],401048),
        ):
            with self.subTest(gender=gender):
                fixture.SpatialTests.start(self,ROOT,gender=gender)
                profile=dict(self.c.profile,_literal_fashion_equipped=fashions)
                self.c.profile=profile
                self.e.update_profile(profile)
                self.assertFalse(self.e.handles(leave))
                self.cast(ROOT)
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                opened=self.tick()
                self.assertTrue(any(fixture.fixture.op(p)==0x15f and int.from_bytes(p[12:16],'big')==spell
                                    and accepted_identity(p)['routine']==3 for p in opened))
                self.assertFalse(self.own())
                self.assertAlmostEqual(self.e.pending['next_at'],self.now+hold)
                if hold:
                    self.assert_no_effects(self.tick(hold-.001))
                    self.assertFalse(self.e.handles(leave))
                    self.now+=.002;self.sample()
                settled=self.tick()
                pose=self.own()[str(buff)]
                self.assertEqual((pose['source'],pose['literal_book_source'],pose['literal_book_anchor']),
                                 (self.owner,POSTURE,ROOT))
                self.assertIn(build_buff_add(self.owner,buff,self.owner,pose['serial'],0,
                                            statuses=((59,1),),run_forever=True),settled)
                self.assertIn(build_skill_change(leave,forget=False,source_type=1),settled)
                self.assertTrue(self.e.handles(leave))
                self.now+=1.01;self.sample()
                closed=self.cast(leave,2)+self.tick()
                self.assertIn(build_buff_remove(self.owner,buff,pose['serial']),closed)
                self.assertIn(build_skill_change(leave,forget=True,source_type=1),closed)
                self.assertFalse(self.e.handles(leave))

    def test_juling_rest_uses_the_original_terminal_gate_in_the_private_room(self):
        import fashion_juling_rest as juling
        from fashion_skill_protocol import build_skill_change

        self.start(juling.ROOT,room=True)
        self.cast(juling.ROOT)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.tick()
        self.e.add_buff(self.e.state,self.owner,1012,4000,[])
        with patch.object(juling,'settle',wraps=juling.settle)as settle:
            blocked=self.tick()
        settle.assert_called_once()
        self.assertNotIn('401047',self.own())
        self.assertFalse(self.e.handles(20200814))
        self.assert_no_effects(blocked)
        self.now+=10.01;self.sample();self.tick()
        self.cast(juling.ROOT,2);self.tick()
        out=self.tick()
        self.assertIn('401047',self.own())
        self.assertIn(build_skill_change(20200814,forget=False,source_type=1),out)

    def test_moon_rest_uses_the_original_inclusive_sign_in_ranges(self):
        from fashion_moon_rest import ROOT

        self.start(ROOT)
        criteria = [frame['conditions'] for frame in self.e.row(ROOT)['functions']['LogicFunc']['frames']]
        for index, (first, last) in enumerate(((1,14),(15,40),(41,80),(81,120),(121,300),
                                             (301,500),(501,800),(801,1100),(1101,1500),(1501,10000))):
            for total in (first, last):
                with self.subTest(total=total):
                    context = dict(literal_book_root=ROOT, moon_rest_sign_in_total=total)
                    self.assertEqual([i for i, cells in enumerate(criteria) if self.e.condition(cells, {}, context)], [index])
        for total in (0,10001):
            context = dict(literal_book_root=ROOT, moon_rest_sign_in_total=total)
            self.assertFalse(any(self.e.condition(cells, {}, context) for cells in criteria))

    def test_moon_rest_learning_activation_and_release_in_both_scopes(self):
        from fashion_moon_rest import ROOT, POSE, PHASES
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove

        leave = 20200814
        for room, total, phase in ((False,1,PHASES[0]),(True,1501,PHASES[-1])):
            with self.subTest(room=room):
                self.start(ROOT,room=room)
                progress = copy.deepcopy(self.store.state)
                progress.welfare.update(total=total, series=1, cycle=1)
                self.store._commit(progress)
                self.assertFalse(self.e.handles(leave))
                scope = self.e.authority('snapshot',dict(spell=ROOT,flow=1,target=0))['scope']
                self.e.scope, self.e.state = scope, self.e.fresh_state(scope)
                self.e.add_buff(self.e.state,self.owner,int(PHASES[1]),0,[],lifetime='cosmetic-scene')
                self.e.add_buff(self.e.state,self.owner,1012,500,[])
                self.cast(ROOT)
                self.assertFalse(self.e.last_result['accepted'],self.e.last_result)
                self.tick(.501);self.sample()
                out = self.cast(ROOT,2)+self.tick()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                pose, moon = self.own()[POSE], self.own()[phase]
                self.assertEqual(moon['moon_rest_pose_serial'],pose['serial'])
                self.assertIn(build_buff_add(self.owner,int(phase),self.owner,moon['serial'],0,run_forever=True),out)
                self.assertIn(build_buff_add(self.owner,int(POSE),self.owner,pose['serial'],0,
                                             statuses=((59,1),),run_forever=True),out)
                self.assertIn(build_skill_change(leave,forget=False,source_type=1),out)
                self.assertTrue(self.e.handles(leave))
                self.tick(1.01);self.sample()
                self.cast(ROOT,3)
                self.assertFalse(self.e.last_result['accepted'],self.e.last_result)
                self.assertEqual(self.own()[phase],moon)
                released = self.cast(leave,4)+self.tick()
                self.assertIn(build_buff_remove(self.owner,int(POSE),pose['serial']),released)
                self.assertIn(build_buff_remove(self.owner,int(phase),moon['serial']),released)
                self.assertIn(build_skill_change(leave,forget=True,source_type=1),released)
                self.assertEqual(set(self.own()),{PHASES[1]})
                self.assertFalse(self.e.handles(leave))

    def test_moon_rest_sign_in_changes_discard_the_old_cast_draft(self):
        from fashion_moon_rest import ROOT

        for room in (False,True):
            with self.subTest(room=room):
                self.start(ROOT,room=room)
                progress = copy.deepcopy(self.store.state)
                progress.welfare['total'] = 14
                self.store._commit(progress)
                before, serial = copy.deepcopy(self.e.state), self.e.serial
                authority = self.e.authority
                def changed(action, proposal):
                    if action=='commit':
                        next_day = copy.deepcopy(self.store.state)
                        next_day.welfare['total'] = 15
                        self.store._commit(next_day)
                    return authority(action,proposal)
                with patch.object(self.e,'authority',side_effect=changed):
                    self.assert_no_effects(self.cast(ROOT))
                self.assertFalse(self.e.last_result['accepted'],self.e.last_result)
                self.assertEqual(self.e.state,before)
                self.assertEqual(self.e.serial,serial)
                self.assertEqual(self.store.state.welfare['total'],15)
                self.cast(ROOT,2);self.tick()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                self.assertEqual(set(self.own()),{'402189','402225'})

    def test_knight_panel_toggles_its_original_menu_marker(self):
        from fashion_knights import CALLS,PANEL
        from native_buff_protocol import build_buff_add,build_buff_remove

        self.start(PANEL)
        self.assertTrue(CALLS.issubset(self.c.profile['_literal_book_skills']))
        opened=self.cast(PANEL)+self.tick()
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        marker=self.own()['402416']
        self.assertIn(build_buff_add(self.owner,402416,self.owner,marker['serial'],0,run_forever=True),opened)
        self.tick(1.01);self.sample()
        closed=self.cast(PANEL,2)+self.tick()
        self.assertIn(build_buff_remove(self.owner,402416,marker['serial']),closed)
        self.assertNotIn('402416',self.own())

    def test_red_bean_rest_tree_follows_the_original_body_and_owned_pose(self):
        import math
        import struct
        from cooldown_protocol import CooldownRow, decode_cooldown
        from fashion_red_bean_rest import BIRTH, LEAVE, POSE, ROOT, TREE
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add, build_buff_remove
        from npc_protocol import build_npc_leave
        from static.world_mobs.world_mob_packets import accepted_identity

        for gender, room in ((0,False),(1,True),(2,False)):
            with self.subTest(gender=gender,room=room):
                self.start(ROOT,room=room,gender=gender)
                manager = self.c.fashion_summons
                manager.clock = lambda:self.now
                self.sample(battle=gender!=1,known=gender!=1)
                self.assertFalse(self.e.handles(LEAVE))
                packets = self.cast(ROOT)
                if gender==2:
                    self.assertEqual(packets,[])
                    query = next(v['payload'] for v in reversed(self.sent) if v['type']=='npc_height_query')
                    self.assertEqual(query['points'],[dict(key='tree',x=9950,y=20000,layer=0)])
                    ground = dict(query['points'][0],ok=True,wire_z=1515,physical_z=3030,z_factor=2)
                    self.assertTrue(self.terrain.receive(dict(query,kind='npc_height_result',points=[ground])))
                    packets = manager.poll()
                group = manager.groups[ROOT]
                tree, = group['actors']
                pose = self.own()[str(POSE)]
                spawn, = [p[12:] for p in packets if fixture.fixture.op(p)==0x58d]
                self.assertEqual(struct.unpack_from('>iiiB',spawn,0x19),
                                 (9950,20000,1515,0) if gender==2 else (10000,20000,1500,0))
                self.assertEqual(struct.unpack_from('>Q',spawn,0x2e)[0],tree)
                name_delta = struct.unpack_from('>I',spawn,0x36)[0]-7
                template, heading = struct.unpack_from('>if',spawn,0x41+name_delta)
                self.assertEqual(template,TREE)
                self.assertAlmostEqual(heading,1.5*math.pi if gender==2 else 0.,places=5)
                self.assertTrue(any(fixture.fixture.op(p)==0x15f and accepted_identity(p)['routine']==0x101
                                    for p in packets))
                self.assertIn(build_buff_add(tree,BIRTH,self.owner,1,0,run_forever=True),packets)
                self.assertIn(build_buff_add(self.owner,POSE,self.owner,pose['serial'],0,
                                             statuses=((59,1),),run_forever=True),packets)
                self.assertIn(build_skill_change(LEAVE,forget=False,source_type=1),packets)
                cooldowns = [row for p in packets if fixture.fixture.op(p)==0x4269 for row in decode_cooldown(p)[1]]
                self.assertIn(CooldownRow(1,ROOT,10000,10000),cooldowns)
                self.assertIn(CooldownRow(0,0,1000,1000),cooldowns)
                self.assertTrue(self.e.handles(LEAVE))
                self.assertEqual(self.cast(ROOT),[])
                self.assertIn(0x17d,map(fixture.fixture.op,self.cast(ROOT,2)))
                self.now += 30
                self.sample()
                self.assertEqual(manager.poll(),[])
                self.assertIn(0x17d,map(fixture.fixture.op,self.cast(ROOT,3)))
                released = self.cast(LEAVE,4)+self.tick()
                for expected in (build_buff_remove(self.owner,POSE,pose['serial']),
                                 build_buff_remove(tree,BIRTH,1),build_npc_leave(tree),
                                 build_skill_change(LEAVE,forget=True,source_type=1)):
                    self.assertIn(expected,released)
                self.assertFalse(self.e.handles(LEAVE))
                self.assertNotIn(ROOT,manager.groups)
                self.assertEqual(manager.poll(),[])

    def test_red_bean_rest_rejects_mount_stale_ground_and_failed_store_commit(self):
        from fashion_red_bean_rest import LEAVE, POSE, ROOT

        self.start(ROOT,gender=2)
        manager = self.c.fashion_summons
        manager.clock = lambda:self.now
        scope = manager._scope()
        self.e.scope, self.e.state = scope, self.e.fresh_state(scope)
        self.e.add_buff(self.e.state,self.owner,1012,500,[])
        self.assertIn(0x17d,map(fixture.fixture.op,self.cast(ROOT)))
        self.assertIsNone(manager.pending)
        self.now += .501
        self.sample()
        self.tick()
        serial = self.e.serial
        for flow, moved in ((2,True),(3,False),(4,False)):
            self.assertEqual(self.cast(ROOT,flow),[])
            query = next(v['payload'] for v in reversed(self.sent) if v['type']=='npc_height_query')
            height = dict(query['points'][0],ok=True,wire_z=1500,physical_z=3000,z_factor=2)
            self.assertTrue(self.terrain.receive(dict(query,kind='npc_height_result',points=[height])))
            if moved:
                self.sample(x=10020)
                rejected = manager.poll()
                self.sample()
            elif flow==3:
                with patch.object(self.store,'_commit',side_effect=OSError('red bean store write failed')):
                    rejected = manager.poll()
            else:
                self.assertTrue(any(fixture.fixture.op(p)==0x58d for p in manager.poll()))
                break
            self.assertIn(0x17d,map(fixture.fixture.op,rejected))
            self.assert_no_effects(rejected)
            self.assertNotIn(ROOT,manager.groups)
            self.assertEqual(self.e.serial,serial)
            self.assertFalse(self.e.handles(LEAVE))
            self.assertFalse(manager.cooldowns)
        self.assertIn(str(POSE),self.own())
        self.assertTrue(self.e.handles(LEAVE))
        injured = copy.deepcopy(self.store.state)
        injured.powers[0] = (0,injured.powers[0][1])
        self.store._commit(injured)
        removed = manager.poll()
        self.assertTrue(any(fixture.fixture.op(p)==0x597 for p in removed))
        self.assertNotIn(str(POSE),self.own())
        self.assertFalse(self.e.handles(LEAVE))

    def test_original_timed_formations_bind_the_effects_to_their_committed_spawn(self):
        import fashion_spirit_formation as spirit
        from native_buff_protocol import build_buff_add,build_buff_remove
        from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
        from static.world_mobs.world_mob_packets import accepted_identity

        for root,chant,hold,fashions,ids in (
            (spirit.JULING,20200942,.7,[4711],{401037,401040}),
            (spirit.FULING,20201308,0,[1986,2002,2003,2049,2050],{401402}),
        ):
            with self.subTest(root=root):
                fixture.SpatialTests.start(self,root,gender=1)
                manager=self.c.fashion_summons
                manager.clock=lambda:self.now
                profile=dict(self.c.profile,_literal_fashion_equipped=fashions)
                self.c.profile=profile;self.e.update_profile(profile)
                self.cast(root)
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                opened=self.tick()
                self.assertTrue(any(fixture.fixture.op(p)==0x15f and int.from_bytes(p[12:16],'big')==chant
                                    and accepted_identity(p)['routine']==3 for p in opened))
                self.assertEqual(manager.groups,{})
                self.assertAlmostEqual(self.e.pending['next_at'],self.now+hold)
                if hold:
                    self.tick(hold-.001)
                    self.assertEqual(manager.groups,{})
                    self.now+=.002;self.sample()
                phase=self.c.active[0].poll_replies()
                out=self.c.accepted_combat(phase)
                group=manager.groups[root]
                actor,=group['actors']
                self.assertIn(build_npc_spawn(NpcSpawn(actor,spirit.NPC,10000,20000,1500,layer=0,
                    name='聚五灵法阵',direction=0.,level=90,hp=(1000,1000),camp=14,nature=3,lord_rid=self.owner)),out)
                self.assertEqual(set(map(int,group['tag_effects'])),ids)
                self.assertFalse(self.own())
                for bid in ids:
                    tag=group['tag_effects'][str(bid)]
                    self.assertEqual(tag['source'],self.owner)
                    self.assertIn(build_buff_add(actor,bid,self.owner,tag['serial'],0,run_forever=True),out)
                self.assertEqual(self.c.accepted_combat(phase),[])
                self.assertEqual(group['until'],self.now+30)
                self.now+=29.999
                self.assertEqual(manager.poll(),[])
                self.now+=.002
                expired=manager.poll()
                for bid in ids:
                    self.assertIn(build_buff_remove(actor,bid,group['tag_effects'][str(bid)]['serial']),expired)
                self.assertIn(build_npc_leave(actor),expired)
                self.assertNotIn(root,manager.groups)

    def test_fuling_rest_releases_the_owners_tag_in_the_actual_private_room(self):
        import fashion_juling_rest as juling
        import fashion_spirit_formation as spirit
        from fashion_skill_protocol import build_skill_change
        from native_buff_protocol import build_buff_add,build_buff_remove
        from npc_protocol import build_npc_leave

        self.start(spirit.REST,room=True)
        self.learn(2020033,60)
        manager=self.c.fashion_summons
        manager.clock=lambda:self.now
        profile=dict(self.c.profile,_literal_fashion_equipped=[1986])
        self.c.profile=profile;self.e.update_profile(profile)
        self.cast(spirit.REST)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.tick()
        self.assertEqual(manager.groups,{})
        out=self.tick()
        group=manager.groups[spirit.REST]
        actor,=group['actors']
        self.assertEqual(group['scope'],self.e.scope)
        self.assertIn(build_buff_add(actor,spirit.REST_MARKER,actor,1,0,run_forever=True),out)
        self.assertEqual(set(map(int,group['tag_effects'])),{401403,401408,401456})
        for row in group['tag_effects'].values():
            self.assertIn(build_buff_add(actor,row['id'],self.owner,row['serial'],0,
                        statuses=((59,1),),run_forever=True),out)
        self.assertFalse(self.own())
        self.assertIn(build_skill_change(spirit.LEAVE,forget=False,source_type=1),out)
        wrong=fixture.request(spirit.LEAVE,2,actor=self.owner+1)
        self.assertEqual(manager.handle(0x172,wrong),[])
        self.assertIs(manager.groups[spirit.REST],group)
        self.now+=31;self.sample()
        self.assertEqual(manager.poll(),[])
        self.cast(juling.ROOT,3);self.tick();self.tick()
        self.assertTrue(self.e.handles(spirit.LEAVE))
        self.now+=1.01;self.sample()
        own_exit=self.cast(spirit.LEAVE,4)+self.tick()
        self.assertNotIn(build_skill_change(spirit.LEAVE,forget=True,source_type=1),own_exit)
        self.assertFalse(self.e.handles(spirit.LEAVE))
        self.assertIs(manager.groups[spirit.REST],group)
        left=self.cast(spirit.LEAVE,5)
        for row in group['tag_effects'].values():
            self.assertIn(build_buff_remove(actor,row['id'],row['serial']),left)
        self.assertIn(build_buff_remove(actor,spirit.REST_MARKER,1),left)
        self.assertIn(build_npc_leave(actor),left)
        self.assertIn(build_skill_change(spirit.LEAVE,forget=True,source_type=1),left)
        self.assertNotIn(spirit.REST,manager.groups)

    def test_formation_recast_retires_only_after_the_actual_phase_commits(self):
        import fashion_spirit_formation as spirit
        import native_entry_world
        from npc_protocol import build_npc_leave

        root=spirit.FULING
        self.start(root)
        manager=self.c.fashion_summons
        manager.clock=lambda:self.now
        self.cast(root);self.tick();self.tick()
        original=manager.groups[root]
        actor,=original['actors']
        self.now+=10.01;self.sample()
        self.cast(root,2);self.tick()
        phase,=self.c.active[0].poll_replies()
        before=copy.deepcopy(self.e.state)
        serials=(manager.serial,self.e.serial)
        with patch.object(self.store,'_commit',side_effect=OSError('injected formation phase write failure')):
            with self.assertRaises(OSError):native_entry_world._accept(self.c.world_mobs,phase)
        self.assertIs(manager.groups[root],original)
        self.assertEqual(self.e.state,before)
        self.assertEqual((manager.serial,self.e.serial),serials)
        replaced=self.c.accepted_combat([phase])
        self.assertIn(build_npc_leave(actor),replaced)
        self.assertNotEqual(manager.groups[root]['actors'],(actor,))
        self.assertEqual(self.c.accepted_combat([phase]),[])

        current=manager.groups[root]
        self.now+=10.01;self.sample()
        self.cast(root,3);self.tick()
        self.sample(battle=True)
        result=self.tick()
        self.assert_no_effects(result)
        self.assertFalse(any(fixture.fixture.op(p)==0x58d for p in result))
        self.assertIs(manager.groups[root],current)

    def test_nonbattle_row_and_noncosmetic_commit_keep_original_context(self):
        context=dict(battle=True,scope=('career','map','scene','room'))
        self.assertIs(context_now(material()['rows'][20201403],context),context)
        self.assertIs(commit_context(None,dict(spell=17100001),context),context)


if __name__=='__main__':unittest.main()
