"""Next-batch125105 quote tests only; no imports of running gameplay owners."""
from dataclasses import FrozenInstanceError
from pathlib import Path
import copy
import json
import sys
import unittest

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
import native_skill_buff_layers as layer

ACTOR=101
SCOPE=(ACTOR,10001,'isolated-layer-scope',0)


def profile(*,wuqu=True):
    return dict(id=7,skills=[12101001,12109001,12104001,12107001,12108001,12112001,12114001,12400001],
                _knack_deco_groups=[12109001]if wuqu else[],deco_ids=[12109001]if wuqu else[])


def initial():return dict(version=3,buffs={},status={},windows={},virtual={},combos={},air_until=0.)


def event(kind='tianxiang_heal_success',*,cast=1,flow=12,root=12101001,skill=None,**kwargs):
    return dict(kind=kind,actor=ACTOR,scope=SCOPE,root=root,skill=root if skill is None else skill,
                cast_serial=cast,flow=flow,success=True,healing_stance=False,healed_amount=10,**kwargs)


def with_buff(layers=5,*,source=ACTOR,until=20.,serial=55):
    state=initial();state['buffs'][str(ACTOR)]={str(layer.BUFF):dict(id=layer.BUFF,source=source,layers=layers,
        serial=serial,until=until,native=False,extra='preserved')};return state


def attack(*,cast=2,flow=13,root=12104001,skill=None):
    return event('tianxiang_attack_cost',cast=cast,flow=flow,root=root,skill=skill)


