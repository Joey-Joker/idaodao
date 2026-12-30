"""真实动作书、原六种姿态和临时还原；离线随机不影响战斗随机源。"""
from pathlib import Path
import copy,random,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_spatial_cast as fixture
from fashion_peach_skills import ROOT,STOP,BUFFS
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add,build_buff_remove
from native_career_speed_owner import decode as speed
from native_growth_profile import compose_profile
from native_purchase_store import PurchaseStore
from literal_skill_books import entry_resources,material


class PeachTests(unittest.TestCase):
    sample=fixture.SpatialTests.sample

    @classmethod
    def setUpClass(cls):
        cls.seeds={}
        for seed in range(2000):cls.seeds.setdefault(random.Random(seed).randint(0,60),seed)
        assert len(cls.seeds)==61

    def start(self,value=0):
        fixture.SpatialTests.start(self,ROOT)
        self.e.cosmetic_rng.seed(self.seeds[value]);self.before_rng=self.e.cosmetic_rng.getstate()
        self.baseline=speed(next(p for p in self.c.roles.scene_packets if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11))

    def request(self,spell=ROOT,flow=1,selected=0):
        return self.c.handle_request(0x172,fixture.request(spell,flow,actor=self.owner,selected=selected))

    def own(self):
        return {int(k):v for k,v in self.e.state.get('buffs',{}).get(str(self.owner),{}).items()if int(k)in BUFFS}

    def speeds(self,packets):
        return [speed(p)for p in packets if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11]

    def test_six_original_shapes_have_one_speed_status_and_source_exit(self):
        for value,bid in((0,401655),(11,401656),(21,401657),(31,401658),(41,401659),(60,401660)):
            with self.subTest(value=value):
                self.start(value);profile=copy.deepcopy(self.c.profile);combat=self.c.world_mobs.rng.getstate()
                out=self.request(selected=(2<<48)|12345)
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                self.assertEqual(set(self.own()),{bid});row=self.own()[bid]
                self.assertEqual(row['original_lifetime_literal'],0);self.assertEqual(row['until'],float('inf'))
                add=next(p for p in out if fixture.fixture.op(p)==0x161 and int.from_bytes(p[24:28],'big')==bid)
                self.assertEqual((add[40],int.from_bytes(add[41:45],'big'),add[47],add[48:52]),(1,0,1,b'\x01\x36\x00\x01'))
                self.assertIn(build_skill_change(STOP,forget=False,source_type=1),out);self.assertTrue(self.e.handles(STOP))
                self.assertEqual((self.speeds(out)[-1]['walk'],self.speeds(out)[-1]['back']),
                    (max(0,self.baseline['walk']-150),max(0,self.baseline['back']-150)))
                out=self.request(STOP,2,selected=(2<<48)|12345)
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result);self.assertFalse(self.own())
                self.assertIn(build_buff_remove(self.owner,bid,row['serial']),out)
                self.assertIn(build_skill_change(STOP,forget=True,source_type=1),out);self.assertFalse(self.e.handles(STOP))
                self.assertEqual(self.speeds(out)[-1]['walk'],self.baseline['walk'])
                self.assertEqual(self.speeds(out)[-1]['back'],self.baseline['back'])
                self.assertEqual(self.c.profile,profile);self.assertEqual(self.c.world_mobs.rng.getstate(),combat)
                self.assertNotIn(STOP,self.c.profile.get('_literal_book_skills',()))

    def test_boundary_runs_both_source_frames_then_local_same_group_replaces(self):
        for value in (10,20,30,40,50):
            with self.subTest(value=value):
                self.start(value);out=self.request();self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                first=401654+value//10
                adds=[p for p in out if fixture.fixture.op(p)==0x161 and int.from_bytes(p[24:28],'big')in BUFFS]
                self.assertEqual([int.from_bytes(p[24:28],'big')for p in adds],[first,first+1])
                serial=int.from_bytes(adds[0][36:40],'big');remove=build_buff_remove(self.owner,first,serial)
                self.assertIn(remove,out);self.assertLess(out.index(adds[0]),out.index(remove));self.assertLess(out.index(remove),out.index(adds[1]))
                self.assertEqual(set(self.own()),{first+1});self.assertEqual(self.speeds(out)[-1]['walk'],max(0,self.baseline['walk']-150))

    def test_failed_authority_commit_preserves_random_state_and_same_flow_retry(self):
        self.start(20);before=copy.deepcopy(self.e.state);disk=self.store.path.read_bytes();authority=self.e.authority
        def fail_commit(action,proposal):
            if action=='commit':raise OSError('injected Entry commit failure')
            return authority(action,proposal)
        with patch.object(self.e,'authority',side_effect=fail_commit):out=self.request()
        self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.e.state,before)
        self.assertEqual(self.e.cosmetic_rng.getstate(),self.before_rng);self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertFalse(any(fixture.fixture.op(p)in (0x161,0x162,0xda3)for p in out))
        out=self.request();self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        adds=[p for p in out if fixture.fixture.op(p)==0x161 and int.from_bytes(p[24:28],'big')in BUFFS]
        self.assertEqual([int.from_bytes(p[24:28],'big')for p in adds],[401656,401657])
        expected=random.Random(0);expected.setstate(self.before_rng);self.assertEqual(expected.randint(0,60),20)
        self.assertEqual(self.e.cosmetic_rng.getstate(),expected.getstate())

    def test_one_draw_per_accepted_request_not_per_range_or_native_phase(self):
        self.start(30);expected=random.Random(0);expected.setstate(self.before_rng);self.assertEqual(expected.randint(0,60),30)
        out=self.request();self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(self.e.cosmetic_rng.getstate(),expected.getstate());after=self.e.cosmetic_rng.getstate()
        self.assertEqual(self.request(),[]);self.assertEqual(self.e.cosmetic_rng.getstate(),after)
        self.c.accepted_combat(self.c.active[0].poll_replies());self.assertEqual(self.e.cosmetic_rng.getstate(),after)
        self.assertEqual(set(self.own()),{401658})

    def test_repeated_root_and_original_battle_or_unknown_never_consume_random(self):
        for mode in('battle','unknown','pose'):
            with self.subTest(mode=mode):
                self.start(0)
                if mode=='pose':self.request()
                else:self.sample(battle=mode=='battle',known=mode!='unknown')
                before=self.e.cosmetic_rng.getstate();out=self.request(flow=2)
                self.assertFalse(self.e.last_result['accepted']);self.assertEqual(self.e.cosmetic_rng.getstate(),before)
                self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in out))

    def test_restore_forgets_temporary_permission_and_reload_keeps_only_real_learning(self):
        self.start(60);self.request();self.request(STOP,2)
        loaded=PurchaseStore(self.store.path,self.owner,self.mall.catalog.policies)
        profile=compose_profile(self.c.base_profile,loaded.state)
        self.assertIn(ROOT,profile['_literal_book_skills']);self.assertNotIn(STOP,profile['skills'])
        self.assertFalse(self.e.handles(STOP));before=self.e.cosmetic_rng.getstate();out=self.request(STOP,3)
        self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in out));self.assertEqual(self.e.cosmetic_rng.getstate(),before)

    def test_scene_clear_removes_shape_permission_and_restores_speed(self):
        self.start(60);self.request();bid,row=next(iter(self.own().items()));out=self.e.clear()
        self.assertIn(build_buff_remove(self.owner,bid,row['serial']),out)
        self.assertIn(build_skill_change(STOP,forget=True,source_type=1),out)
        self.assertEqual(self.speeds(out)[-1]['walk'],self.baseline['walk']);self.assertFalse(self.e.handles(STOP))

    def test_card_roots_remain_outside_local_peach_interpreter(self):
        data=material();profile=dict(id=5,_literal_book_skills=data['books'][2020116]['learns'])
        resources=entry_resources(profile)
        for spell in profile['_literal_book_skills']:
            self.assertIn(spell,resources['entries'])
            self.assertFalse(resources['rows'][spell].get('literal_random_source'))

    def test_final_commit_does_not_reuse_frozen_combat_battle_sample(self):
        for known in(True,False):
            with self.subTest(known=known):
                self.start(20);authority=self.e.authority;disk=self.store.path.read_bytes()
                def changed_at_commit(action,proposal):
                    if action=='commit':self.sample(battle=known,known=known)
                    return authority(action,proposal)
                with patch.object(self.e,'authority',side_effect=changed_at_commit):out=self.request()
                self.assertFalse(self.e.last_result['accepted']);self.assertIsNone(self.e.state)
                self.assertEqual(self.e.cosmetic_rng.getstate(),self.before_rng);self.assertEqual(self.store.path.read_bytes(),disk)
                self.assertFalse(any(fixture.fixture.op(p)in(0x161,0x162,0xda3)for p in out))


