"""Observed native17103003 input through actual temporary public/private owners."""
from pathlib import Path
import copy,struct,sys,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.skill_semantics import test_bianfu_entry_integration as fixture
from native_career_bianfu_request import dispatch,DYNAMIC_RECAST
from native_wudu_bianfu import ENTRY,CANCEL,WUQU,QISHA,POJUN
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure

# Unchanged native56-byte Pojun recast captured in sessioned2c... flow2.
OBSERVED=bytes.fromhex('0000003800000172000000000001c0d400010000034fa03300000172000000000104f89b000203bfc90fdb14de4000000000000000000000')

def request(actor,flow,spell=DYNAMIC_RECAST):
    raw=bytearray(OBSERVED);struct.pack_into('>Q',raw,16,actor)
    struct.pack_into('>I',raw,32,spell);struct.pack_into('>H',raw,36,flow)
    return bytes(raw)

def role(c,e):
    c.role=dict(actor_id=e.actor,career=5);c.scene_ready=True
    c.instance_id=e.scope[3]if e.scope else 0
    if e.scope:c.npcs.map_id=e.scope[1]
    elif getattr(c,'travel',None):c.npcs.map_id=c.travel.location['map_id']

def coordinator(f):
    from career_session import create_career_handlers
    from static.combat.test_entry_owned_authority import CORE
    old=f.c
    with patch('career_session.Roles',return_value=NS(handle_request=lambda *a:None)):
        c=create_career_handlers(CORE/'player_speed_candidate.dat',f.skills.emit)[0]
    c.__dict__.update(old.__dict__);role(c,f.entry)
    c.identity=None;c.team=None;c.instances=None;c.movement=None
    c.world_mobs=f.w;c.dungeon=None
    c.npcs.handle_request=lambda *a:None;c.travel.handle_request=lambda *a:None
    f.c=c;f.w.c=c
    return c