class LocalLayerQuoteTests(unittest.TestCase):
    def test_original_two_use_twelve_second_heal_reward_is_detached(self):
        state=initial();before=copy.deepcopy(state);p=profile();ev=event();ev0=copy.deepcopy(ev)
        quote=layer.plan(p,state,ev,now=10.,new_instance=77)
        row=quote.state['buffs'][str(ACTOR)][str(layer.BUFF)]
        self.assertEqual((row['layers'],row['source'],row['serial'],row['until']),(2,ACTOR,77,22.))
        self.assertEqual(state,before);self.assertEqual(ev,ev0)
        self.assertFalse(quote.original_server_layer_algorithm_recovered)

    def test_wuqu_five_layers_uses_explicit_local_five_second_fallback(self):
        quote=layer.plan(profile(),initial(),event('tianxiang_umbrella_wuqu',root=12109001),now=10.,new_instance=78)
        row=quote.state['buffs'][str(ACTOR)][str(layer.BUFF)]
        self.assertEqual((row['layers'],row['until']),(5,15.))
        self.assertIn('not-in-original-description',row['lifetime_policy'])

    def test_selected_wuqu_is_required_and_never_automatically_added(self):
        p=profile(wuqu=False);before=copy.deepcopy(p)
        with self.assertRaisesRegex(layer.LayerRejected,'committed umbrella Wuqu'):
            layer.plan(p,initial(),event('tianxiang_umbrella_wuqu',root=12109001),now=10.,new_instance=78)
        self.assertEqual(p,before)
        p=profile();p['deco_ids']=[]
        with self.assertRaisesRegex(layer.LayerRejected,'committed umbrella Wuqu'):
            layer.plan(p,initial(),event('tianxiang_umbrella_wuqu',root=12109001),now=10.,new_instance=78)

    def test_grants_set_two_or_five_and_never_blindly_stack_addbuff(self):
        state=with_buff(5)
        quote=layer.plan(profile(),state,event(),now=10.,new_instance=78)
        self.assertEqual(quote.state['buffs'][str(ACTOR)][str(layer.BUFF)]['layers'],2)
        self.assertEqual(quote.effects[0].previous_instance,55)
        self.assertEqual(quote.effects[0].action,'replace')

    def test_one_layer_cost_preserves_instance_source_expiry_and_other_metadata(self):
        state=with_buff();before=copy.deepcopy(state)
        quote=layer.plan(profile(),state,attack(),now=10.)
        row=quote.state['buffs'][str(ACTOR)][str(layer.BUFF)]
        self.assertEqual((row['layers'],row['serial'],row['source'],row['until']),(4,55,ACTOR,20.))
        self.assertEqual(row['extra'],'preserved');self.assertEqual(state,before)
        self.assertEqual(quote.effects[0].action,'layer_update');self.assertEqual(quote.damage_bonus_percent,23)

    def test_only_last_layer_removes_the_exact_owned_buff(self):
        state=with_buff(1);state['buffs'][str(ACTOR)]['999']=dict(id=999,layers=7,source=202,until=float('inf'))
        quote=layer.plan(profile(),state,attack(),now=10.)
        self.assertNotIn(str(layer.BUFF),quote.state['buffs'][str(ACTOR)])
        self.assertEqual(quote.state['buffs'][str(ACTOR)]['999'],state['buffs'][str(ACTOR)]['999'])
        self.assertEqual(quote.effects[0].action,'remove')

    def test_only_eight_exact_original_cost_callback_bindings_are_enabled(self):
        self.assertEqual(len(layer.ATTACK_PAIRS),8)
        for root,skill in layer.ATTACK_PAIRS:
            with self.subTest(root=root,skill=skill):
                quote=layer.plan(profile(),with_buff(),attack(root=root,skill=skill),now=10.)
                self.assertEqual(quote.state['buffs'][str(ACTOR)][str(layer.BUFF)]['layers'],4)
        with self.assertRaisesRegex(layer.LayerRejected,'No captured125105'):
            layer.plan(profile(),with_buff(),attack(root=12112001,skill=12112001),now=10.)

    def test_same_accepted_cast_deduplicates_per_hit_or_repeated_stage_notifications(self):
        old=with_buff();ev=attack()
        first=layer.plan(profile(),old,ev,now=10.)
        second=layer.plan(profile(),first.state,ev,now=11.)
        self.assertTrue(second.duplicate);self.assertEqual(second.effects,());self.assertEqual(second.damage_bonus_percent,0)
        self.assertEqual(second.state,first.state)

    def test_client_flow_reuse_with_a_new_owner_cast_identity_is_not_false_duplicate(self):
        first=layer.plan(profile(),with_buff(),attack(cast=2,flow=12),now=10.)
        second=layer.plan(profile(),first.state,attack(cast=3,flow=12),now=11.)
        self.assertFalse(second.duplicate)
        self.assertEqual(second.state['buffs'][str(ACTOR)][str(layer.BUFF)]['layers'],3)

    def test_cost_without_a_buff_cannot_later_consume_a_new_reward_on_retry(self):
        cost=layer.plan(profile(),initial(),attack(cast=1),now=10.)
        grant=layer.plan(profile(),cost.state,event(cast=2),now=11.,new_instance=66)
        replay=layer.plan(profile(),grant.state,attack(cast=1),now=12.)
        self.assertTrue(replay.duplicate)
        self.assertEqual(replay.state['buffs'][str(ACTOR)][str(layer.BUFF)]['layers'],2)

    def test_owner_io_failure_discards_quote_and_retry_spends_only_once(self):
        live=with_buff();before=copy.deepcopy(live)
        first=layer.plan(profile(),live,attack(),now=10.)
        def commit(quote,*,fail):
            proposed=layer.materialize(live,quote)
            if fail:raise OSError('isolated owner commit failed')
            return proposed
        with self.assertRaises(OSError):commit(first,fail=True)
        self.assertEqual(live,before)
        retry=layer.plan(profile(),live,attack(),now=11.)
        self.assertFalse(retry.duplicate)
        live=commit(retry,fail=False)
        self.assertEqual(live['buffs'][str(ACTOR)][str(layer.BUFF)]['layers'],4)

    def test_quote_is_immutable_and_each_materialization_is_independent(self):
        quote=layer.plan(profile(),with_buff(),attack(),now=10.)
        with self.assertRaises(FrozenInstanceError):quote.damage_bonus_percent=999
        with self.assertRaises(FrozenInstanceError):quote.effects[0].new_layers=999
        copy1=quote.state;copy1['buffs'][str(ACTOR)][str(layer.BUFF)]['layers']=999
        self.assertEqual(quote.state['buffs'][str(ACTOR)][str(layer.BUFF)]['layers'],4)

    def test_revalidate_rejects_newer_progress_even_if_owner_version_was_not_bumped(self):
        state=with_buff();quote=layer.plan(profile(),state,attack(),now=10.)
        changed=copy.deepcopy(state);changed['version']+=1
        with self.assertRaisesRegex(layer.LayerRejected,'state changed'):layer.materialize(changed,quote)
        changed=copy.deepcopy(state);changed['status']['user_progress']=3
        with self.assertRaisesRegex(layer.LayerRejected,'state changed'):layer.materialize(changed,quote)

    def test_source_mismatch_or_missing_layers_instance_never_overwrites_other_producer(self):
        for row_change in (dict(source=202),dict(source=None),dict(layers=None),dict(serial=None)):
            state=with_buff();state['buffs'][str(ACTOR)][str(layer.BUFF)].update(row_change);before=copy.deepcopy(state)
            with self.assertRaises(layer.LayerRejected):layer.plan(profile(),state,attack(),now=10.)
            self.assertEqual(state,before)
            with self.assertRaises(layer.LayerRejected):layer.plan(profile(),state,event(),now=10.,new_instance=77)

    def test_expired_buff_cost_does_not_consume_or_refresh_it(self):
        state=with_buff(until=10.)
        quote=layer.plan(profile(),state,attack(),now=10.)
        self.assertEqual(quote.effects,());self.assertEqual(quote.damage_bonus_percent,0)
        self.assertEqual(quote.state['buffs'],state['buffs'])

    def test_rejected_cast_full_health_no_heal_or_healing_stance_grants_nothing(self):
        for patch in (dict(success=False),dict(healed_amount=0),dict(healing_stance=True),dict(healing_stance=None)):
            ev=event();ev.update(patch);state=initial()
            with self.assertRaises(layer.LayerRejected):layer.plan(profile(),state,ev,now=10.,new_instance=77)
            self.assertEqual(state,initial())

    def test_owned_stance_marker_cannot_be_overridden_by_false_event_flag(self):
        state=initial();state['buffs'][str(ACTOR)]={'121180':dict(id=121180,until=50.)}
        with self.assertRaisesRegex(layer.LayerRejected,'stance marker contradicts'):
            layer.plan(profile(),state,event(),now=10.,new_instance=77)
        state['buffs'][str(ACTOR)]['121180']['until']=9.
        quote=layer.plan(profile(),state,event(),now=10.,new_instance=77)
        self.assertEqual(quote.state['buffs'][str(ACTOR)][str(layer.BUFF)]['layers'],2)

    def test_scope_cast_serial_instance_and_layer_bounds_are_fail_closed(self):
        first=layer.plan(profile(),with_buff(),attack(cast=5),now=10.)
        wrong=attack(cast=6);wrong['scope']=(ACTOR,10002,'new-scene',0)
        with self.assertRaisesRegex(layer.LayerRejected,'scope changed'):layer.plan(profile(),first.state,wrong,now=11.)
        with self.assertRaisesRegex(layer.LayerRejected,'Stale'):layer.plan(profile(),first.state,attack(cast=4),now=11.)
        with self.assertRaisesRegex(layer.LayerRejected,'newly reserved'):layer.plan(profile(),with_buff(),event(),now=10.,new_instance=55)
        with self.assertRaisesRegex(layer.LayerRejected,'layers'):layer.plan(profile(),with_buff(6),attack(),now=10.)

    def test_yihua_and_unregistered_buff_events_are_not_enabled_by_this_kernel(self):
        spec=layer.deferred_yihua_charge_spec()
        self.assertEqual(spec['original_max_layers'],11);self.assertFalse(spec['enabled'])
        self.assertIn('owned actual charge elapsed proof',spec['requires'])
        ev=event('yihua_charge_count');p=profile();p['id']=9
        with self.assertRaises(layer.LayerRejected):layer.plan(p,initial(),ev,now=10.,new_instance=77)
        with self.assertRaisesRegex(layer.LayerRejected,'Unregistered'):
            layer.plan(profile(),initial(),event('generic_addbuff'),now=10.,new_instance=77)
        wrong=event();wrong['buff_id']=999
        with self.assertRaisesRegex(layer.LayerRejected,'Unregistered Buff ID'):
            layer.plan(profile(),initial(),wrong,now=10.,new_instance=77)

    def test_spec_preserves_original_text_and_marks_unproved_buff_mapping(self):
        spec=json.loads((CORE/'static/skill_semantics/skill_buff_layers_candidate_spec.json').read_text('utf8'))
        self.assertEqual(spec['coverage']['principal_roots'],208)
        self.assertEqual(spec['coverage']['selectable_knack_options'],252)
        rule=spec['rules']['125105']
        self.assertFalse(rule['binding_is_original_proved']);self.assertIsNone(rule['original_buff_maximum'])
        self.assertEqual(rule['local_cap'],5)
        self.assertEqual([(r['layers'],r['lifetime_ms'])for r in rule['grants']],[(2,12000),(5,5000)])
        self.assertFalse(spec['rules']['20003032']['enabled'])
        self.assertEqual(spec['rules']['20003032']['original_metadata']['maxStack'],11)

    def test_eight_consumers_match_the_preserved_exact_original_operation_cells(self):
        spec=json.loads((CORE/'static/skill_semantics/skill_buff_layers_candidate_spec.json').read_text('utf8'))
        rows=[r for r in spec['original_target_cells']if r['operation']=='DelBuffLayer']
        self.assertEqual(len(rows),8)
        self.assertTrue(all(r['callback']=='CostExtraFunc'and r['arguments']==['EventSource','1','ID','125105','Stack','1']for r in rows))
        self.assertEqual({r['skill']for r in rows},{skill for root,skill in layer.ATTACK_PAIRS})


if __name__=='__main__':unittest.main()
