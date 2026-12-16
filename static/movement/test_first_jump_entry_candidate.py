"""Production normal Skills,SharedEntry,public/private temporary Stores."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/mall')]
import native_first_jump as candidate
from static.movement import test_jump_self_selection_candidate as fixture
from native_offline_learning import decorate_profile
from emulate_empty_actor import CPU,OUTPUT,STREAM


class FirstJumpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.CandidateTests.setUpClass.__func__(cls)
    def private(self):return fixture.CandidateTests.private(self)
    def public(self):
        c=fixture.CandidateTests.public(self);sample=c.f.terrain.player_sample
        c.f.c.npcs.scene=c.r.scene='a'*32
        c.r.state['scene']='a'*32
        def dry(*args):
            result=sample(*args)
            return dict(result,native_status={'water':{'known':True,'value':False}})if result else None
        c.f.terrain.player_sample=dry
        return c
    def case(self,factory):
        return factory()
    def raw(self,c,flow=1):return fixture.selected_frame(1101091,c.skills.actor,flow)
    def prepare(self,c,flow=1):
        raw=self.raw(c,flow);pre=c.r.preflight(0x172,raw)
        return pre if pre is not None else c.skills.handle_request(0x172,raw)
    def assert45(self,packets,skill=1101091,height=250):
        visual=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15F]
        self.assertEqual(len(visual),1)
        p=visual[0];self.assertEqual((p[37],p[38],p[45]),(2,36,45))
        self.assertEqual(len(p),82)
        cpu=CPU(p[12:]);self.assertEqual(cpu.run(0x3BEFEF0),(0,len(p)-12))
        self.assertEqual(cpu.read(OUTPUT,4),skill)
        event=CPU(p[46:74]);event.reg.update(rdx=45,r8=STREAM)
        self.assertEqual(event.run(0x3BEE3E0),(0,28))
        self.assertEqual([event.read(OUTPUT+4*i,4)for i in range(7)],[height,0,0,0,0,0,0x3F800000])
        self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x54,0x53D,0x533)for p in packets))
    def test_private_public_owned_default_once_mp10_and_continuation_marker(self):
        for factory in(self.private,self.public):
            c=self.case(factory);e=c.skills.entry_skills;profile=copy.deepcopy(c.profile)
            powers=copy.deepcopy(c.store.state.powers)
            position=tuple(c.skills.movement.position)
            enemy=copy.deepcopy(c.r.boss['hp']if hasattr(c.r,'boss')else c.r.state['mobs'])
            packets=self.prepare(c)
            self.assertTrue(e.last_result['accepted'],e.last_result);self.assertTrue(e.handles(1101091))
            self.assertEqual(c.store.state.powers[1],(powers[1][0]-10,powers[1][1]))
            self.assertEqual(e.state['status']['mana_restore_at'],c.clock()+2)
            self.assertEqual(e.state['air_until'],0)
            self.assertFalse(any(str(sid)in e.state['buffs'].get(str(e.actor),{})for sid in(11010,11012,11013)))
            ack=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x15F)
            self.assertEqual(ack[37],1) # Candidate45 is only added by owned DEFAULT adapter.
            out=c.r.accepted(packets);self.assert45(out)
            buffs=[p for p in out if int.from_bytes(p[4:8],'big')==0x161]
            self.assertEqual([int.from_bytes(p[24:28],'big') for p in buffs],[11010])
            self.assertEqual(c.r.accepted([ack]),[])
            self.assertEqual(self.prepare(c),[])
            self.assertEqual(c.store.state.powers[0],powers[0])
            self.assertEqual(c.r.boss['hp']if hasattr(c.r,'boss')else c.r.state['mobs'],enemy)
            self.assertEqual(c.profile,profile)
            self.assertEqual(tuple(c.skills.movement.position),position)
            self.assertFalse(set(candidate.STAGES)&set(c.profile['skills']))
            self.assertTrue(all(e.handles(skill) for skill in candidate.STAGES))
            self.assertIsNone(e.pending)

    def test_three_distinct_inputs_consume_original_costs_and_emit_three_heights(self):
        for factory in (self.private,self.public):
            c=self.case(factory);e=c.skills.entry_skills
            p=copy.deepcopy(c.profile);p['_description_semantics_enabled']=True
            c.r.c.profile=p;c.skills.update_profile(p)
            first=self.raw(c)
            def cast(skill,flow):
                raw=bytearray(first)
                raw[32:36]=skill.to_bytes(4,'big');raw[36:38]=flow.to_bytes(2,'big')
                raw=bytes(raw);pre=c.r.preflight(0x172,raw)
                return pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw))
            initial=c.store.state.powers[1][0]
            cast(1101391,11)
            self.assertFalse(e.last_result['accepted'])
            for flow,(skill,height,cost) in enumerate(zip(candidate.STAGES,(250,450,560),(10,22,37)),1):
                out=cast(skill,flow)
                self.assertTrue(e.last_result['accepted'],e.last_result)
                self.assert45(out,skill,height)
                self.assertEqual(c.store.state.powers[1][0],initial-cost)
                if hasattr(c.clock,'advance'):c.clock.advance(.15)
                else:c.clock.now+=.15
            self.assertNotIn(candidate.CHAIN,e.state['status'])
            self.assertFalse(e._buff(e.state,e.actor,11010,c.clock()))
            self.assertFalse(e._buff(e.state,e.actor,11012,c.clock()))
    def test_cancellation_before_default_and_scene_loss_never_publish45(self):
        for factory in(self.private,self.public):
            c=self.case(factory);e=c.skills.entry_skills;packets=self.prepare(c)
            self.assertTrue(e.last_result['accepted'],e.last_result)
            e.cancel('test_cancel_before_default');out=c.r.accepted(packets)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15F for p in out))
            c=self.case(factory);packets=self.prepare(c);c.r.c.scene_ready=False
            self.assertTrue(c.skills.entry_skills.last_result['accepted'])
            out=c.r.accepted(packets)
            # Inactive public owner can pass an original minimal ACK through;
            # this contains no candidate45 and must not count as physical issue.
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15F and p[37]>1 for p in out))
    def test_cost_failure_private_and_public_never_accept_or_emit45(self):
        for factory in(self.private,self.public):
            c=self.case(factory);e=c.skills.entry_skills;disk=c.store.path.read_bytes();powers=copy.deepcopy(c.store.state.powers)
            with patch.object(c.store,'_commit',side_effect=OSError('temporary cost failure'))as writer:out=self.prepare(c)
            self.assertTrue(writer.called)
            self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state)
            self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.store.state.powers,powers)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15F for p in out))
    def test_failed_private_default_commit_retry_once_preserves_single_cost(self):
        c=self.case(self.private);packets=self.prepare(c);e=c.skills.entry_skills
        before=copy.deepcopy(e.state);disk=c.store.path.read_bytes();powers=copy.deepcopy(c.store.state.powers)
        serial=e.serial
        with patch.object(c.r,'_commit',side_effect=OSError('temporary phase receipt failure')):
            with self.assertRaises(OSError):c.r.accepted(packets)
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(e.state,before)
        self.assertEqual(e.serial,serial)
        self.assertEqual(c.store.state.powers,powers)
        out=c.r.accepted(packets);self.assert45(out)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15F for p in c.r.accepted(packets)))
        self.assertEqual(c.store.state.powers,powers)
    def test_original19050_and_missing_mana_are_gates_not_free_jump(self):
        for blocker in('buff','mana'):
            c=self.case(self.private);e=c.skills.entry_skills
            if blocker=='buff':
                context=e.authority('snapshot',dict(spell=1101091,flow=1,target=0))
                state=e.fresh_state(context['scope']);e.add_buff(state,e.actor,19050,5000,[])
                e.state=state;e.scope=context['scope']
            else:
                state=copy.deepcopy(c.store.state);state.powers[1]=(9,state.powers[1][1]);c.store._commit(state)
                c.effect.powers[1]=state.powers[1]
            disk=c.store.path.read_bytes();out=self.prepare(c)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
            self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x15F for p in out))
    def test_missing_source_wrong_actor_shape_and_old_stop_authority_preserved(self):
        c=self.case(self.private);e=c.skills.entry_skills
        with patch.object(candidate,'source',side_effect=ValueError('missing original fixed capture')):
            self.assertEqual(c.skills.handle_request(0x172,self.raw(c)),[])
        for offset,value in((16,(e.actor+1).to_bytes(8,'big')),(28,(1).to_bytes(4,'big')),(39,b'\x34')):
            raw=bytearray(self.raw(c));raw[offset:offset+len(value)]=value
            self.assertEqual(c.skills.handle_request(0x172,bytes(raw)),[])
        original=copy.deepcopy(c.profile);original['_offline_learning']['intrinsic_ids']=[]
        with self.assertRaises(ValueError):candidate.producer_material(original,e.common)
        from static.movement.test_native_jump_cleanup import NativeJumpCleanupTests
        for sid,flow in((1105013,2),(1105002,3)):
            NativeJumpCleanupTests.send(self,c,sid,flow)
            self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.members(e.state,e.actor,'Group',11015,c.clock()))


if __name__=='__main__':unittest.main()
