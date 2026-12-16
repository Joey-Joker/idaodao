"""微明一次重建共享闭包，跨付款/命中仍读取当前真实源。"""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
from static.skill_semantics import test_career_driver_parent as fixture
import native_career_driver_parent as driver
import native_career_cast_bridge as cast_bridge
import native_career_sequence as sequence


class WeimingClosureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass();cls.profile=fixture.DriverParentTests.profile

    def ready(self):return fixture.DriverParentTests.ready(self)

    def paid(self):
        f,r,e=self.ready();f.route(18103001,123)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        return f,r,e,driver._service(e).paid

    def test_payment_and_hit_each_traverse_current_closure_once(self):
        f,r,e=self.ready()
        with patch.object(sequence,'_closure',wraps=sequence._closure)as closure:
            f.route(18103001,123)
            self.assertEqual(closure.call_count,1)
            self.assertEqual([s.leaf for s in driver._service(e).window.specs],list(range(18103101,18103601,100)))
            r.accepted(f.skills.poll_replies())
            self.assertEqual(closure.call_count,2)
            self.assertEqual([s.leaf for s in driver._service(e).window.specs],list(range(18103201,18103601,100)))

    def test_every_input_and_remaining_ordinal_matches_independent_closures(self):
        f,r,e,paid=self.paid();stage=sequence._stage
        def independent(*args,**kwargs):
            kwargs.pop('source_closure',None)
            return stage(*args,**kwargs)
        for index in range(5):
            plan=copy.deepcopy(paid.plan);plan['original_manual_chain']['index']=index
            current=replace(paid,plan=plan)
            for ordinal in(0,1):
                with self.subTest(input=index+1,ordinal=ordinal):
                    with patch.object(sequence,'_stage',side_effect=independent):expected=driver._remaining(current,ordinal)
                    actual=driver._remaining(current,ordinal)
                    self.assertEqual(actual,expected)
                    self.assertEqual([s.leaf for s in actual],list(range(18103101+100*(index+ordinal),18103601,100)))

    def test_remaining_reads_each_current_source_row_once(self):
        f,r,e,paid=self.paid()
        with patch.object(e,'row',wraps=e.row)as row:
            actual=driver._remaining(paid,0)
        reads=[call.args[0]for call in row.call_args_list]
        self.assertEqual(len(reads),len(set(reads)))
        self.assertEqual(set(reads),{18103001,18103101,18103201,18103301,18103401,18103501})
        self.assertEqual(actual,fixture.DriverParentTests.original_weiming_specs(self,paid,0))

    def first_hit_result(self,independent):
        f,r,e=self.ready();stage=sequence._stage
        def rebuild(*args,**kwargs):
            kwargs.pop('source_closure',None)
            return stage(*args,**kwargs)
        try:
            context=patch.object(sequence,'_stage',side_effect=rebuild)if independent else patch.object(sequence,'_stage',wraps=stage)
            with context:
                packets=list(f.route(18103001,123))
                packets.extend(r.accepted(f.skills.poll_replies()))
            hits=[v for name,v in f.events if name=='dungeon_player_hit']
            paid=driver._service(e).paid
            self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual(len(hits),1)
            return dict(hp=tuple(r.boss['hp']),dingli=tuple(r.boss['dingli']),
                powers=copy.deepcopy(f.effect.powers),rng=r.rng.getstate(),events=hits,
                packets=tuple(bytes(packet)for packet in packets),specs=driver._service(e).window.specs,
                persisted_hp=tuple(f.store.state.travel['instance']['hp'][str(r.boss['actor'])]),
                cast_signature_valid=paid.source.cast.payload_sha256==cast_bridge._payload(paid.source.cast))
        finally:f.close()

    def test_row_reuse_preserves_real_quote_rng_feedback_store_and_signature(self):
        self.assertEqual(self.first_hit_result(False),self.first_hit_result(True))

    def test_changed_source_edge_is_not_cached_between_calls(self):
        f,r,e,paid=self.paid();driver._remaining(paid,0)
        # 真正闭包边来自捕获Entry rows，profile.resources只覆盖部分字段。
        e.rows=copy.deepcopy(e.rows);e.rows[18103001]['subSkills']['values'].remove(18103501)
        with self.assertRaisesRegex(ValueError,'outside original declared root closure'):driver._remaining(paid,0)
        with self.assertRaisesRegex(ValueError,'outside original declared root closure'):sequence._stage(e,18103001,18103501)

    def test_missing_current_leaf_is_rejected_even_when_declared(self):
        f,r,e,paid=self.paid();driver._remaining(paid,0)
        e.rows=dict(e.rows);del e.rows[18103501]
        with self.assertRaisesRegex(ValueError,'Original selected phase row unavailable'):driver._remaining(paid,0)

    def test_profile_overlay_is_rebuilt_between_calls(self):
        f,r,e,paid=self.paid();before=driver._remaining(paid,0)
        row=next(row for row in e.profile['resources']['rows']if row['id']==18103501)
        row['costMP']=before[-1].row['costMP']+17
        after=driver._remaining(paid,0)
        self.assertEqual(after[-1].row['costMP'],row['costMP'])
        self.assertEqual(before[-1].row['costMP']+17,after[-1].row['costMP'])
        e.profile['fight'][39]+=1
        self.assertFalse(driver.can_cast(e)) # 已付款窗口仍受原资料指纹约束。

    def test_returned_nested_rows_and_catalogs_remain_independent(self):
        f,r,e,paid=self.paid();before=copy.deepcopy((e.rows,e.profile));specs=driver._remaining(paid,0)
        expected=copy.deepcopy(specs)
        specs[0].row['selection']['distanceMax']=987654
        specs[0].catalog['nodes']['18103501']['fields']['m_nLifeDamageValue']=987654
        self.assertEqual(specs[1:],expected[1:])
        self.assertEqual(driver._remaining(paid,0),expected)
        self.assertEqual((e.rows,e.profile),before)

    def test_weiming_failed_store_keeps_payment_and_hit_retry_boundaries(self):
        f,r,e=self.ready();saved=f.store.path.read_bytes();powers=copy.deepcopy(f.effect.powers)
        with patch.object(f.store,'_commit',side_effect=OSError('微明付款失败')):f.route(18103001,123)
        self.assertFalse(driver.can_cast(e));self.assertEqual(f.store.path.read_bytes(),saved);self.assertEqual(f.effect.powers,powers)
        f.route(18103001,124);self.assertTrue(e.last_result['accepted'],e.last_result)
        packets=f.skills.poll_replies();before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,f.effect.powers));saved=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('微明命中失败')):r.accepted(packets)
        self.assertEqual((r.boss,r.rng.getstate(),e.state,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),saved)
        f.clock.advance(.31);r.accepted(f.skills.poll_replies())
        self.assertEqual(len([v for name,v in f.events if name=='dungeon_player_hit']),1)
        self.assertEqual([s.leaf for s in driver._service(e).window.specs],list(range(18103201,18103601,100)))


if __name__=='__main__':unittest.main()
