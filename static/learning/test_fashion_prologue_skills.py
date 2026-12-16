"""原序章动作书、两阶段Entry、原性别时间与临时子技能完整链。"""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_spatial_cast as fixture
import test_fashion_private_scene as private
from fashion_prologue_skills import ROOT,CHILD,STOP
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_remove
from native_career_speed_owner import decode as speed


class PrologueTests(unittest.TestCase):
    sample=fixture.SpatialTests.sample
    learn=private.PrivateFashionTests.learn
    loaded=private.PrivateFashionTests.loaded
    enter=private.PrivateFashionTests.enter

    def start(self,gender=0):
        fixture.SpatialTests.start(self,ROOT,gender=gender)

    def cast(self,spell=ROOT,flow=1):
        return self.c.handle_request(0x172,fixture.request(spell,flow,actor=self.owner,selected=(2<<48)|12345))

    def tick(self,delta=0):
        self.now+=delta;self.sample()
        return self.c.accepted_combat(self.c.active[0].poll_replies())

    def own(self):return self.e.state.get('buffs',{}).get(str(self.owner),{})if self.e.state else{}

    def defaults(self,packets):
        return [int.from_bytes(p[12:16],'big')for p in packets if fixture.fixture.op(p)==0x15f and struct.unpack_from('>H',p,35)[0]==0x101]

    def speeds(self,packets):
        return [speed(p)for p in packets if len(p)==32 and fixture.fixture.op(p)==0xda3 and p[22]==11]

    def pose(self):
        self.cast();self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.tick();delay=self.e.pending['plan']['prologue_cast_delay_ms'];out=self.tick(delay/1000)
        self.assertIn('401646',self.own());self.assertTrue(self.e.handles(STOP));return out

    def test_three_sexes_root_default_precedes_original_delayed_child_and_permissions(self):
        for gender,delay,marker,sound in((0,18140,32460,28140),(1,19320,33640,29320),(2,18140,32460,28140)):
            with self.subTest(gender=gender):
                self.start(gender);profile=copy.deepcopy(self.c.profile);out=self.cast()
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                self.assertNotIn(CHILD,self.c.profile['_literal_book_skills']);self.assertFalse(self.e.handles(CHILD));self.assertFalse(self.e.handles(STOP))
                self.assertEqual([s['skill']for s in self.e.pending['plan']['stages']],[ROOT,CHILD])
                self.assertNotIn('literal_cast_delay_ms',self.e.pending['plan'])
                self.assertEqual(self.own()['401645']['original_lifetime_literal'],marker)
                self.assertEqual(self.own()['401648']['original_lifetime_literal'],sound)
                self.assertEqual(self.defaults(self.tick()),[ROOT]);self.assertNotIn('401646',self.own())
                self.assertFalse(self.speeds(out));self.assertEqual(self.defaults(self.tick(delay/1000-.001)),[])
                out=self.tick(.001);self.assertEqual(self.defaults(out),[CHILD]);self.assertIn('401646',self.own())
                self.assertTrue(self.e.handles(CHILD));self.assertTrue(self.e.handles(STOP))
                self.assertIn(build_skill_change(CHILD,forget=False,source_type=1),out)
                self.assertIn(build_skill_change(STOP,forget=False,source_type=1),out)
                self.assertEqual((self.speeds(out)[-1]['walk'],self.speeds(out)[-1]['back']),(250,50))
                self.assertEqual(self.c.profile,profile)

    def test_source_stop_only_clears_pose_and_preserves_original_other_buff_lifetimes(self):
        self.start();self.pose();row=copy.deepcopy(self.own()['401646']);others={k:copy.deepcopy(self.own()[k])for k in('401645','401648')}
        out=self.cast(STOP,2);self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertIn(build_buff_remove(self.owner,401646,row['serial']),out)
        self.assertFalse(self.e.handles(CHILD));self.assertFalse(self.e.handles(STOP))
        self.assertEqual(self.own()['401645'],others['401645'])
        self.assertNotIn('401648',self.own())
        self.assertIn(build_buff_remove(self.owner,401648,others['401648']['serial']),out)
        self.assertEqual(self.own()['401649']['original_lifetime_literal'],5000)
        self.assertEqual((self.speeds(out)[-1]['walk'],self.speeds(out)[-1]['back']),(500,300))
        self.assertIn(build_skill_change(STOP,forget=True,source_type=1),out)
        self.assertIn(STOP,self.defaults(self.tick()))

    def test_hidden_input_before_grant_and_lost_delayed_marker_never_grant_pose(self):
        self.start();self.assertFalse(self.e.handles(CHILD));self.assertFalse(self.e.handles(STOP))
        for flow,spell in((10,CHILD),(11,STOP)):
            out=self.cast(spell,flow);self.assertFalse(any(fixture.fixture.op(p)==0x161 for p in out))
        self.cast(flow=1);self.tick();self.own().pop('401645')
        out=self.tick(18.14);self.assertNotIn('401646',self.own());self.assertFalse(self.e.handles(STOP))
        self.assertFalse(self.speeds(out))

    def test_cancel_and_scene_clear_retire_delayed_child(self):
        for mode in('cancel','clear'):
            with self.subTest(mode=mode):
                self.start();self.cast();self.tick()
                if mode=='cancel':self.e.cancel('other_accepted_cast')
                else:self.e.clear()
                out=self.tick(20);self.assertNotIn('401646',self.own());self.assertFalse(self.e.handles(STOP))
                self.assertFalse(self.defaults(out));self.assertFalse(self.speeds(out))

    def test_original_battle_known_and_final_commit_recheck(self):
        for mode in('battle','unknown','commit'):
            with self.subTest(mode=mode):
                self.start();disk=self.store.path.read_bytes()
                if mode!='commit':
                    self.sample(battle=mode=='battle',known=mode!='unknown');out=self.cast()
                else:
                    authority=self.e.authority
                    def enter_battle(action,proposal):
                        if action=='commit':self.sample(battle=True)
                        return authority(action,proposal)
                    with patch.object(self.e,'authority',side_effect=enter_battle):out=self.cast()
                self.assertFalse(self.e.last_result['accepted']);self.assertFalse(self.own());self.assertFalse(self.e.handles(STOP))
                self.assertEqual(self.store.path.read_bytes(),disk);self.assertFalse(self.speeds(out))

    def test_delayed_default_store_failure_retries_without_partial_pose_speed_or_permission(self):
        self.start();self.cast();self.tick();self.now+=18.14;self.sample()
        before=copy.deepcopy(self.e.state);serial=self.e.serial;disk=self.store.path.read_bytes()
        with patch.object(self.store,'_commit',side_effect=OSError('prologue child commit unavailable')):
            out=self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertEqual(self.e.state,before);self.assertEqual(self.e.serial,serial);self.assertEqual(self.store.path.read_bytes(),disk)
        self.assertFalse(self.e.handles(STOP));self.assertFalse(self.speeds(out))
        out=self.tick(.251);self.assertIn('401646',self.own());self.assertTrue(self.e.handles(STOP))
        self.assertEqual(len(self.speeds(out)),1);self.assertEqual(self.e.serial,serial+1)
        self.assertFalse(self.speeds(self.tick(.3)))

    def test_replay_does_not_restart_delay_and_active_original_pose_blocks_new_root(self):
        self.start();self.cast();next_at=self.e.pending['next_at'];before=copy.deepcopy(self.e.state)
        self.assertEqual(self.cast(),[]);self.assertEqual(self.e.state,before);self.assertEqual(self.e.pending['next_at'],next_at)
        self.tick();out=self.cast(flow=2);self.assertFalse(self.e.last_result['accepted'])
        self.assertEqual(self.own(),before['buffs'][str(self.owner)])

    def test_same_sequence_and_stop_use_confirmed_private_room_authority(self):
        private.PrivateFashionTests.start(self);self.learn(2020118,56);self.enter()
        inventory=copy.deepcopy(self.store.state.items);wallet=copy.deepcopy(self.store.state.wallets)
        self.pose();self.assertEqual(self.e.scope[3],self.store.state.travel['instance']['id'])
        out=self.cast(STOP,2);self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual((self.speeds(out)[-1]['walk'],self.speeds(out)[-1]['back']),(500,300))
        self.tick();self.assertEqual(self.store.state.items,inventory);self.assertEqual(self.store.state.wallets,wallet)


if __name__=='__main__':unittest.main()
