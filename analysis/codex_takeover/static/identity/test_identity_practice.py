import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_practice as p
import identity_practice_protocol as wire


class IdentityPracticeTests(unittest.TestCase):
    def test_empty_fixed_twelve_types_and_original_cook_level_one(self):
        state=p.initial_practice(100);p.validate_practice(state)
        self.assertEqual(len(state['rows']),12);self.assertEqual(state['rows'][9]['practice_level'],1)
        self.assertEqual(wire.decode_snapshot(wire.initial(state['rows'])),state)
        self.assertEqual(len(wire.initial(state['rows'])),252)
        self.assertEqual(p.PLAY_ENUM['DIAOYU'],7);self.assertEqual(p.PLAY_ENUM['COOK'],9)
        self.assertEqual(p.level_resource(9,1)['nPracticeLevelMax'],'8000')
        self.assertEqual(p.level_resource(9,2)['nGonliNeed'],'6000')
    def test_native_full_decoder_exact_twelve_five_i32(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        rows=[dict(zip(wire.FIELDS,(i*13,i+1,i*3,i*5,1700000000+i))) for i in range(12)]
        body=wire.initial(rows)[12:];cpu=CPU(body)
        self.assertEqual(cpu.run(0x3aaadb0),(0,240))
        self.assertEqual(cpu.read(OUTPUT+9*20+4,4),10)
        self.assertEqual(cpu.read(OUTPUT+11*20+16,4),1700000011)
    def test_native_single_decoder_seven_i32_and_field_order(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        row=dict(zip(wire.FIELDS,(120,1,100,120,1700000000)))
        body=wire.update(9,row,120)[12:];cpu=CPU(body)
        self.assertEqual(cpu.run(0x39007a0),(0,28))
        self.assertEqual([cpu.read(OUTPUT+i*4,4) for i in range(7)],[9,120,120,1,100,120,1700000000])
        self.assertEqual(wire.decode_snapshot(wire.update(9,row,120)),{'play_type':9,'delta':120,'row':row})
    def test_preview_uses_additive_ratio_and_separate_progress_domains(self):
        self.assertEqual(p.lilian_preview(9,1,120)['total_identity_exp'],720)
        self.assertEqual(p.lilian_preview(9,2,120)['total_identity_exp'],792)
        self.assertEqual(p.lilian_preview(9,3,120)['total_identity_exp'],864)
        self.assertIn('policy_required',p.lilian_preview(9,1,120))
        with self.assertRaises(ValueError):p.lilian_preview(8,1,120) # No original YAJI alias level table guessed.
    def test_counts_actor_and_noncanonical_rejected(self):
        actor=0x10000034fa033
        packet=struct.pack('>IIIIQI',32,0x7a45,0,1,actor,0x7a45)+struct.pack('>i',120)
        self.assertEqual(wire.decode_request(0x7a45,packet,actor)['value'],120)
        with self.assertRaises(ValueError):wire.decode_request(0x7a45,packet,actor+1)
        with self.assertRaises(ValueError):wire.initial(p.initial_practice()['rows'][:-1])
        with self.assertRaises(ValueError):wire.update(12,p.initial_practice()['rows'][0],1)
        state=p.initial_practice();state['rows'][9]['practice_value']=-1
        with self.assertRaises(ValueError):p.validate_practice(state)

    def core(self,now=100):
        from identity_core import initial_core
        return initial_core(130,'SEX_MALE',now)

    def test_local_play_cost_ratio_identity_gain_and_separate_counters(self):
        import copy
        practice=p.initial_practice(100);core=self.core();before=(copy.deepcopy(practice),copy.deepcopy(core))
        q=p.quote_play(practice,core,9,120,101,10000)
        self.assertEqual(q['practice_after']['rows'][9]['practice_value'],120)
        self.assertEqual(q['earned_exp'],720);self.assertEqual(q['core_after']['talent_exp']['exp'],720)
        self.assertEqual(q['core_after']['talent_exp']['daily_exp_get'],720)
        self.assertEqual(q['practice_after']['rows'][9]['daily_basic'],0)
        self.assertEqual(q['practice_after']['rows'][9]['daily_total'],0)
        self.assertEqual(q['metadata']['money_reward'],0)
        self.assertEqual((practice,core),before)
        self.assertEqual([int.from_bytes(v[4:8]) for v in q['packets']],[0x7a48,0xc3c])
    def test_cumulative_threshold_next_level_gongli_and_prior_level_bonus(self):
        practice=p.initial_practice();practice['rows'][9]['practice_value']=7990
        q=p.quote_play(practice,self.core(),9,120,101,5999)
        self.assertEqual(q['practice_after']['rows'][9]['practice_level'],1)
        q=p.quote_play(practice,self.core(),9,120,101,6000)
        self.assertEqual(q['practice_after']['rows'][9]['practice_level'],2)
        self.assertEqual(q['earned_exp'],720) # Newlevel bonus is not retroactive.
        after=p.quote_play(q['practice_after'],q['core_after'],9,120,102,6000)
        self.assertEqual(after['earned_exp'],792)
    def test_only_exp_storage_cap_utc8_day_and_no_unproven_100k_cap(self):
        core=self.core();core['talent_exp'].update(exp=core['talent_exp']['max_exp']-5,daily_exp_get=100001,last_daily_exp_time=100)
        q=p.quote_play(p.initial_practice(),core,9,120,101,0)
        self.assertEqual(q['earned_exp'],5);self.assertEqual(q['core_after']['talent_exp']['daily_exp_get'],100006)
        self.assertEqual(q['metadata']['storage_cap_lost'],715)
        self.assertFalse(q['metadata']['unproven_attr_daily_cap_applied'])
        # UTC+8 midnight is UTC16:00, not host locale or UTC00:00.
        core=self.core(57599);core['talent_exp']['daily_exp_get']=99
        q=p.quote_play(p.initial_practice(),core,9,120,57600,0)
        self.assertTrue(q['metadata']['identity_daily_reset'])
        self.assertEqual(q['core_after']['talent_exp']['daily_exp_get'],720)
        self.assertEqual(q['practice_after']['rows'][9]['daily_total'],0)
    def test_no_free_ratio_or_missing_level_alias_and_failed_input_unchanged(self):
        for typ,cost in ((10,1),(8,120),(9,0),(12,120)):
            with self.assertRaises(ValueError):p.quote_play(p.initial_practice(),self.core(),typ,cost,100,0)
        with self.assertRaises(ValueError):p.quote_play(p.initial_practice(),{},9,120,100,0)

if __name__=='__main__':unittest.main()
