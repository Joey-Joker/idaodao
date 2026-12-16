from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from native_shenbing_advanced_qls import (QlsController,QlsRejected,QlsPolicy,QlsTier,
    PROPOSED_LOCAL_POLICY,load_qls_policy,validate_runtime)
from shenbing_state import default_progress

ACTOR=0x1000000000001
SCOPE=(ACTOR,10001,'scene-one',0)
POWERS={0:(100,1000),1:(100,400)}
def progress(level=8,enabled=1):
    p=default_progress();p['rows'][15]=dict(level=level,zhiliao={},zhuhun=int(level>16));p['qls_enabled']=enabled;return p

class QlsTests(unittest.TestCase):
    def setUp(self):self.now=100.;self.p=progress();self.controller=QlsController(ACTOR,lambda:self.p,policy=load_qls_policy(),clock=lambda:self.now)
    def quote(self,event='attack:1',damage=100,powers=None,scope=SCOPE):
        return self.controller.quote_damage(scope,event,damage,POWERS if powers is None else powers)
    def test_proposed_policy_has_explicit_user_selected_local_configuration(self):
        self.assertEqual(load_qls_policy(),PROPOSED_LOCAL_POLICY)
        self.assertEqual([t.level for t in load_qls_policy().tiers],[8,12,16])
        self.assertEqual(load_qls_policy().cooldown_seconds,300)
        inactive=QlsController(ACTOR,lambda:self.p,clock=lambda:self.now)
        plan=inactive.quote_damage(SCOPE,'a',100,POWERS)
        self.assertEqual(plan.damage_remaining,100);self.assertEqual(plan.reason,'offline_policy_not_enabled')
    def test_ownership_enabled_and_true_lethal_gates(self):
        for level,enabled,damage,trigger in((7,1,100,False),(8,0,100,False),(8,1,99,False),(8,1,100,True)):
            with self.subTest(level=level,enabled=enabled,damage=damage):
                self.p=progress(level,enabled);plan=self.quote(damage=damage)
                self.assertEqual(plan.revived,trigger)
                self.assertEqual(plan.damage_remaining,0 if trigger else damage)
    def test_durable_proposal_then_commit_and_no_synthetic_buff_packet(self):
        before=self.controller.dump_runtime();plan=self.quote()
        self.assertEqual(self.controller.dump_runtime(),before)
        self.assertEqual(plan.power_changes(),{0:(250,1000)})
        self.assertEqual(plan.feedback_damage,100);self.assertEqual(plan.packets,())
        self.assertEqual(plan.after_state['ready_at'],400)
        self.assertTrue(self.controller.validate(plan,POWERS))
        self.controller.committed(plan,POWERS)
        self.assertEqual(self.controller.dump_runtime(),plan.after_state)
        self.assertEqual(validate_runtime(plan.after_state,actor=ACTOR).ready_at,400)
    def test_store_failure_does_not_consume_icd_and_stale_hp_cannot_commit(self):
        before=self.controller.dump_runtime();plan=self.quote()
        # The owning Store failed:there is deliberately no committed call.
        self.assertEqual(before,self.controller.dump_runtime())
        with self.assertRaisesRegex(QlsRejected,'power_changed'):
            self.controller.validate(plan,{**POWERS,0:(99,1000)})
        self.assertEqual(before,self.controller.dump_runtime())
        self.assertTrue(self.quote(event='retry').revived)
    def test_same_scene_god_king_absorbs_without_extending_then_independent_icd(self):
        plan=self.quote();self.controller.committed(plan,POWERS)
        powers={**POWERS,0:(250,1000)};self.now=101
        shield=self.quote(event='attack:2',damage=200,powers=powers)
        self.assertFalse(shield.revived);self.assertEqual(shield.damage_remaining,0)
        self.assertEqual(shield.feedback_damage,0);self.assertEqual(shield.power_changes(),{})
        self.assertEqual(shield.after_state['invulnerable_until'],103)
        self.controller.committed(shield,powers)
        self.now=104;cooldown=self.quote(event='attack:3',damage=250,powers=powers)
        self.assertEqual(cooldown.damage_remaining,250);self.assertEqual(cooldown.reason,'rebirth_cooldown')
        self.now=400;self.assertTrue(self.quote(event='attack:4',damage=250,powers=powers).revived)
    def test_scope_change_clears_window_without_resetting_role_icd(self):
        plan=self.quote();self.controller.committed(plan,POWERS);self.now=101
        new_scope=(ACTOR,10002,'scene-two',1)
        nextplan=self.quote(event='another-map',damage=250,powers={**POWERS,0:(250,1000)},scope=new_scope)
        self.assertEqual(nextplan.reason,'rebirth_cooldown');self.assertEqual(nextplan.damage_remaining,250)
    def test_exact_tiers_and_mana_restore_is_capped_addition(self):
        for level,hp,mp in((8,250,100),(12,500,100),(16,1000,200),(32,1000,200)):
            with self.subTest(level=level):
                self.p=progress(level);plan=self.quote()
                self.assertEqual(plan.power_changes()[0],(hp,1000))
                self.assertEqual(plan.power_changes().get(1,POWERS[1]),(mp,400))
        self.p=progress(16);plan=self.quote(powers={0:(100,1000),1:(350,400)})
        self.assertEqual(plan.power_changes()[1],(400,400))
    def test_restore_runtime_across_restart_retains_icd_and_rejects_replay(self):
        plan=self.quote();self.controller.committed(plan,POWERS)
        saved=json.loads(json.dumps(self.controller.dump_runtime()))
        self.now=104;fresh=QlsController(ACTOR,lambda:self.p,policy=load_qls_policy(),runtime=saved,clock=lambda:self.now)
        with self.assertRaisesRegex(QlsRejected,'duplicate'):
            fresh.quote_damage(SCOPE,'attack:1',100,POWERS)
        nextplan=fresh.quote_damage(SCOPE,'new-attack',100,POWERS)
        self.assertFalse(nextplan.revived);self.assertEqual(nextplan.reason,'rebirth_cooldown')
        disabled=QlsController(ACTOR,lambda:self.p,runtime=saved,clock=lambda:self.now)
        self.assertEqual(disabled.dump_runtime(),saved)
    def test_zero_maximum_mana_never_blocks_hp_damage_or_rebirth(self):
        powers={0:(100,1000),1:(0,0)}
        self.p=progress(16);plan=self.quote(powers=powers)
        self.assertEqual(plan.power_changes(),{0:(1000,1000)})
        self.assertTrue(self.controller.validate(plan,powers))
        self.controller.committed(plan,powers)
    def test_corrupt_runtime_wrong_actor_and_bad_policy_are_not_replaced_with_free_rebirth(self):
        good=self.controller.dump_runtime()
        for key,value in(('ready_at',float('nan')),('actor',ACTOR+1),('events',[[]]),('version',True)):
            with self.subTest(key=key),self.assertRaises(QlsRejected):
                validate_runtime(dict(good,**{key:value}),actor=ACTOR)
        with self.assertRaises(QlsRejected):QlsPolicy('official',300,(QlsTier(8,1,4),))
        with self.assertRaises(QlsRejected):self.controller.quote_damage(SCOPE,'x',100,POWERS,expected_hp=(101,1000))

if __name__=='__main__':unittest.main()
