from pathlib import Path
from unittest.mock import patch
import copy,hashlib,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_native_npc_metadata as p
from identity_contract_services import merge_world_catalog as contracts
from identity_assassination_services import merge_world_catalog as assassination
import identity_treasure_npcs as treasure
from identity_treasure_catalog import catalog

class NativeNpcTests(unittest.TestCase):
    def test_exact_current25_raw_fields_original_xml_and_group_counts(self):
        rows=p._catalog();self.assertEqual(len(rows),25)
        self.assertEqual(sum(r['group']=='publisher'for r in rows.values()),14)
        self.assertEqual(sum(r['group']=='lower_treasure'for r in rows.values()),10)
        self.assertEqual(sum(r['group']=='assassination_broker'for r in rows.values()),1)
        for tid in rows:
            n=p.metadata(tid);o=p.original(tid);self.assertEqual(n['name'],o['attributes']['szName'])
            self.assertEqual(n['level'],int(o['attributes']['nLevel']));self.assertEqual(len(bytes.fromhex(n['raw_hex'])),648)
        with self.assertRaises(ValueError):p.metadata(168003) # Not sampled; never invent a merchantnativeverify.
    def test_publishers_and_board_only_upgrade_evidence_not_fields_or_points(self):
        for name,merge in(('contract_services.json',contracts),('assassination_services.json',assassination)):
            original=json.loads((p.BASE/name).read_text('utf8'));current=merge({})
            for mid,w in original['worlds'].items():
                manifest,functions=current[int(mid)];self.assertEqual(manifest['npcs'],w['manifest']['npcs']);self.assertEqual(functions,w['functions'])
                for tid,old in w['manifest']['definitions'].items():
                    new=manifest['definitions'][tid];self.assertTrue(new['native_verified'])
                    self.assertEqual(new['native_verification']['snapshot_sha256'],p.SOURCE_SHA)
                    self.assertEqual({k:v for k,v in new.items()if k not in('native_verified','native_verification')},
                        {k:v for k,v in old.items()if k not in('native_verified','native_verification')})
            again=merge(current);self.assertEqual(current,again)
    def test_manifest_or_native_identity_change_does_not_get_verification(self):
        manifest=contracts({})[10001][0]['definitions']['20104718'];manifest['avatar_id']+=1
        with self.assertRaises(ValueError):p.verify_definition(manifest)
        row=copy.deepcopy(next(iter(p._catalog().values())));native=copy.deepcopy(row['native']);row['native']['level']+=1
        with self.assertRaises(ValueError):p._validate_row(row,native)
    def test_changed_capture_or_catalog_source_sha_fails(self):
        real=Path.read_bytes
        for target in(p.BASE/p.SOURCE,p.BASE/'identity_npc_verified_catalog.json'):
            p._catalog.cache_clear()
            def changed(path):return real(path)+b' 'if path==target else real(path)
            try:
                with patch.object(Path,'read_bytes',changed):
                    with self.assertRaises(ValueError):p.metadata(20104578)
            finally:p._catalog.cache_clear()
        self.assertEqual(p.metadata(20104578)['name'],'暗杀情报板')
    def test_all61_to95_original_npc_branches_fixed_values_and_old_five_unchanged(self):
        reached=set()
        for level in range(61,96):
            row=catalog().reward(10001,level,1)
            for b in catalog().branches(row):
                if b['type']!='TREASURE_REWARD_TYPE_NPC'or not b['weight']:continue
                d=treasure.definition(b['id'],level)
                if b['id']in p.LOW_TREASURE_IDS:
                    reached.add(b['id']);self.assertEqual(d['composition_policy'],None)
                    self.assertEqual(d['level'],p.metadata(b['id'])['level']);self.assertEqual(d['hp'],int(p.original(b['id'])['attributes']['nMAX_HP']))
        self.assertEqual(reached,set(p.LOW_TREASURE_IDS))
        old=json.loads((p.BASE/'treasure_npc_original.json').read_text('utf8'))
        for r in old['rows']:
            retained=treasure.resources()[r['id']];self.assertEqual(retained['original'],r)
            self.assertEqual(retained['capture_sha256'],hashlib.sha256((p.BASE/'activity_resources_20261101_080013.json').read_bytes()).hexdigest())
        self.assertEqual(len(treasure.resources()),15);self.assertEqual(len(treasure.source_files()),2)
if __name__=='__main__':unittest.main()
