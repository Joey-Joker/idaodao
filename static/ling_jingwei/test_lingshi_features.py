import unittest,sys,copy,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
from emulate_empty_actor import CPU,OUTPUT
import native_lingshi
from lingshi_features import feature_effect_ids
from lingshi_protocol import feature_response

def equipped(power=1300):return {'template_id':4020501,'guid':11,'position':0,'container':52,'flags':1,'lingshi':{'main_attr':8102012,'refine':0,'identified':1,'lingli':power,'refining':0,'entries':[{'id':1012,'refine':0},{'id':1022,'refine':0}]}}
class Tests(unittest.TestCase):
 def test_original_slot_ack_and_raw_request(self):
  packet=feature_response(0,1)
  cpu=CPU(packet[12:]);ret,used=cpu.run(0x3a53a10)
  self.assertEqual((ret,used),(0,9));self.assertEqual(cpu.read(OUTPUT+4,1),0);self.assertEqual(cpu.read(OUTPUT+5,4),1)
  raw=struct.pack('>IIQQI',29,0x207a,0,123,0x207a)+b'\0'
  request=native_lingshi.decode_request(raw,123)
  plan=native_lingshi.quote({'level':130,'equipped':[equipped()]},{},request,0)
  self.assertEqual(plan['progress']['slots'],{'0':1});self.assertEqual(plan['materials'],[{'template_id':3333031,'count':1}])
  self.assertEqual(plan['effect_ids'],[8103011])
 def test_power_eligibility_effect_disable_preserves_stored_level(self):
  state={'slots':{'0':2}};before=copy.deepcopy(state)
  self.assertEqual(feature_effect_ids(state,[equipped(1400)]),[8103012])
  self.assertEqual(feature_effect_ids(state,[equipped(1300)]),[8103011])
  self.assertEqual(feature_effect_ids(state,[equipped(1299)]),[])
  self.assertEqual(feature_effect_ids(state,[]),[]);self.assertEqual(state,before)
 def test_power_missing_equipment_level_and_max_fail_before_change(self):
  command={'mid':0x207a,'action':'slot_upgrade','slot':0}
  for role,progress in (({'level':130,'equipped':[equipped(1299)]},{}),({'level':119,'equipped':[equipped()]},{}),({'level':130,'equipped':[]},{}),({'level':130,'equipped':[equipped(99999)]},{'slots':{'0':10}})):
   before=copy.deepcopy(progress)
   with self.assertRaises(ValueError):native_lingshi.quote(role,progress,command,0)
   self.assertEqual(progress,before)
if __name__=='__main__':unittest.main()
