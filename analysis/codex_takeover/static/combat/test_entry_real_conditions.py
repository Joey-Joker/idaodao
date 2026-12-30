"""Fresh source gates and owned offline windows through normal typed casts."""
from pathlib import Path
import copy,json,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE.parents[1]),str(HERE)]
import audit_normal_skill_routes as audit
import native_fusion
from native_entry_skills import resources

class RealEntryConditionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles=audit.load_profiles(200);audit.fixture.RuntimeTests.setUpClass()
    def case(self,career,fusion=None):
        profile=self.profiles[career]
        if fusion:
            option=next(r for r in native_fusion.options(career)if r['target']==fusion)
            profile=native_fusion.compose_profile(profile,dict(version=1,selected_serial=option['serial'],backup=[]))
        c=audit.RouteCase(profile);self.addCleanup(c.close);return c
    def test_exact_fusion_capture_is_not_replaced_by_unknown_empty_gates(self):
        original=json.loads((HERE.parent/'learning/5aa04bf06ca9409c98864b9e1849ac20_joint_fusion_motion.json').read_bytes())
        index={r['id']:r for r in original['conditions']['rows']}
        for root in(17150001,17150011,14405009,11150405,11150411,11132001,11132005):
            self.assertEqual(resources()['rows'][root]['functions'],index[root]['functions'])
        c=self.case(5,17150011)
        self.assertEqual(c.skills.entry_skills.row(17150011)['functions'],index[17150011]['functions'])
    def test_original_pvp_fusion_rejects_npc_before_resources_or_receipt(self):
        c=self.case(5,17150011);disk=c.store.path.read_bytes();powers=copy.deepcopy(c.effect.powers);hp=c.r.boss['hp']
        c.route(17150011,2);e=c.skills.entry_skills
        self.assertFalse(e.last_result['accepted']);self.assertIn('NeedsStatusFunc',e.last_result['reason'])
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.effect.powers,powers);self.assertEqual(c.r.boss['hp'],hp)
        self.assertIsNone(e.pending);self.assertNotIn((17150011,2),e.seen)
    def test_original_pve_fusion_still_accepts_npc_and_preserves_real_gates(self):
        c=self.case(5,17150001);c.route(17150001,2);e=c.skills.entry_skills
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[17150002,17150003])
        context=e.authority('snapshot',dict(spell=17150001,flow=3,target=c.r.boss['actor']))
        context['target_is_player']=True
        with self.assertRaisesRegex(ValueError,'NeedsStatusFunc'):e.check(e.row(17150001),e.fresh_state(context['scope']),context)
    def test_native_template_categories_are_not_overwritten_by_offline_window(self):
        c=self.case(7);e=c.skills.entry_skills
        with patch('native_career_enhancements.buff_material',return_value={'definition':{'group':121180,'categories':[0,0,0,0]}}):
            c.route(12118001,2)
        actual=e.state['buffs'][str(e.actor)]['121180']
        self.assertEqual(actual['categories'],[0,0,0,0]);self.assertEqual(actual['original_lifetime_literal'],0)
        self.assertEqual(actual['lifetime_policy'],'offline-scene-until-clear')
        self.assertTrue(e.members(e.state,e.actor,'Category',17,c.clock()))
        c.clock.advance(5.01)
        self.assertFalse(e.members(e.state,e.actor,'Category',17,c.clock()))
        self.assertTrue(e.members(e.state,e.actor,'Group',121180,c.clock()))
        disk=c.store.path.read_bytes();c.route(12106001,3)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
        e.clear();self.assertIsNone(e.state)
    def test_bind_buff_does_not_imply_original_airborne_label(self):
        c=self.case(0);e=c.skills.entry_skills;context=e.authority('snapshot',dict(spell=18103001,flow=2,target=c.r.boss['actor']))
        state=e.fresh_state(context['scope']);e.add_buff(state,context['target'],1004,2000,[])
        cell=dict(operation_name='IsHaveLabel',arguments=[dict(value=v)for v in('EventSource','EventTarget','1')])
        self.assertFalse(e.condition([cell],state,context))
        self.assertTrue(e.members(state,context['target'],'Group',1004,c.clock()))
    def test_new_accepted_entry_clears_old_career_driver_windows(self):
        for career,root,attribute,method in((5,17101001,'wudu_advanced','on_other_cast'),(0,18103001,'zhenwu_window','on_cast')):
            c=self.case(career);window=getattr(c.skills,attribute)
            with patch.object(window,method,wraps=getattr(window,method))as called:
                c.route(root,2)
            self.assertTrue(c.skills.entry_skills.last_result['accepted'])
            called.assert_called_once_with(root)
    def test_tang_original_category_gate_requires_short_owned_offline_prerequisite(self):
        c=self.case(4,14405009);e=c.skills.entry_skills;disk=c.store.path.read_bytes()
        c.route(14405009,2);self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
        c.route(14109001,3)
        self.assertTrue(e.members(e.state,e.actor,'Category',9,c.clock()))
        self.assertFalse(any(9 in b['categories']for b in e.state['buffs'].get(str(e.actor),{}).values()))
        c.route(14405009,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        c.clock.advance(5.01);self.assertFalse(e.members(e.state,e.actor,'Category',9,c.clock()))
    def test_zero_source_shendao_xp_is_explicit_temporary_offense_not_fake_coefficients(self):
        root=19140001;c=self.case(resources()['entries'][root]['career']);e=c.skills.entry_skills
        proposal=copy.deepcopy(c.store.state);proposal.powers[4]=(500,1000);c.store._commit(proposal);c.effect.powers[4]=(500,1000)
        before=c.r._player(c.f.terrain.point);original=copy.deepcopy(c.profile);c.route(root,2)
        raw=c.skills.poll_replies();c.r.accepted(raw)
        after=c.r._player(c.f.terrain.point)
        self.assertEqual(after.stats.external_attack,tuple(v*1.2 for v in before.stats.external_attack))
        self.assertEqual(after.stats.internal_attack,tuple(v*1.2 for v in before.stats.internal_attack))
        self.assertEqual(c.store.state.powers[4],(0,1000));self.assertEqual(c.profile,original)
        c.clock.advance(10.01);self.assertEqual(c.r._player(c.f.terrain.point).stats.external_attack,before.stats.external_attack)
    def test_changing_selected_enhancement_cancels_old_issued_phase(self):
        c=self.case(0);e=c.skills.entry_skills;c.route(18103001,2);raw=c.skills.poll_replies();hp=c.r.boss['hp']
        changed=copy.deepcopy(c.profile);changed['_knack_deco_groups']=[9990001]
        e.update_profile(changed)
        self.assertIsNone(e.pending);self.assertIsNone(e.authorize(next(p for p in raw if int.from_bytes(p[4:8],'big')==0x15f)))
        c.r.accepted(raw);self.assertEqual(c.r.boss['hp'],hp)
    def test_tianxiang_original_buff_cast_edges_give_single_heal_stage_and_final_cost(self):
        c=self.case(7);e=c.skills.entry_skills;c.route(12118001,1)
        original=copy.deepcopy(c.profile);proposal=copy.deepcopy(c.store.state);maximum=proposal.powers[0][1]
        proposal.powers[0]=(max(1,maximum//10),maximum);c.store._commit(proposal);c.effect.powers.update(proposal.powers)
        boss_hp=c.r.boss['hp'];seen=[];hp=[]
        for flow in(2,3,4):
            c.route(12106001,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual(len(e.pending['plan']['stages']),1)
            sid=e.pending['plan']['stages'][0]['skill'];seen.append(sid)
            self.assertNotIn(sid,c.skills.spells)
            raw=c.skills.poll_replies();c.r.accepted(raw);hp.append(c.store.state.powers[0][0]);c.clock.advance(20.01)
        self.assertEqual(seen,[12106101,12106301,12106401]);self.assertGreater(hp[0],maximum//10)
        self.assertEqual(hp[1],hp[0]);self.assertGreaterEqual(hp[2],hp[1])
        self.assertEqual(c.effect.powers[9],(70,100));self.assertEqual(c.r.boss['hp'],boss_hp);self.assertEqual(c.profile,original)
        self.assertFalse(e.members(e.state,e.actor,'Category',17,c.clock()))
        disk=c.store.path.read_bytes();c.route(12106001,5);self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
    def test_altered_entry_phase_cannot_fall_back_to_generic_root_aggregation(self):
        from skill_protocol import build_cast_visual_probe
        c=self.case(0);c.route(18103001,2);raw=c.skills.poll_replies();e=c.skills.entry_skills
        sid=e.pending['plan']['stages'][0]['skill'];forged=build_cast_visual_probe(sid,e.actor,2,routine=0x101,caster_direction=.5)
        hp=c.r.boss['hp'];disk=c.store.path.read_bytes()
        self.assertEqual(c.r.accepted([forged]),[]);self.assertEqual(c.r.boss['hp'],hp);self.assertEqual(c.store.path.read_bytes(),disk)
        self.assertTrue(any(k=='dungeon_hit_rejected'and v['reason']=='entry_visual_without_issued_token'for k,v in c.events))
        c.r.accepted(raw);self.assertLess(c.r.boss['hp'][0],hp[0])
    def test_zero_source_wanxiang_ward_reduces_real_counterattack_without_base_stat_edit(self):
        import random
        plain=self.case(13);plain.r.rng=random.Random(1);plain_before=plain.store.state.powers[0][0]
        self.assertTrue(plain.r._attack(plain.f.terrain.point));plain_damage=plain_before-plain.store.state.powers[0][0]
        c=self.case(13);e=c.skills.entry_skills;original=copy.deepcopy(c.profile);c.route(11170060,1)
        while e.pending:
            c.r.accepted(c.skills.poll_replies());c.clock.advance(.81)
        c.route(11161501,2);self.assertTrue(e.last_result['accepted']);c.r.accepted(c.skills.poll_replies())
        self.assertEqual(c.effect.powers[9],(70,100));self.assertEqual(c.r._player(c.f.terrain.point).stats.dingli_absorb,.2)
        c.r.rng=random.Random(1);before=c.store.state.powers[0][0];self.assertTrue(c.r._attack(c.f.terrain.point))
        damage=before-c.store.state.powers[0][0]
        self.assertGreater(plain_damage,0);self.assertGreater(damage,0);self.assertLess(damage,plain_damage)
        self.assertEqual(c.profile,original);self.assertEqual(c.store.state.powers[0][1],plain.store.state.powers[0][1])
        c.clock.advance(8.01);self.assertEqual(c.r._player(c.f.terrain.point).stats.dingli_absorb,0)
    def test_first_skills_snapshot_honors_trusted_profile_entry_rank(self):
        from skill_protocol import decode_learn_all
        profile=copy.deepcopy(self.profiles[0]);sid=profile['skills'][0]
        profile['skill_entries']=[dict(group_id=s,level=3 if s==sid else 1,skill_id=s,type=0)for s in profile['skills']]
        c=audit.RouteCase(profile);self.addCleanup(c.close)
        actor,entries=decode_learn_all(c.skills.learn_packet)
        self.assertEqual(actor,c.skills.actor);self.assertEqual(next(r.level for r in entries if r.skill_id==sid),3)
        self.assertEqual(c.profile,profile)
    def test_fresh_native_height_overrides_explicit_offline_air_fallback_without_inventing_isair(self):
        c=self.case(0);e=c.skills.entry_skills;context=e.authority('snapshot',dict(spell=18103001,flow=2,target=c.r.boss['actor']))
        state=e.fresh_state(context['scope']);state['air_until']=c.clock()+2
        cell=dict(operation_name='CompareHeight',arguments=[dict(value=v)for v in('EventSource','>','300')])
        self.assertTrue(e.condition([cell],state,context))
        context['native_height']=0;self.assertFalse(e.condition([cell],state,context))
        state['air_until']=0;context['native_height']=450;self.assertTrue(e.condition([cell],state,context))
        self.assertFalse(e.condition([dict(operation_name='IsAir',arguments=[dict(value='EventSource')])],state,context))
        context['native_height']=-1
        with self.assertRaises(ValueError):e.condition([cell],state,context)

if __name__=='__main__':unittest.main()
