"""暴雨七杀长提示、真实来源门槛与原物理回调的窄契约。"""
from pathlib import Path
from types import SimpleNamespace
import copy,json,sys,unittest

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import native_tangmen_mechanics as tm
from native_career_tangmen_channels import BAOYU,source_row

ACTOR=101;TARGET=202;PUPPET=0x1f000000000065;SCOPE=(ACTOR,10001,'baoyu-qisha-contract',0)


class BaoyuQishaContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.decos=json.loads((CORE/'static/knack/deco_groups.json').read_text(encoding='utf8'))
        cls.tails=json.loads((CORE/'static/skill_semantics/knack_tail_material.json').read_text(encoding='utf8'))['rows']

    def profile(self,*kids):
        groups=[tm.KNACK[k]for k in kids]
        return dict(id=4,skills=[BAOYU,14111001,14124001],_description_semantics_enabled=True,
                    _knack_deco_groups=groups,deco_ids=sorted({v for g in groups for v in self.decos['groups'][str(g)]}))

    def context(self,**values):
        puppet=dict(actor=PUPPET,owner=ACTOR,scope=SCOPE,identity_verified=True,pose_fresh=True,
                    state_verified=True,revision_kind='state_transition',revision=1,mode='placed',
                    position=[500,0,0,0],ground_verified=True,arrived=True,displayed=False)
        out=dict(scope=SCOPE,powers={0:(100,1000),1:(50,100),3:(100,100),9:(100,200)},now=10.,
                 root=BAOYU,flow=1,generation=1,ordinal=1,event_id='actual-baoyu',accepted=True,
                 target=TARGET,target_is_player=False,target_is_elite=False,position=[0,0,0,0],
                 puppet=puppet,damage_source='puppet',damage_source_actor=PUPPET,puppet_attack_proven=True)
        out.update(values);return out

    def test_qisha_cast_is_puppet_only_without_substitute_bonus_or_child_permission(self):
        profile=self.profile(43003);state=dict(career_semantics={});context=self.context()
        plan=tm.evaluate('cast',profile,state,context);after=plan.install(state)
        channel=after['career_semantics']['4']['statuses']['baoyu']
        self.assertEqual((channel['mode'],channel['actor'],channel['replacement_bonus']),('puppet_only',PUPPET,1))
        self.assertEqual(channel['until'],14)
        action,=[a for a in plan.actions if a.get('feature')=='baoyu.channel']
        self.assertEqual((action['mode'],action['puppet_actor'],action['interval_ms']),('puppet_only',PUPPET,600))
        self.assertFalse(action['new_child_permission']);self.assertTrue(action['no_synthetic_hits'])
        self.assertFalse(any(a.get('feature','').startswith('substitute.')for a in plan.actions))
        self.assertNotIn('self_substitute',after['career_semantics']['4']['statuses'])
        self.assertNotIn(14111200,profile['_knack_deco_groups']);self.assertNotIn(14405005,profile['skills'])

    def test_qisha_triples_npc_damage_and_keeps_player_base_multiplier(self):
        profile=self.profile(43003);state=dict(career_semantics={})
        state=tm.evaluate('cast',profile,state,self.context()).install(state)
        for player,expected in ((False,3),(True,1),(None,1)):
            with self.subTest(target_is_player=player):
                plan=tm.evaluate('before_damage',profile,state,self.context(now=10.1,target_is_player=player))
                self.assertEqual(plan.modifiers.get('damage_multiplier',1),expected)
                self.assertNotIn('substitute.qisha_damage',plan.handled)
                if player is False:self.assertIn('baoyu.qisha_npc_damage',plan.handled)
                if player is None:
                    self.assertTrue(any(a['kind']=='defer_mechanic'and a.get('feature')=='baoyu.qisha_npc_damage'for a in plan.actions))

    def test_qisha_rejects_body_unproved_attack_and_changed_puppet(self):
        profile=self.profile(43003);state=dict(career_semantics={})
        state=tm.evaluate('cast',profile,state,self.context()).install(state)
        foreign=dict(self.context()['puppet'],actor=PUPPET+1)
        for values in (dict(damage_source='owner'),dict(puppet_attack_proven=False),dict(puppet=foreign),dict(puppet=None)):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    tm.evaluate('before_damage',profile,state,self.context(now=10.1,**values))

    def test_substitute_selection_does_not_supply_baoyu_qisha_qualification(self):
        for kids in ((),(42903,),(43004,)):
            with self.subTest(kids=kids):
                profile=self.profile(*kids);state=dict(career_semantics={})
                state=tm.evaluate('cast',profile,state,self.context()).install(state)
                channel=state['career_semantics']['4']['statuses']['baoyu']
                source='puppet'if channel['mode']=='puppet_only'else'owner'
                for player in (False,True):
                    plan=tm.evaluate('before_damage',profile,state,self.context(now=10.1,damage_source=source,target_is_player=player))
                    self.assertNotIn('baoyu.qisha_npc_damage',plan.handled)
                    self.assertEqual(plan.modifiers.get('damage_multiplier',1),1)

    def test_qisha_puppet_skill_releases_existing_puppet_binding(self):
        profile=self.profile(43003)
        state=dict(career_semantics={'4':dict(statuses=dict(bind=dict(target=TARGET,until=15)),once=[],counters={})})
        plan=tm.evaluate('cast',profile,state,self.context())
        self.assertNotIn('bind',plan.install(state)['career_semantics']['4']['statuses'])
        action,=[a for a in plan.actions if a.get('feature')=='bind.cancel'and a['kind']=='clear_owned_control']
        self.assertEqual((action['target'],action['source_root']),(TARGET,14112001))

    def test_missing_child_filter_preserves_physical_callbacks_and_gcd_operands(self):
        profile=self.profile(43003);tail=self.tails['14201423']['tail'];gcd=self.tails['14201425']['tail']
        self.assertEqual(self.decos['groups']['14201423'],[14201423,14201425])
        for phrase in ('傀儡替代自身释放','对非玩家目标伤害提高200%','暴雨梨花变为傀儡技能'):
            self.assertIn(phrase,tail['tips'])
        self.assertEqual((gcd['gcd_groups'],gcd['gcd_lengths'],gcd['gcd_factors']),
                         ([0,11,3],[0,0,0],[0,0,1]))
        row=dict(id=BAOYU,functions=copy.deepcopy(tail['functions']),effective_knack_gcd={
            k:dict(row_id=14201425,operation=2,operands=copy.deepcopy(gcd[k]))
            for k in ('gcd_groups','gcd_lengths','gcd_factors')})
        original=copy.deepcopy(row);entry=SimpleNamespace(profile=profile,rows={BAOYU:row})
        result=source_row(entry,BAOYU,row)
        self.assertEqual(row,original);self.assertEqual(result['effective_knack_gcd'],row['effective_knack_gcd'])
        for callback in ('NeedsCostExtraFunc','NeedsStatusFunc','PreCastFunc'):
            self.assertEqual(result['functions'][callback],row['functions'][callback])
        expected=copy.deepcopy(row['functions']['LogicFunc'])
        for frame in expected['frames']:
            frame['operations']=[op for op in frame['operations']if not(op['operation_name']=='CastSkill'
                and [a['value']for a in op['arguments']]==['EventSource','EventSource','14405005','0','0'])]
        self.assertEqual(result['functions']['LogicFunc'],expected)
        removed=result['_career_tangmen_missing_callback']
        self.assertEqual(removed['child'],14405005);self.assertFalse(removed['child_permission'])
        self.assertEqual(len(removed['operations']),1)
        entry.rows[14405005]=object()
        self.assertIs(source_row(entry,BAOYU,row),row)


if __name__=='__main__':unittest.main()
