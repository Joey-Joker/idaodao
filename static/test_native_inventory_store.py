from pathlib import Path
import json,sys,tempfile,unittest
from dataclasses import replace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_items import NormalItem
from native_inventory_store import save_state,load_state,SaveError

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'bag.json'
        self.actor=281475032260657;self.item=NormalItem(2220250,0x7000000000000001,5,0)
        self.powers={0:(100,280),1:(300,500)}
    def tearDown(self):self.tmp.cleanup()
    def save(self,items=None,ready=None):
        save_state(self.path,self.actor,[self.item] if items is None else items,self.powers,
                   {} if ready is None else ready,wall_now=1000,mono_now=10)
    def load(self,wall=1000,mono=10):return load_state(self.path,self.actor,wall_now=wall,mono_now=mono)
    def test_absent_differs_from_empty(self):
        self.assertIsNone(self.load());self.save(items=[])
        self.assertEqual(self.load().items,[])
    def test_moved_stack_and_powers(self):
        moved=replace(self.item,position=31,count=4);self.save([moved])
        self.assertEqual(self.load().items,[moved]);self.assertEqual(self.load().powers,self.powers)
    def test_restart_preserves_remaining_cooldown(self):
        self.save(ready={2220250:190})
        self.assertEqual(self.load(wall=1060,mono=50).ready_at,{2220250:170})
        self.assertEqual(self.load(wall=1180).ready_at,{})
        self.assertEqual(self.load(wall=900,mono=50).ready_at,{2220250:230})
    def test_corrupt_never_defaults(self):
        for raw in [b'',b'{',b'null',b'[]',b'\xff',b'{"version":1,"version":2}',b'x'*65537]:
            self.path.write_bytes(raw)
            with self.assertRaises(SaveError):self.load()
    def test_actor_version_and_schema(self):
        for field,value in [('actor_id',1),('version',2),('schema','wrong'),('bag_slots',33)]:
            self.save();data=json.loads(self.path.read_text());data[field]=value
            self.path.write_text(json.dumps(data))
            with self.assertRaises(SaveError):self.load()
    def test_item_validation_and_duplicate_identity(self):
        invalid=[replace(self.item,position=32),replace(self.item,count=0),replace(self.item,count=10000),
                 replace(self.item,guid=0),replace(self.item,count=True),replace(self.item,template_id=123),
                 replace(self.item,container=1),replace(self.item,flags=1),replace(self.item,subtype=1)]
        for item in invalid:
            with self.assertRaises(SaveError):self.save([item])
        for items in [[self.item,replace(self.item,position=1)],
                      [self.item,replace(self.item,guid=2)]]:
            with self.assertRaises(SaveError):self.save(items)
    def test_atomic_failure_keeps_previous_file(self):
        self.save();original=self.path.read_bytes()
        with patch('native_inventory_store.os.replace',side_effect=OSError('test failure')):
            with self.assertRaises(SaveError):self.save([])
        self.assertEqual(self.path.read_bytes(),original)
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])
    def test_invalid_cooldown_or_powers_do_not_overwrite(self):
        self.save();original=self.path.read_bytes()
        for ready in [{2220250:191},{123:20},{2220250:float('nan')}]:
            with self.assertRaises(SaveError):self.save(ready=ready)
        self.assertEqual(self.path.read_bytes(),original)
        with self.assertRaises(SaveError):save_state(self.path,self.actor,[self.item],{0:(999,280),1:(500,500)}, {})

if __name__=='__main__':unittest.main()
