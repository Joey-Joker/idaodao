"""Production self targeting through normal private/public temporary Stores."""
from pathlib import Path
from types import SimpleNamespace as NS
import copy,json,struct,sys,unittest
from contextlib import ExitStack
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static'),str(CORE/'static/mall')]
from native_jump_request import project_self_jump_request as normalized_request
from static.movement import test_native_jump_cleanup as cleanup_fixture
from native_offline_learning import decorate_profile
from native_gameplay import Skills
from native_item_effects import ItemEffects
from native_movement_state import MovementState
from skill_protocol import decode_cast_request
from native_jump_cleanup import STATUS_KEY
from static.protocol.buff_codec_oracle import decode_remove
from emulate_empty_actor import CPU,OUTPUT
import current_listen_static as native

SELECTED=748208491991453


def selected_frame(sid,actor,flow,selected=SELECTED):
    if sid==1101091:
        packet=bytearray.fromhex(json.loads((CORE/'static/movement/jump_requests.json').read_bytes())[str(sid)])
        packet[16:24]=actor.to_bytes(8,'big');packet[36:38]=flow.to_bytes(2,'big')
    else:packet=bytearray(cleanup_fixture.frame(sid,actor,flow))
    packet[-9:-1]=selected.to_bytes(8,'big')
    return bytes(packet)


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cleanup_fixture.NativeJumpCleanupTests.setUpClass.__func__(cls)

    def private(self):return cleanup_fixture.NativeJumpCleanupTests.case(self)

    def public(self):
        from static.world_mobs import test_world_mob_runtime as world
        from native_entry_world import authority
        world.RuntimeTests.setUpClass();f=world.RuntimeTests();f.setUp();self.addCleanup(f.doCleanups);f.spawn()
        profile=decorate_profile(f.profile);f.c.profile=profile
        powers={i:(v,v)for i,v in enumerate(profile['powers'])if v>0 or i in(0,1,4)};powers.update(f.store.state.powers)
        effect=ItemEffects(world.ACTOR,powers,clock=f.clock);f.c.active[1].bag.effect_handler=effect
        skills=Skills(CORE/'player_speed_candidate.dat',lambda *a,**k:None,profile=profile,actor=world.ACTOR,
            clock=f.clock,movement=MovementState(world.ACTOR,f.terrain.pos))
        skills.skillbar.root=Path(f.tmp.name);skills.skillbar.path=Path(f.tmp.name)/'qa.skillbar.json'
        skills.bind_power_effect(effect);f.c.active[0]=skills
        skills.entry_skills.bind_authority(lambda action,proposal:authority(f.rt,action,proposal))
        sample=f.terrain.player_sample
        def dry(*args):
            result=sample(*args)
            return dict(result,native_status={'water':{'known':True,'value':False}})if result else None
        f.terrain.player_sample=dry
        return NS(skills=skills,r=f.rt,store=f.store,clock=f.clock,profile=profile,f=f,effect=effect)

    def candidate(self,c):
        pass  # Historical method name;production now owns all three entrypoints.

    def send(self,c,sid,flow,selected=SELECTED):
        packet=selected_frame(sid,c.skills.actor,flow,selected)
        pre=c.r.preflight(0x172,packet)
        return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,packet)or[])

    def test_original_decoder_selected_tail_is_independent_of_one_byte_target_union(self):
        c=self.private();raw=selected_frame(1101091,c.skills.actor,77)
        cpu=CPU(raw[28:]);self.assertEqual(cpu.run(0x3BE8500),(0,len(raw)-28))
        self.assertEqual(cpu.read(OUTPUT+0xA,1),0)
        self.assertEqual(cpu.read(OUTPUT+0xB,1),0x33)
        self.assertEqual(cpu.read(OUTPUT+0x53,8),SELECTED)
        self.assertEqual(native.rd(0x49ED9D4,5),bytes.fromhex('ba04000000'))
        self.assertEqual(native.string(0x523CBB0),'SI_SELF')
        request=decode_cast_request(raw);before=copy.deepcopy(request)
        result=normalized_request(request,raw,c.skills.actor,c.profile)
        self.assertEqual(request,before);self.assertEqual(result['selected_target_id'],0)
        self.assertEqual(result['observed_selected_target_id'],SELECTED)

    def test_private_and_public_start_stop_with_unrelated_selection_only_mutate_self(self):
        for factory in(self.private,self.public):
            c=factory();e=c.skills.entry_skills;self.candidate(c)
            original=copy.deepcopy(c.profile);hp=c.store.state.powers[0]
            targets=copy.deepcopy(c.r.boss['hp']if hasattr(c.r,'boss')else c.r.state['mobs'])
            start=self.send(c,1105013,66);self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual(c.r.casts[(1105013,66)]['request']['selected_target_id'],0)
            # A foreign actor's owned Buff record must not be cleared by the
            # self-only stop,even while its RID remains the UI selection.
            foreign={'11028':dict(id=11028,group=11015,serial=999,until=c.clock()+50,native=True,categories=[])}
            e.state['buffs'][str(SELECTED)]=copy.deepcopy(foreign)
            powers=copy.deepcopy(c.store.state.powers);end=self.send(c,1105002,67)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual(e.state['buffs'][str(SELECTED)],foreign)
            self.assertFalse(e.members(e.state,e.actor,'Group',11015,c.clock()))
            self.assertNotIn(STATUS_KEY,e.state['status'])
            for packet in end:
                if int.from_bytes(packet[4:8],'big')==0x162:self.assertEqual(decode_remove(packet)['target'],e.actor)
            self.assertEqual(c.store.state.powers,powers);self.assertEqual(c.store.state.powers[0],hp)
            self.assertEqual(c.r.boss['hp']if hasattr(c.r,'boss')else c.r.state['mobs'],targets)
            self.assertEqual(c.profile,original);self.assertNotIn(1105002,c.profile['skills'])
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17D for p in start+end))
            self.assertEqual(self.send(c,1105002,67),[])
            c.clock.now+=1
            jump=self.send(c,1101091,77);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15F for p in jump))

    def test_selected_metadata_cannot_replace_producer_scope_or_fresh_sample(self):
        for factory in(self.private,self.public):
            c=factory();self.candidate(c);e=c.skills.entry_skills
            disk=c.store.path.read_bytes();self.send(c,1105002,1)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
            self.send(c,1105013,2);self.assertTrue(e.last_result['accepted'])
            state=copy.deepcopy(e.state);disk=c.store.path.read_bytes()
            c.f.terrain.have_sample=False;self.send(c,1105002,3)
            self.assertEqual(e.state,state);self.assertEqual(c.store.path.read_bytes(),disk)
            c.f.terrain.have_sample=True
            e.scope=(*e.scope[:2],'other-scene',e.scope[3]);self.send(c,1105002,4)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)

    def test_strict_actor_union_sequence_and_direction_guards_remain(self):
        c=self.private();raw=selected_frame(1101091,c.skills.actor,1)
        for off,value in((16,(c.skills.actor+1).to_bytes(8,'big')),(28,(1).to_bytes(4,'big')),
            (39,b'\x34'),(40,struct.pack('>f',float('nan')))):
            invalid=bytearray(raw);invalid[off:off+len(value)]=value
            with self.assertRaises(ValueError):normalized_request(decode_cast_request(invalid),invalid,c.skills.actor,c.profile)
        request=decode_cast_request(raw);request['spell_id']=17104001
        self.assertEqual(normalized_request(request,raw,c.skills.actor,c.profile)['selected_target_id'],SELECTED)

    def test_actual_selected_world_monster_is_not_a_self_jump_combat_target(self):
        c=self.public();e=c.skills.entry_skills;target=sorted(c.r.visible)[0]
        packet=selected_frame(1105013,e.actor,90,target)
        from native_jump import validate_jump
        with self.assertRaises(ValueError):validate_jump(decode_cast_request(packet),packet,e.actor)
        self.assertIsNone(c.r.preflight(0x172,packet))
        before=c.store.state.powers[1];monsters=copy.deepcopy(c.r.state['mobs'])
        out=c.r.accepted(c.skills.handle_request(0x172,packet));self.assertTrue(e.last_result['accepted'],e.last_result)
        context=e.authority('snapshot',dict(spell=1105013,flow=90,target=0))
        self.assertIsNone(context['target']);self.assertFalse(context['battle'])
        self.assertEqual(c.store.state.powers[1],(before[0]-10,before[1]))
        self.assertEqual(c.r.state['mobs'],monsters)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x17D for p in out))


if __name__=='__main__':unittest.main()
