"""Common renderer with real owner registries and temporary atomic Stores."""
from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import test_entry_world as fixture
from native_entry_world import snapshot
from native_career_target_registry import bind
from native_dungeon_damage import Combatant,CombatStats
from native_skill_cooldowns import binding
import native_career_effects as fx

ROOT=17103001


class CareerEffectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.WorldEntryTests.setUpClass()
    def setUp(self):
        self.f=fixture.WorldEntryTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.e=self.f.skills.entry_skills
        self.ctx=snapshot(self.w,dict(spell=ROOT,flow=0,target=0))
        self.ctx.update(root=ROOT,now=self.e.clock(),flow=1)
        self.registry=bind(self.w,self.e,self.ctx);self.actor=next(iter(self.w.state['mobs']))
    def prepare(self,*actions):
        actions=[dict(source_root=ROOT,**a)for a in actions]
        return fx.prepare(self.e,actions,self.e.fresh_state(self.ctx['scope']),self.ctx,
            registry=self.registry,cooldowns=self.w.cooldowns)
    def commit(self,p):
        fx.validate(p,cooldowns=self.w.cooldowns)
        self.f.f.store._commit(copy.deepcopy(self.f.f.store.state))
        return fx.install(p,cooldowns=self.w.cooldowns)
    def test_prepare_is_detached_from_ledger_allocator_npc_and_cooldowns(self):
        before=copy.deepcopy((self.e.state,self.e.serial,self.w.state,self.w.cooldowns))
        p=self.prepare(dict(kind='control',target=self.actor,control='knockdown',seconds=2),
            dict(kind='buff_lease_request',target='self',buff=171214,seconds=5))
        self.assertEqual((self.e.state,self.e.serial,self.w.state,self.w.cooldowns),before)
        self.assertGreater(p.after_serial,p.before_serial)
        self.assertEqual(len(p.targets),1);self.assertFalse(p.state['status']['career_controls'][str(self.actor)]['native_animation_verified'])
    def test_store_failure_has_no_control_buff_or_allocator_partial_commit(self):
        p=self.prepare(dict(kind='control',target=self.actor,control='knockdown',seconds=2),
            dict(kind='buff_lease_request',buff=171214,seconds=5))
        disk=self.f.f.store.path.read_bytes();before=copy.deepcopy((self.e.state,self.e.serial,self.w.state))
        with patch.object(self.f.f.store,'_commit',side_effect=OSError('atomic writer unavailable')):
            with self.assertRaises(OSError):self.commit(p)
        self.assertEqual((self.e.state,self.e.serial,self.w.state),before)
        self.assertEqual(self.f.f.store.path.read_bytes(),disk)
        self.commit(p);self.assertTrue(self.e.controlled(self.actor))
        self.assertIn('171214',self.e.state['buffs'][str(self.e.actor)])
        with self.assertRaisesRegex(ValueError,'already installed'):fx.install(p,cooldowns=self.w.cooldowns)
    def test_control_expires_and_spawn_generation_change_revokes_it(self):
        p=self.prepare(dict(kind='control',target=self.actor,control='launch',seconds=2));self.commit(p)
        self.assertTrue(self.e.controlled(self.actor))
        self.w.state['mobs'][self.actor]['generation']+=1
        self.assertFalse(self.e.controlled(self.actor))
        self.w.state['mobs'][self.actor]['generation']-=1
        self.f.f.clock.now+=2;self.assertFalse(self.e.controlled(self.actor))
    def test_native_immunity_flag_resists_local_control(self):
        self.w.state['mobs'][self.actor]['control_immune']=True
        p=self.prepare(dict(kind='control',target=self.actor,control='launch',seconds=2))
        self.assertEqual(p.targets,());self.commit(p)
        self.assertFalse(self.e.controlled(self.actor))
        self.assertEqual(p.applied[0]['kind'],'control_resisted')
        self.assertNotIn('1004',p.state['buffs'].get(str(self.actor),{}))
    def test_knockup_publishes_original_airborne_marker_and_cleanse_removes_it(self):
        p=self.prepare(dict(kind='control',target=self.actor,control='knockup',seconds=2))
        markers=[raw for raw in p.packets if int.from_bytes(raw[4:8],'big')==0x161]
        self.assertEqual(len(markers),1);self.assertEqual(int.from_bytes(markers[0][24:28],'big'),1004)
        self.commit(p)
        marker=self.e.state['buffs'][str(self.actor)]['1004']
        self.assertEqual(marker['until'],self.e.clock()+2);self.assertEqual(marker['group'],1004)
        p=self.prepare(dict(kind='clear_control',target=self.actor))
        self.assertNotIn('1004',p.state['buffs'][str(self.actor)])
        self.assertTrue(any(int.from_bytes(raw[4:8],'big')==0x162 for raw in p.packets))
    def test_cooldown_exact_binding_delta_reset_and_stale_rejection(self):
        cd=binding(ROOT)['cd_id'];self.w.cooldowns[cd]=123
        p=self.prepare(dict(kind='cooldown',skill=ROOT,delta_ms=-5000))
        self.assertEqual(dict(p.cooldown_after)[cd],118);self.assertEqual(self.w.cooldowns[cd],123)
        self.w.cooldowns[cd]=124
        with self.assertRaisesRegex(ValueError,'cooldown changed'):fx.validate(p,cooldowns=self.w.cooldowns)
        self.w.cooldowns[cd]=123;self.commit(p);self.assertEqual(self.w.cooldowns[cd],118)
        p=self.prepare(dict(kind='cooldown',skill=ROOT,reset=True));self.commit(p)
        self.assertEqual(self.w.cooldowns[cd],100)
    def test_self_and_target_stat_leases_are_scoped_and_expire(self):
        p=self.prepare(dict(kind='combat_stat_modifier',target='self',external_attack_multiplier=1.2,seconds=5),
            dict(kind='target_stat_modifier',target=self.actor,external_defense_multiplier=.5,hit_rate_add=-9,seconds=5))
        self.commit(p)
        player=Combatant(self.e.actor,'player',100,100,stats=CombatStats(external_attack=(100,200)))
        npc=Combatant(self.actor,'npc',100,100,stats=CombatStats(external_defense=100))
        self.assertEqual(self.e.modify_combatant(player).stats.external_attack,(120,240))
        self.assertEqual(self.e.modify_combatant(npc).stats.external_defense,50)
        self.assertEqual(self.e.modify_combatant(npc).stats.hit_rate,0)
        self.f.f.clock.now=105;self.assertEqual(self.e.modify_combatant(player),player)
        self.assertEqual(self.e.modify_combatant(npc),npc)
    def test_payload_mutation_rejected_before_any_install(self):
        p=self.prepare(dict(kind='control',target=self.actor,control='knockdown',seconds=2))
        p.state['status']['career_controls'][str(self.actor)]['until']=999
        with self.assertRaisesRegex(ValueError,'payload changed'):fx.validate(p,cooldowns=self.w.cooldowns)
        self.assertIsNone(self.e.state)
    def test_target_copy_install_preserves_new_damage_hp_and_only_patches_effect_fields(self):
        p=self.prepare(dict(kind='control',target=self.actor,control='knockdown',seconds=2))
        fx.validate(p,cooldowns=self.w.cooldowns)
        copied=copy.deepcopy(self.w.state['mobs']);copied[self.actor]['hp']=(1,copied[self.actor]['hp'][1])
        fx.install(p,cooldowns=self.w.cooldowns,target_nodes=copied)
        self.assertEqual(copied[self.actor]['hp'][0],1)
        self.assertEqual(copied[self.actor]['career_control_until'],102)
    def test_deferred_specialized_action_is_explicit_and_not_claimed_applied(self):
        p=self.prepare(dict(kind='rush_target',target=self.actor,distance_cm=500))
        self.assertEqual(p.applied,());self.assertEqual(p.deferred[0]['kind'],'rush_target')
        self.assertEqual(p.packets,())
    def test_missing_install_owner_is_rejected_without_partial_changes(self):
        p=self.prepare(dict(kind='cooldown',skill=ROOT,reset=True))
        with self.assertRaisesRegex(ValueError,'cooldown owner'):fx.install(p)
        self.assertIsNone(self.e.state)
    def test_target_stat_lease_validates_hp_before_store_and_revokes_on_respawn(self):
        p=self.prepare(dict(kind='target_stat',target=self.actor,field='external_defense',multiplier=.5,seconds=5))
        self.assertEqual(len(p.targets),1)
        node=self.w.state['mobs'][self.actor];old=node['hp'];node['hp']=(1,old[1])
        with self.assertRaises(ValueError):fx.validate(p)
        node['hp']=old;self.commit(p)
        npc=Combatant(self.actor,'npc',100,100,stats=CombatStats(external_defense=100))
        self.assertEqual(self.e.modify_combatant(npc).stats.external_defense,50)
        node['generation']+=1
        self.assertEqual(self.e.modify_combatant(npc).stats.external_defense,100)


if __name__=='__main__':unittest.main()
