"""实际原生请求驱动临时存档，验证扣费、分离、恢复和技能结算。"""
from pathlib import Path
import copy,json,struct,sys,unittest
from unittest.mock import patch
from dataclasses import asdict

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import test_gm_tool as fixtures
import native_zhenpai as z
import zhenpai_protocol as p
from native_cultivation import Cultivation
from native_purchase_store import ItemPolicy,VERSION
from native_items import NormalItem,EquipmentItem
from native_equipment_catalog import catalog
from career_profiles import load_profiles
from native_growth_profile import compose_profile


class ZhenpaiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base=load_profiles(150)[0]

    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp();self.mall=self.case.mall
        self.mall.store.policies=dict(self.mall.store.policies);self.case.catalog.policies=self.mall.store.policies
        for tid in (180932,581001):self.mall.store.policies[tid]=ItemPolicy('normal',9999,allowed_flags=(0,1))
        for tid in (6101505,6102505,6501082,6501041,6502082,6502041,6501001,6502001,6501181,6502181):
            self.mall.store.policies[tid]=ItemPolicy('equipment',1,catalog().row(tid)['durability'],allowed_flags=(0,1))
        self.role=dict(fixtures.ROLE,career=0,level=150)
        state=copy.deepcopy(self.mall.store.state)
        state.items=[NormalItem(180932,1000,1000,0,flags=1),NormalItem(581001,1001,100,1,flags=1)]
        state.equipped=[EquipmentItem(tid,8000+pos,pos,catalog().row(tid)['durability'],container=1,flags=1)for pos,tid in enumerate((6501001,6502001))]
        state.wallets.update(bound_silver=10**10,silver=10**10)
        self.mall.store._commit(state);self.mall._restore();self.events=[];self.profiles=[]
        def prepare(progress,*,equipped):
            profile=compose_profile(self.base,self.mall.store.state,cultivation=progress,equipped=equipped)
            return profile,self.mall.store.state.powers
        def committed(profile):self.profiles.append(profile);return []
        self.engine=Cultivation(self.mall,self.role,'town-connection',lambda *a,**k:self.events.append((a,k)),
            adapters={'zhenpai':z.adapter(self.role)},prepare_profile=prepare,post_commit=committed)
        self.sequence=0

    def tearDown(self):self.case.tearDown()

    def request(self,mid,body):
        self.sequence+=1
        return struct.pack('>IIQQI',28+len(body),mid,self.sequence,self.mall.actor,mid)+body

    def send(self,position=0,mid=0x45eb):
        return self.engine.handle_request(mid,self.request(mid,struct.pack('>i',position)))

    def assert_success(self,packets,mid=0x45ec):
        self.assertEqual(int.from_bytes(packets[-1][4:8],'big'),mid)
        self.assertEqual(struct.unpack_from('>i',packets[-1],12)[0],0)

    def test_query_initial_and_malformed_requests_do_not_save(self):
        original=self.mall.store.path.read_bytes()
        reply=self.engine.handle_request(0x45e9,self.request(0x45e9,b'\0'))
        self.assertEqual(reply,[p.query([]),p.sync([])])
        for body in (b'',bytes(3),struct.pack('>i',13),struct.pack('>i',-1)):
            self.assertEqual(self.engine.handle_request(0x45eb,self.request(0x45eb,body)),[])
        raw=bytearray(self.request(0x45eb,bytes(4)));raw[16:24]=(self.mall.actor+1).to_bytes(8,'big')
        self.assertEqual(self.engine.handle_request(0x45eb,bytes(raw)),[])
        self.assertEqual(self.mall.store.path.read_bytes(),original)

    def test_activation_charges_original_cost_grants_fashion_and_reloads(self):
        before=compose_profile(self.base,self.mall.store.state);wallet=self.mall.store.state.wallets['bound_silver']
        self.assert_success(self.send())
        state=self.mall.store.state
        self.assertEqual(next(i.count for i in state.items if i.template_id==180932),980)
        self.assertEqual(wallet-state.wallets['bound_silver'],111000000)
        self.assertEqual(state.cultivation['zhenpai'],{'slots':{'0':dict(group=70000,level=1,cuixing=False)}})
        self.assertEqual(state.fashion_owned[4515],0)
        self.assertNotEqual(self.profiles[-1]['fight'],before['fight'])
        self.assertNotIn(2500400,self.profiles[-1]['skills'])
        reloaded=self.case.make_mall().store.state
        self.assertEqual(reloaded.cultivation,state.cultivation);self.assertEqual(reloaded.fashion_owned,state.fashion_owned)
        self.assertEqual(compose_profile(self.base,reloaded)['fight'],self.profiles[-1]['fight'])

    def test_pair_mixed_level_awaken_and_actual_town_cast(self):
        from native_entry_skills import EntrySkills
        state=copy.deepcopy(self.mall.store.state)
        state.equipped=[EquipmentItem(tid,9000+pos,pos,catalog().row(tid)['durability'],container=8,flags=1)
                        for pos,tid in ((0,6501181),(1,6502181))]
        self.mall.store._commit(state);self.mall._restore()
        self.assert_success(self.send(0));self.assert_success(self.send(0));self.assert_success(self.send(1))
        self.assertEqual(self.profiles[-1]['_equipment_town']['level'],1)
        for position in (0,1):self.assert_success(self.send(position,0x45ed),0x45ee)
        profile=self.profiles[-1]
        self.assertTrue({2036,2024}<=set(self.mall.store.state.fashion_owned))
        self.assertTrue({251021149,251021150}<=set(profile['deco_ids']))
        entry=EntrySkills(self.mall.actor,profile,clock=lambda:0.)
        self.assertTrue(entry.handles(2500400));self.assertFalse(entry.handles(2500403))
        context=dict(target=0,target_is_player=False,target_is_boss=False,distance=0,native_height=0,
            powers={0:(100,200),1:(50,100),4:(10,1000)},scope=(self.mall.actor,10001,'scene',0))
        plan=entry.plan(2500400,42,0.,context)
        self.assertEqual(plan['state']['buffs'][str(self.mall.actor)]['20756']['until'],8.)
        self.assertFalse(plan['precast_unresolved'])
        self.assert_success(self.send(1))
        self.assertEqual(self.profiles[-1]['_equipment_town']['level'],2)
        self.assertNotIn(2500400,self.profiles[-1]['skills']);self.assertIn(2500503,self.profiles[-1]['skills'])

    def test_duplicate_and_delayed_retry_charge_once_and_sync_current_level(self):
        raw=self.request(0x45eb,bytes(4));self.assert_success(self.engine.handle_request(0x45eb,raw))
        self.assert_success(self.send());saved=self.mall.store.path.read_bytes()
        reply=self.engine.handle_request(0x45eb,raw)
        self.assertEqual(saved,self.mall.store.path.read_bytes())
        query=next(x for x in reply if int.from_bytes(x[4:8],'big')==0x45ea)
        self.assertEqual(struct.unpack_from('>iiii',query,20),(0,70000,2,0))

    def test_material_and_money_shortage_full_level_and_repeated_awaken_are_atomic(self):
        state=copy.deepcopy(self.mall.store.state);state.items[0]=NormalItem(180932,1000,19,0,flags=1)
        self.mall.store._commit(state);self.mall._restore();saved=self.mall.store.path.read_bytes()
        self.assertNotEqual(struct.unpack_from('>i',self.send()[-1],12)[0],0);self.assertEqual(saved,self.mall.store.path.read_bytes())
        state.items[0]=NormalItem(180932,1000,1000,0,flags=1);state.wallets.update(silver=0,bound_silver=0)
        self.mall.store._commit(state);self.mall._restore();saved=self.mall.store.path.read_bytes()
        self.send();self.assertEqual(saved,self.mall.store.path.read_bytes())
        state.wallets.update(bound_silver=10**10)
        state.cultivation['zhenpai']={'slots':{'0':dict(group=70000,level=20,cuixing=True)}}
        self.mall.store._commit(state);self.mall._restore();saved=self.mall.store.path.read_bytes()
        self.send();self.send(0,0x45ed);self.send(0,0x45f0)
        self.assertEqual(saved,self.mall.store.path.read_bytes())

    def test_disk_failure_preserves_bag_money_fashion_and_progress(self):
        saved=self.mall.store.path.read_bytes();state=self.mall.store.state
        raw=self.request(0x45eb,bytes(4))
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')) as replace_file:
            reply=self.engine.handle_request(0x45eb,raw)
            replace_file.assert_called_once()
        self.assertEqual(int.from_bytes(reply[-1][4:8],'big'),0x45ec)
        self.assertNotEqual(struct.unpack_from('>i',reply[-1],12)[0],0)
        self.assertTrue(any(args[0]=='cultivation_rejected' and fields['error']=='disk unavailable'
            for args,fields in self.events))
        self.assertIs(self.mall.store.state,state);self.assertEqual(saved,self.mall.store.path.read_bytes());self.assertEqual(self.profiles,[])
        self.assert_success(self.engine.handle_request(0x45eb,raw))
        saved=self.mall.store.path.read_bytes()
        self.assert_success(self.engine.handle_request(0x45eb,raw))
        self.assertEqual(self.mall.store.path.read_bytes(),saved)
        self.assertEqual(next(i.count for i in self.mall.store.state.items if i.template_id==180932),980)

    def add_legacy_pair(self):
        state=copy.deepcopy(self.mall.store.state)
        state.items.extend(EquipmentItem(tid,9000+pos,pos,catalog().row(tid)['durability'],flags=1)for pos,tid in ((5,6101505),(31,6102505)))
        self.mall.store._commit(state);self.mall._restore()
        return self.request(0x45e7,struct.pack('>iiiii',2,2,5,2,31))

    def test_observed_separation_packet_retains_rank_awaken_and_returns_both_sets(self):
        raw=self.add_legacy_pair();before=self.mall.store.state.wallets.copy()
        reply=self.engine.handle_request(0x45e7,raw)
        self.assertEqual(int.from_bytes(reply[-1][4:8],'big'),0x45e8)
        self.assertEqual(struct.unpack_from('>ii',reply[-1],12),(2,0))
        state=self.mall.store.state;tids={i.template_id for i in state.items}
        self.assertFalse({6101505,6102505}&tids);self.assertTrue({6501082,6501041,6502082,6502041}<=tids)
        self.assertEqual(before,state.wallets)
        self.assertTrue(all(r['cuixing']for r in state.cultivation['zhenpai']['slots'].values()))
        from native_entry_skills import EntrySkills
        loaded=compose_profile(self.base,self.case.make_mall().store.state)
        self.assertEqual(loaded['_equipment_town'],self.profiles[-1]['_equipment_town'])
        self.assertEqual(loaded['_equipment_town']['level'],1)
        self.assertIn(2500400,loaded['skills'])
        entry=EntrySkills(self.mall.actor,loaded,clock=lambda:0.)
        context=dict(target=0,target_is_player=False,target_is_boss=False,distance=0,native_height=0,
            powers={0:(100,200),1:(50,100),4:(10,1000)},scope=(self.mall.actor,10001,'scene',0))
        plan=entry.plan(2500400,42,0.,context)
        self.assertEqual(plan['state']['buffs'][str(self.mall.actor)]['20756']['until'],8.)
        saved=self.mall.store.path.read_bytes();self.engine.handle_request(0x45e7,raw)
        self.assertEqual(saved,self.mall.store.path.read_bytes())

    def test_full_bag_separation_rolls_back_entire_batch(self):
        raw=self.add_legacy_pair();state=copy.deepcopy(self.mall.store.state)
        used={r.position for r in state.items};state.items.extend(NormalItem(100,10000+i,1,i)for i in range(32)if i not in used)
        self.mall.store._commit(state);self.mall._restore();saved=self.mall.store.path.read_bytes()
        reply=self.engine.handle_request(0x45e7,raw)
        self.assertEqual(struct.unpack_from('>ii',reply[-1],12),(2,-120008))
        self.assertEqual(saved,self.mall.store.path.read_bytes())

    def test_separation_retry_cannot_clear_newly_equipped_weapon(self):
        state=copy.deepcopy(self.mall.store.state)
        state.equipped=[EquipmentItem(6101505,9000,0,catalog().row(6101505)['durability'],container=8,flags=1)]
        self.mall.store._commit(state);self.mall._restore()
        raw=self.request(0x45e7,struct.pack('>iii',1,8,0))
        self.engine.handle_request(0x45e7,raw)
        state=copy.deepcopy(self.mall.store.state)
        replacement=EquipmentItem(6501041,9001,0,catalog().row(6501041)['durability'],container=8,flags=1)
        state.equipped=[replacement];self.mall.store._commit(state);self.mall._restore()
        reply=self.engine.handle_request(0x45e7,raw)
        from native_items import build_update
        obsolete=build_update([],clear=[(8,0)])
        self.assertNotIn(obsolete,reply)
        self.assertIn(replacement,self.mall.store.state.equipped)
        mids=[int.from_bytes(x[4:8],'big')for x in reply]
        self.assertLess(mids.index(0x492),mids.index(0x45ea))

    def test_refinement_weapon_skill_survives_ordinary_equipment_page_change_and_reload(self):
        from native_items import EquipmentItem
        from native_entry_skills import EntrySkills
        progress={'slots':{str(pos):dict(group=z.base(0,pos,7)['group'],level=7,cuixing=False)for pos in (0,1)}}
        state=copy.deepcopy(self.mall.store.state)
        state.cultivation['zhenpai']=progress
        state.cultivation['equipment']={'active_container':8}
        skill=z.resources()['ranks']['2500400']['7']
        self.assertIn(skill,z.effects(progress,0)['skills'])
        pair=[EquipmentItem(tid,9500+pos,pos,catalog().row(tid)['durability'],container=8)
              for pos,tid in ((0,6501181),(1,6502181))]
        other_page=[EquipmentItem(tid,9600+pos,pos,catalog().row(tid)['durability'],container=1)
                    for pos,tid in ((0,6501181),(1,6502181))]
        for active in (1,8):
            state.cultivation['equipment']['active_container']=active
            for equipped in ([],pair[:1],pair,other_page,state.equipped):
                with self.subTest(active=active,equipped=[i.template_id for i in equipped]):
                    profile=compose_profile(self.base,state,equipped=equipped)
                    self.assertEqual(profile['_equipment_town']['level'],7)
                    self.assertEqual(profile['_equipment_town']['id'],skill)
                    self.assertIn(skill,profile['skills'])
                    entry=EntrySkills(self.mall.actor,profile,clock=lambda:0.)
                    self.assertTrue(entry.handles(skill))
                    self.assertTrue(entry.handles(2500400))
        state.cultivation['zhenpai']['slots']['0']['level']=12
        self.mall.store._commit(state);self.mall._restore()
        loaded=compose_profile(self.base,self.case.make_mall().store.state)
        self.assertEqual(loaded['_equipment_town']['level'],7)
        self.assertEqual(loaded['_equipment_town']['id'],skill)

    def test_mixed_legacy_and_refinement_weapon_sources_take_highest_per_slot(self):
        state=copy.deepcopy(self.mall.store.state)
        state.cultivation['zhenpai']={'slots':{'0':dict(group=70000,level=7,cuixing=False)}}
        for sub,expected in ((6502001,0),(6502181,1),(6502182,2)):
            with self.subTest(sub=sub):
                state.equipped=[EquipmentItem(tid,9700+pos,pos,catalog().row(tid)['durability'],container=1)
                    for pos,tid in enumerate((6501001,sub))]
                profile=compose_profile(self.base,state)
                if expected:self.assertEqual(profile['_equipment_town']['level'],expected)
                else:self.assertIsNone(profile['_equipment_town'])
        state.cultivation['zhenpai']['slots']['1']=dict(group=70001,level=1,cuixing=False)
        self.assertEqual(compose_profile(self.base,state)['_equipment_town']['level'],2)

    def test_historical_system_schemas_add_only_empty_town_progress(self):
        import cultivation_state as c
        for version in range(8,24):
            names=c.LEGACY_SYSTEMS if version<10 else c.V10_SYSTEMS if version==10 else c.V11_SYSTEMS if version==11 else c.V18_SYSTEMS if version<19 else c.V23_SYSTEMS
            old={name:{}for name in names};expected=c.default_progress()
            self.assertEqual(c.migrate_progress(old,version),expected)
            self.assertEqual(set(old),set(names))
            with self.assertRaises(ValueError):c.migrate_progress(dict(old,zhenpai={}),version)
        for bad in ({'slots':{'0':dict(group=70000,level=True,cuixing=False)}},
                    {'slots':{'2':dict(group=71202,level=1,cuixing=True)}},
                    {'slots':{'0':dict(group=1,level=1,cuixing=False)}}):
            with self.assertRaises(ValueError):z.validate_saved(bad)

    def test_migrate_v23_without_touching_disk_or_previous_systems(self):
        from cultivation_state import V23_SYSTEMS
        current=json.loads(self.mall.store.path.read_bytes())
        # v23只含当时已发布的存档字段，后续系统由加载迁移补齐。
        fields=('schema','version','actor_id','bag_slots','saved_at','items','powers','cooldowns','wallets',
            'receipts','next_guid','equipped','fashion_owned','fashion_sets','fashion_active','gm_history',
            'shenbing','shenbing_history','cultivation','cultivation_history','travel','identity',
            'installed_bags','bag_expansion_history','skill_books','shenbing_runtime','xinfa_fragments')
        doc={key:current[key] for key in fields}
        doc['version']=23
        doc['cultivation']={key:current['cultivation'][key] for key in V23_SYSTEMS}
        self.mall.store.path.write_text(json.dumps(doc),encoding='utf8');saved=self.mall.store.path.read_bytes()
        loaded=self.case.make_mall().store
        self.assertEqual(saved,loaded.path.read_bytes());self.assertEqual(loaded.state.cultivation['zhenpai'],{})
        self.assertEqual({k:loaded.state.cultivation[k] for k in V23_SYSTEMS},doc['cultivation'])
        self.assertEqual(loaded.state.cultivation['affix'],{})
        self.assertEqual(loaded.state.items,self.mall.store.state.items)
        self.assertEqual(loaded.state.equipped,self.mall.store.state.equipped)
        self.assertEqual(loaded.state.wallets,self.mall.store.state.wallets)
        loaded._commit(loaded.state);self.assertEqual(json.loads(loaded.path.read_bytes())['version'],VERSION)

    def test_all_careers_twenty_ranks_and_suit_passives_use_original_rules(self):
        from native_equipment_effects import project
        from native_skill_entries import entries_for_skills
        profiles=load_profiles(150)
        for career in range(14):
            profile=profiles[career]
            profile['skill_entries']=[asdict(entry)for entry in entries_for_skills(profile['skills'],career_resources=profile['resources'])]
            for level in (1,5,10,15,20):
                progress={'slots':{str(i):dict(group=z.base(career,i,level)['group'],level=level,cuixing=z.base(career,i,level)['can_awaken'])for i in range(13)}}
                effects=z.effects(progress,career)
                self.assertIn(z.resources()['ranks']['2500400'][str(level)],effects['skills'])
                self.assertEqual(len(z.attribute_sources(progress,career)),19)
                self.assertTrue(all(not s['unresolved_nonzero']for s in z.passive_sources(progress,career)))
                granted=project(profile,[],1,zhenpai=progress)
                self.assertEqual(granted['_equipment_town']['level'],level)
                self.assertTrue(set(effects['skills'])<=set(granted['skills']))
        state=copy.deepcopy(self.mall.store.state)
        progress={'slots':{str(i):dict(group=z.base(0,i,20)['group'],level=20,cuixing=False)for i in range(13)}}
        state.cultivation['zhenpai']=progress
        composed=compose_profile(self.base,state)
        weapon_skills=set(z.resources()['ranks']['2500400'].values())
        self.assertTrue(set(z.effects(progress,0)['skills'])<=set(composed['skills']))
        self.assertEqual(weapon_skills&set(composed['skills']),{z.resources()['ranks']['2500400']['20']})

    def test_full_suit_crit_points_reach_combat_at_each_original_threshold(self):
        from native_dungeon_damage import player_from_profile
        state=copy.deepcopy(self.mall.store.state)
        baseline=compose_profile(self.base,state)['fight'][168]
        for level,points in ((4,0),(5,50),(9,50),(10,120),(14,120),(15,170),(19,170),(20,240)):
            with self.subTest(level=level):
                state.cultivation['zhenpai']={'slots':{str(i):dict(group=z.base(0,i,level)['group'],
                    level=level,cuixing=False)for i in range(13)}}
                profile=compose_profile(self.base,state)
                self.assertEqual(profile['fight'][168]-baseline,points)
                self.assertEqual(player_from_profile(profile,self.mall.actor).stats.town_crit_points,baseline+points)
        state.cultivation['zhenpai']['slots']['12']['level']=4
        profile=compose_profile(self.base,state)
        self.assertEqual(player_from_profile(profile,self.mall.actor).stats.town_crit_points,baseline)

    def test_hidden_weapon_upgrades_replace_effect_and_survive_reload(self):
        from native_equipment_effects import resources as weapon_resources
        from native_entry_skills import EntrySkills,fields
        ranks=weapon_resources()['hidden_weapon_ranks'];all_ids={251021122,*ranks.values()}
        for level in range(1,21):
            with self.subTest(level=level):
                self.assert_success(self.send(2))
                profile=self.profiles[-1]
                self.assertEqual(all_ids&set(profile['deco_ids']),{251021122,ranks[str(level)]})
                self.assertIn(z.resources()['ranks']['122504301'][str(level)],profile['skills'])
        loaded=compose_profile(self.base,self.case.make_mall().store.state)
        self.assertEqual(loaded['deco_ids'],self.profiles[-1]['deco_ids'])
        self.assertEqual(fields(EntrySkills(self.mall.actor,loaded).row(2101001)),
            fields(EntrySkills(self.mall.actor,self.profiles[-1]).row(2101001)))

    def test_legacy_hidden_weapon_separation_retains_effect_on_ordinary_equipment(self):
        from native_entry_skills import EntrySkills,fields
        for tid in (6009307,6009212,6009211):
            self.mall.store.policies[tid]=ItemPolicy('equipment',1,catalog().row(tid)['durability'],allowed_flags=(0,1))
        state=copy.deepcopy(self.mall.store.state)
        state.equipped.append(EquipmentItem(6009307,9010,2,catalog().row(6009307)['durability'],container=1,flags=1))
        self.mall.store._commit(state);self.mall._restore()
        before=fields(EntrySkills(self.mall.actor,compose_profile(self.base,state)).row(2101001))
        raw=self.request(0x45e7,struct.pack('>iii',1,1,2))
        packets=self.engine.handle_request(0x45e7,raw)
        self.assertEqual(struct.unpack_from('>ii',packets[-1],12),(1,0))
        self.assertTrue({251021122,251022002}<=set(self.profiles[-1]['deco_ids']))
        loaded=copy.deepcopy(self.case.make_mall().store.state)
        ordinary=next(item for item in loaded.items if item.template_id==6009212)
        loaded.items.remove(ordinary)
        from dataclasses import replace
        loaded.equipped.append(replace(ordinary,container=1,position=2))
        profile=compose_profile(self.base,loaded)
        self.assertEqual(fields(EntrySkills(self.mall.actor,profile).row(2101001)),before)
        self.assertEqual(loaded.cultivation['zhenpai']['slots']['2'],dict(group=71202,level=8,cuixing=False))


if __name__=='__main__':unittest.main()
