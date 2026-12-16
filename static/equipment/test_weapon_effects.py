"""镇派装备实际生效页、原始技能、卸装和外观同步回归。"""
from pathlib import Path
from types import SimpleNamespace
import copy,json,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_equipment_effects import project,resources
from native_items import EquipmentItem,build_update
from career_profiles import load_profiles
from native_growth_profile import compose_profile
from native_equipment_catalog import catalog,physical_slots


def worn(main=6501181,sub=6502181,container=8):
    return [EquipmentItem(tid,9000+i,i,catalog().row(tid)['durability'],container)for i,tid in enumerate((main,sub))]


class WeaponEffectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from dataclasses import asdict
        from native_skill_entries import entries_for_skills
        cls.profiles=load_profiles(150)
        for p in cls.profiles.values():
            p['skill_entries']=[asdict(e)for e in entries_for_skills(p['skills'],career_resources=p['resources'])]

    def state(self,items,active=8):
        return SimpleNamespace(equipped=items,cultivation={'equipment':{'active_container':active}},
            shenbing={'rows':{},'qls_enabled':0,'last_toggle':0})

    def test_all_original_legacy_pairs_and_models(self):
        from equipment_attributes import sources
        data=resources();capture=json.loads((Path(__file__).parent/'66c2dd3a51a647f380f1c5746368e820_weapon_resources.json').read_bytes())['conditions']['items']
        for tid,old in data['legacy'].items():
            if old['position']not in (0,1):continue
            with self.subTest(tid=tid):
                self.assertTrue(any(capture[tid]['avatar'].values()))
                mate=next(int(k)for k,v in data['legacy'].items()if v['group']==old['group']^1 and v['level']==old['level'] and v['cuixing']==old['cuixing'])
                pair=worn(int(tid),mate)if old['position']==0 else worn(mate,int(tid))
                career=catalog().row(int(tid))['martial_art_demand'][0]
                p=project(self.profiles[career],pair,8)
                self.assertEqual(p['_equipment_town']['level'],old['level'])
                self.assertIn(data['rank_skills'][str(old['level'])],p['skills'])
                self.assertNotIn(2500403,p['skills'])
                self.assertEqual([r['id']for r in p['resources']['rows']if r['group_at8']==2500400],[p['_equipment_town']['id']])
                self.assertTrue(sources(pair,career,150,active_container=8))

    def test_page_selection_mixed_rank_and_unequip_are_pure(self):
        pair=worn(6501182,6502181)
        starter=[EquipmentItem(r['template_id'],500+i,r['position'],r['durability'],1)for i,r in enumerate(self.profiles[0]['equipment'])]
        s=self.state(starter+pair,1);original=copy.deepcopy(s)
        pve=compose_profile(self.profiles[0],s)
        self.assertIsNone(pve['_equipment_town'])
        s.cultivation['equipment']['active_container']=8
        town=compose_profile(self.profiles[0],s)
        self.assertEqual(town['_equipment_town']['level'],1)
        self.assertNotEqual(town['fight'],pve['fight'])
        s.equipped=starter+pair[:1]
        self.assertIsNone(compose_profile(self.profiles[0],s)['_equipment_town'])
        s.equipped=starter
        self.assertEqual(compose_profile(self.profiles[0],s)['fight'],pve['fight'])
        self.assertEqual(original.equipped,starter+pair)

    def test_cast_uses_original_behavior_buffs_xp_and_cooldown(self):
        from native_entry_skills import EntrySkills
        from native_skill_cooldowns import binding,build_skill_cooldown
        for main,sub,duration in [(6501181,6502181,5.),(6101505,6502181,6.5),(6101505,6102505,8.)]:
            with self.subTest(main=main,sub=sub):
                p=compose_profile(self.profiles[0],self.state(worn(main,sub)))
                e=EntrySkills(1234,p,clock=lambda:0.)
                self.assertTrue(e.handles(2500400));self.assertFalse(e.handles(2500403))
                c=dict(target=0,target_is_player=False,target_is_boss=False,distance=0,native_height=0,
                    powers={0:(100,200),1:(50,100),4:(10,1000)},scope=(1234,10001,'scene',0))
                plan=e.plan(2500400,42,0.,c)
                self.assertEqual(plan['stages'][0]['override'],182109)
                self.assertEqual(plan['costs'][4],(510,1000))
                self.assertEqual(plan['state']['buffs']['1234']['20756']['until'],duration)
                self.assertTrue(all(b['native']for b in plan['state']['buffs']['1234'].values()))
                self.assertFalse(plan['precast_unresolved'])
                self.assertEqual(binding(2500400)['native_cd_ms'],300000)
                self.assertEqual(int.from_bytes(build_skill_cooldown(binding(2500400))[4:8],'big'),0x4269)
                p2=compose_profile(self.profiles[0],self.state(worn(main,sub)[:1]))
                e.update_profile(p2);self.assertFalse(e.handles(2500400))

    def test_all_careers_starter_composition_retains_learning(self):
        for career,p in self.profiles.items():
            items=[EquipmentItem(r['template_id'],500+i,r['position'],r['durability'],1)for i,r in enumerate(p['equipment'])]
            out=compose_profile(p,self.state(items,1))
            self.assertIsNone(out['_equipment_town'])
            self.assertTrue(set(p['skills'])<=set(out['skills']))

    def test_eight_town_hidden_weapons_apply_original_damage_and_precast(self):
        from native_entry_skills import EntrySkills
        from native_common_skills import equipment_snapshot
        from native_dungeon_damage import Combatant,CombatStats,_raw_node,quote_player_attack,POLICY
        import random
        plain=compose_profile(self.profiles[0],self.state([]))
        original=EntrySkills(1234,plain,clock=lambda:0.).row(2101001)
        def damage(row):
            caster=Combatant(0x1000000001234,'player',1000,1000,position=(0,0,0,0),
                stats=CombatStats(external_attack=(1000,1000),internal_attack=(1000,1000)),
                learned_skills=(2101001,),skill_catalog={'nodes':{'2101001':_raw_node(row)}})
            target=Combatant(0x2000000001234,'npc',100000,100000,position=(100,0,0,0))
            return quote_player_attack(2101001,caster,target,policy=POLICY,rng=random.Random(1),aggregate_combo=False)['damage']
        before=damage(original)
        for tid in range(6009300,6009308):
            s=self.state([EquipmentItem(tid,3,2,2200,8)])
            p=compose_profile(self.profiles[0],s);e=EntrySkills(1234,p,clock=lambda:0.)
            self.assertFalse(any(e.handles(sid)for sid in p['_equipment_skills']))
            c=dict(target=2345,target_is_player=False,target_is_boss=True,distance=100,native_height=0,
                equipment=equipment_snapshot(s),powers={0:(100,200),1:(100,100),4:(10,1000)},scope=(1234,10001,'scene',0))
            plan=e.plan(2101001,42,0.,c);stage=plan['stages'][0]
            self.assertEqual(stage['override'],2101401)
            self.assertGreater(damage(stage['row']),before)
            self.assertEqual(plan['state']['buffs']['1234']['250101']['until'],10.)
            self.assertTrue(plan['state']['buffs']['1234']['250101']['native'])
            e.update_profile(plain)
            self.assertEqual(damage(e.row(2101001)),before)


