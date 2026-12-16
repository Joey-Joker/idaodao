"""Validate original transfer packets, mappings, and isolated pill delivery."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import re
import struct
import tempfile
import unittest
from unittest.mock import patch

from build_create_role_probe import records_from_file
from career_transfer_protocol import (
    CHECK_REQ, INFO_QUERY, START_REQ, TransferRequest, check_result, decode_request, start_result,
    transfer_info,
)
from career_transfer_rules import (confirmation_issue, mapped_id, original_tables,
                                   prepare_equipment_wardrobe_and_longzhu, qualification_issue,
                                   remap_bound_equipment, transfer_genders, valid_transfer_gender)
from fashion_protocol import build_set_wire, decode_set_wire
from native_longzhu import catalog as longzhu_catalog, normalize as normalize_longzhu
from native_item_lifetime import activate
from native_items import EquipmentItem, NormalItem
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer, PurchaseStore, State
from native_role_protocol import decode_create_request
from role_appearance_protocol import EMPTY_AVATAR, encode_avatar
from static.mall.emulate_empty_actor import CPU, OUTPUT


class CareerTransferFoundation(unittest.TestCase):
    ACTOR = 0x1000000001234
    NOW = 1795053600

    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        captures = records_from_file(root/'player_speed_candidate.dat')
        original = next(raw for mid,direction,raw in captures if mid==0x2f8 and direction==1)
        role = decode_create_request(original)
        cls.model = role['model']
        cls.uid = role['uid']
        cls.catalog = MallCatalog()

    def request(self, mid, body):
        return struct.pack('>IIQQI',28+len(body),mid,1,self.ACTOR,mid)+body

    def verify_native(self, buf):
        cpu = CPU(buf)
        self.assertEqual(cpu.run(0x3cb09f0),(0,len(buf)))
        return cpu

    def test_start_request_all_careers_and_unlock_vector(self):
        unlocks = (674, 10501, 128888)
        for career in range(14):
            for ids in ((),unlocks,tuple(range(10))):
                body = struct.pack('>IQB',self.uid,self.ACTOR,career)+self.model
                body += struct.pack('>i',len(ids))+b''.join(struct.pack('>i',n) for n in ids)
                packet = self.request(START_REQ,body)
                actual = decode_request(START_REQ,packet)
                self.assertEqual((actual.uid,actual.actor_id,actual.career,actual.model,actual.unlock_ids),
                                 (self.uid,self.ACTOR,career,self.model,ids))
                cpu = self.verify_native(packet[24:])
                self.assertEqual((cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,8),cpu.read(OUTPUT+16,1)),
                                 (self.uid,self.ACTOR,career))
                self.assertEqual(cpu.read(OUTPUT+4+0x5c5,4),len(ids))
                self.assertEqual([cpu.read(OUTPUT+8+0x5c5+4*i,4) for i in range(len(ids))],list(ids))

    def test_start_request_rejects_bounds_truncation_and_trailing(self):
        head = struct.pack('>IQB',self.uid,self.ACTOR,1)+self.model
        for count in (-1,11):
            body = head+struct.pack('>i',count)
            with self.assertRaises(ValueError):
                decode_request(START_REQ,self.request(START_REQ,body))
            self.assertNotEqual(CPU(struct.pack('>I',START_REQ)+body).run(0x3cb09f0)[0],0)
        for tail in (b'',bytes(3),struct.pack('>i',1),bytes(5)):
            with self.assertRaises(ValueError):
                decode_request(START_REQ,self.request(START_REQ,head+tail))
        invalid = struct.pack('>IQB',self.uid,self.ACTOR,14)+self.model+bytes(4)
        with self.assertRaises(ValueError):
            decode_request(START_REQ,self.request(START_REQ,invalid))

    def test_check_info_and_start_response_codecs(self):
        for msg in (CHECK_REQ,INFO_QUERY):
            request = self.request(msg,bytes(1))
            self.assertIsNone(decode_request(msg,request))
            self.verify_native(request[24:])
            with self.assertRaises(ValueError):
                decode_request(msg,self.request(msg,b''))
        for response in (
                check_result(self.ACTOR,-120008), transfer_info(7,self.NOW,2),
                start_result(self.ACTOR,7,EMPTY_AVATAR,-120008),
                start_result(self.ACTOR,7,encode_avatar([0]*50+[6501256]),0)):
            cpu = self.verify_native(response[8:])
            mid = struct.unpack_from('>I',response,4)[0]
            if mid==0x78ba:
                self.assertEqual(cpu.read(OUTPUT+4,4),2**32-120008)
                self.assertEqual(cpu.read(OUTPUT+8,8),self.ACTOR)
            elif mid==0x78b8:
                self.assertEqual([cpu.read(OUTPUT+4+i*4,4) for i in range(3)],[7,self.NOW,2])
            else:
                self.assertEqual(cpu.read(OUTPUT+8,8),self.ACTOR)
                self.assertEqual(cpu.read(OUTPUT+16,1),7)

    def test_original_migration_rules_and_bound_instance(self):
        tables = original_tables()
        self.assertEqual({kind:len(tab['rows']) for kind,tab in tables['mappings'].items()},
                         {'equip':589,'fashion':262,'child_skill':1,'title':44,'achievement':41,'longzhu':16})
        self.assertEqual(Counter(r['enumUpgradeType'] for r in tables['upgrade']['rows']),{0:24,1:169,2:416})
        self.assertEqual(mapped_id('fashion',683,0,6),3417)
        self.assertEqual(mapped_id('achievement',677,0,13),1145)
        self.assertEqual(mapped_id('title',110,0,1),6)
        self.assertEqual(mapped_id('child_skill',10501,0,7),10601)
        self.assertEqual(mapped_id('longzhu',25100,0,4),24200)
        bound = EquipmentItem(6501256,1,0,123,container=1,flags=1)
        loose = EquipmentItem(6501256,2,9,76)
        unrelated = NormalItem(1000929,3,1,10,flags=1)
        items = [bound,loose,unrelated]
        target = remap_bound_equipment(items,0,6)
        self.assertEqual(target,[replace(bound,template_id=7001256),loose,unrelated])
        self.assertEqual(remap_bound_equipment(target,6,0),items)
        self.assertIs(target[1],loose)
        with self.assertRaisesRegex(ValueError,'290, 291'):
            mapped_id('equip',6022390,8,0)
        incomplete = next(row for row in tables['mappings']['equip']['rows'] if row[0]==8)
        with self.assertRaisesRegex(ValueError,'无唯一目标'):
            mapped_id('equip',incomplete[1],0,13)

    def test_return_pill_delivery_start_and_expiry_from_official_quote(self):
        offers=self.catalog.quote(dict(commodity_id=8309,count=1,price=50000,price_type=1),now=self.NOW,level=160)
        self.assertEqual([(o.template_id,n,o.currency,o.unit_price) for o,n in offers],
                         [(180958,1,'bound_points',50000),(180956,1,'bound_points',0)])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'transfer.json'
            store = PurchaseStore(path,self.ACTOR,self.catalog.policies,wall_clock=lambda:self.NOW)
            proposed = store.inventory_proposal([],store.state.powers,store.state.ready_at)
            for offer,count in offers:
                store._offer(offer)
                store._deliver(proposed,offer,count)
            store._commit(proposed)
            reloaded = PurchaseStore(path,self.ACTOR,self.catalog.policies,wall_clock=lambda:self.NOW+86400)
            pills={item.template_id:item for item in reloaded.state.items}
            self.assertEqual((pills[180958].expire_time,pills[180958].expire_duration),(0,0))
            deadline=self.NOW+30*86400
            self.assertEqual((pills[180956].expire_time,pills[180956].expire_duration),(deadline,0))
            self.assertEqual(activate(pills[180956],deadline-1),pills[180956])
            with self.assertRaisesRegex(ValueError,'item_expired'):
                activate(pills[180956],deadline)

    def test_transfer_gender_preserves_supported_current_gender_and_restores_origin(self):
        source = Path(__file__).resolve().parents[1] / 'careers' / 'PlayerAvatarCreateTable.xml'
        pairs = {(int(career), int(gender)) for career, gender in
                 re.findall(rb'<mPlayerAvatarConfig mJobID="(\d+)"[^>]* mSex="(\d+)"', source.read_bytes())}
        self.assertEqual(len(pairs), 38)
        self.assertEqual({(career, gender) for career, genders in transfer_genders().items()
                          for gender in genders}, pairs)
        for career, allowed in transfer_genders().items():
            for current in range(3):
                role = {'model': f'{current:08x}'}
                for gender in range(3):
                    with self.subTest(career=career, current=current, gender=gender):
                        expected = gender == current if current in allowed else gender in allowed
                        self.assertEqual(valid_transfer_gender(role, career, gender), expected)
                        for origin in allowed:
                            expected = gender == (current if current in allowed else origin)
                            self.assertEqual(valid_transfer_gender(
                                role, career, gender, {'model': f'{origin:08x}'}), expected)

    def test_return_confirmation_checks_cooldown_expiry_and_original_gender(self):
        now = self.NOW
        original_model = bytes(3)+b'\x02'+self.model[4:]
        current_model = bytes(3)+b'\x01'+self.model[4:]
        source = dict(career=6, model=original_model.hex())
        target = dict(career=7, model=current_model.hex())
        role = dict(target, level=80)
        journal = dict(before=source, after=target, at=now-3599, pending=False, returning=False)
        state = State(items=[], powers={}, ready_at={}, wallets={}, receipts={}, career_transfer=journal)
        command = TransferRequest(self.uid, self.ACTOR, 6, original_model, ())
        self.assertIn('冷却',confirmation_issue(role,state,command,now)[1])
        journal['at'] -= 1
        self.assertIn('初心丹',confirmation_issue(role,state,command,now)[1])
        forward = NormalItem(180958, 2, 1, 0, flags=1)
        unknown_birth = NormalItem(180956, 3, 1, 1, flags=1)
        expired = NormalItem(180956, 4, 1, 2, flags=1, expire_time=now)
        state.items = [forward, unknown_birth, expired]
        self.assertIn('初心丹',confirmation_issue(role,state,command,now)[1])
        state.items.append(NormalItem(180956, 5, 1, 3, flags=1, expire_time=now+1))
        before = deepcopy(state)
        self.assertIsNone(confirmation_issue(role,state,command,now))
        self.assertIn('体型',confirmation_issue(role,state,replace(command,model=bytes(264)),now)[1])
        self.assertIn('妆容',confirmation_issue(role,state,replace(command,unlock_ids=(100,)),now)[1])
        self.assertEqual(state,before)

    def test_transfer_commit_boundaries_and_reversible_provenance_survive_reload(self):
        from career_transfer_store import prepare_and_commit, recover_store
        from native_fashion import CATALOG
        from native_role_store import load_roles, save_roles

        fashions = {int(k): v for k, v in json.loads(CATALOG.read_bytes())['fashions'].items()}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            role_path = root / 'offline_roles.json'
            initial = dict(actor_id=self.ACTOR, name='转职隔离角色', career=0, model=self.model.hex(),
                           level=160, map_id=10001, map_x=0, map_y=0, create_time=self.NOW)
            save_roles(role_path, [initial])
            now = self.NOW
            path = root / 'stock.json'
            store = PurchaseStore(path, self.ACTOR, self.catalog.policies, wall_clock=lambda: now)
            item = EquipmentItem(6501256, 7, 0, 123, flags=1)
            proposed = store.inventory_proposal([item], store.state.powers, store.state.ready_at)
            proposed.fashion_owned[683] = now + 86400
            for tid in (180958, 180956):
                store._deliver(proposed, Offer(f'transfer.fixture.{tid}', tid, 1, 'points', 0, 1), 1)
            store._commit(proposed)
            pills = {i.template_id: i.guid for i in store.state.items}
            inventory_before, roles_before = path.read_bytes(), role_path.read_bytes()
            progress = lambda state, role: None
            with patch.object(store, '_commit', side_effect=OSError('initial stock write')):
                with self.assertRaisesRegex(OSError, 'initial stock write'):
                    prepare_and_commit(store, initial, 6, initial['model'], pills[180958], fashions, progress)
            self.assertEqual((path.read_bytes(), role_path.read_bytes()), (inventory_before, roles_before))

            original_commit = store._commit

            def fail_final_mark(state):
                if not state.career_transfer['pending']:
                    raise OSError('final stock write')
                original_commit(state)

            with patch.object(store, '_commit', side_effect=fail_final_mark):
                with self.assertRaisesRegex(OSError, 'final stock write'):
                    prepare_and_commit(store, initial, 6, initial['model'], pills[180958], fashions, progress)
            target = dict(initial, career=6)
            self.assertEqual(load_roles(role_path), [target])
            reloaded = PurchaseStore(path, self.ACTOR, self.catalog.policies, wall_clock=lambda: now)
            self.assertEqual(reloaded.state.career_transfer['fashion'], [[3417, 683]])
            self.assertEqual(reloaded.state.career_transfer['equipment'], [[7, 6501256, 7001256]])
            self.assertTrue(reloaded.state.career_transfer['pending'])
            self.assertEqual(reloaded.state.fashion_owned, {3417: self.NOW + 86400})
            self.assertEqual(reloaded.state.items[0], replace(item, template_id=7001256))
            self.assertEqual({i.guid for i in reloaded.state.items}, {7, pills[180956]})

            save_roles(role_path, [dict(target, career=1)])
            saved = path.read_bytes()
            with self.assertRaisesRegex(ValueError, '冲突'):
                recover_store(reloaded)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(load_roles(role_path), [dict(target, career=1)])
            save_roles(role_path, [target])
            with patch('career_transfer_store.save_roles') as role_write:
                self.assertEqual(recover_store(reloaded), {'career': 6, 'model': target['model']})
                role_write.assert_not_called()
            self.assertIsNone(recover_store(reloaded))

            def return_to(career=0):
                return prepare_and_commit(reloaded, target, career, initial['model'], pills[180956], fashions, progress)

            saved = path.read_bytes()
            now = self.NOW + 3599
            with self.assertRaisesRegex(ValueError, '冷却'):
                return_to()
            now = self.NOW + 3600
            with self.assertRaisesRegex(ValueError, '原门派'):
                return_to(career=1)
            from weekly_calendar_state import week_start
            next_week = week_start(self.NOW) + 7 * 86400
            for locked in (next_week-2, next_week-1, next_week, next_week+10):
                now = locked
                with self.assertRaisesRegex(ValueError, '当前时段'):
                    return_to()
            now = self.NOW + 30 * 86400
            with self.assertRaisesRegex(ValueError, 'item_expired'):
                return_to()
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(load_roles(role_path), [target])
            now = self.NOW + 30 * 86400 - 1
            self.assertEqual(return_to(), {'career': 0, 'model': initial['model']})
            final = PurchaseStore(path, self.ACTOR, self.catalog.policies, wall_clock=lambda: now)
            self.assertEqual(load_roles(role_path), [initial])
            self.assertEqual(final.state.fashion_owned, {683: self.NOW + 86400})
            self.assertEqual(final.state.items, [item])
            self.assertEqual((final.state.career_transfer['equipment'], final.state.career_transfer['fashion']), ([], []))

    def test_transfer_proposal_preserves_bound_items_outfit_and_dye(self):
        from native_fashion import CATALOG
        fashions = {int(k):v for k,v in json.loads(CATALOG.read_bytes())['fashions'].items()}
        dye = dict(flag=1,current=bytes(13).hex(),saved=[bytes(13).hex(),*([None]*15)])
        outfit = [0]*35
        outfit[8] = 683
        palette = [0]*35
        palette[8] = 1
        wire = build_set_wire(outfit,name='原搭配',dye=palette,face_model_slot=2)
        state = State(
            [EquipmentItem(6501256,2,9,76),EquipmentItem(6501256,3,10,70,flags=1)],
            {0:(100,100),1:(50,50)}, {}, {'bound_points':50000}, {},
            equipped=[EquipmentItem(6501256,1,0,123,container=1,flags=1)],
            fashion_owned={683:self.NOW+86400},fashion_active=1,
            fashion_sets={1:wire.hex()},fashion_dyes={683:dye},
            cultivation={'longzhu':normalize_longzhu({},0)})
        before = deepcopy(state)
        result, origin = prepare_equipment_wardrobe_and_longzhu(state,0,6,fashions)
        self.assertEqual(state,before)
        self.assertEqual(result.items,[state.items[0],replace(state.items[1],template_id=7001256)])
        self.assertEqual(result.equipped,[replace(state.equipped[0],template_id=7001256)])
        self.assertEqual(result.fashion_owned,{3417:self.NOW+86400})
        self.assertEqual(result.fashion_dyes,{3417:dye})
        target_wire=bytes.fromhex(result.fashion_sets[1])
        self.assertEqual(decode_set_wire(target_wire)['fashion_ids'][8],3417)
        self.assertEqual(target_wire[140:],wire[140:])
        self.assertEqual(result.fashion_active,1)
        self.assertEqual(origin,{'source':0,'target':6,
            'equipment':{1:(6501256,7001256),3:(6501256,7001256)},'fashion':{3417:683}})
        with self.assertRaisesRegex(ValueError,'1, 2'):
            prepare_equipment_wardrobe_and_longzhu(result,6,0,fashions)
        restored, _ = prepare_equipment_wardrobe_and_longzhu(result,6,0,fashions,returning=origin)
        self.assertEqual(restored,before)
        state.fashion_owned[3417]=0
        with self.assertRaisesRegex(ValueError,'同一目标'):
            prepare_equipment_wardrobe_and_longzhu(state,0,6,fashions)
        self.assertEqual(state.fashion_owned,{683:self.NOW+86400,3417:0})

    def test_transfer_proposal_all_career_longzhu_heart_levels(self):
        for source in range(14):
            for active in (False,True):
                progress=normalize_longzhu({},source)
                progress['switch_state']=int(active)
                for slot in progress['slots']:
                    slot['jinggong_level']=2
                    if active and slot['teji_id']:
                        slot['teji_id']=longzhu_catalog().next_row(slot['teji_id'])['iId']
                state=State([],{}, {}, {}, {},cultivation={'longzhu':progress})
                for target in range(14):
                    if source==target:continue
                    with self.subTest(source=source,target=target,active=active):
                        result,origin=prepare_equipment_wardrobe_and_longzhu(state,source,target,{})
                        hearts=result.cultivation['longzhu']
                        self.assertEqual(hearts['switch_state'],int(active))
                        for slot in hearts['slots']:
                            self.assertEqual(slot['jinggong_level'],2)
                            if slot['teji_id']:
                                row=longzhu_catalog().row(slot['teji_id'])
                                self.assertEqual((row['nCareer'],row['iLevel']),(target,int(active)))
                        restored,_=prepare_equipment_wardrobe_and_longzhu(result,target,source,{},returning=origin)
                        self.assertEqual(restored,state)

    def test_transfer_precheck_distinguishes_quest_completion_from_stage_reached(self):
        from story_opening import PAID, SCHOOL_PATHS, validate
        role=dict(level=80,career=12)
        path=SCHOOL_PATHS[12]
        state=State([],{}, {}, {}, {})
        for qid, expected in ((3421,-211506),(25339,None)):
            state.story_opening = dict(quest=qid,since=self.NOW,bits=0,
                receipt=[f'{i:032x}.{i:064x}' for i,_ in enumerate(set(path[:path.index(qid)])&PAID,1)])
            validate(state.story_opening)
            actual=qualification_issue(role,state,self.NOW)
            self.assertEqual(actual[0] if actual else None,expected)
        self.assertEqual(qualification_issue(dict(role,level=79),state,self.NOW)[0],-120008)
        self.assertEqual(qualification_issue(dict(role,career=6),State([],{}, {}, {}, {}),self.NOW)[0],-211507)

    def test_transfer_precheck_requires_completion_of_active_school_events(self):
        from native_story_quick import initial

        state = State([], {}, {}, {}, {}, story_quick=initial())
        state.story_quick['effects'] = {'events': [18596, 18597, 18598]}
        self.assertEqual(qualification_issue(dict(career=10, level=80), state, self.NOW),
                         (-211507, '转职前请先完成见闻《清明祭·丹心寄人间》、《长相思·幽夜照影来》、《意凌云·海阔任天空》。'))
