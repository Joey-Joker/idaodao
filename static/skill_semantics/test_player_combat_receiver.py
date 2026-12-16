"""真实双owner关系与独立受方Store验证防护顺序、原子提交及真人破定。"""
from dataclasses import asdict,replace
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import copy,random,sys,tempfile,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.skill_semantics import test_player_combat_relation as relation_tests
from native_purchase_store import PurchaseStore
from native_world_mob_runtime import WorldMobRuntime
from native_dungeon_damage import player_from_profile
from native_career_phase_sources import caster as source_caster
from native_item_effects import ItemEffects
from career_profiles import load_profiles
from native_skill_entries import entries_for_skills
import native_player_combat_receiver as receiver


class PlayerCombatReceiverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):relation_tests.PlayerCombatRelationTests.setUpClass()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.w=relation_tests.PlayerCombatRelationTests()
        self.w.profile=copy.deepcopy(type(self.w).profile)
        self.w.profile['_description_semantics_enabled']=True
        self.w.setUp();self.addCleanup(self.w.doCleanups)
        self.peer=self.w.b
        for peer in(self.w.a,self.w.b):
            p=peer.e.profile
            powers={i:(v,v)for i,v in enumerate(p['powers'])}
            powers.update({0:(p['fight'][0],p['fight'][0]),1:(100,100),3:(7,110),9:(20,100),10:(0,3)})
            peer.current=replace(peer.current,powers=tuple(sorted(powers.items())))
            self.w.refresh(peer)
        self.host=self.peer.call(self.make_host)
        self.w.active();self.grant=self.w.authorize()
        self.host.c.player_combat=NS(lease=self.peer.lease,relation_for=lambda actor:self.grant)

    def make_host(self):
        peer=self.peer;view=peer.current;e=peer.e;powers=dict(view.powers)
        store=PurchaseStore(Path(self.tmp.name)/'target.mall.json',peer.actor,{},initial_powers={i:powers[i]for i in(0,1)})
        store._commit(store.state)
        effect=ItemEffects(peer.actor,powers,clock=lambda:self.w.now)
        mall=NS(actor=peer.actor,store=store)
        c=NS(active=[NS(entry_skills=e),NS(bag=NS(effect_handler=effect)),mall],profile=e.profile,
             npcs=NS(scene=view.scope[2],map_id=view.scope[1],ready=True,by_actor={}),scene_ready=True,
             travel=NS(location={'map_id':view.scope[1]}),session_nonce='temporary:'+str(peer.actor))
        terrain=NS(player_sample=lambda *args:dict(physical_position=peer.current.physical[:3],position=peer.current.position))
        host=WorldMobRuntime(c,terrain,lambda *args,**kwargs:None,catalog=NS(map=lambda mid:None),
                             clock=lambda:self.w.now,rng=random.Random(13))
        host.scene_loaded(view.scope[1]);return host

    def prepare(self,extra_attack=0):
        snapshot=self.grant.source_snapshot
        caster=player_from_profile(snapshot.profile,snapshot.lease.actor,hp=snapshot.context['powers'][0],
            dingli=snapshot.context['powers'][3],position=snapshot.context['position'])
        if extra_attack:
            caster=replace(caster,stats=replace(caster.stats,extra_attack=(extra_attack,extra_attack)))
        projected=self.w.a.call(lambda:source_caster(self.w.a.e,caster,
            self.w.a.e.stage_row(self.grant.root,self.grant.root))[0])
        return self.peer.call(lambda:receiver.prepare(self.host,self.peer.e,self.grant,caster=projected,
            event_modifiers=None,career_modifiers=None,rng_state=random.Random(0).getstate(),event_id='qa:main:1'))

    def commit(self,p):
        def apply():
            p.validate();self.host.store._commit(p.store);p.install()
        return self.peer.call(apply)

    def refresh(self,authorize=True):
        def sync():
            p=dict(self.host.c.active[1].bag.effect_handler.powers);p.update(self.host.store.state.powers)
            self.peer.current=replace(self.peer.current,powers=tuple(sorted(p.items())))
        self.peer.call(sync);self.w.refresh(self.peer)
        self.w.a.flush();self.w.b.flush()
        if authorize:self.grant=self.w.authorize()

    def role(self,career):
        self.w.a.call(lambda:self.w.relations.finish(self.w.a.lease))
        self.w.flush(self.w.a);self.w.flush(self.w.b)
        def change():
            p=copy.deepcopy(load_profiles(130)[career]);p['_description_semantics_enabled']=True
            p['skill_entries']=[asdict(r)for r in entries_for_skills(p['skills'],career_resources=p['resources'])]
            self.peer.e.update_profile(p);self.host.c.profile=p
            self.peer.current=replace(self.peer.current,role=(*self.peer.current.role[:3],career,130))
            powers={i:(v,v)for i,v in enumerate(p['powers'])};powers[3]=(1,p['fight'][62])
            powers.update({0:(p['fight'][0],p['fight'][0]),1:(100,100)})
            self.host.c.active[1].bag.effect_handler.powers=powers
            draft=copy.deepcopy(self.host.store.state);draft.powers.update({i:powers[i]for i in(0,1)})
            self.host.store._commit(draft)
        self.peer.call(change);self.refresh(authorize=False)
        self.w.request(self.w.a,0,self.w.b.actor);self.w.flush(self.w.a);self.w.flush(self.w.b)
        self.w.request(self.w.b,2,self.w.a.actor);self.w.flush(self.w.a);self.w.flush(self.w.b)
        self.w.advance(5);self.w.flush(self.w.a);self.w.flush(self.w.b);self.grant=self.w.authorize()

    def god(self):
        from native_shenbing_combat import ShenbingCombat
        def attach():
            draft=copy.deepcopy(self.host.store.state)
            draft.shenbing['rows'][15]=dict(level=8,zhiliao={},zhuhun=0);draft.shenbing['qls_enabled']=1
            self.host.store._commit(draft)
            god=ShenbingCombat(self.peer.actor,self.host.store,scope_provider=lambda:self.peer.current.scope,
                               clock=lambda:self.w.now)
            self.host.c.shenbing_combat=god;return god
        return self.peer.call(attach)

    def shield(self,pool):
        from native_entry_world import snapshot
        import native_bianfu_local_bridge as bridge
        def opened():
            e=self.peer.e;effect=self.host.c.active[1].bag.effect_handler
            effect.powers[9]=(pool,pool)
            ctx=snapshot(self.host,dict(spell=17103001,flow=501,target=0))
            q=e.bianfu_controller.quote_open(ctx['scope'],501,e.profile,ctx['powers'])
            p=bridge.prepare(e,q,ctx,registry=bridge.world_registry(self.host,e,ctx))
            bridge.validate(p,ctx['powers']);self.host.store._commit(copy.deepcopy(self.host.store.state))
            effect.powers.update(bridge.committed(p,ctx['powers'],commit_shield=True))
        self.peer.call(opened);self.refresh();return self.peer.e.bianfu_controller

    def test_prepare_is_pure_and_original_store_installs_hp_dp_once(self):
        e=self.peer.e;effect=self.host.c.active[1].bag.effect_handler
        before=copy.deepcopy((e.state,effect.powers,self.host.state));saved=self.host.store.path.read_bytes()
        rng=self.host.rng.getstate();p=self.prepare()
        self.assertEqual(before,(e.state,effect.powers,self.host.state));self.assertEqual(saved,self.host.store.path.read_bytes())
        self.assertTrue(p.value['hit']);self.assertGreater(p.value['plan']['damage'],0)
        self.assertFalse(p.value['defeat']);self.commit(p)
        self.assertIs(self.host.store.state,p.store)
        self.assertEqual(effect.powers[0],p.value['plan']['new_hp'])
        self.assertEqual(effect.powers[3],p.value['plan']['new_dingli'])
        self.assertEqual(rng,self.host.rng.getstate())
        self.assertTrue(all(type(raw)is bytes for raw in p.packets))
        with self.assertRaisesRegex(ValueError,'唯一'):
            self.peer.call(p.install)

    def test_lethal_hit_keeps_one_hp_and_never_reports_death(self):
        self.peer.call(lambda:self.host.store.state.powers.update({0:(1,self.host.store.state.powers[0][1])}))
        self.refresh();p=self.prepare()
        self.assertTrue(p.value['hit']);self.assertTrue(p.value['defeat'])
        self.assertEqual(p.value['plan']['new_hp'][0],1);self.assertFalse(p.value['plan']['killed'])
        self.commit(p);self.assertEqual(self.host.store.state.powers[0][0],1)
        self.assertEqual(self.host.c.active[1].bag.effect_handler.powers[0][0],1)

    def test_failed_store_never_installs_effects_or_rng(self):
        p=self.prepare();before=copy.deepcopy((self.peer.e.state,self.host.c.active[1].bag.effect_handler.powers,self.host.state))
        saved=self.host.store.path.read_bytes();rng=self.host.rng.getstate()
        with patch.object(self.host.store,'_commit',side_effect=OSError('qa-disk-failure')):
            with self.assertRaisesRegex(OSError,'qa-disk-failure'):self.commit(p)
        self.assertEqual(before,(self.peer.e.state,self.host.c.active[1].bag.effect_handler.powers,self.host.state))
        self.assertEqual(saved,self.host.store.path.read_bytes());self.assertEqual(rng,self.host.rng.getstate())
        self.commit(p)

    def test_local_pool_or_relation_change_before_store_is_rejected(self):
        p=self.prepare()
        self.peer.call(lambda:self.host.c.active[1].bag.effect_handler.powers.update({3:(6,110)}))
        with self.assertRaisesRegex(ValueError,'resources|powers'):self.peer.call(p.validate)

    def test_god_revives_before_duel_defeat_and_persists_runtime_once(self):
        god=self.god()
        self.peer.call(lambda:self.host.store.state.powers.update({0:(1,self.host.store.state.powers[0][1])}))
        self.refresh();p=self.prepare();self.assertFalse(p.value['defeat'])
        self.assertEqual(p.value['plan']['new_hp'][0],p.value['plan']['new_hp'][1]//4)
        self.assertEqual(god.qls.runtime.ready_at,0)
        with patch.object(self.host.store,'_commit',wraps=self.host.store._commit)as saves:self.commit(p)
        self.assertEqual(saves.call_count,1);self.assertEqual(god.qls.runtime.ready_at,self.w.now+300)

    def test_counter_number_uses_final_hp_loss_after_partial_shield(self):
        from struct import unpack_from
        from native_dungeon_packets import _cast_layout
        from native_zhenwu_target_visuals import shangshan_counter_hit
        self.role(5);self.shield(1000)
        plan=self.prepare(extra_attack=2000).value['plan']
        hit,=plan['hits']
        self.assertGreater(hit['extra_attack_damage'],plan['damage'])
        self.assertEqual(hit['damage']-plan['damage'],700)
        visual=shangshan_counter_hit(plan,1,(0,0,0),(1,0,0))
        offsets=[];targets,*_=_cast_layout(visual,health_events=offsets)
        self.assertEqual(targets,[self.peer.actor]);offset,=offsets
        amount,soul,weather,critical,hp=unpack_from('>iiiBi',visual,offset+4)
        self.assertEqual((amount,hp,critical,weather),(plan['damage'],plan['new_hp'][0],int(hit['critical']),0))
        self.assertEqual(soul,round(amount*hit['extra_attack_damage']/(hit['raw_damage']*hit['mitigation']+hit['extra_attack_damage'])))
        self.assertTrue(0<soul<amount)

    def test_full_shield_absorption_keeps_true_hit_and_original_dp_loss(self):
        self.role(5);shield=self.shield(100000)
        before=self.host.store.state.powers[0];old=shield.state;p=self.prepare()
        self.assertTrue(p.value['hit']);self.assertEqual(p.value['plan']['damage'],0)
        self.assertEqual(p.value['plan']['new_hp'],before);self.assertFalse(p.value['defeat'])
        self.assertEqual(p.value['plan']['new_dingli'][0],0);self.assertEqual(shield.state,old)
        self.commit(p)
        remaining=self.host.c.active[1].bag.effect_handler.powers[9][0]
        self.assertGreater(remaining,0);self.assertLess(remaining,100000)

    def test_broken_shield_then_god_preserves_actual_resource_debit(self):
        self.role(5);shield=self.shield(1);god=self.god()
        self.peer.call(lambda:self.host.store.state.powers.update({0:(1,self.host.store.state.powers[0][1])}))
        self.refresh();p=self.prepare();self.assertFalse(p.value['defeat']);self.commit(p)
        self.assertFalse(shield.can_cancel(self.peer.current.scope))
        self.assertEqual(self.host.c.active[1].bag.effect_handler.powers[9][0],0)
        self.assertEqual(god.qls.runtime.ready_at,self.w.now+300)

    def test_real_player_dp_break_has_source_and_survives_relation_finish(self):
        import native_career_self_conditions as conditions
        from native_entry_world import snapshot
        self.role(1);p=self.prepare();self.assertEqual(p.value['plan']['new_dingli'][0],0)
        self.commit(p)
        def facts():return conditions.facts(self.peer.e,snapshot(self.host,dict(spell=0,flow=0,target=0,observe_only=True)))
        self.assertTrue(self.peer.call(facts)['source_dingli_broken'])
        self.assertFalse(self.peer.e.controlled(self.peer.actor))
        source=next(iter(self.peer.e._career_self_break_ready.values()))
        from native_player_combat_targets import PlayerTarget
        self.assertIs(type(source.attacker),PlayerTarget)
        self.assertEqual(source.attacker.snapshot.signature,self.grant.source_snapshot.signature)
        self.w.a.call(lambda:self.w.relations.finish(self.w.a.lease))
        self.assertTrue(self.peer.call(facts)['source_dingli_broken'])

    def test_unsupported_counter_rejects_before_damage_or_store(self):
        def guarded():
            e=self.peer.e;e.scope=self.peer.current.scope;e.state=e.fresh_state(e.scope)
            e.state['career_semantics']={'0':dict(statuses={'shangshan_guard':dict(until=self.w.now+5,source=18106001)},once=[],counters={})}
        self.peer.call(guarded);self.refresh();saved=self.host.store.path.read_bytes()
        self.assertFalse(self.peer.call(lambda:receiver.purepreflight(self.grant.target_snapshot,self.w.now))['ready'])
        with patch.object(receiver.damage,'quote',side_effect=AssertionError('unsupported counter reached quote')):
            with self.assertRaisesRegex(receiver.Unsupported,'shangshan_guard'):self.prepare()
        self.assertEqual(self.host.store.path.read_bytes(),saved)


if __name__=='__main__':unittest.main()
