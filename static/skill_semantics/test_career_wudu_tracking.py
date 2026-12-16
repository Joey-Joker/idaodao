from pathlib import Path
import copy,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
from native_entry_runtime import _snapshot
from native_career_mechanic_facts import augment
from native_career_mechanic_dispatch import Builder
import native_career_wudu_tracking as tracking
import native_career_action_owner as owner_actions

class TrackingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profile=fixture.load_profiles(130)[5]
    def ready(self):
        p=copy.deepcopy(self.profile);p['_description_semantics_enabled']=True
        f=fixture.RouteCase(p);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills;b=r.boss
        f.route(17121901,800);f.drain();self.assertIn(b['actor'],r.wudu_tracking.marks)
        f.effect.powers[9]=(1000,f.effect.powers[9][1])
        ctx=_snapshot(r,dict(spell=17112001,flow=801,target=b['actor'],observe_only=True))
        facts=augment(r,e,ctx,root=17112001,flow=801,generation=e.generation+1,event_id='tracking-test:801')
        return f,r,e,ctx,facts
    def proposal(self,v,event='cast'):
        f,r,e,ctx,facts=v
        state=tracking.mirror_entry(e,ctx['scope'],e.fresh_state(ctx['scope']))
        builder=Builder(e.profile,state,facts);builder.add(event);batch=builder.finish()
        qctx=dict(facts,store_draft=copy.deepcopy(r.store.state))
        tp=tracking.prepare(r,e,batch.actions,builder.state,qctx)
        self.assertIsNotNone(tp)
        return tp,builder
    def action(self,v,tp,builder):
        f,r,e,ctx,facts=v
        return owner_actions.prepare_actions(r,e,list(tp.actions),builder.state,
            dict(facts,store_draft=tp.store,_career_wudu_tracking=tp),cooldowns=r.cooldowns)
    def test_real_mark_shenyi_consumption_uses_original_settler_once(self):
        v=self.ready();f,r,e,ctx,facts=v;before=copy.deepcopy((tracking._view(r.wudu_tracking),f.effect.powers,r.rng.getstate()))
        tp,b=self.proposal(v);tracking.validate(tp)
        self.assertEqual((tracking._view(r.wudu_tracking),f.effect.powers,r.rng.getstate()),before)
        self.assertEqual(tp.changes[9],(1000+3898*30//100,3898))
        r._commit(tp.store);tracking.installed(tp,committed_store=r.store.state)
        self.assertEqual(r.wudu_tracking.marks,{})
        after=f.effect.powers[9];f.clock.advance(10);r.wudu_tracking.poll()
        self.assertEqual(f.effect.powers[9],after)
    def test_player_target_type_gets_local_head_player_soul_recovery(self):
        v=self.ready();f,r,e,ctx,facts=v;target=r.boss['actor']
        from types import SimpleNamespace
        from native_player_combat_targets import PlayerTarget
        player=PlayerTarget(None,None,SimpleNamespace(signature='player-snapshot'),target,99,
            dict(actor=target,hp=tuple(r.boss['hp']),dingli=(1,1),enemy=True,visible=True,
                 alive=True,service=False,is_elite=False,is_boss=False),
            tuple(facts['target_position']),tuple(facts['target_position']))
        with patch.object(tracking,'selected',return_value=player),patch.object(tracking,'validate_target'):
            tp,b=self.proposal(v)
            tracking.validate(tp)
        self.assertEqual(tp.changes[9],(2169,3898))
    def test_soul_original_description_literal_runs_real_calculator_same_store(self):
        v=self.ready();f,r,e,ctx,facts=v;tp,b=self.proposal(v);action=self.action(v,tp,b)
        self.assertEqual(len(action.quotes),1)
        plan=action.quotes[0]['damage_plan'];self.assertGreater(plan['damage'],0)
        self.assertEqual(plan['skill_id'],17131101)
        self.assertEqual(plan['hits'][0]['life_damage_type'],1)
        oldrng=r.rng.getstate();owner_actions.validate(action,cooldowns=r.cooldowns);tracking.validate(tp)
        with patch.object(r.store,'_commit',wraps=r.store._commit)as write:r._commit(action.after_store_state)
        owner_actions.install_after_store(action,cooldowns=r.cooldowns,committed_store=r.store.state)
        tracking.installed(tp,committed_store=r.store.state)
        self.assertEqual(write.call_count,1);self.assertNotEqual(r.rng.getstate(),oldrng)
        self.assertEqual(f.effect.powers[9],tp.changes[9])
        self.assertEqual(r.boss['hp'],tuple(plan['new_hp']))
    def test_failed_store_keeps_real_status_pool_rng_and_hp_unchanged(self):
        v=self.ready();f,r,e,ctx,facts=v;tp,b=self.proposal(v);action=self.action(v,tp,b)
        before=copy.deepcopy((tracking._view(r.wudu_tracking),f.effect.powers,r.rng.getstate(),r.boss,e.state))
        disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('temporary consume disk failure')):
            with self.assertRaises(OSError):r._commit(action.after_store_state)
        self.assertEqual((tracking._view(r.wudu_tracking),f.effect.powers,r.rng.getstate(),r.boss,e.state),before)
        self.assertEqual(r.store.path.read_bytes(),disk)
    def test_unowned_mark_never_fabricates_damage_or_twentypercent(self):
        v=self.ready();f,r,e,ctx,facts=v;tp,b=self.proposal(v)
        r.wudu_tracking.remove_target(r.boss['actor'])
        with self.assertRaisesRegex(ValueError,'mark owner'):tracking.validate(tp)
    def test_actual_expiry_uses_same_settle_and_cancels_next_original_poll(self):
        v=self.ready();f,r,e,ctx,facts=v;f.clock.advance(10)
        facts['now']=f.clock();facts['targets']={str(r.boss['actor']):dict(alive=True,enemy=True,visible=True)}
        tp,b=self.proposal(v,'tick');self.assertEqual(tp.changes[9],(1000+3898*30//100,3898))
        r._commit(tp.store);tracking.installed(tp,committed_store=r.store.state)
        after=f.effect.powers[9];r.wudu_tracking.poll();self.assertEqual(f.effect.powers[9],after)
    def test_install_without_actual_store_replacement_is_rejected(self):
        v=self.ready();tp,b=self.proposal(v)
        with self.assertRaisesRegex(ValueError,'Store replacement'):
            tracking.installed(tp,committed_store=v[1].store.state)
    def test_real_reimplant_settles_old_once_and_new_expiry_stays_single(self):
        v=self.ready();f,r,e,ctx,facts=v;f.clock.advance(1)
        facts.update(root=17121901,phase=17121901,now=f.clock(),hit=True,damage=1,killed=False,event_id='actual-reimplant-test')
        tp,b=self.proposal(v,'hit');self.assertEqual(len(tp.soul_receipts),1)
        self.assertEqual(len(tp.after.marks),1)
        r._commit(tp.store);tracking.installed(tp,committed_store=r.store.state)
        after=f.effect.powers[9];f.clock.advance(9);r.wudu_tracking.poll()
        self.assertEqual(f.effect.powers[9],after)
        f.clock.advance(1);r.wudu_tracking.poll()
        self.assertEqual(f.effect.powers[9],(min(after[1],after[0]+after[1]//5),after[1]))
    def test_hit_after_deadline_settles_old_mark_as_expired_before_reimplant(self):
        v=self.ready();f,r,e,ctx,facts=v;target=r.boss['actor'];_,deadline=r.wudu_tracking.marks[target]
        f.clock.advance(deadline-f.clock())
        facts.update(root=17121901,phase=17121901,now=f.clock(),hit=True,damage=1,killed=False,event_id='late-reimplant-test')
        tp,b=self.proposal(v,'hit');action=self.action(v,tp,b)
        self.assertEqual(len(tp.soul_receipts),1)
        self.assertEqual(tp.handled[0]['reason'],'expiry')
        self.assertEqual(len(action.quotes),1)
        self.assertEqual(tp.changes[9],(2169,3898))
        self.assertEqual(tp.after.marks[target][1],deadline+10)
    def test_public_real_ownership_implant_then_shenyi_consumes_same_mark(self):
        from static.combat import test_entry_world as public
        public.WorldEntryTests.setUpClass();f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        w=f.w;e=f.skills.entry_skills;e.profile['_description_semantics_enabled']=True;e._refresh_resources()
        from native_entry_world import snapshot
        from static.world_mobs.test_world_mob_runtime import request
        raw=request(17121901,804,f.f.target());self.assertIsNone(w.preflight(0x172,raw))
        ctx=snapshot(w,dict(spell=17121901,flow=804,target=0,observe_only=True))
        facts=augment(w,e,ctx,root=17121901,flow=804,generation=1,event_id='public-real-target-hit')
        builder=Builder(e.profile,e.fresh_state(ctx['scope']),facts)
        builder.add('hit',hit=True,damage=1,killed=False)
        tp=tracking.prepare(w,e,builder.finish().actions,builder.state,dict(facts,store_draft=copy.deepcopy(w.store.state)))
        self.assertIsNotNone(tp);self.assertIsNone(tp.source)
        with self.assertRaisesRegex(ValueError,'Store replacement'):tracking.installed(tp,committed_store=w.store.state)
        w.store._commit(tp.store);tracking.installed(tp,committed_store=w.store.state)
        self.assertEqual(set(getattr(w,tracking.ATTR).marks),{ctx['target']})
        f.effect.powers[9]=(1000,3898)
        raw=request(17112001,805,f.f.target());self.assertIsNone(w.preflight(0x172,raw))
        ctx=snapshot(w,dict(spell=17112001,flow=805,target=0,observe_only=True))
        facts=augment(w,e,ctx,root=17112001,flow=805,generation=2,event_id='public-actual-shenyi')
        state=tracking.mirror_entry(e,ctx['scope'],e.fresh_state(ctx['scope']))
        builder=Builder(e.profile,state,facts);builder.add('cast')
        consume=tracking.prepare(w,e,builder.finish().actions,builder.state,dict(facts,store_draft=copy.deepcopy(w.store.state)))
        self.assertEqual(consume.changes[9],(1779,3898))
        w.store._commit(consume.store);tracking.installed(consume,committed_store=w.store.state)
        self.assertEqual(getattr(w,tracking.ATTR).marks,{})
    def test_public_owned_mark_feique_uses_original_pursuit_path_without_teleport_or_settlement(self):
        from static.combat import test_entry_world as public
        public.WorldEntryTests.setUpClass();f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        w=f.w;e=f.skills.entry_skills;e.profile['_description_semantics_enabled']=True;e._refresh_resources()
        from native_entry_world import snapshot
        from static.world_mobs.test_world_mob_runtime import request
        raw=request(17121901,806,f.f.target());w.preflight(0x172,raw)
        ctx=snapshot(w,dict(spell=17121901,flow=806,target=0,observe_only=True))
        facts=augment(w,e,ctx,root=17121901,flow=806,generation=1,event_id='public-mark-pursuit-source')
        builder=Builder(e.profile,e.fresh_state(ctx['scope']),facts);builder.add('hit',hit=True,damage=1,killed=False)
        tp=tracking.prepare(w,e,builder.finish().actions,builder.state,dict(facts,store_draft=copy.deepcopy(w.store.state)))
        w.store._commit(tp.store);tracking.installed(tp,committed_store=w.store.state)
        before=copy.deepcopy((w._sample(),tracking._view(getattr(w,tracking.ATTR)),f.effect.powers))
        raw=request(17104001,807,f.f.target());self.assertIsNone(w.preflight(0x172,raw))
        from native_career_dedicated_bridge import prepare_wudu
        p=prepare_wudu(w,e,f.skills.wudu_advanced,17104001,807,0,f.f.target())
        self.assertEqual(p.source_after['last']['visual_branch'],17104201)
        self.assertEqual(p.source_after['last']['pursuit']['target'],f.f.target())
        self.assertEqual((w._sample(),tracking._view(getattr(w,tracking.ATTR)),f.effect.powers),before)
    def test_production_action_owner_soul_kill_same_store_journal_installs_without_poststore_error(self):
        v=self.ready();f,r,e,ctx,facts=v;b=r.boss
        b['hp']=(1,b['hp'][1]);draft=copy.deepcopy(r.store.state)
        draft.travel['instance']['hp'][str(b['actor'])]=list(b['hp']);r._commit(draft)
        facts['target_hp_before']=b['hp'];facts['target_powers'][0]=b['hp']
        state=tracking.mirror_entry(e,ctx['scope'],e.fresh_state(ctx['scope']))
        builder=Builder(e.profile,state,facts);builder.add('cast')
        action=owner_actions.prepare_actions(r,e,builder.finish().actions,builder.state,
            dict(facts,store_draft=copy.deepcopy(r.store.state)),cooldowns=r.cooldowns)
        self.assertEqual(len(action.external_wudu),1);self.assertEqual(len(action.death_requests),1)
        death=action.death_requests[0];self.assertTrue(death['quote']['damage_plan']['killed'])
        proposed=copy.deepcopy(action.after_store_state);instance=proposed.travel['instance']
        instance['dead'].append(b['actor'])
        import dungeon_journal
        dungeon_journal.death(proposed,r.instance,instance['map_id'],b['row']['boss_id'],[],final=False)
        owner_actions.validate(action,cooldowns=r.cooldowns)
        owner_actions.validate_store_draft(action,proposed,death_owner_prepared=(death['receipt'],))
        with patch.object(r.store,'_commit',wraps=r.store._commit)as writes:
            r._commit(proposed)
        result=owner_actions.install_after_store(action,cooldowns=r.cooldowns,
            committed_store=r.store.state,death_owner_prepared=(death['receipt'],))
        self.assertEqual(writes.call_count,1);self.assertEqual(b['hp'][0],0)
        self.assertEqual(r.wudu_tracking.marks,{})
        self.assertEqual(f.effect.powers[9],(2169,3898))
        self.assertTrue(result['packets'])
    def test_source_owned_death_and_scene_cleanup_never_settle_or_write_store(self):
        v=self.ready();f,r,e,ctx,facts=v;before=f.effect.powers[9];disk=r.store.path.read_bytes()
        target=r.boss['actor'];packets=tracking.cleanup(r,target)
        self.assertTrue(packets);self.assertEqual(r.wudu_tracking.marks,{})
        self.assertEqual(tracking.cleanup(r,target),[])
        self.assertEqual(f.effect.powers[9],before);self.assertEqual(r.store.path.read_bytes(),disk)
        # Scene cleanup uses original clear and suppresses released-scene bytes.
        f,r,e,ctx,facts=self.ready();before=f.effect.powers[9];disk=r.store.path.read_bytes()
        self.assertTrue(r.wudu_tracking.marks)
        self.assertEqual(tracking.cleanup(r,scene_released=True),[])
        self.assertEqual(r.wudu_tracking.marks,{})
        self.assertEqual(f.effect.powers[9],before);self.assertEqual(r.store.path.read_bytes(),disk)
    def test_real_shenyi_request_consumes_actual_mark_with_one_store_no_expiry_double_refund(self):
        f,r,e,ctx,facts=self.ready();before=r.boss['hp'][0]
        with patch.object(r.store,'_commit',wraps=r.store._commit)as writes:f.route(17112001,816)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(writes.call_count,1);self.assertLess(r.boss['hp'][0],before)
        self.assertEqual(f.effect.powers[9],(2169,3898));self.assertEqual(r.wudu_tracking.marks,{})
        f.clock.advance(10);f.skills.poll_replies()
        self.assertEqual(f.effect.powers[9],(2169,3898))
    def test_real_entry_poll_settles_actual_expiry_poison_and_twentypercent_same_store(self):
        f,r,e,ctx,facts=self.ready();before=r.boss['hp'][0];f.clock.advance(10)
        with patch.object(r.store,'_commit',wraps=r.store._commit)as writes:f.skills.poll_replies()
        self.assertEqual(writes.call_count,1);self.assertEqual(r.wudu_tracking.marks,{})
        self.assertEqual(f.effect.powers[9],(2169,3898));self.assertLess(r.boss['hp'][0],before)

if __name__=='__main__':unittest.main()
