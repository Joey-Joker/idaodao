"""回读来源及草案，定点核验原商城物品策略；不运行剧情大模块测试。"""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from compression import zstd

SOURCE = json.loads((ROOT/'static/wanxiang_63/next_public_sources.json').read_text('utf8'))


def xml(raw):
    return ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"', b'', raw))


class NextPublicSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parents = {r['quest']: r for r in SOURCE['quests']}

    def test_table_slices_hashes_and_parsed_attributes(self):
        rows = [*SOURCE['quests'], *SOURCE['subquests'].values(), *SOURCE['npcs'].values(),
                *SOURCE['dialogs'].values(), *SOURCE['activities'], *SOURCE['transfers'],
                *SOURCE['voice_resources'], SOURCE['event_context']['27005'],
                *SOURCE['event_context']['planes_260810']]
        self.assertGreater(len(rows), 40)
        with open(SOURCE['source'], 'rb') as handle:
            self.assertEqual(Path(SOURCE['source']).stat().st_size, SOURCE['table_bytes'])
            for row in rows:
                with self.subTest(offset=row['offset']):
                    handle.seek(row['offset'])
                    raw = handle.read(row['length'])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
                    self.assertEqual(raw, row['xml'].encode('utf8'))
                    self.assertEqual(xml(raw).attrib, row['attributes'])

    def test_predecessors_successors_and_prior_parent_evidence(self):
        self.assertEqual({(r['predecessor'], r['successor']) for r in SOURCE['chain_links']},
                         {(41603,41604), (41604,41605), (41605,41701)})
        with open(SOURCE['source'], 'rb') as handle:
            for link in SOURCE['chain_links']:
                needle = f'<dwForwardQuestsIdArray v="{link["predecessor"]}"/>'.encode()
                handle.seek(link['offset'])
                self.assertEqual(handle.read(len(needle)), needle)
                successor = self.parents[link['successor']]
                self.assertLessEqual(successor['offset'], link['offset'])
                self.assertLess(link['offset'], successor['offset']+successor['length'])
        for qid, previous in ((41604,41603), (41605,41604), (41701,41605)):
            node = xml(self.parents[qid]['xml'].encode())
            self.assertEqual([int(n.attrib['v']) for n in node.findall('./dwForwardQuestsIdArray/dwForwardQuestsIdArray')], [previous])
            self.assertEqual(self.parents[qid]['predecessors'], [previous])
        old = json.loads((ROOT/'static/wanxiang_63/parent_sources.json').read_text('utf8'))
        previous, = [r for r in old['quests'] if r['quest']==41603]
        self.assertEqual(SOURCE['prior_parent_match'], {k:previous[k] for k in ('quest','offset','length','sha256')})
        self.assertEqual(self.parents[41603]['xml'], previous['xml'])

    def test_original_direct_children_order_and_request_indices(self):
        parent = xml(self.parents[41604]['xml'].encode())
        children = parent.findall('./vecQiaoduan/vecQiaoduan')
        self.assertEqual([int(c.attrib['nID']) for c in children], list(range(64018,64025)))
        self.assertEqual(SOURCE['stages']['41604']['children'], list(range(64018,64025)))
        for index, child in enumerate(children):
            cid = child.attrib['nID']
            row = SOURCE['subquests'][cid]
            node = xml(row['xml'].encode())
            self.assertEqual(node.attrib, child.attrib)
            self.assertEqual(row['parent'], 41604)
            self.assertEqual(row['request_indices'], [index])
            self.assertEqual([int(i.attrib['v']) for i in node.findall('./vecRequestIndex/vecRequestIndex')], [index])
            self.assertEqual(SOURCE['stages'][cid]['name'], child.attrib['szName'])
            self.assertEqual(SOURCE['stages'][cid]['chapter'], 900416)
            self.assertEqual(SOURCE['stages'][cid]['children'], [])
            self.assertIn(row['xml'], self.parents[41604]['xml'])
        self.assertEqual(xml(self.parents[41605]['xml'].encode()).findall('./vecQiaoduan/vecQiaoduan'), [])
        self.assertEqual(SOURCE['stages']['41605']['children'], [])
        self.assertEqual(SOURCE['stage_order'], [*range(64018,64025),41604,41605])
        self.assertEqual(set(SOURCE['stages']), {str(q) for q in SOURCE['stage_order']})

    def test_all_original_goals_preserved_in_draft(self):
        expected = [('QRT_NPC_TALK',10150125,0), ('QRT_WAIT',8,0),
                    ('QRT_NPC_TALK',10150127,0), ('QRT_ENTER_AREA',10012,80528),
                    ('QRT_WAIT',5,0), ('QRT_NPC_TALK',10150130,0), ('QRT_NPC_TALK',10150128,0)]
        node = xml(self.parents[41604]['xml'].encode())
        requests = node.findall('./request/request')
        self.assertEqual(len(requests), 7)
        for index, (request, triple) in enumerate(zip(requests,expected,strict=True)):
            attrs = request.attrib
            target, = SOURCE['stages'][str(64018+index)]['targets']
            self.assertEqual((attrs['enumGoal'],int(attrs['dwGoalParam1']),int(attrs['nGoalParam2'])), triple)
            self.assertEqual((target['kind'],target['target'],target['second']), triple)
            self.assertEqual(target['index'], int(attrs['requestIndex']))
            self.assertEqual((attrs['nGoalParam3'],attrs['nGoalParam4'],attrs['nGoalParam5']), ('0','0',''))
        self.assertEqual(SOURCE['stages']['41604']['targets'], [])
        activity, = SOURCE['stages']['41605']['targets']
        self.assertEqual(activity, dict(index=0,kind='QRT_ACTIVITY_START',target=2854,second=0,instance=0))
        original, = xml(self.parents[41605]['xml'].encode()).findall('./request/request')
        self.assertEqual((original.attrib['enumGoal'],original.attrib['dwGoalParam1']), ('QRT_ACTIVITY_START','2854'))

    def test_sfc_original_path_index_decompression_and_selected_rows(self):
        archive = SOURCE['archive']
        with open(archive['path'], 'rb') as handle:
            self.assertEqual(struct.unpack('<III',handle.read(12)), (0x1a434653,4,archive['index_count']))
            raw_index = handle.read(archive['index_count']*12)
            self.assertEqual(hashlib.sha256(raw_index).hexdigest(),archive['index_sha256'])
            index = dict(struct.iter_unpack('<QI',raw_index))
            for filename, row in SOURCE['assets'].items():
                with self.subTest(asset=filename):
                    value = 0x1712e27f4d2960db
                    for byte in row['path'].upper().encode('ascii'):
                        value = (value*0x43+byte)&((1<<64)-1)
                    self.assertEqual(f'{value:016x}',row['path_hash'])
                    self.assertEqual(index[value],row['offset'])
                    self.assertEqual(row['frame'],row['offset']+4)
                    handle.seek(row['offset'])
                    size, = struct.unpack('<I',handle.read(4))
                    self.assertEqual(size,row['compressed_length'])
                    raw = zstd.decompress(handle.read(size))
                    self.assertEqual(len(raw),row['length'])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                    self.assertEqual((ROOT/row['backup']).read_bytes(),raw)
                    tree = xml(raw)
                    self.assertEqual([n.attrib for n in tree.iter() if n.get('InstanceID') in ('5757','5758','5759','5760','301392')],row['rows'])
                    helper = [n.attrib for n in tree.iter() if n.get('TypeId')=='10150129' or n.get('NPCID')=='10150129']
                    self.assertEqual(helper,row['speech_helper_10150129_rows'])
                    self.assertEqual(helper,[])

    def test_npc_coordinates_layers_avatars_and_dialogue_targets(self):
        points = {r['InstanceID']:r for r in SOURCE['assets']['MonsterPointConfig.xml']['rows']}
        designers = {r['InstanceID']:r for r in SOURCE['assets']['DesignerStats.xml']['rows']}
        dialog = xml(SOURCE['dialogs']['41604']['xml'].encode())
        chains = [n.attrib for n in dialog.findall('./m_RequestChain/m_RequestChain')]
        self.assertEqual([int(r['m_nNPCID']) for r in chains], [10150125,10150127,10150130,10150128])
        expected = {64018:(5757,303868,86737,5862),64020:(5758,299123,92249,4254),
                    64023:(5759,263316,77778,3815),64024:(5760,263359,78706,3815)}
        for sid, (slot,x,y,z) in expected.items():
            target, = SOURCE['stages'][str(sid)]['targets']
            point, designer = points[str(slot)], designers[str(slot)]
            npc = SOURCE['npcs'][str(target['target'])]['attributes']
            self.assertEqual((target['instance'],target['x'],target['y'],target['z']), (slot,x,y,z))
            self.assertEqual((int(point['PosX']),int(point['PosY']),int(point['PosZ'])), (x,y,z))
            self.assertEqual((designer['MapID'],designer['NPCID'],designer['PosX'],designer['PosY']),
                             ('10012',point['TypeId'],str(x),str(y)))
            self.assertEqual((target['layer'],int(point['AlignedLayer'])), (0,0))
            self.assertEqual((target['avatar'],target['level'],target['direction']),
                             (int(npc['iAvatarID']),int(npc['nLevel']),int(point['Direction'])))
            self.assertEqual(target['name'],npc['szName'].strip())
            self.assertEqual(SOURCE['stages'][str(sid)]['map_id'],10012)

    def test_area_identity_geometry_and_floor(self):
        area, = SOURCE['assets']['AreaCfg.xml']['rows']
        target, = SOURCE['stages']['64021']['targets']
        self.assertEqual((area['InstanceID'],area['AreaID']), ('301392','80528'))
        self.assertEqual((target['instance'],target['second'],target['layer']), (301392,80528,0))
        self.assertEqual(target['region'],dict(x=263182,y=78901,z=3815,layer=0,shape='AREA_SHAPE_CIRCLE',radius=300))
        for key, source_key in (('x','PosX'),('y','PosY'),('z','PosZ'),('layer','AlignedLayer'),('radius','LRange')):
            self.assertEqual(target['region'][key],int(area[source_key]))
        self.assertEqual((area['EnableRH'],area['AreaType']), ('false','AREA_SHAPE_CIRCLE'))
        designer, = [r for r in SOURCE['assets']['DesignerStats.xml']['rows'] if r['InstanceID']=='301392']
        self.assertEqual((designer['ObjectType'],designer['ObjectID'],designer['MapID']), ('Area','80528','10012'))

    def test_original_rewards_once_on_parent_only(self):
        expected = [(2220501,5),(450013001,20),(1801578,20),(150245,200)]
        node = xml(self.parents[41604]['xml'].encode())
        items = [n.attrib for n in node.findall('./regularItemReward/regularItemReward') if n.attrib['dwItemReward']!='0']
        self.assertEqual([(int(n['dwItemReward']),int(n['nItemRewardCount'])) for n in items],expected)
        self.assertTrue(all(n['bBinding']=='true' and n['nCareer']=='ANY_MARTIALART' and n['enumItemType']=='QUEST_REWARD_ITEM_ITEM' for n in items))
        reward = dict(silver=0,xiuwei=0,goods=[dict(id=q,count=c,bound=True) for q,c in expected])
        self.assertEqual(SOURCE['stages']['41604']['reward'],reward)
        self.assertEqual(self.parents[41604]['reward'],reward)
        self.assertEqual((node.attrib['nMoneyReward'],node.attrib['nMoneyNoBoundReward'],node.attrib['nXiuweiReward']), ('0','0','0'))
        self.assertEqual([sid for sid,r in SOURCE['stages'].items() if 'reward' in r], ['41604'])
        for qid in (41604,41605):
            original = xml(self.parents[qid]['xml'].encode())
            self.assertTrue(all(n.attrib['dwItemReward']=='0' for n in original.findall('./selectItemReward/selectItemReward')))

    def test_reward_catalog_original_entries_and_offer_acceptance(self):
        from dataclasses import asdict
        from types import SimpleNamespace
        from native_mall_catalog import MallCatalog
        from native_purchase_store import Offer, PurchaseError, PurchaseStore

        audit = SOURCE['reward_catalog']
        catalog = MallCatalog()
        for filename, row in audit['sources'].items():
            raw = (ROOT/filename).read_bytes()
            self.assertEqual((len(raw),hashlib.sha256(raw).hexdigest()),(row['length'],row['sha256']))
        expected = [(2220501,5),(450013001,20),(1801578,20),(150245,200)]
        self.assertEqual([(r['template_id'],r['offer']['pack_count']) for r in audit['rows']],expected)
        original = xml(self.parents[41604]['xml'].encode())
        original_rows = {int(n.attrib['dwItemReward']):n.attrib for n in original.findall('./regularItemReward/regularItemReward') if n.attrib['dwItemReward']!='0'}
        for row in audit['rows']:
            tid = row['template_id']
            with self.subTest(template_id=tid):
                self.assertEqual(row['original_reward'],original_rows[tid])
                self.assertEqual(row['original_reward']['enumItemType'],'QUEST_REWARD_ITEM_ITEM')
                self.assertEqual(row['original_reward']['bBinding'],'true')
                self.assertEqual(row['catalog_entry'],catalog.items[str(tid)])
                self.assertEqual(row['catalog_entry']['kind'],'normal')
                self.assertEqual(row['catalog_entry']['stack_limit'],9999)
                policy = asdict(catalog.policies[tid])
                policy['allowed_flags'] = list(policy['allowed_flags'])
                self.assertEqual(row['policy'],policy)
                self.assertEqual(policy['allowed_flags'],[0,1])
                self.assertEqual(policy['kind'],'normal')
                offer = Offer(**row['offer'])
                self.assertEqual((offer.flags,offer.unit_price,offer.currency),(1,0,'points'))
                PurchaseStore._offer(SimpleNamespace(policies=catalog.policies),offer)
                with self.assertRaisesRegex(PurchaseError,'Offer item is unsupported'):
                    PurchaseStore._offer(SimpleNamespace(policies={}),offer)
                self.assertEqual(row['offer_check'],'accepted')

    def test_activity_versions_kept_without_inventing_completion(self):
        self.assertEqual(len(SOURCE['activities']),2)
        self.assertEqual({r['attributes']['StartTime'] for r in SOURCE['activities']}, {'2026;10;21;0;0;0;0','2026;9;30;0;0;0;0'})
        for row in SOURCE['activities']:
            attrs = row['attributes']
            self.assertEqual((attrs['ID'],attrs['Type'],attrs['EndTime']), ('2854','E_ACTIVITY_TYPE_QUEST','2036;12;31;0;23;59'))
            node = xml(row['xml'].encode())
            self.assertEqual(';'.join(n.attrib['v'] for n in node.findall('./StartTimeArray/StartTimeArray')),attrs['StartTime'])
        self.assertEqual(self.parents[41605]['attributes']['dwMapIdConditon'],'0')
        self.assertEqual(self.parents[41605]['attributes']['transmissionID'],'0')
        self.assertNotIn('layer',SOURCE['stages']['41605']['targets'][0])
        self.assertNotIn('terminal_done',SOURCE['stages']['41605'])
        self.assertNotIn('41701',SOURCE['stages'])
        audit = json.loads((ROOT/'static/story_activity_2854_audit.json').read_text('utf8'))
        branch = audit['runtime']['quest_dispatch']
        workspace = Path(audit['workspace'])
        report_raw = (workspace/branch['source']['file']).read_bytes()
        self.assertEqual(hashlib.sha256(report_raw).hexdigest(),branch['source']['sha256'])
        report = json.loads(report_raw)
        for field in ('dispatch','consumed_state','produced_goal_state'):
            self.assertEqual(branch[field],report[field])
        self.assertEqual(branch['source']['evidence_range_count'],30)
        chunks = {}
        for index, evidence in enumerate(report['evidence']):
            with self.subTest(evidence=evidence['id']):
                self.assertEqual(branch['source']['anchor_json_pointers'][evidence['id']],f'/evidence/{index}')
                with (workspace/evidence['file']).open('rb') as handle:
                    handle.seek(evidence['offset'])
                    raw = handle.read(evidence['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(),evidence['sha256'])
                self.assertEqual(raw.hex(),evidence['bytes'])
                chunks[evidence['id']] = raw
        route = branch['dispatch']['route']
        self.assertEqual(branch['dispatch']['function'],'0x2453e10')
        self.assertEqual(route,dict(enum='0x84',remap_address='0x2456213',remap_index='0x39',
                                    jump_entry='0x2456188',target_rva='0x2055e61',handler='0x2455e61'))
        index = chunks['goal_remap'][0x84-1]
        self.assertEqual(index,0x39)
        self.assertEqual(0x400000+struct.unpack_from('<I',chunks['goal_jump_table'],index*4)[0],0x2455e61)
        for site, target in ((0x2455e66,0x1e25390),(0x2455e76,0x1dec8f0),
                             (0x2455e7d,0x1dec8e0),(0x2455e8e,0x1fb70a0),
                             (0x2455e9b,0x1e69e10),(0x2455ee2,0x2440140)):
            offset = site-0x2455e61
            self.assertEqual(chunks['activity_start_case'][offset],0xe8)
            self.assertEqual(site+5+struct.unpack_from('<i',chunks['activity_start_case'],offset+1)[0],target)
        self.assertIn(bytes.fromhex('0fb64029'),chunks['selector'])
        self.assertEqual(chunks['activity_start_case'][0x11:0x15],bytes.fromhex('84c07407'))
        self.assertEqual(chunks['table_getters'][:7],bytes.fromhex('488b81580d0000'))
        self.assertEqual(chunks['table_getters'][0x10:0x17],bytes.fromhex('488b81600d0000'))
        state = branch['consumed_state']
        self.assertEqual(state['predicate'],'0x1e69e10')
        self.assertEqual(state['result'],'adjusted_now >= convert_tm_via_slot0x4eb2588(parsed_start) - 0x7080')
        for field in ('reads_end_time','reads_runtime_interval_tree','reads_activity_config_role_or_level_fields'):
            self.assertIs(state[field],False)
        self.assertIn(bytes.fromhex('488b4f38'),chunks['start_time_predicate'])
        self.assertIn(bytes.fromhex('4c8ba3f80000004c03e0'),chunks['start_time_predicate'])
        self.assertIn(bytes.fromhex('4805808fffff'),chunks['start_time_predicate'])
        self.assertIn(bytes.fromhex('0f9dc0'),chunks['start_time_predicate'])
        self.assertIs(audit['decision']['client_quest_dispatch_identified'],True)
        for field in ('runtime_activity_state_confirmed','can_faithfully_enable_41605_now',
                      'terminal_done_allowed','qrt_reads_51a6_runtime_tree'):
            self.assertIs(audit['decision'][field],False)
        self.assertIs(audit['runtime']['producer_followup']['consumed_by_qrt_activity_start'],False)
        self.assertEqual(audit['decision']['required_behavior'],'keep_locked')
        production = json.loads((ROOT/'static/story_wanxiang_main.json').read_text('utf8'))['41605']
        self.assertEqual(production['targets'],SOURCE['stages']['41605']['targets'])
        self.assertNotIn('terminal_done',production)
        handler = (ROOT/'story_wanxiang_main.py').read_text('utf8')
        self.assertIn("if terminal and 'terminal_done' not in definition:",handler)
        self.assertIn("row['bits']!=completion_bits(definition)",handler)

    def test_transfers_preserved_without_guessing_binding_or_layer(self):
        transfers = {r['attributes']['TransferId']:r['attributes'] for r in SOURCE['transfers']}
        self.assertEqual(set(transfers), {'260811','260812'})
        self.assertEqual(tuple(transfers['260812'][k] for k in ('MapId','PosX','PosY','PosZ','Direction')), ('10012','302481','88494','5870','316'))
        self.assertEqual(tuple(transfers['260811'][k] for k in ('MapId','PosX','PosY','PosZ')), ('10012','200971','139961','38388'))
        self.assertTrue(all('accept_transfer' not in row for row in SOURCE['stages'].values()))
        self.assertTrue(all('AlignedLayer' not in row and 'layer' not in row for row in transfers.values()))

    def test_event_voice_hooks_and_inbound_event_boundary(self):
        self.assertEqual([r['stage'] for r in SOURCE['event_hooks']], [64018,64019,64021])
        for hook in SOURCE['event_hooks']:
            original = xml(SOURCE['subquests'][str(hook['stage'])]['xml'].encode())
            self.assertEqual(hook['script'],original.attrib[hook['field']])
            self.assertLessEqual(set(re.findall(r'(\w+)\(',hook['script'])), {'AddNpcTalkTime','AddSelfTalkTime'})
        names = {r['attributes']['dwResIDName'] for r in SOURCE['voice_resources']}
        for base in ('voice_QJZX_a_62','voice_QJZX_a_63','voice_QJZX_a_64','voice_QJZX_a_65','voice_QJZXWJ_a_23','voice_QJZXWJ_a_24'):
            self.assertTrue(any(n==base or n.startswith(base+'_') for n in names),base)
        self.assertEqual(SOURCE['event_context']['27005']['attributes']['MapID'],'260810')
        for row in SOURCE['event_context']['planes_260810']:
            self.assertEqual((row['attributes']['dwPlaneId'],row['attributes']['dwNormalMapId']), ('260810','10007'))
        for sid, stage in SOURCE['stages'].items():
            self.assertNotIn('scene_done',stage)
            self.assertNotIn('movie_seconds',stage)
            self.assertNotIn('terminal_done',stage)
        self.assertIn('10150129',SOURCE['subquests']['64019']['attributes']['finishEvent'])
        self.assertFalse(any(t['target']==10150129 for s in SOURCE['stages'].values() for t in s['targets']))

    def test_backup_draft_and_unknowns_match_delivery(self):
        backup = ROOT/'backups/story_continue63_20261125/next_public'
        self.assertEqual(json.loads((backup/'STAGE_draft.json').read_text('utf8')),SOURCE['stages'])
        self.assertEqual(json.loads((backup/'handoff.json').read_text('utf8')),SOURCE['handoff'])
        self.assertEqual(json.loads((backup/'reward_catalog_audit.json').read_text('utf8')),SOURCE['reward_catalog'])
        self.assertEqual(len(SOURCE['handoff']['unknowns']),5)
        for row in SOURCE['quests']:
            self.assertEqual((backup/f'table_quest_{row["quest"]}.xml').read_bytes(),row['xml'].encode())


if __name__=='__main__':
    unittest.main()