class Public(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.BianfuPublicEntryTests.setUpClass()
    def setUp(self):
        f=self.f=fixture.BianfuPublicEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        p=copy.deepcopy(f.c.profile);p['_description_semantics_enabled']=True
        f.c.profile=p;f.skills.update_profile(p);role(f.c,f.entry)
    def normal(self,mid,raw):
        f=self.f;pre=f.w.preflight(mid,raw)
        return pre if pre is not None else f.w.accepted(f.skills.handle_request(mid,raw)or[])
    def open(self,variant=POJUN):
        f=self.f;f.opened(101,variant);role(f.c,f.entry);f.f.clock.now+=.1
    def test_coordinator_actual_native_carrier_cancels_all_three_variants(self):
        for variant in (WUQU,QISHA,POJUN):
            with self.subTest(variant=variant):
                f=self.f;f.f.clock.now+=30;f.opened(variant%1000+100,variant);f.f.clock.now+=.1
                cd=f.w.cooldowns[f.cdkey];old=f.effect.powers[9][0]
                c=coordinator(f);out=c.handle_request(0x172,request(f.entry.actor,variant%1000+600))
                self.assertFalse(f.shield.can_cancel(f.scope),(f.entry.last_result,f.events[-8:]));self.assertEqual(f.w.cooldowns[f.cdkey],cd)
                self.assertIn(0x162,[fixture.opcode(p)for p in out])
                expected=min(1000,old+350)if variant==WUQU else old
                self.assertEqual(f.effect.powers[9][0],expected)
                self.assertNotIn(DYNAMIC_RECAST,f.skills.spells)
                self.assertNotIn(DYNAMIC_RECAST,f.entry.profile['skills'])
                # The delayed native DEFAULT must also survive the shared
                # phase validator; the shield reply alone hid its rejection.
                f.drain(1)
                flow=variant%1000+600
                self.assertTrue(any(k=='career_world_entry_phase_committed'
                    and r['skill']==CANCEL and r['flow']==flow and r['reason'] is None
                    for k,r in f.events),f.events[-12:])
                self.assertEqual(f.effect.powers[9][0],expected)
    def test_delayed_cancel_phase_uses_issued_authority_after_pending_cursor_expires(self):
        self.open(WUQU);f=self.f;raw=request(f.entry.actor,102)
        dispatch(f.c,0x172,raw,self.normal)
        locks={actor:row['bianfu_control_until'] for actor,row in f.w.state['mobs'].items()
               if 'bianfu_control_until' in row}
        self.assertTrue(locks)
        cancel=next(p for p in f.skills.poll_replies() if fixture.opcode(p)==0x15f
                    and int.from_bytes(p[12:16],'big')==CANCEL)
        f.f.clock.now+=1
        f.skills.poll_replies()
        self.assertIsNone(f.entry.pending)
        first=f.w.accepted([cancel])
        self.assertIn(cancel,first)
        self.assertEqual(f.w.accepted([cancel]),[])
        self.assertEqual(f.effect.powers[9],(550,1000))
        self.assertEqual({actor:row['bianfu_control_until'] for actor,row in f.w.state['mobs'].items()
                          if 'bianfu_control_until' in row},locks)
    def test_base_shield_uses_same_existing_cancel_transaction_without_new_learn(self):
        self.open(0);f=self.f;out=dispatch(f.c,0x172,request(f.entry.actor,102),self.normal)
        self.assertFalse(f.shield.can_cancel(f.scope));self.assertIn(0x162,[fixture.opcode(p)for p in out])
    def test_store_failure_retries_same_real_flow_without_consuming_shield_or_cd(self):
        self.open(WUQU);f=self.f;raw=request(f.entry.actor,102);before=f.shield.state;disk=f.f.store.path.read_bytes()
        with patch.object(f.f.store,'_commit',side_effect=OSError('disk unavailable')):
            out=dispatch(f.c,0x172,raw,self.normal)
        self.assertEqual(f.shield.state,before);self.assertEqual(f.f.store.path.read_bytes(),disk)
        failure=next(p for p in out if fixture.opcode(p)==0x17d)
        self.assertEqual(int.from_bytes(failure[12:16],'big'),DYNAMIC_RECAST)
        dispatch(f.c,0x172,raw,self.normal);self.assertFalse(f.shield.can_cancel(f.scope))
        self.assertEqual(f.effect.powers[9],(550,1000))
    def test_replay_after_cancel_does_not_refund_or_open_again(self):
        self.open(WUQU);f=self.f;raw=request(f.entry.actor,102)
        dispatch(f.c,0x172,raw,self.normal);saved=f.f.store.path.read_bytes();powers=copy.deepcopy(f.effect.powers)
        out=dispatch(f.c,0x172,raw,self.normal)
        self.assertEqual(f.f.store.path.read_bytes(),saved);self.assertEqual(f.effect.powers,powers)
        self.assertEqual([fixture.opcode(p)for p in out],[0x17d])
    def test_expiry_dead_actor_foreign_actor_scene_and_unlearned_cannot_admit(self):
        self.open();f=self.f;raw=request(f.entry.actor,102)
        changes=[(f.c,'scene_ready',False),(f.c,'role',dict(actor_id=f.entry.actor+1,career=5)),
            (f.c,'profile',dict(f.c.profile)),(f.entry,'scope',(f.entry.actor,999,'foreign',0))]
        for obj,name,value in changes:
            with self.subTest(name=name):
                old=getattr(obj,name);setattr(obj,name,value)
                try:
                    called=[];out=dispatch(f.c,0x172,raw,lambda *a:called.append(a))
                    self.assertFalse(called);self.assertEqual([fixture.opcode(p)for p in out],[0x17d])
                finally:setattr(obj,name,old)
        called=[];dispatch(f.c,0x172,request(f.entry.actor+1,102),lambda *a:called.append(a));self.assertFalse(called)
        old_hp=f.effect.powers[0];draft=copy.deepcopy(f.f.store.state)
        draft.powers[0]=(0,old_hp[1]);f.f.store._commit(draft);f.effect.powers[0]=(0,old_hp[1])
        dispatch(f.c,0x172,raw,lambda *a:called.append(a));self.assertFalse(called)
        draft.powers[0]=old_hp;f.f.store._commit(draft);f.effect.powers[0]=old_hp
        old_skills=f.entry.profile['skills'];f.entry.profile['skills']=[s for s in old_skills if s!=ENTRY]
        try:dispatch(f.c,0x172,raw,lambda *a:called.append(a));self.assertFalse(called)
        finally:f.entry.profile['skills']=old_skills
        f.f.clock.now+=16;dispatch(f.c,0x172,raw,lambda *a:called.append(a));self.assertFalse(called)
    def test_selected_hostile_id_is_preserved_but_cannot_change_self_cancel_targets(self):
        self.open(WUQU);f=self.f;raw=bytearray(request(f.entry.actor,102))
        struct.pack_into('>Q',raw,47,f.f.target());raw=bytes(raw)
        out=dispatch(f.c,0x172,raw,self.normal)
        self.assertFalse(f.shield.can_cancel(f.scope));self.assertIn(0x162,[fixture.opcode(p)for p in out])
        self.assertEqual(f.effect.powers[9],(550,1000))
    def test_normal_request_payload_unchanged_and_alias_changes_only_spell(self):
        self.open();f=self.f;seen=[];raw=request(f.entry.actor,102)
        dispatch(f.c,0x172,raw,lambda mid,data:seen.append((mid,data))or[])
        self.assertEqual(seen[0][1][:32],raw[:32]);self.assertEqual(seen[0][1][36:],raw[36:])
        self.assertEqual(decode_cast_request(seen[0][1]),dict(decode_cast_request(raw),spell_id=ENTRY))
        other=request(f.entry.actor,103,17101001);dispatch(f.c,0x172,other,lambda mid,data:seen.append((mid,data)))
        self.assertIs(seen[-1][1],other)
    def test_identity_adapter_self_cancel_predicates_require_exact_original_registry(self):
        from native_identity_contracts import Contracts
        from native_identity_treasure import Treasure
        from native_identity_assassination import Assassination
        self.open();f=self.f;raw=request(f.entry.actor,102,ENTRY)
        adapter=NS(combat=f.w,state={'active':{'target_rid':f.f.target()}})
        # Isolated predicate checks;the actual Coordinator/Store test below
        # separately exercises the original live arrest contract implementation.
        for cls in (Contracts,Treasure,Assassination):
            with self.subTest(adapter=cls.__name__):
                self.assertTrue(cls.owns_request(adapter,0x172,raw))
                original=f.entry._bianfu_local_owner;f.entry._bianfu_local_owner=object()
                try:self.assertFalse(cls.owns_request(adapter,0x172,raw))
                finally:f.entry._bianfu_local_owner=original

class Private(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.BianfuPrivateEntryTests.setUpClass()
    def test_real_private_owner_accepts_dynamic_recast_and_one_wuqu_refund(self):
        f=fixture.BianfuPrivateEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        p=copy.deepcopy(f.c.profile);p['_description_semantics_enabled']=True
        f.c.profile=p;f.skills.update_profile(p);role(f.c,f.entry);f.open();role(f.c,f.entry);f.case.clock.advance(.1)
        def normal(mid,raw):
            pre=f.r.preflight(mid,raw)
            return pre if pre is not None else f.r.accepted(f.skills.handle_request(mid,raw)or[])
        cd=f.r.cooldowns[f.cdkey];out=dispatch(f.c,0x172,request(f.entry.actor,302),normal)
        self.assertFalse(f.shield.can_cancel(f.scope));self.assertEqual(f.effect.powers[9],(550,1000))
        self.assertEqual(f.r.cooldowns[f.cdkey],cd);self.assertIn(0x162,[fixture.opcode(p)for p in out])
        ack=next(p for p in out if fixture.opcode(p)==0x15f)
        self.assertEqual(int.from_bytes(ack[12:16],'big'),CANCEL)
        f.case.drain()
        self.assertTrue(any(k=='career_entry_phase_committed'
            and r['skill']==CANCEL and r['flow']==302 and r['reason'] is None
            for k,r in f.case.events),f.case.events[-12:])
        self.assertEqual(f.effect.powers[9],(550,1000))

class OwnedContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.BianfuOwnedLeaseTests.setUpClass()
    def test_actual_coordinator_owned_contract_recast_uses_same_final_store(self):
        f=fixture.BianfuOwnedLeaseTests();f.setUp();self.addCleanup(f.doCleanups)
        p=copy.deepcopy(f.c.profile);p['_description_semantics_enabled']=True
        f.c.profile=p;f.skills.update_profile(p);role(f.c,f.entry)
        f.route(201);f.f.clock.now+=.1
        original=f.f.store._commit
        with patch.object(f.f.store,'_commit',wraps=original)as commit:
            out=f.c.handle_request(0x172,request(f.entry.actor,202))
        self.assertFalse(f.shield.can_cancel(f.scope));self.assertEqual(f.effect.powers[9],(550,1000))
        self.assertEqual(commit.call_count,1);self.assertIn(0x162,[fixture.opcode(p)for p in out])
        self.assertTrue(f.w.casts[(ENTRY,202)]['charged'])
    def test_owned_cancel_store_failure_retains_shield_and_same_request_retries(self):
        f=fixture.BianfuOwnedLeaseTests();f.setUp();self.addCleanup(f.doCleanups)
        p=copy.deepcopy(f.c.profile);p['_description_semantics_enabled']=True
        f.c.profile=p;f.skills.update_profile(p);role(f.c,f.entry)
        f.route(201);f.f.clock.now+=.1;before=f.shield.state;disk=f.f.store.path.read_bytes()
        raw=request(f.entry.actor,202)
        with patch.object(f.f.store,'_commit',side_effect=OSError('owned disk unavailable')):
            out=f.c.handle_request(0x172,raw)
        self.assertEqual(f.shield.state,before);self.assertEqual(f.f.store.path.read_bytes(),disk)
        self.assertEqual(f.effect.powers[9],(200,1000))
        f.c.handle_request(0x172,raw);self.assertFalse(f.shield.can_cancel(f.scope))
        self.assertEqual(f.effect.powers[9],(550,1000))

if __name__=='__main__':unittest.main()
