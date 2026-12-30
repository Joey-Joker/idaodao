import copy,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_contract as p

class ArrestRulesTests(unittest.TestCase):
    def test_member_multiple_scales_cost_and_frozen_rewards(self):
        self.command['multiplier']=3;self.ctx.update(member_multiple=3,vitality_current=2400)
        quote=self.quote();self.assertEqual(quote['vitality_cost'],2400)
        self.assertEqual(quote['state_after']['active']['member_multiple'],3)
        context=self.finish_context(quote);context['member_multiple']=1
        finish=p.quote_arrest_finish(quote['state_after'],context,verify_progress=self.progress)
        self.assertEqual(finish['grants'],[dict(template_id=1000049,amount=3)])
        self.assertEqual(finish['practice_gain'],3600)
        self.ctx['member_multiple']=1
        with self.assertRaises(p.ContractRuleError):self.quote()
    def setUp(self):
        self.c=p.catalog();o=self.c.options(10001,130)
        self.ctx=dict(actor=7,level=130,now=100,day=20261101,alive=True,identity_unlocked=True,
            scene=dict(map_id=10001,instance_id=3,generation=5),service_npc_verified=True,
            service_npc_id=o['service_npc_id'],vitality_current=1000)
        self.command=dict(arrest_type=3,multiplier=1)
        self.selection=[dict(plane_row_id=int(s['choices'][0]['nId']),enemy_row_id=int(o['enemy_rows'][0]['nId']))for s in o['stations']]
    def build(self,b,c):
        stages=[]
        for s in b['stages']:
            stages.append(dict(index=s['index'],plane_row_id=s['plane_row_id'],play_type='APT_BATTLE',navigation_verified=True,
                targets=[dict(rid=100+s['index'],generation=1,spawn_token='spawn-'+str(s['index']),npc_id=s['allowed_npc_ids'][0],
                    owner=c['actor'],contract_id=b['id'],resource_verified=True,resource_sha256='a'*64)]))
        return dict(verified=True,source_id='test-verified-original-npcs',scene=dict(map_id=10001,instance_id=55,generation=6),stages=stages)
    def quote(self,state=None,**kw):
        args=dict(contract_id='server-owned-contract',selection=self.selection,build_scene=self.build);args.update(kw)
        return p.quote_arrest_start(state or {},self.command,self.ctx,**args)
    def progress(self,a,c):
        rows=[]
        for s in a['stages']:
            targets=[dict(rid=t['rid'],generation=t['generation'],spawn_token=t['spawn_token'],npc_id=t['npc_id'],
                dead=True,death_receipt='death-'+t['spawn_token'])for t in s['targets']]
            rows.append(dict(index=s['index'],play_type='APT_BATTLE',inside_original_region_verified=True,
                entered_at=100+s['index']*2,completed_at=101+s['index']*2,targets=targets))
        return dict(verified=True,contract_id=a['id'],actor=a['actor'],scene=a['scene'],stages=rows)
    def finish_context(self,q):
        c=copy.deepcopy(self.ctx);c['scene']=q['state_after']['active']['scene'];c['now']=120;return c
    def test_original_seven_maps_and_high_level_local_extension(self):
        maps={int(r['nMapId'])for r in self.c.arrest['ArrestPlanePathTable']}
        self.assertEqual(len(maps),7);self.assertNotIn(10011,maps)
        self.assertEqual(self.c.tier(31)['enArrestType'],'AT_LOW')
        self.assertEqual(self.c.tier(41)['enArrestType'],'AT_MEDIUM')
        self.assertTrue(self.c.options(10001,130)['high_level_local_extension'])
        for level in(30,201):
            with self.assertRaises(p.ContractRuleError):self.c.tier(level)
    def test_start_once_original_cost_five_real_battle_stations(self):
        q=self.quote();self.assertEqual(q['vitality_cost'],800);self.assertEqual(q['practice_gain'],0)
        self.assertEqual(q['grants'],[]);self.assertEqual(q['local_daily_chains'],4)
        after=p.apply_quote({},q,self.ctx);self.assertEqual(after['daily_used'],1)
        self.assertEqual(len(after['active']['stages']),5)
        with self.assertRaises(p.ContractRuleError):p.apply_quote(after,q,self.ctx)
        with self.assertRaises(p.ContractRuleError):self.quote(after)
    def test_finish_requires_whole_chain_then_only_original_one_star(self):
        q=self.quote();state=q['state_after'];ctx=self.finish_context(q)
        f=p.quote_arrest_finish(state,ctx,verify_progress=self.progress)
        self.assertEqual(f['vitality_cost'],0);self.assertEqual(f['practice_gain'],1200)
        self.assertEqual(f['grants'],[dict(template_id=1000049,amount=1)])
        self.assertEqual(f['money_grants'],[]);self.assertIsNone(f['identity_exp'])
        done=p.apply_quote(state,f,ctx,verify_progress=self.progress)
        self.assertFalse(done['active']);self.assertEqual(done['completed']['server-owned-contract'],120)
        with self.assertRaises(p.ContractRuleError):p.apply_quote(done,f,ctx,verify_progress=self.progress)
        with self.assertRaises(p.ContractRuleError):self.quote(done)
    def test_missing_current_world_proof_or_client_finish_cannot_pay(self):
        q=self.quote();ctx=self.finish_context(q)
        for proof in(lambda a,c:True,lambda a,c:dict(verified=True),lambda a,c:self.progress(a,c)|{'stages':[]}):
            with self.assertRaises(p.ContractRuleError):p.quote_arrest_finish(q['state_after'],ctx,verify_progress=proof)
        f=p.quote_arrest_finish(q['state_after'],ctx,verify_progress=self.progress)
        with self.assertRaises(p.ContractRuleError):p.apply_quote(q['state_after'],f,ctx)
    def test_npc_source_owner_generation_and_duplicate_death_rejected(self):
        q=self.quote();ctx=self.finish_context(q)
        def changed(field,value):
            def f(a,c):
                out=self.progress(a,c);out['stages'][0]['targets'][0][field]=value;return out
            return f
        for field,value in(('generation',2),('npc_id',1),('spawn_token','foreign'),('dead',False),('death_receipt','death-spawn-2')):
            with self.assertRaises(p.ContractRuleError):p.quote_arrest_finish(q['state_after'],ctx,verify_progress=changed(field,value))
        for field,value in(('owner',8),('resource_verified',False),('npc_id',1)):
            def bad(b,c):
                out=self.build(b,c);out['stages'][0]['targets'][0][field]=value;return out
            with self.assertRaises(p.ContractRuleError):self.quote(build_scene=bad)
    def test_nonbattle_stage_is_never_converted_and_nav_required(self):
        for field,value in(('play_type','APT_DEFEND'),('navigation_verified',False)):
            def bad(b,c):
                out=self.build(b,c);out['stages'][0][field]=value;return out
            with self.assertRaises(p.ContractRuleError):self.quote(build_scene=bad)
        row=next(r for r in self.c.arrest['ArrestEnemyNPCTable']if r['enPlayType']!='APT_BATTLE')
        self.selection[0]['enemy_row_id']=int(row['nId'])
        with self.assertRaises(p.ContractRuleError):self.quote()
    def test_stale_scene_dead_actor_service_cost_and_quota(self):
        q=self.quote()
        for field,value in(('alive',False),('service_npc_verified',False),('vitality_current',799),('service_npc_id',1)):
            ctx=copy.deepcopy(self.ctx);ctx[field]=value
            with self.assertRaises(p.ContractRuleError):p.quote_arrest_start({},self.command,ctx,
                contract_id='x',selection=self.selection,build_scene=self.build)
        with self.assertRaises(p.ContractRuleError):self.quote(dict(day=20261101,daily_used=4))
        self.ctx['day']+=1;self.assertEqual(self.quote(dict(day=20261101,daily_used=4))['state_after']['daily_used'],1)
        with self.assertRaises(p.ContractRuleError):p.apply_quote({},q,self.ctx)
    def test_canonical_state_and_frozen_original_sources(self):
        q=self.quote();state=q['state_after']
        for mutate in(lambda s:s['active']['stages'][0].update(play_type='APT_DEFEND'),
                      lambda s:s['active']['stages'][0].update(x=1),
                      lambda s:s['active']['stages'][0]['targets'][0].update(npc_id=1)):
            bad=copy.deepcopy(state);mutate(bad)
            with self.assertRaises(p.ContractRuleError):p.validate_arrest(bad)
        for bad in({'completed':{1:2}},{'day':1.0}):
            with self.assertRaises(p.ContractRuleError):p.validate_arrest(bad)

if __name__=='__main__':unittest.main()
