"""Actual identity-owned basic phase retry after outer persistence failure.

Uses the existing temporary Store/Coordinator fixture, real typed172 and
native-decoded event37. No hand-built accepted phase or game process exists.
"""
import copy,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
from career_profiles import load_profiles
from native_movement_state import MovementState
from native_entry_owned_authority import owned_entry_atomic_rollback
from static.combat.test_entry_owned_authority import OwnedEntryTests
from static.combat.test_basic_attack_real_routes import positive_feedback
from static.identity.test_native_identity_contracts import ACTOR,cast

class BasicOwnedAtomicRollbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OwnedEntryTests.setUpClass();cls.profiles=load_profiles(130)
    def setUp(self):
        f=self.f=OwnedEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        self.c=f.c;self.skills=f.skills;self.e=self.skills.entry_skills
        self.owner=f.owner;self.w=f.w;self.clock=f.f.clock;self.target=f.target
        self.c.movement=self.skills.movement;self.effect=f.f.effect
        self.w.rng=lambda:.5
    def switch_career(self,career):
        p=copy.deepcopy(self.profiles[career]);self.c.profile=p;self.c.role['career']=career
        self.skills.update_profile(p)
        proposed=copy.deepcopy(self.f.f.store.state)
        proposed.powers[0]=(p['fight'][0],p['fight'][0]);proposed.powers[1]=(p['fight'][1],p['fight'][1])
        self.f.f.store._commit(proposed);self.effect.powers.update(proposed.powers);self.effect.powers[9]=(0,100)
    def issue(self,root,flow):
        start=self.c.handle_request(0x172,cast(root,flow,self.target))
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertFalse(positive_feedback(start))
        for _ in range(12):
            pending=self.e.pending;self.assertIsNotNone(pending)
            self.clock.now=max(self.clock.now,pending['next_at'])+.00001
            packets=self.skills.poll_replies()
            defaults=[p for p in packets if self.e.authorize(p)and self.e.authorize(p)['kind']=='default']
            if defaults:return defaults
            self.c.accepted_combat(packets)
        self.fail('No real DEFAULT was issued')
    def hp(self):return self.w.state['mobs'][self.target]['hp'][0]
    def test_persist_failure_restores_real_phase_and_prediction_then_same_raw_hits_once(self):
        raw=self.issue(17100001,501);before=self.hp();saved=self.f.f.path.read_bytes()
        ledger=copy.deepcopy({k:getattr(self.e,k)for k in('state','pending','issued','seen','generation','scope','last_result')})
        powers=copy.deepcopy(self.effect.powers);position=self.c.movement.position
        serial=self.e.serial;allocated_at_failure=[]
        def failure(combat):
            self.assertLess(self.hp(),before)
            self.assertTrue(self.e.authorize(raw[0])['done'])
            self.assertNotEqual(self.c.movement.position,position)
            # Serial must never reuse an allocated token after rollback.
            allocated_at_failure.append(self.e.serial)
            self.e.serial+=1
            raise OSError('synthetic owned persistence failure')
        with patch.object(self.owner,'_persist_combat',side_effect=failure):
            with self.assertRaisesRegex(OSError,'synthetic owned persistence failure'):
                self.c.accepted_combat(raw)
        self.assertEqual(self.hp(),before);self.assertEqual(self.f.f.path.read_bytes(),saved)
        self.assertEqual({k:getattr(self.e,k)for k in ledger},ledger)
        self.assertIs(self.e.pending['plan']['state'],self.e.state)
        self.assertEqual(self.effect.powers,powers);self.assertEqual(self.c.movement.position,position)
        # A legitimate Chuanfeng hit now allocates its own Buff serial too.
        # Preserve every allocation plus the explicit fixture increment.
        self.assertGreaterEqual(allocated_at_failure[0],serial)
        self.assertEqual(self.e.serial,allocated_at_failure[0]+1)
        self.assertFalse(self.e.authorize(raw[0]).get('done'))
        packets=self.c.accepted_combat(raw);hits=positive_feedback(packets)
        self.assertEqual(len(hits),1);self.assertEqual(hits[0][0]['skill'],17100101)
        self.assertEqual(hits[0][1]['amount'],before-self.hp());self.assertTrue(self.e.authorize(raw[0])['done'])
        after=self.hp();saved=self.f.f.path.read_bytes()
        self.assertFalse(positive_feedback(self.c.accepted_combat(raw)))
        self.assertEqual(self.hp(),after);self.assertEqual(self.f.f.path.read_bytes(),saved)
    def test_real_shaolin_third_hit_zen_is_not_leaked_when_identity_save_fails(self):
        self.switch_career(6)
        for flow,child in((511,11001101),(512,11001201)):
            raw=self.issue(11001001,flow);hits=positive_feedback(self.c.accepted_combat(raw))
            self.assertEqual(len(hits),1);self.assertEqual(hits[0][0]['skill'],child)
        raw=self.issue(11001001,513)
        before=self.hp();zen=self.effect.powers[9];saved=self.f.f.path.read_bytes()
        state=copy.deepcopy(self.e.state)
        def failure(combat):
            self.assertEqual(self.effect.powers[9],(zen[0]+10,zen[1]))
            self.assertTrue(self.e.authorize(raw[0])['done'])
            raise OSError('shaolin third-hit save failure')
        with patch.object(self.owner,'_persist_combat',side_effect=failure):
            with self.assertRaisesRegex(OSError,'shaolin third-hit save failure'):self.c.accepted_combat(raw)
        self.assertEqual(self.hp(),before);self.assertEqual(self.effect.powers[9],zen)
        self.assertEqual(self.e.state,state);self.assertFalse(self.e.authorize(raw[0]).get('done'))
        self.assertEqual(self.f.f.path.read_bytes(),saved)
        packets=self.c.accepted_combat(raw);hits=positive_feedback(packets)
        self.assertEqual(len(hits),1);self.assertEqual(hits[0][0]['skill'],11001301)
        self.assertEqual(self.effect.powers[9],(zen[0]+10,zen[1]))
        self.assertFalse(positive_feedback(self.c.accepted_combat(raw)))
        self.assertEqual(self.effect.powers[9],(zen[0]+10,zen[1]))
    def test_real_tianxiang_child_buff_consumption_rolls_back_with_failed_outer_save(self):
        self.switch_career(7);raw=self.issue(12112001,521)
        self.e.add_buff(self.e.state,ACTOR,125105,5000,[])
        before=copy.deepcopy(self.e.state);hp=self.hp()
        def failure(combat):
            self.assertNotIn('125105',self.e.state['buffs'][str(ACTOR)])
            raise OSError('buff phase save failure')
        with patch.object(self.owner,'_persist_combat',side_effect=failure):
            with self.assertRaisesRegex(OSError,'buff phase save failure'):self.c.accepted_combat(raw)
        self.assertEqual(self.e.state,before);self.assertEqual(self.hp(),hp)
        self.assertFalse(self.e.authorize(raw[0]).get('done'))
        hits=positive_feedback(self.c.accepted_combat(raw));self.assertEqual(len(hits),1)
        self.assertNotIn('125105',self.e.state['buffs'][str(ACTOR)])
    def test_normal_scope_leaves_committed_values_and_replaced_movement_is_never_undone(self):
        self.issue(17100001,531)
        with owned_entry_atomic_rollback(self.c):
            self.e.last_result['fixture_success']=True
            self.effect.powers[9]=(3,100)
        self.assertTrue(self.e.last_result['fixture_success']);self.assertEqual(self.effect.powers[9],(3,100))
        new=MovementState(ACTOR,(901,902,903,0))
        with self.assertRaises(OSError):
            with owned_entry_atomic_rollback(self.c):
                self.c.movement=new;new.position=(904,905,906,0)
                self.e.last_result['failed']=True
                raise OSError('fixture replaced movement')
        self.assertIs(self.c.movement,new);self.assertEqual(new.position,(904,905,906,0))
        self.assertNotIn('failed',self.e.last_result)
    def test_replaced_role_controller_or_effect_is_not_restored_from_stale_checkpoint(self):
        self.issue(17100001,541)
        with self.assertRaises(OSError):
            with owned_entry_atomic_rollback(self.c):
                self.c.role=dict(self.c.role)
                self.e.last_result['new_role']=True
                raise OSError('new role')
        self.assertTrue(self.e.last_result['new_role'])
        replacement=NS(actor=ACTOR,entry_skills=NS(state={'new':True}))
        with self.assertRaises(OSError):
            with owned_entry_atomic_rollback(self.c):
                self.c.active[0]=replacement
                raise OSError('new controller')
        self.assertIs(self.c.active[0],replacement);self.assertEqual(replacement.entry_skills.state,{'new':True})
    def test_invalid_expired_or_nonbasic_phase_does_not_capture_unrelated_state(self):
        raw=self.issue(17100001,551);phase=self.e.authorize(raw[0])
        # This tests the Basic-only boundary. Learned Chuanfeng is now a
        # separate valid rollback participant, covered by its own IO tests.
        profile=copy.deepcopy(self.c.profile);profile['skills']=[s for s in profile['skills']if s!=17130801]
        self.c.profile=profile;self.skills.profile=profile;self.e.profile=profile
        for change in(dict(valid=False),dict(root=17105001),dict(expires=self.clock()-1)):
            old=copy.deepcopy(phase);phase.update(change)
            with self.subTest(change=change),self.assertRaises(OSError):
                with owned_entry_atomic_rollback(self.c):
                    self.e.last_result['unrelated']=str(change)
                    raise OSError('not a valid basic phase')
            self.assertEqual(self.e.last_result['unrelated'],str(change))
            phase.clear();phase.update(old)

if __name__=='__main__':unittest.main()
