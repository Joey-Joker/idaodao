from pathlib import Path
import copy,json,sys,unittest
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.movement.native_air_gate_proposal import original_air,project_context,predicate,POLICY


class AirTests(unittest.TestCase):
    def sample(self,flags=0,forced=0,extra=0):
        return dict(actor='281475032260659',map_id=10034,scene='a'*32,
            native_air=dict(known=True,value=bool(flags&0x40000 or forced or extra),
                            flags=flags,forced=forced,extra=extra,policy=POLICY))
    @property
    def scope(self):return (281475032260659,10034,'a'*32,0)
    def test_original_three_native_inputs_are_independent_of_height_and_expiry(self):
        for flags,forced,extra in((0,0,0),(0x20001,0,0),(0x40001,0,0),(0,1,0),(0,0,-1)):
            sample=self.sample(flags,forced,extra)
            context={'scope':self.scope,'native_height':9999,'air_until':9999}
            got=project_context(context,sample)
            self.assertEqual(predicate(got,'EventSource',self.scope[0]),sample['native_air']['value'])
            self.assertNotIn('original_native_is_air',context)
    def test_unknown_linked_or_wrong_reader_does_not_become_false(self):
        for fact in(dict(known=False,value=None,policy=POLICY),dict(known=True,value=False),
                    dict(self.sample()['native_air'],flags=True),dict(self.sample()['native_air'],value=True)):
            sample=self.sample();sample['native_air']=fact
            with self.assertRaises(ValueError):original_air(sample,self.scope)
    def test_foreign_actor_map_scene_and_target_are_not_accepted(self):
        for key,value in(('actor','1'),('map_id',1),('scene','b'*32)):
            sample=self.sample();sample[key]=value
            with self.assertRaises(ValueError):original_air(sample,self.scope)
        context=project_context({'scope':self.scope,'target':123},self.sample(0x40000))
        with self.assertRaises(ValueError):predicate(context,'EventTarget',self.scope[0])
        self.assertTrue(predicate(context,'EventSource',self.scope[0]))
    def test_closed_session_saved_samples_agree_with_original_raw_predicate(self):
        path=CORE/'offline_sessions/73208591e1824a5db6d5b0a047f51d24.hook.jsonl'
        samples=[]
        for line in path.read_text(encoding='utf8').splitlines():
            p=json.loads(line).get('payload',{})
            if p.get('kind')=='npc_player_sample'and p.get('native_air',{}).get('known')is True:samples.append(p)
        true=0
        for sample in samples:
            scope=(int(sample['actor']),sample['map_id'],sample['scene'],0)
            true+=original_air(sample,scope)
        self.assertGreater(len(samples),900);self.assertGreater(true,0)


if __name__=='__main__':unittest.main()
