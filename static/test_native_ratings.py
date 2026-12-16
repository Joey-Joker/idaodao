"""Rating source separation, scaling, sparse wire updates, and query identity."""
from pathlib import Path
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_ratings as n

ACTOR=0x10000034fa033

class RatingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc=json.loads((Path(__file__).parent/'ratings/rating_resources.json').read_text(encoding='utf-8'))
        cls.tables={}
        # Arithmetic fixtures use original explicit literals plus declared
        # zero cross-score coefficients. Production requires the guarded live
        # snapshot instead; these fixtures do not claim runtime verification.
        for mode,name in (('gongli','stUnitAttrZhanliTransTable'),('zhanli','stUnitAttrJianxinTransTable')):
            table=next(t for t in doc['tables'] if t['name']==name and len(t['rows'])==14)
            cls.tables[mode]={}
            for row in table['rows']:
                values={k:v for k,v in row.items() if k.endswith('TransRatio')}
                values.setdefault('m_fGongliTransRatio','0');values.setdefault('m_fPrimeJianxinTransRatio','0')
                cls.tables[mode][row['m_nCareer']]=values
    def profile(self,career=5):
        fight=[0]*169;fight[0]=100;fight[37]=100 # native fraction .001 =>10%
        return dict(id=career,primary=[999]*6,fight=[999999]*169,
            _rating_basis=dict(policy='source-aware-v1',primary=[10,0,0,0,0,0],fight=fight,gongli=20,zhanli=30))
    def test_original_coefficients_scale_percentage_then_round_once(self):
        for career in range(14):
            self.assertEqual(n.ratings(self.profile(career),tables=self.tables),{'gongli':88,'zhanli':64})
    def test_final_combat_stats_are_never_implicitly_scored(self):
        profile=self.profile();before=copy.deepcopy(profile)
        result=n.ratings(profile,tables=self.tables)
        profile['fight'][0]=2**31-1;profile['primary']=[2**30]*6
        self.assertEqual(n.ratings(profile,tables=self.tables),result)
        self.assertEqual(before['_rating_basis'],profile['_rating_basis'])
        del profile['_rating_basis']
        with self.assertRaises(n.RatingError):n.ratings(profile,tables=self.tables)
    def test_original_additional_jianxin_survives_growth_as_pve_only_correction(self):
        from additional_attributes import normalize
        from career_profiles import load_profiles
        from native_growth_profile import apply_sources
        source=normalize(1208)
        self.assertEqual(source['explicit_pve_rating'],48)
        self.assertEqual(source['fight'][99],0)
        without=copy.deepcopy(source);without['explicit_pve_rating']=0
        results=[]
        for row in (without,source):
            profile=apply_sources(load_profiles(130)[5],[row])
            profile['_rating_basis']=dict(policy='source-aware-v1',
                primary=profile['primary'],fight=profile['fight'],
                gongli=profile['primary_cache'][6],zhanli=profile['primary_cache'][7])
            results.append(n.ratings(profile,tables=self.tables))
        self.assertEqual(results[1]['gongli'],results[0]['gongli'])
        self.assertEqual(results[1]['zhanli']-results[0]['zhanli'],48)
    def test_direct_scores_once_and_no_self_referential_rating(self):
        profile=self.profile();profile['_rating_basis']['fight'][91]=999999;profile['_rating_basis']['fight'][99]=888888
        self.assertEqual(n.ratings(profile,tables=self.tables),{'gongli':88,'zhanli':64})
        profile['_rating_basis']['gongli']+=10
        self.assertEqual(n.ratings(profile,tables=self.tables),{'gongli':98,'zhanli':64})
    def test_apply_changes_only_score_and_display_slots_and_is_idempotent(self):
        profile=self.profile();before=copy.deepcopy(profile);values={'gongli':88,'zhanli':64}
        result=n.apply_ratings(profile,values)
        self.assertEqual(profile,before)
        self.assertEqual({i for i,(a,b) in enumerate(zip(profile['fight'],result['fight'])) if a!=b},{91,99,160,161})
        self.assertEqual(n.apply_ratings(result,values),result)
    def test_sparse_packets_preserve_types_and_own_query(self):
        profile=n.apply_ratings(self.profile(),{'gongli':88,'zhanli':64})
        packet,shown=n.sync(profile,serial=0x1234)
        self.assertEqual(struct.unpack_from('>hh',packet,12),(0,4))
        self.assertEqual(struct.unpack_from('>Biii',packet,16),(91,88,88,0))
        self.assertEqual(struct.unpack_from('>Biii',packet,29),(99,64,64,0))
        self.assertEqual(struct.unpack_from('>Biii',packet,42),(160,88,88,0))
        self.assertEqual(struct.unpack_from('>Biii',packet,55),(161,64,64,0))
        self.assertEqual(int.from_bytes(packet[-4:],'big'),0x1234)
        self.assertEqual(struct.unpack_from('>ii',shown,12),(88,91))
        request=lambda owner,target:struct.pack('>IIIIQIQi',40,0x1bc,0,12,owner,0x1bc,target,0)
        reply=n.show_query(request(ACTOR,ACTOR),ACTOR,profile)[0]
        self.assertEqual(struct.unpack_from('>iQii',reply,12),(0,ACTOR,88,91))
        self.assertEqual(n.show_query(request(10,ACTOR),ACTOR,profile),[])
        self.assertEqual(n.show_query(request(ACTOR,0),ACTOR,profile),[])
        other=n.show_query(request(ACTOR,ACTOR+1),ACTOR,profile)[0]
        self.assertEqual(int.from_bytes(other[12:16],'big',signed=True),-1)
    def test_invalid_basis_overflow_and_unknown_coefficients_fail(self):
        for value in (True,'NaN','Infinity'):
            profile=self.profile();profile['_rating_basis']['gongli']=value
            with self.assertRaises(n.RatingError):n.ratings(profile,tables=self.tables)
        profile=self.profile();profile['_rating_basis']['gongli']=2**40
        with self.assertRaises(n.RatingError):n.ratings(profile,tables=self.tables)
        tables=copy.deepcopy(self.tables);tables['gongli']['5']['m_fUnknownStatTransRatio']='1'
        with self.assertRaises(n.RatingError):n.ratings(self.profile(),tables=tables)
    def test_wire_mapping_uses_existing_definition_not_resource_enum(self):
        self.assertEqual(n.field_source('m_fPvpExtraCritRateTransRatio')[1],156)
        self.assertEqual(n.field_source('m_fCritMulWeakRateTransRatio')[1:],(47,n.Decimal('0.0001')))

    def test_original_decoder_instructions_accept_sparse_score_packet(self):
        sys.path.insert(0,str(Path(__file__).parent/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        profile=n.apply_ratings(self.profile(),{'gongli':123456,'zhanli':789012})
        packet=n.sync(profile,serial=45)[0];cpu=CPU(packet[12:])
        self.assertEqual(cpu.run(0x3acfa40),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT,2),0);self.assertEqual(cpu.read(OUTPUT+0x6a,2),4)
        for offset,kind,value in ((0x6c,91,123456),(0x79,99,789012),(0x86,160,123456),(0x93,161,789012)):
            self.assertEqual(cpu.read(OUTPUT+offset,1),kind)
            self.assertEqual(cpu.read(OUTPUT+offset+1,4),value)
            self.assertEqual(cpu.read(OUTPUT+offset+5,4),value)
            self.assertEqual(cpu.read(OUTPUT+offset+9,4),0)
        self.assertEqual(cpu.read(OUTPUT+0x901,4),45)

    def test_signed_calibration_keeps_associated_primary_stats(self):
        profile=self.profile();fight=[0]*169;fight[0]=30170
        basis=n.make_basis([0]*6,fight)
        profile['_rating_basis']=basis;bare=n.ratings(profile)
        self.assertEqual(bare,{'gongli':3017,'zhanli':905})
        profile['_rating_basis']=n.add_source(basis,name='level-additional',primary=[990]*5+[0],gongli=-4964)
        scores=n.ratings(profile)
        self.assertEqual(scores,{'gongli':2013,'zhanli':1796})
        self.assertEqual(basis['sources'],[])

    def test_complete_gongli_skips_only_that_metric_and_ineligible_source_skips_both(self):
        profile=self.profile();basis=n.make_basis([0]*6,[0]*169)
        profile['_rating_basis']=n.add_source(basis,name='lingshi:slot1',primary=[100,0,0,0,0,0],complete_gongli=50)
        self.assertEqual(n.ratings(profile,tables=self.tables),{'gongli':50,'zhanli':18})
        profile['_rating_basis']=n.add_source(profile['_rating_basis'],name='no-score-passive',primary=[9999]*6,affects_zhanli=False)
        self.assertEqual(n.ratings(profile,tables=self.tables),{'gongli':50,'zhanli':18})
        with self.assertRaises(n.RatingError):n.add_source(profile['_rating_basis'],name='lingshi:slot1')

    def test_original_shenbing_not_affect_operations_are_filtered_without_mutating_resources(self):
        from native_shenbing_profile import resources
        _,effects,*_=resources();before=copy.deepcopy(effects['77240349'])
        result=n.eligible_effects([77240349,77240349],effects)
        self.assertEqual(len(result),1);self.assertEqual(result[0]['excluded_ops'],2)
        self.assertTrue(all(op['affects_zhanli'] for op in result[0]['ops']))
        self.assertEqual(len(result[0]['ops']),len(before['ops'])-2)
        self.assertEqual(before,effects['77240349'])
        unknown={'1':{'ops':[{'family':'primary'}]}}
        with self.assertRaises(n.RatingError):n.eligible_effects([1],unknown)

if __name__=='__main__':unittest.main()
