"""Actual temporary PurchaseStore cage→owned pet→native follow replay."""
import copy,struct,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.identity import test_native_identity_hunting_adapter as fixtures
from static.identity.test_native_identity_contracts import request,ACTOR
from native_identity_pets import NativePets,adoption_record
from native_items import NormalItem
from native_purchase_store import PurchaseStore
from identity_hunting_pet_catalog import row,capacity

class Pets(unittest.TestCase):
    def setUp(self):
        fixtures.HuntingAdapter.setUpClass();self.f=fixtures.HuntingAdapter();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.rt=NativePets(self.f.host);p=copy.deepcopy(self.f.store.state)
        p.items=[NormalItem(30101001,3333333,2,0,flags=1)];self.f.store._commit(p)
        self.open=request(0x3e80,struct.pack('>BBHBIHHHi',3,2,0,0,0,1,0,0,77),500)
    def adopt(self):
        out=self.rt.handle_request(0x3e80,self.open)
        self.assertEqual(len(self.rt.state['owned']),1)
        return next(iter(self.rt.state['owned'].values())),out
    def skill(self,rid,skill=90011,flow=501,target=ACTOR):
        return self.rt.handle_request(0x48db,request(0x48db,b'\x04'+struct.pack('>iQiiiQ',1,rid,0,skill,0,target),flow))
    def test_repeated_capability_uses_host_catalog_without_reloading(self):
        expected=self.rt.capability();before=self.f.path.read_bytes()
        with patch('identity_catalog.IdentityCatalog',side_effect=MemoryError('unexpected catalog reload')):
            for _ in range(20):self.assertEqual(self.rt.capability(),expected)
        self.assertEqual(self.f.path.read_bytes(),before)
    def test_adoption_uses_host_catalog_without_reloading(self):
        with patch('identity_catalog.IdentityCatalog',side_effect=MemoryError('unexpected catalog reload')):
            pet,out=self.adopt()
        self.assertEqual(pet['type_id'],30101001)
        self.assertEqual(self.f.store.state.items[0].count,1)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x48dd for p in out))
    def test_capacity_recomputes_current_talents_with_supplied_catalog_and_bounds(self):
        from unittest.mock import Mock
        from identity_hunting_pet_catalog import _capacity_rows
        core=self.f.host.state['core'];before=copy.deepcopy(core)
        base=_capacity_rows()[(self.f.host.role['career'],self.f.host.role['level'])]
        additions=(3,5,-base,201-base);attributes=[]
        for extra in additions:
            row=[0]*97;row[32]=extra;attributes.append(row)
        owner=Mock();owner.attributes.side_effect=attributes
        with patch('identity_catalog.IdentityCatalog',side_effect=MemoryError('unexpected catalog reload')):
            self.assertEqual(capacity(self.f.host.role,core,owner),base+3)
            self.assertEqual(capacity(self.f.host.role,core,owner),base+5)
            for _ in range(2):
                with self.assertRaisesRegex(ValueError,'original pet capacity native bounds'):
                    capacity(self.f.host.role,core,owner)
        self.assertEqual(owner.attributes.call_count,4)
        owner.attributes.assert_called_with(core['identities'])
        self.assertEqual(core,before)
    def test_actual_cage_once_owned_save_initial_and_capability(self):
        before=self.rt.capability();self.assertTrue(before['can_add_pet']);self.assertEqual(before['capacity'],16)
        pet,out=self.adopt();self.assertEqual(pet['type_id'],30101001)
        self.assertEqual(self.f.store.state.items[0].count,1)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x48dd for p in out))
        old=self.f.path.read_bytes();self.rt.handle_request(0x3e80,self.open);self.assertEqual(old,self.f.path.read_bytes())
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock)
        self.assertEqual(loaded.state,self.f.store.state);self.assertEqual(self.rt.capability()['owned_count'],1)
        self.assertEqual(int.from_bytes(self.rt.initial()[-1][4:8],'big'),0x48dd)
    def test_malformed_native_pet_queries_and_cage_use_do_not_escape_or_mutate(self):
        before=self.f.path.read_bytes()
        for body in(b'',b'\x01',b'\x01\0\0',b'\x01\0\0\0\0\0',b'\x09',b'\x04\0\0\0\x01',b'\xff'):
            self.assertEqual(self.rt.handle_request(0x48db,request(0x48db,body,900)),[])
        # Original reserved is I32 and has no authorization meaning; querying
        # with a nonzero value still returns only this actor's existing list.
        for reserved in(0,1,-1):
            raw=request(0x48db,b'\x01'+struct.pack('>i',reserved),901)
            out=self.rt.handle_request(0x48db,raw);self.assertEqual(int.from_bytes(out[0][4:8],'big'),0x48dc)
        for n in(29,32,len(self.open)-1):
            truncated=self.open[:n];truncated=len(truncated).to_bytes(4,'big')+truncated[4:]
            self.assertEqual(self.rt.handle_request(0x3e80,truncated),[])
        self.assertEqual(self.rt.handle_request(0x3e80,self.open+b'\0'),[])
        self.assertEqual(before,self.f.path.read_bytes());self.assertFalse(self.rt.state['owned'])
    def test_plural_schema17_snapshot_packets_on_adopt_and_replay(self):
        from native_items import build_update
        plural=[build_update([]),build_update(self.f.store.state.items)]
        self.f.host.mall.snapshot_packets=lambda:list(plural)
        self.f.host.mall.snapshot=lambda:(_ for _ in()).throw(AssertionError('legacy singular snapshot called'))
        _,out=self.adopt();self.assertTrue(all(p in out for p in plural))
        before=self.f.path.read_bytes();out=self.rt.handle_request(0x3e80,self.open)
        self.assertTrue(all(p in out for p in plural));self.assertEqual(before,self.f.path.read_bytes())
    def test_original_follow_native_reply_pet_cost_no_player_vitality_and_cancel(self):
        pet,_=self.adopt();before=self.f.store.state.identity['vitality']['current'];out=self.skill(pet['rid'])
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x48dc for p in out));self.assertTrue(self.rt.state['following'])
        self.f.clock.now+=60;self.rt.poll_replies()
        self.assertEqual(self.rt.state['owned'][str(pet['rid'])]['vitality']['current'],355)
        self.assertEqual(self.f.store.state.identity['vitality']['current'],before)
        self.f.clock.now+=60;self.rt.poll_replies()
        self.assertEqual(self.rt.state['owned'][str(pet['rid'])]['vitality']['current'],351)
        self.skill(pet['rid'],90041,502);self.assertFalse(self.rt.state['following'])
        old=self.f.path.read_bytes();out=self.skill(pet['rid'],90011,501)
        self.assertEqual(self.f.path.read_bytes(),old);self.assertFalse(self.rt.state['following'])
        self.assertEqual(int.from_bytes(out[0][25:29],'big'),90041)
    def test_adoption_disk_failure_freezes_gender_and_skills_across_flow(self):
        before=copy.deepcopy(self.f.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk')):
            with self.assertRaises(OSError):self.rt.handle_request(0x3e80,self.open)
        self.assertEqual(before,self.f.store.state);self.assertFalse(self.rt.state['owned'])
        self.open=self.open[:8]+(501).to_bytes(8,'big')+self.open[16:]
        pet,_=self.adopt();origin=self.rt.state['origins'][str(pet['rid'])]
        expected=adoption_record(row(30101001),3,origin['ticket'],int(self.f.clock()))
        self.assertEqual(pet,expected)
    def test_follow_disk_failure_no_player_or_pet_debit_then_retry(self):
        pet,_=self.adopt();self.skill(pet['rid']);self.f.clock.now+=60;before=copy.deepcopy(self.f.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk')):
            with self.assertRaises(OSError):self.rt.poll_replies()
        self.assertEqual(before,self.f.store.state);self.f.clock.now+=1;self.rt.poll_replies()
        self.assertEqual(self.rt.state['owned'][str(pet['rid'])]['vitality']['current'],355)
    def test_unowned_and_foreign_target_cannot_follow_or_charge(self):
        pet,_=self.adopt();before=self.f.path.read_bytes()
        self.skill(pet['rid']+1);self.skill(pet['rid'],flow=502,target=ACTOR+1)
        self.assertEqual(before,self.f.path.read_bytes());self.assertFalse(self.rt.state['following'])
    def test_scene_or_close_revoke_without_offline_pet_drain(self):
        pet,_=self.adopt();self.skill(pet['rid']);self.f.c.npcs.scene='other';self.f.clock.now+=1;out=self.rt.poll_replies()
        self.assertFalse(self.rt.state['following']);self.assertEqual(self.rt.state['owned'][str(pet['rid'])]['vitality']['current'],360)
        self.assertTrue(out)
    def test_capacity_full_prevents_consumption_and_ui_permission(self):
        p=copy.deepcopy(self.f.store.state);s=self.rt.state
        for i in range(16):
            r=adoption_record(row(30101001),3,'fixture'+str(i),1000);key=str(r['rid']);s['owned'][key]=r;s['origins'][key]={'fixture':i}
        p.identity['activities']['pets']=s;self.f.store._commit(p);before=self.f.path.read_bytes()
        self.assertFalse(self.rt.capability()['can_add_pet']);self.rt.handle_request(0x3e80,self.open)
        self.assertEqual(before,self.f.path.read_bytes());self.assertEqual(capacity(self.f.host.role,self.f.host.state['core']),16)
    def test_all90_original_cages_assign_skills_and_gender_domains_without_blocking(self):
        import identity_hunting_capture_catalog as c
        for tid,item in c._catalog()['cages'].items():
            r=adoption_record(row(item['pet_id']),item['gender_rule'],'all90-'+str(tid),1000)
            self.assertIn(r['gender'],(0,1));self.assertEqual(r['special_skills'],[])
        for pid,expected in((30101151,{10101}),(30101161,{10101,10201}),(30101171,{10101,10021})):
            r=adoption_record(row(pid),3,'assigned',1000)
            self.assertEqual({s['skill_id']for s in r['common_skills']},expected)
        self.assertTrue(self.rt.capability()['can_add_pet'])
        p=copy.deepcopy(self.f.store.state);p.items=[];self.f.store._commit(p)
        self.assertTrue(self.rt.capability()['can_add_pet']);self.assertEqual(self.rt.capability()['cage_guids'],[])
    def test_three_explicit_assigned_skill_cages_actual_atomic_save(self):
        for index,pid in enumerate((30101151,30101161,30101171),1):
            p=copy.deepcopy(self.f.store.state);p.items=[NormalItem(pid,3333333+index,1,0,flags=1)];self.f.store._commit(p)
            raw=self.open[:8]+(700+index).to_bytes(8,'big')+self.open[16:]
            out=self.rt.handle_request(0x3e80,raw);self.assertTrue(out);self.assertEqual(self.f.store.state.items,[])
            pets=[r for r in self.rt.state['owned'].values()if r['type_id']==pid];self.assertEqual(len(pets),1)
            self.assertEqual(len(pets[0]['common_skills']),int(row(pid)['original']['iAssignCommSkillNum']))
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock);self.assertEqual(loaded.state,self.f.store.state)

    def test_pet_learning_records_referenced_achievement_only_after_atomic_success(self):
        import identity_hunting_pet_catalog as pet_catalog
        from achievement_catalog import catalog as achievements
        from achievement_progress import Conditions, completed
        from personal_mail import MAIL_SKILL

        p=copy.deepcopy(self.f.store.state);p.items=[NormalItem(30101161,3333333,1,0,flags=1)];self.f.store._commit(p)
        pet,_=self.adopt()
        skill_rows=pet_catalog.skills()
        skill_id=next(skill for skill in (10061,MAIL_SKILL)
                      if skill not in {entry['skill_id'] for entry in pet['common_skills']}
                      and all(skill_rows[entry['skill_id']]['iSkillGroup']!=skill_rows[skill]['iSkillGroup']
                              for entry in pet['common_skills']))
        definition=skill_rows[skill_id];item_id=int(definition['iLearnCostItemID']);amount=int(definition['iLearnCostItemCnt'])
        p=copy.deepcopy(self.f.store.state);p.items.append(NormalItem(item_id,3333334,amount,1,flags=1));self.f.store._commit(p)
        raw=request(0x48db,b'\x03'+struct.pack('>Qi',pet['rid'],skill_id),702)
        before=copy.deepcopy(self.f.store.state);saved=self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk')):
            self.rt.handle_request(0x48db,raw)
        self.assertEqual(self.f.store.state,before);self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertNotIn('786',self.f.store.state.achievements.get('counters',{}))

        self.rt.handle_request(0x48db,raw)
        self.assertEqual(self.f.store.state.achievements['counters']['786'],1)
        learned=self.rt.state['owned'][str(pet['rid'])]['common_skills']
        self.assertIn(skill_id,{entry['skill_id'] for entry in learned})
        self.assertTrue(Conditions(self.f.store.state,self.f.host.role).eligible(
            achievements()['definitions']['345'],int(self.f.clock())))
        committed=copy.deepcopy(self.f.store.state)
        self.rt.handle_request(0x48db,raw)
        self.assertEqual(self.f.store.state,committed)
        legacy=copy.deepcopy(self.f.store.state);legacy.achievements['counters'].pop('786')
        self.f.store._commit(legacy)
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock)
        self.assertNotIn('786',loaded.state.achievements['counters'])
        self.f.store.state=loaded.state
        conditions=Conditions(loaded.state,self.f.host.role)
        self.assertEqual(conditions.value(achievements()['requirements']['786']),1)
        self.assertTrue(conditions.eligible(achievements()['definitions']['345'],int(self.f.clock())))
        from achievement_protocol import build_requirement_value
        synced=self.f.sync_achievements()
        self.assertIn(build_requirement_value(786,1),synced)
        from native_achievements import handle_completion
        claim=request(0x1d6d,struct.pack('>I',345),703)
        packets=handle_completion(self.f.host.mall,self.f.host.role,lambda *a,**kw:None,0x1d6d,claim)
        self.assertEqual(struct.unpack_from('>i',packets[0],16)[0],0)
        self.assertIn(345,completed(self.f.store.state))
        saved=self.f.path.read_bytes()
        handle_completion(self.f.host.mall,self.f.host.role,lambda *a,**kw:None,0x1d6d,claim)
        self.assertEqual(self.f.path.read_bytes(),saved)
        loaded=PurchaseStore(self.f.path,ACTOR,self.f.policies,wall_clock=self.f.clock)
        self.assertIn(345,completed(loaded.state))
    def test_age_achievements_adopt_follow_death_claim_and_reload_atomically(self):
        from achievement_protocol import build_requirement_value
        from achievement_progress import completed
        from native_achievements import handle_completion
        self.f.clock.now = 1700000000.
        before = copy.deepcopy(self.f.store.state); saved = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('adoption disk failure')):
            with self.assertRaises(OSError):
                self.rt.handle_request(0x3e80, self.open)
        self.assertEqual(self.f.store.state, before); self.assertEqual(self.f.path.read_bytes(), saved)
        pet, _ = self.adopt(); key = str(pet['rid'])
        self.assertEqual(self.f.store.state.achievements['counters'].get('782', 0), 1)
        saved = self.f.path.read_bytes()
        self.rt.handle_request(0x3e80, self.open)
        self.assertEqual(self.f.path.read_bytes(), saved)
        resource = row(pet['type_id'])['original']; lifetime = int(resource['iLifeTime'])
        boundaries = (0, lifetime*int(resource['iChildPercent'])//100,
                      lifetime*int(resource['iAdultPercent'])//100, lifetime)
        for index, (requirement, boundary) in enumerate(zip((782,835,784,785), boundaries)):
            aid = 341 + index
            claim = request(0x1d6d, struct.pack('>I', aid), 8000+index)
            if index:
                rejected = handle_completion(self.f.host.mall, self.f.c.role, lambda *a,**kw:None, 0x1d6d, claim)
                self.assertNotEqual(struct.unpack_from('>i', rejected[0], 16)[0], 0)
                if self.rt.state['following']:
                    self.skill(pet['rid'], 90041, flow=8200+index)
                proposed = copy.deepcopy(self.f.store.state)
                owned = proposed.identity['activities']['pets']['owned'][key]
                owned.update(birth_time=int(self.f.clock())-boundary+60,
                             frozen_time=int(self.f.clock()), status_mask=0)
                self.f.store._commit(proposed)
                self.skill(pet['rid'], flow=8100+index)
                self.f.clock.now += 59; self.rt.poll_replies()
                self.assertNotIn(str(requirement), self.f.store.state.achievements['counters'])
                self.f.clock.now += 1
                before = copy.deepcopy(self.f.store.state); saved = self.f.path.read_bytes()
                with patch('native_purchase_store.os.replace', side_effect=OSError('age tick disk failure')):
                    with self.assertRaises(OSError):self.rt.poll_replies()
                self.assertEqual(self.f.store.state, before); self.assertEqual(self.f.path.read_bytes(), saved)
                self.f.clock.now += 1; self.rt.poll_replies()
                self.assertEqual(self.f.store.state.achievements['counters'].get(str(requirement), 0), 1)
            synced = self.f.sync_achievements()
            self.assertIn(build_requirement_value(requirement, 1), synced)
            ready = {rid for packet in synced if int.from_bytes(packet[4:8], 'big') == 0x1d79
                     for rid in struct.unpack_from(f'>{struct.unpack_from(">i",packet,12)[0]}I',packet,16)}
            self.assertIn(requirement, ready)
            packets = handle_completion(self.f.host.mall, self.f.c.role, lambda *a,**kw:None, 0x1d6d, claim)
            self.assertEqual(struct.unpack_from('>i', packets[0], 16)[0], 0)
            saved = self.f.path.read_bytes()
            handle_completion(self.f.host.mall, self.f.c.role, lambda *a,**kw:None, 0x1d6d, claim)
            self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertFalse(self.rt.state['following'])
        burial = request(0x48db, b'\x02'+struct.pack('>Q',pet['rid']), 8300)
        self.rt.handle_request(0x48db, burial)
        self.assertFalse(self.rt.state['owned'])
        saved = self.f.path.read_bytes(); self.rt.handle_request(0x48db, burial)
        self.assertEqual(self.f.path.read_bytes(), saved)
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
        self.assertEqual([cold.state.achievements['counters'][str(rid)] for rid in (782,835,784,785)], [1]*4)
        self.assertTrue({341,342,343,344} <= completed(cold.state).keys())

    def test_old_pet_stage_restores_and_survives_live_release_without_death_credit(self):
        import json
        from achievement_progress import Conditions, completed
        from achievement_catalog import catalog as achievements
        from native_achievements import handle_completion
        self.f.clock.now = 1700000000.
        pet, _ = self.adopt(); key = str(pet['rid'])
        resource = row(pet['type_id'])['original']
        age = int(resource['iLifeTime']) * int(resource['iAdultPercent']) // 100
        proposed = copy.deepcopy(self.f.store.state)
        proposed.identity['activities']['pets']['owned'][key]['birth_time'] -= age
        self.f.store._commit(proposed)
        document = json.loads(self.f.path.read_bytes())
        for requirement in ('782','835','784','785'):
            document['achievements']['counters'].pop(requirement, None)
        self.f.path.write_text(json.dumps(document), encoding='utf8')
        cold = PurchaseStore(self.f.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
        self.f.store.state = cold.state; self.f.store.persisted_sha256 = cold.persisted_sha256
        conditions = Conditions(cold.state, self.f.c.role)
        self.assertTrue(conditions.eligible(achievements()['definitions']['343'], int(self.f.clock())))
        self.assertFalse(conditions.eligible(achievements()['definitions']['344'], int(self.f.clock())))
        release = request(0x48db, b'\x02'+struct.pack('>Q',pet['rid']), 8400)
        before = copy.deepcopy(self.f.store.state); saved = self.f.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('release disk failure')):
            self.rt.handle_request(0x48db, release)
        self.assertEqual(self.f.store.state, before); self.assertEqual(self.f.path.read_bytes(), saved)
        self.rt.handle_request(0x48db, release)
        self.assertFalse(self.rt.state['owned'])
        self.assertEqual(self.f.store.state.achievements['counters']['784'], 1)
        self.assertNotIn('785', self.f.store.state.achievements['counters'])
        self.assertNotIn('835', self.f.store.state.achievements['counters'])
        claim = request(0x1d6d, struct.pack('>I',343), 8401)
        packets = handle_completion(self.f.host.mall, self.f.c.role, lambda *a,**kw:None, 0x1d6d, claim)
        self.assertEqual(struct.unpack_from('>i',packets[0],16)[0], 0)
        reloaded = PurchaseStore(self.f.path, ACTOR, self.f.policies, wall_clock=self.f.clock)
        self.assertIn(343, completed(reloaded.state))
        self.assertNotIn('785', reloaded.state.achievements['counters'])

    def test_pet_capacity_talent_and_exhausted_follow_revoke(self):
        core=copy.deepcopy(self.f.host.state['core'])
        core['identities'][0]['talents'].append(dict(talent_id=32,talent_level=5))
        self.assertEqual(capacity(self.f.host.role,core),26)
        pet,_=self.adopt();self.skill(pet['rid']);p=copy.deepcopy(self.f.store.state)
        r=p.identity['activities']['pets']['owned'][str(pet['rid'])];r['vitality']['current']=4;r['vitality']['next_restore']=2**32-1
        self.f.store._commit(p);self.f.clock.now+=60;out=self.rt.poll_replies()
        self.assertTrue(out);self.assertFalse(self.rt.state['following'])
        self.assertEqual(self.rt.state['owned'][str(pet['rid'])]['vitality']['current'],4)

if __name__=='__main__':unittest.main()