class MengPoseTests(unittest.TestCase):
    start=fixture.SpatialTests.start
    sample=fixture.SpatialTests.sample
    request=PeachTests.request

    def cast_pose(self,spell,flow,value,leaf):
        self.now+=1.01;self.sample()
        seed=next(n for n in range(1000) if random.Random(n).randint(0,99)==value)
        self.e.cosmetic_rng.seed(seed)
        expected=random.Random(seed);expected.randint(0,99)
        combat=self.c.world_mobs.rng.getstate()
        before=self.e.state and self.e.state['buffs'].get(str(self.owner),{})
        ack=self.request(spell,flow,selected=(2<<48)|12345)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(self.e.cosmetic_rng.getstate(),expected.getstate())
        self.assertEqual(self.request(spell,flow,selected=(2<<48)|12345),[])
        self.assertEqual(self.e.cosmetic_rng.getstate(),expected.getstate())
        out=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertEqual([int.from_bytes(p[12:16],'big')for p in out if fixture.fixture.op(p)==0x15f],[leaf])
        bid=401676+leaf-20201428
        active=self.e.state['buffs'][str(self.owner)]
        self.assertEqual(set(active),{str(bid)})
        current=active[str(bid)]
        self.assertEqual((current['literal_book_source'],current['literal_book_anchor']), (leaf,spell))
        self.assertEqual(current['until'],self.now+60)
        self.assertIn(build_buff_add(self.owner,bid,self.owner,current['serial'],60000),out)
        for old in (before or {}).values():
            self.assertIn(build_buff_remove(self.owner,old['id'],old['serial']),ack)
        self.assertEqual(self.c.world_mobs.rng.getstate(),combat)
        return current

    def test_both_learned_pose_roots_choose_a_different_pose_and_switch_families(self):
        first,second=20201411,20201412
        self.start(first,additional_spells=(second,))
        self.sample(battle=True)
        before=self.e.cosmetic_rng.getstate()
        denied=self.request(first,1)
        self.assertIn(0x17d,map(fixture.fixture.op,denied))
        self.assertEqual(self.e.cosmetic_rng.getstate(),before)
        sequence=(
            (first,0,20201428),(first,26,20201429),(first,51,20201430),
            (first,76,20201431),(first,0,20201432),(first,0,20201428),
            (second,0,20201433),(second,0,20201434),(second,26,20201435),
            (second,51,20201436),(second,76,20201437),(second,76,20201433),
            (first,81,20201432),
        )
        for flow,(spell,value,leaf) in enumerate(sequence,2):
            with self.subTest(spell=spell,draw=value,leaf=leaf):
                current=self.cast_pose(spell,flow,value,leaf)
                self.assertEqual(self.c.world_mobs.cooldowns[spell],self.now+1)
        self.now+=60.01
        out=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertIn(build_buff_remove(self.owner,current['id'],current['serial']),out)
        self.assertFalse(self.e.state['buffs'].get(str(self.owner)))

    def test_all_twelve_learned_random_actions_can_be_cast_directly(self):
        self.start(20201411,additional_spells=(20201412,))
        for flow,(spell,leaf) in enumerate((
            (20201415,20201428),(20201416,20201432),(20201417,20201432),(20201418,20201432),
            (20201419,20201432),(20201421,20201428),(20201422,20201433),(20201423,20201434),
            (20201424,20201433),(20201425,20201434),(20201426,20201434),(20201427,20201434),
        ),1):
            with self.subTest(spell=spell):self.cast_pose(spell,flow,0,leaf)

    def test_failed_family_switch_preserves_previous_pose_and_random_state(self):
        self.start(20201411,additional_spells=(20201412,))
        self.cast_pose(20201411,1,0,20201428)
        self.now+=1.01;self.sample()
        state=copy.deepcopy(self.e.state)
        rng=self.e.cosmetic_rng.getstate()
        authority=self.e.authority
        def fail_commit(action,proposal):
            if action=='commit':raise OSError('injected Entry commit failure')
            return authority(action,proposal)
        with patch.object(self.e,'authority',side_effect=fail_commit):
            denied=self.request(20201412,2)
        self.assertIn(0x17d,map(fixture.fixture.op,denied))
        self.assertNotIn(0x162,map(fixture.fixture.op,denied))
        self.assertEqual(self.e.state,state)
        self.assertEqual(self.e.cosmetic_rng.getstate(),rng)
        self.cast_pose(20201412,2,0,20201433)


