"""道生已付款阶段的轻量契约；不代替网络与Store验证。"""
import copy,unittest
from dataclasses import replace
from static.skill_semantics import test_player_combat_phase as fixture
from static.skill_semantics.player_daosheng_20261117 import test_drinking_projection as drinking_fixture
import native_player_combat_daosheng as daosheng
import native_zhenwu_mechanics as mechanics
import native_career_sequence as sequence


class PaidSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.PlayerSourceTests.setUpClass()

    def setUp(self):
        self.f=fixture.PlayerSourceTests();self.f.setUp();f=self.f;root=daosheng.ROOT
        f.o.store.state.shenbing=dict(rows={},qls_enabled=0,last_toggle=0)
        cast=f.o.casts.pop((fixture.phase.ROOT,10));f.o.casts[(root,10)]=cast
        f.issued.update(root=root,skill=root);f.context['root']=root

    def paid(self):
        f=self.f;root=daosheng.ROOT;f.status('chongying_armed')
        context=dict(copy.deepcopy(f.context),root=root,phase=root,flow=10,generation=f.e.generation+1,
            ordinal=0,now=f.now,accepted=True,event_id='paid-daosheng')
        mechanic=mechanics.evaluate('cast',f.e.profile,f.e.state,context)
        self.assertEqual(mechanic.power_changes()[10],(0,3))
        base=sequence.base_plan(f.e,root,10,0,context,mechanic=mechanic)
        proposed=sequence.prepare(f.e,base,mechanic,context);plan=sequence.adapted_plan(proposed)
        sequence.committed(f.e,plan)
        f.e.state=mechanic.install(plan['state']);f.e.generation=plan['generation'];f.e.scope=plan['scope']
        f.effect.powers.update(mechanic.power_changes());f.context['powers']=copy.deepcopy(f.effect.powers)
        cast=f.o.casts[(root,10)];cast['entry_generation']=f.e.generation;cast['entry_scope']['generation']=f.e.generation
        f.issued.update(generation=f.e.generation,career_sequence=sequence.phase_annotation(plan,1))
        return proposed

    def hit(self,source):
        return mechanics.evaluate('hit',self.f.e.profile,source.before_state,
            dict(source.facts,hit=True,actual_hit_count=1,damage=1,killed=False,critical=False,blocked=False))

    def test_paid_phase_retains_range_and_suppression_after_short_status_expires(self):
        f=self.f;p=self.paid();f.now+=6;f.issued['expires']=f.now+5
        f.context['target_position']=(2500,0,100,0)
        source=f.source();self.assertTrue(source.facts['zhenwu_empowered_daosheng'])
        self.assertEqual(source.facts['daosheng_sequence_sha256'],p.payload_sha256)
        self.assertEqual(source.row['selection']['distanceMax'],2500)
        self.assertTrue(fixture.phase.validate_source(source))
        self.assertTrue(any(a['kind']=='control'and a['feature']=='chongying.daosheng_suppress'for a in self.hit(source).actions))
        self.assertEqual(f.e.stage_row(daosheng.ROOT,daosheng.ROOT)['selection']['distanceMax'],2000)

    def test_plain_phase_ignores_unowned_short_empowerment_status(self):
        f=self.f;f.status(f'empowered:{daosheng.ROOT}:1:10');source=f.source()
        self.assertIs(source.facts['zhenwu_empowered_daosheng'],False)
        self.assertEqual(source.row['selection']['distanceMax'],2000)
        self.assertFalse(any(a['kind']=='control'for a in self.hit(source).actions))

    def test_paid_flag_or_range_mutation_invalidates_original_sequence(self):
        f=self.f;p=self.paid();before=copy.deepcopy(p.plan)
        p.plan[daosheng.FLAG]=False
        with self.assertRaises(ValueError):f.source()
        p.plan.clear();p.plan.update(copy.deepcopy(before))
        p.plan['stages'][0]['row']['selection']['distanceMax']+=1
        with self.assertRaises(ValueError):f.source()

    def test_armed_preview_is_pure_and_requires_available_three_yang(self):
        f=self.f;f.status('chongying_armed');f.context['target_position']=(2500,0,100,0)
        before=copy.deepcopy((f.e.state,f.effect.powers))
        self.assertEqual(fixture.phase.preflight_source(f.o,f.e,f.context)['maximum_range'],2500)
        self.assertEqual((f.e.state,f.effect.powers),before)
        f.effect.powers[10]=(2,3);f.context['powers']=copy.deepcopy(f.effect.powers)
        with self.assertRaises(ValueError):fixture.phase.preflight_source(f.o,f.e,f.context)


class DrinkingRangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):drinking_fixture.DrinkingProjectionTests.setUpClass()

    def setUp(self):
        self.f=drinking_fixture.DrinkingProjectionTests();self.f.setUp()

    def test_paid_range_changes_only_selection_and_original_drinking_coefficients(self):
        f=self.f;original=copy.deepcopy(f.caster.skill_catalog)
        f.facts.update(zhenwu_empowered_daosheng=True,daosheng_sequence_sha256='a'*64)
        data=copy.deepcopy(original);data['nodes'][str(daosheng.ROOT)]['selection']['distanceMax']+=500
        f.caster=replace(f.caster,skill_catalog=data);p=f.prepare()
        self.assertTrue(p.empowered);self.assertTrue(p.qualified);self.assertTrue(f.validate(p))
        expected=copy.deepcopy(data)
        for key in drinking_fixture.drinking.FIELDS:expected['nodes'][str(daosheng.ROOT)]['fields'][key]*=2
        self.assertEqual(p.caster.skill_catalog,expected)
        self.assertEqual(original['nodes'][str(daosheng.ROOT)]['selection']['distanceMax'],2000)
        with self.assertRaises(ValueError):f.validate(replace(p,empowered=False))

    def test_plain_request_cannot_smuggle_extended_range_or_changed_coefficient(self):
        f=self.f;data=copy.deepcopy(f.caster.skill_catalog)
        data['nodes'][str(daosheng.ROOT)]['selection']['distanceMax']+=500
        f.caster=replace(f.caster,skill_catalog=data)
        with self.assertRaises(ValueError):f.prepare()
        f.facts.update(zhenwu_empowered_daosheng=True,daosheng_sequence_sha256='a'*64)
        data['nodes'][str(daosheng.ROOT)]['fields']['m_nLifeDamageValue']+=1
        with self.assertRaises(ValueError):f.prepare()


if __name__=='__main__':unittest.main()