class WeaponTransactionTests(unittest.TestCase):
    def test_real_pair_equip_switch_reload_unequip_and_packet_order(self):
        import test_gm_tool as fixtures
        import native_equipment
        from native_cultivation import Cultivation
        from native_purchase_store import ItemPolicy
        from role_fashion_projection import project_role_appearance
        case=fixtures.GMTests();case.setUp()
        try:
            mall=case.mall;role=dict(fixtures.ROLE,career=0,level=150);base=load_profiles(150)[0]
            s=copy.deepcopy(mall.store.state)
            s.equipped=[]
            for i,item in enumerate(worn()):
                policy=ItemPolicy('equipment',1,item.durability,allowed_flags=(0,1))
                mall.store.policies[item.template_id]=policy;case.catalog.policies[item.template_id]=policy
                s.items.append(EquipmentItem(item.template_id,item.guid,26+i,item.durability))
            mall.store._commit(s);mall._restore()
            def prepare(progress,*,equipped):
                return compose_profile(base,mall.store.state,cultivation=progress,equipped=equipped),mall.store.state.powers
            engine=Cultivation(mall,role,'town-test',lambda *a,**k:None,adapters={'equipment':native_equipment},prepare_profile=prepare)
            def send(src,slot,dst,target,flow):
                body=struct.pack('>BBHBHHi',1,src,slot,dst,target,0,0)
                reply=engine.handle_request(0x3e80,struct.pack('>IIQQI',28+len(body),0x3e80,flow,mall.actor,0x3e80)+body)
                self.assertEqual(struct.unpack_from('>i',reply[-1],13)[0],0)
                return reply
            send(2,26,8,0,1);self.assertIsNone(compose_profile(base,mall.store.state)['_equipment_town'])
            send(2,27,8,1,2)
            raw=struct.pack('>IIQQIB',29,0x496,3,mall.actor,0x496,8)
            reply=engine.handle_request(0x496,raw)
            page=next(i for i,p in enumerate(reply)if int.from_bytes(p[4:8],'big')==0x492)
            occupied={(i.container,i.position)for i in mall.store.state.equipped}
            snapshot=build_update(mall.store.state.equipped,clear=[(c,p)for c in (1,8)for p in physical_slots()if(c,p)not in occupied])
            self.assertLess(page,reply.index(snapshot))
            before=mall.store.path.read_bytes();engine.handle_request(0x496,raw)
            self.assertEqual(mall.store.path.read_bytes(),before)
            loaded=case.make_mall().store.state
            self.assertEqual(compose_profile(base,loaded)['_equipment_town']['id'],2500400)
            self.assertEqual(project_role_appearance(role,loaded)['equipment'][:2],[6501181,6502181])
            self.assertEqual(mall.items.active_equipment_container,8)
            from native_gameplay import Items
            mall.items.testing=False;mall.items.emit=lambda *a,**k:None
            login=Items.decorate_replies(mall.items,0x320,[])
            mids=[int.from_bytes(p[4:8],'big')for p in login]
            self.assertLess(mids.index(0x492),mids.index(0x3e82))
            body=struct.pack('>III',10001,0,0)
            scene=Items.handle_request(mall.items,0xd47,struct.pack('>IIQQI',40,0xd47,5,mall.actor,0xd47)+body)
            mids=[int.from_bytes(p[4:8],'big')for p in scene]
            self.assertLess(mids.index(0x492),mids.index(0x3e82))
            send(8,1,2,27,4)
            self.assertIsNone(compose_profile(base,mall.store.state)['_equipment_town'])
            self.assertEqual(project_role_appearance(role,mall.store.state)['equipment'][:2],[6501181,0])
        finally:case.tearDown()


if __name__=='__main__':unittest.main()
