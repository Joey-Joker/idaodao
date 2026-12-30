"""Recorded1105013->1105002 through normal handlers and temporary Stores."""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,json,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
from native_jump_cleanup import can_cleanup,producer_qualified,STATUS_KEY
from native_jump import jump_rows
from skill_child_visuals import build_base_branch_visuals
from skill_protocol import decode_cast_request

BASE=json.loads((CORE/'static/movement/jump_mount_regression_20261102_jump_baseline.json').read_bytes())
REQUESTS={int.from_bytes(bytes.fromhex(r['hex'])[32:36],'big'):bytes.fromhex(r['hex'])for r in BASE['events']if r['kind']=='request'and r.get('mid')==0x172}

def frame(spell,actor,flow):
    raw=bytearray(REQUESTS[spell]);raw[16:24]=actor.to_bytes(8,'big');raw[36:38]=flow.to_bytes(2,'big');return bytes(raw)

class NativeJumpCleanupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self,career=5):
        c=audit.RouteCase(decorate_profile(self.profiles[career]));self.addCleanup(c.close);return c
    def send(self,c,spell,flow):
        raw=frame(spell,c.skills.actor,flow);pre=c.r.preflight(0x172,raw)
        return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw)or[])
    def context(self,c):return c.skills.entry_skills.authority('snapshot',dict(spell=1105002,flow=2,target=0,observe_only=True))
    def test_exact_recorded_pair_clears_owned_run_with_same_legacy_ack_and_no_second_path_or_cost(self):
        c=self.case();e=c.skills.entry_skills;profile=copy.deepcopy(c.profile);hp=c.r.boss['hp'];before=c.store.state.powers[1]
        start=self.send(c,1105013,1);old_ack=next(p for p in start if int.from_bytes(p[4:8],'big')==0x15f)
        res=dict(c.profile['resources'],rows=[*c.profile['resources']['rows'],*jump_rows()]);direction=decode_cast_request(frame(1105013,e.actor,1))['caster_direction']
        expected=build_base_branch_visuals(1105013,e.actor,1,res,branches=c.profile['branches'],caster_direction=direction)[0]
        self.assertEqual(old_ack,expected);self.assertTrue(can_cleanup(e,self.context(c)));self.assertTrue(e.members(e.state,e.actor,'Group',11015,c.clock()))
        self.assertNotIn(1105002,c.profile['skills']);self.assertNotIn(1105002,c.profile.get('script_casts',()))
        after_start=copy.deepcopy(c.store.state.powers);end=self.send(c,1105002,2)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertFalse(e.members(e.state,e.actor,'Group',11015,c.clock()))
        self.assertFalse(can_cleanup(e,self.context(c)));self.assertNotIn(STATUS_KEY,e.state['status']);self.assertIsNone(e.pending)
        self.assertEqual(c.store.state.powers,after_start);self.assertEqual(c.store.state.powers[1],(before[0]-10,before[1]));self.assertEqual(c.r.boss['hp'],hp)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in end));self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17d for p in end))
        visual=[p for p in end if int.from_bytes(p[4:8],'big')==0x15f];self.assertEqual(len(visual),1);self.assertEqual(visual[0][37],1)
        self.assertEqual(struct.unpack_from('>HH',visual[0],33),(2,0x101));self.assertIsNone(e.authorize(old_ack))
        disk=c.store.path.read_bytes();self.assertEqual(self.send(c,1105002,2),[]);self.assertEqual(self.send(c,1105013,1),[]);self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.profile,profile)
    def test_all_careers_require_real_producer_and_never_learn_the_control_leaf(self):
        for career in self.profiles:
            c=self.case(career);e=c.skills.entry_skills
            self.assertTrue(producer_qualified(c.profile));self.assertFalse(can_cleanup(e,self.context(c)))
            self.send(c,1105013,1);self.assertTrue(can_cleanup(e,self.context(c)))
            self.send(c,1105002,2);self.assertTrue(e.last_result['accepted']);self.assertFalse(e.members(e.state,e.actor,'Group',11015,c.clock()))
            self.assertNotIn(1105002,c.profile['skills'])
    def test_no_producer_scope_death_or_replaced_serial_cannot_authorize_cleanup(self):
        c=self.case();e=c.skills.entry_skills;disk=c.store.path.read_bytes();self.send(c,1105002,2)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
        self.send(c,1105013,1);context=self.context(c);self.assertTrue(can_cleanup(e,context))
        for changed in(dict(context,scope=(e.actor,999,42,0)),dict(context,powers={0:(0,1)}),dict(context,source_sequence=99)):
            self.assertFalse(can_cleanup(e,changed))
        state=copy.deepcopy(e.state);e.state['buffs'][str(e.actor)]['11028']['serial']+=1;self.assertFalse(can_cleanup(e,context));e.state=state
        p=copy.deepcopy(c.profile);p['_offline_learning']['intrinsic_ids']=[s for s in p['_offline_learning']['intrinsic_ids']if s!=1105001]
        self.assertFalse(producer_qualified(p))
    def test_malformed_requests_do_not_cancel_existing_jump_token_or_clear_its_run_state(self):
        c=self.case();e=c.skills.entry_skills;start=self.send(c,1105013,1);ack=next(p for p in start if int.from_bytes(p[4:8],'big')==0x15f)
        state=copy.deepcopy(e.state);disk=c.store.path.read_bytes();raw=frame(1105002,e.actor,2)
        for off,data in((16,(e.actor+1).to_bytes(8,'big')),(28,(1).to_bytes(4,'big')),(39,b'\x34'),(40,struct.pack('>f',float('nan')))):
            changed=bytearray(raw);changed[off:off+len(data)]=data
            self.assertEqual(c.skills.handle_request(0x172,bytes(changed)),[])
            self.assertEqual(e.state,state);self.assertEqual(c.store.path.read_bytes(),disk);self.assertIsNotNone(e.authorize(ack))
    def test_failed_private_cleanup_cost_commit_keeps_original_run_and_can_retry_same_flow(self):
        c=self.case();e=c.skills.entry_skills;self.send(c,1105013,1);state=copy.deepcopy(e.state);disk=c.store.path.read_bytes()
        with patch.object(c.r,'_commit',side_effect=OSError('isolated cleanup proposal write failure')):out=self.send(c,1105002,2)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.state,state);self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x162,0x15f)for p in out));self.assertTrue(can_cleanup(e,self.context(c)))
        self.send(c,1105002,2);self.assertTrue(e.last_result['accepted']);self.assertFalse(e.members(e.state,e.actor,'Group',11015,c.clock()))
    def test_missing_fresh_position_does_not_clear_run_or_consume_flow(self):
        c=self.case();e=c.skills.entry_skills;self.send(c,1105013,1);state=copy.deepcopy(e.state);disk=c.store.path.read_bytes()
        c.f.terrain.have_sample=False;self.send(c,1105002,2)
        self.assertEqual(e.state,state);self.assertEqual(c.store.path.read_bytes(),disk);self.assertNotIn((1105002,2),e.seen)
        c.f.terrain.have_sample=True;self.send(c,1105002,2)
        self.assertTrue(e.last_result['accepted']);self.assertFalse(e.members(e.state,e.actor,'Group',11015,c.clock()))
    def test_public_world_uses_same_producer_ledger_and_never_spawns_a_second_path(self):
        from static.world_mobs import test_world_mob_runtime as world
        from native_gameplay import Skills
        from native_item_effects import ItemEffects
        from native_movement_state import MovementState
        from native_entry_world import authority
        world.RuntimeTests.setUpClass();f=world.RuntimeTests();f.setUp();self.addCleanup(f.doCleanups)
        f.c.npcs.scene='a'*32;f.rt.scene_loaded(10011);f.spawn()
        p=decorate_profile(f.profile);f.c.profile=p
        p['_description_semantics_enabled']=True
        from native_roles import Roles
        from native_career_speed_owner import decode as decode_speed
        f.c.role=dict(actor_id=world.ACTOR,career=p['id'])
        f.c.roles=Roles(CORE/'player_speed_candidate.dat',Path(f.tmp.name)/'roles.json',f.rt.emit,lambda *a:None,lambda *a:True,lambda *a:[])
        powers={i:(v,v)for i,v in enumerate(p['powers'])if v>0 or i in(0,1,4)};powers.update(f.store.state.powers)
        effect=ItemEffects(world.ACTOR,powers,clock=f.clock);f.effect=effect;f.c.active[1].bag.effect_handler=effect
        skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,profile=p,actor=world.ACTOR,clock=f.clock,movement=MovementState(world.ACTOR,f.terrain.pos))
        skills.skillbar.root=Path(f.tmp.name);skills.skillbar.path=Path(f.tmp.name)/'isolated.skillbar.json';skills.bind_power_effect(effect);f.c.active[0]=skills
        skills.entry_skills.bind_authority(lambda action,proposal:authority(f.rt,action,proposal))
        c=NS(skills=skills,r=f.rt,store=f.store,clock=f.clock);e=skills.entry_skills;before=f.store.state.powers[1]
        start=self.send(c,1105013,1);self.assertTrue(can_cleanup(e,self.context(c)));mob_hp={k:v['hp']for k,v in f.rt.state['mobs'].items()}
        out=self.send(c,1105002,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.members(e.state,e.actor,'Group',11015,f.clock()));self.assertEqual(f.store.state.powers[1],(before[0]-10,before[1]))
        self.assertEqual({k:v['hp']for k,v in f.rt.state['mobs'].items()},mob_hp)
        for packets,expected in ((start,1000),(out,500)):
            speeds=[decode_speed(p) for p in packets if len(p)==32 and int.from_bytes(p[4:8],'big')==0xda3 and p[22]==11]
            self.assertEqual([(p['walk'],p['back']) for p in speeds],[(expected,300)])
        visual=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f];self.assertEqual(len(visual),1);self.assertEqual(visual[0][37],1)

if __name__=='__main__':unittest.main()