class AnimalFormTests(unittest.TestCase):
    sample=fixture.SpatialTests.sample
    speeds=PeachTests.speeds

    def test_each_wolf_and_sheep_form_uses_its_own_cancel_and_restores_speed(self):
        seeds={}
        for seed in range(1000):
            seeds.setdefault(random.Random(seed).randint(0,99),seed)
        for root,stop,first in ((20201372,20201380,401584),(20201373,20201381,401587)):
            with self.subTest(spell=root):
                fixture.SpatialTests.start(self,root)
                self.assertTrue(self.e.handles(root))
                self.assertFalse(self.e.handles(stop))
                baseline=speed(next(p for p in self.c.roles.scene_packets
                                    if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11))
                combat=self.c.world_mobs.rng.getstate()
                rng=self.e.cosmetic_rng.getstate()
                self.sample(battle=True)
                blocked=self.c.handle_request(0x172,fixture.request(root,19,actor=self.owner))
                self.assertIn(0x17d,map(fixture.fixture.op,blocked))
                self.assertEqual(self.e.cosmetic_rng.getstate(),rng)
                own_buffs=range(first,first+3)
                for index,(draw,offset) in enumerate(((0,0),(33,0),(34,1),(66,1),(67,2),(99,2))):
                    with self.subTest(draw=draw):
                        flow=20+3*index
                        self.e.cosmetic_rng.seed(seeds[draw])
                        expected=random.Random(seeds[draw]);expected.randint(0,99)
                        self.sample()
                        out=self.c.handle_request(0x172,fixture.request(root,flow,actor=self.owner,selected=(2<<48)|12345))
                        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                        own=self.e.state['buffs'][str(self.owner)]
                        bid=first+offset;row=own[str(bid)]
                        self.assertEqual(set(own)&set(map(str,own_buffs)),{str(bid)})
                        self.assertEqual(row['source'],self.owner)
                        self.assertIn(build_buff_add(self.owner,bid,self.owner,row['serial'],0,
                            statuses=((54,1),),run_forever=True),out)
                        self.assertIn(build_skill_change(stop,forget=False,source_type=1),out)
                        current=self.speeds(out)[-1]
                        self.assertEqual((current['walk'],current['back']),
                            (max(0,baseline['walk']-150),max(0,baseline['back']-150)))
                        self.assertEqual(self.e.cosmetic_rng.getstate(),expected.getstate())
                        self.assertTrue(self.e.handles(stop))
                        self.assertFalse(self.e.handles(20201381 if stop==20201380 else 20201380))
                        cancel=fixture.request(stop,flow+1,actor=self.owner)
                        if index==0:
                            self.now+=10
                            self.sample()
                            repeated=self.c.handle_request(0x172,fixture.request(root,flow+2,actor=self.owner))
                            self.assertIn(0x17d,map(fixture.fixture.op,repeated))
                            self.assertEqual(self.e.last_result['reason'],'original_cosmetic_SkillOutFunc_blocked')
                            self.assertEqual(self.e.cosmetic_rng.getstate(),expected.getstate())
                            before=copy.deepcopy(self.e.state);authority=self.e.authority

                            def fail_commit(action,proposal):
                                if action=='commit':raise OSError('animal form cancel commit failed')
                                return authority(action,proposal)

                            with patch.object(self.e,'authority',side_effect=fail_commit):
                                failed=self.c.handle_request(0x172,cancel)
                            self.assertIn(0x17d,map(fixture.fixture.op,failed))
                            self.assertEqual(self.e.state,before)
                            self.assertTrue(self.e.handles(stop))
                        out=self.c.handle_request(0x172,cancel)
                        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                        self.assertIn(build_buff_remove(self.owner,bid,row['serial']),out)
                        self.assertIn(build_skill_change(stop,forget=True,source_type=1),out)
                        self.assertFalse(self.e.handles(stop))
                        restored=self.speeds(out)[-1]
                        self.assertEqual((restored['walk'],restored['back']),(baseline['walk'],baseline['back']))
                        self.assertEqual(self.e.cosmetic_rng.getstate(),expected.getstate())
                        self.assertEqual(self.c.world_mobs.rng.getstate(),combat)
                        self.now+=10


if __name__=='__main__':unittest.main()
