"""原始172输入经过话本/公共场景所有者：二次施放、冷却、过期及回滚。"""
from pathlib import Path
from dataclasses import asdict
from unittest.mock import patch
import copy,struct,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
import audit_normal_skill_routes as audit
from native_equipment_effects import project,resources
from native_skill_entries import entries_for_skills
from native_items import EquipmentItem
from native_equipment_catalog import catalog
from native_zhenpai import base as zhenpai_base
from native_skill_cooldowns import binding,build_skill_cooldown
from native_buff_protocol import build_buff_remove


def town_pair(career):
    rows=resources()['legacy'];items=[]
    for position in (0,1):
        group=zhenpai_base(career,position,1)['group']
        tid=next(int(tid)for tid,row in rows.items()
                 if row['position']==position and row['group']==group and row['level']==1 and not row['cuixing'])
        items.append(EquipmentItem(tid,8000+position,position,catalog().row(tid)['durability'],container=1))
    return items


class RecastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        audit.fixture.RuntimeTests.setUpClass()
        cls.base=audit.load_profiles(130)[0]
        cls.base['skill_entries']=[asdict(e)for e in entries_for_skills(cls.base['skills'],career_resources=cls.base['resources'])]

    def case(self,level=1):
        p=project(self.base,town_pair(self.base['id']),1,
            zhenpai={'slots':{str(i):dict(group=70000+i,level=level,cuixing=False)for i in(0,1)}})
        x=audit.RouteCase(p);self.addCleanup(x.close)
        return x,x.skills.entry_skills,resources()['rank_skills'][str(level)]

    def cast(self,x,e,sid,flow):
        out=x.route(sid,flow)
        self.assertEqual(e.last_result.get('flow'),flow,e.last_result)
        self.assertTrue(e.last_result.get('accepted'),e.last_result)
        x.drain()
        return out

    def test_low_and_high_rank_second_cast_only_once_and_no_new_xp_or_cooldown(self):
        for level in (1,6,7,10,11,17,20):
            with self.subTest(level=level):
                x,e,sid=self.case(level)
                first=self.cast(x,e,sid,10);ready=x.r.cooldowns[x.r._cd_key(sid)]
                self.assertIn(build_skill_cooldown(binding(sid),remaining_ms=0),first)
                xp=x.effect.powers[4];buff=e.state['buffs'][str(e.actor)][str(199899+level)].copy()
                marker=next(r.copy()for r in e.state['buffs'][str(e.actor)].values()if r['id']in (199031,199032))
                x.clock.advance(1)
                second=self.cast(x,e,sid,11)
                from cooldown_protocol import decode_cooldown
                town_rows=[row for p in second if int.from_bytes(p[4:8],'big')==0x4269
                    for row in decode_cooldown(p)[1]if row.id in (sid,2500400)]
                self.assertEqual({row.id for row in town_rows},{sid,2500400})
                self.assertTrue(all(0<row.left<row.total==300000 for row in town_rows))
                self.assertEqual(len({row.left for row in town_rows}),1)
                self.assertIn(build_buff_remove(e.actor,marker['id'],marker['serial']),second)
                self.assertEqual(x.effect.powers[4],xp)
                self.assertEqual(x.r.cooldowns[x.r._cd_key(sid)],ready)
                self.assertEqual(e.state['buffs'][str(e.actor)][str(199899+level)],buff)
                self.assertFalse({'199031','199032'} & e.state['buffs'][str(e.actor)].keys())
                raw=x.store.path.read_bytes();out=x.route(sid,12)
                self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out))
                self.assertEqual(x.store.path.read_bytes(),raw)
                self.assertTrue(any(k=='career_entry_phase_committed' and v['flow']==11 and v['reason']is None for k,v in x.events))

    def test_high_rank_town_shortcut_uses_current_rank_skill(self):
        x,e,sid=self.case(7)
        self.assertEqual(sid,2500521)
        self.assertTrue(e.handles(2500400))
        first=self.cast(x,e,2500400,31)
        self.assertIn(build_skill_cooldown(binding(2500400),total_ms=300000,remaining_ms=0),first)
        self.assertIn('199906',e.state['buffs'][str(e.actor)])
        cooldowns=x.r.cooldowns.copy();xp=x.effect.powers[4]
        x.clock.advance(1)
        self.cast(x,e,2500400,32)
        self.assertFalse({'199031','199032'} & e.state['buffs'][str(e.actor)].keys())
        self.assertEqual(x.r.cooldowns,cooldowns)
        self.assertEqual(x.effect.powers[4],xp)
        y,entry,_=self.case(7);self.cast(y,entry,2500400,33);y.clock.advance(45.)
        remaining=max(0,round((y.r.cooldowns[y.r._cd_key(2500400)]-y.clock())*1000))
        self.assertIn(build_skill_cooldown(binding(2500400),remaining_ms=remaining),entry.poll())

    def test_current_rank_cooldown_icon_and_panel_bonus_follow_buff_lifecycle(self):
        x,e,sid=self.case(12)
        self.assertEqual(sid,20269502)
        first=self.cast(x,e,2500400,51)
        from cooldown_protocol import decode_cooldown
        self.assertEqual(x.r.cooldowns[2500400],x.r.cooldowns[sid])
        town_rows=[row for p in first if int.from_bytes(p[4:8],'big')==0x4269
            for row in decode_cooldown(p)[1] if row.id in (2500400,sid)]
        self.assertEqual({row.id for row in town_rows},{2500400,sid})
        self.assertTrue(all(row.left==0 and row.total==300000 for row in town_rows))
        fight=e.profile['fight']
        x.clock.advance(45.)
        expired=e.poll()
        town_rows=[row for p in expired if int.from_bytes(p[4:8],'big')==0x4269
            for row in decode_cooldown(p)[1] if row.id in (2500400,sid)]
        self.assertEqual({row.id for row in town_rows},{2500400,sid})
        self.assertTrue(all(0<row.left<row.total==300000 for row in town_rows))
        for packets,bonuses in ((first,{96:300,101:750,103:4000,104:4800}),
                               (expired,{96:0,101:0,103:0,104:0})):
            attribute_index,packet=next((i,p)for i,p in enumerate(packets)if p[4:8]==b'\0\0\x05\x15')
            primary_count,count=struct.unpack_from('>hh',packet,12)
            self.assertEqual(primary_count,0)
            self.assertEqual(dict((row[0],row[1:])for row in
                (struct.unpack_from('>Biii',packet,16+13*i)for i in range(count))),
                {i:(fight[i],fight[i]+bonus,0)for i,bonus in bonuses.items()})
            refresh=packets[attribute_index+1]
            self.assertEqual(struct.unpack('>IIIiQii',refresh),(32,0x1bd,0x1bd,0,e.actor,fight[91],91))

    def test_refinement_pair_cast_with_ordinary_weapons_survives_page_change_and_expires(self):
        from types import SimpleNamespace
        from native_growth_profile import compose_profile
        from native_dungeon_damage import player_from_profile
        from native_purchase_store import ItemPolicy
        from native_zhenpai_combat import attributes,immune_control
        for level,attack in ((12,(4000,4800)),(20,(5600,6400))):
            with self.subTest(level=level):
                items=[EquipmentItem(tid,9000+pos+container*10,pos,catalog().row(tid)['durability'],container)
                    for container in (1,8)for pos,tid in enumerate((6501001,6502001))]
                progress={'slots':{str(pos):dict(group=70000+pos,level=level,cuixing=True)for pos in (0,1)}}
                state=SimpleNamespace(equipped=items,cultivation={'zhenpai':progress,'equipment':{'active_container':1}},
                    shenbing={'rows':{},'qls_enabled':0,'last_toggle':0})
                profile=compose_profile(self.base,state)
                x=audit.RouteCase(profile);self.addCleanup(x.close)
                e=x.skills.entry_skills;sid=resources()['rank_skills'][str(level)]
                self.assertEqual(profile['_equipment_town']['id'],sid)
                x.effect.powers[4]=(10,1000)
                x.store.policies=dict(x.store.policies)
                for item in items:
                    x.store.policies[item.template_id]=ItemPolicy('equipment',1,item.durability,allowed_flags=(0,1))
                saved=copy.deepcopy(x.store.state);saved.powers[4]=(10,1000);saved.equipped=items
                saved.cultivation.update(state.cultivation);x.store._commit(saved)
                original=player_from_profile(profile,e.actor);start=x.clock()
                first=self.cast(x,e,sid,61)
                self.assertEqual(x.effect.powers[4],(510,1000))
                self.assertEqual(x.store.state.powers[4],(510,1000))
                expected=dict(ExtraAtkMin=attack[0],ExtraAtkMax=attack[1],DmgEnhanceLvl=750,WaigongAvoidDmgLvl=300)
                self.assertEqual(attributes(e,e.state,x.clock()),expected)
                self.assertTrue(immune_control(e,e.state,start+7.99))
                self.assertFalse(immune_control(e,e.state,start+8.))
                boosted=e.modify_combatant(original)
                self.assertEqual(boosted.stats.extra_attack,tuple(a+b for a,b in zip(original.stats.extra_attack,attack)))
                self.assertEqual(boosted.stats.external_avoid_level,original.stats.external_avoid_level+300)
                self.assertEqual(boosted.stats.damage_enhance_level,original.stats.damage_enhance_level+750)
                self.assertTrue(any(packet[4:8]==b'\0\0\x05\x15'for packet in first))
                buffs=copy.deepcopy(e.state['buffs'][str(e.actor)])
                state.cultivation['equipment']['active_container']=8
                saved=copy.deepcopy(x.store.state);saved.cultivation['equipment']['active_container']=8;x.store._commit(saved)
                switched=compose_profile(self.base,state)
                x.c.profile=switched;x.skills.update_profile(switched)
                self.assertTrue(e.handles(sid))
                self.assertEqual(e.state['buffs'][str(e.actor)],buffs)
                self.assertEqual(e.modify_combatant(original).stats,boosted.stats)
                e.poll()
                x.clock.advance(start+45.-x.clock())
                expired=e.poll()
                self.assertFalse(attributes(e,e.state,x.clock()))
                self.assertEqual(e.modify_combatant(original).stats,original.stats)
                self.assertTrue(any(packet[4:8]==b'\0\0\x05\x15'for packet in expired))

    def test_expired_window_restores_remaining_first_cooldown(self):
        x,e,sid=self.case();self.cast(x,e,sid,1)
        x.clock.advance(45.)
        packets=e.poll()
        remaining=max(0,round((x.r.cooldowns[x.r._cd_key(sid)]-x.clock())*1000))
        self.assertIn(build_skill_cooldown(binding(sid),remaining_ms=remaining),packets)
        out=x.route(sid,2)
        self.assertTrue(any(p[4:8]==b'\0\0\x01\x7d'for p in out))

    def test_failed_second_store_preserves_window_and_retries_once(self):
        x,e,sid=self.case();self.cast(x,e,sid,1)
        x.clock.advance(1);before=copy.deepcopy(e.state);raw=x.store.path.read_bytes()
        with patch.object(x.store,'_commit',side_effect=OSError('disk unavailable')):
            x.route(sid,2)
        self.assertEqual(e.state,before);self.assertEqual(x.store.path.read_bytes(),raw)
        self.cast(x,e,sid,3)
        self.assertNotIn('199031',e.state['buffs'][str(e.actor)])

    def test_public_map_second_cast_after_selected_monster_dies(self):
        from static.combat.test_entry_world import WorldEntryTests
        WorldEntryTests.setUpClass();f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        f.c.npcs.scene='a'*32;f.f.spawn()
        e=f.skills.entry_skills;career=e.profile['id']
        profile=copy.deepcopy(e.profile)
        profile['skill_entries']=[asdict(r)for r in entries_for_skills(profile['skills'],career_resources=profile['resources'])]
        profile=project(profile,town_pair(career),1,
            zhenpai={'slots':{str(i):dict(group=zhenpai_base(career,i,20)['group'],level=20,cuixing=False)for i in(0,1)}})
        profile['_description_semantics_enabled']=True
        f.c.profile=profile;f.skills.update_profile(profile)
        accepted=f.route(2500400,1)
        self.assertIn(build_skill_cooldown(binding(2500400),total_ms=300000,remaining_ms=0),accepted)
        from cooldown_protocol import decode_cooldown
        rank_id=profile['_equipment_town']['id']
        self.assertEqual(f.w.cooldowns[2500400],f.w.cooldowns[rank_id])
        town_rows=[row for p in accepted if int.from_bytes(p[4:8],'big')==0x4269
            for row in decode_cooldown(p)[1]if row.id in (2500400,rank_id)]
        self.assertEqual({row.id for row in town_rows},{2500400,rank_id})
        phase_packets=f.drain(1)
        self.assertTrue(e.last_result['accepted'])
        self.assertTrue(any(k=='career_world_entry_phase_committed' and v['flow']==1 and v['reason']is None for k,v in f.events))
        self.assertTrue(any(len(p)>=24 and int.from_bytes(p[4:8],'big')==0x15f
            and int.from_bytes(p[12:16],'big')==2500400 for p in [*accepted,*phase_packets]))
        self.assertIn('199919',e.state['buffs'][str(e.actor)])
        from native_zhenpai_combat import attributes as town_attributes
        self.assertEqual(town_attributes(e,e.state,e.clock()),dict(
            ExtraAtkMin=5600,ExtraAtkMax=6400,DmgEnhanceLvl=750,WaigongAvoidDmgLvl=300))
        from build_full_attr_cache_probe import build_fight_cache_update
        from native_zhenpai_combat import PANEL_INDEX
        fight=e.profile['fight']
        panel_rows={PANEL_INDEX[name]:(fight[PANEL_INDEX[name]],fight[PANEL_INDEX[name]]+value,0)
            for name,value in town_attributes(e,e.state,e.clock()).items()}
        self.assertIn(build_fight_cache_update(panel_rows),accepted)
        cooldown=f.w.cooldowns.copy();xp=f.effect.powers[4]
        self.assertEqual(f.w.state['mobs'][f.f.target()]['hp'][0],0)
        second=f.route(2500522,2)
        remaining=max(0,round((cooldown[2500400]-f.w.clock())*1000))
        self.assertIn(build_skill_cooldown(binding(2500400),remaining_ms=remaining),second)
        town_rows=[row for p in second if int.from_bytes(p[4:8],'big')==0x4269
            for row in decode_cooldown(p)[1]if row.id in (2500400,rank_id)]
        self.assertEqual({row.id for row in town_rows},{2500400,rank_id})
        self.assertTrue(all(0<row.left<row.total==300000 for row in town_rows))
        self.assertEqual(len({row.left for row in town_rows}),1)
        phase_packets=f.drain(1)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertTrue(any(k=='career_world_entry_phase_committed' and v['flow']==2 and v['reason']is None for k,v in f.events))
        self.assertTrue(any(len(p)>=24 and int.from_bytes(p[4:8],'big')==0x15f
            and int.from_bytes(p[12:16],'big')==2500522 for p in [*second,*phase_packets]))
        self.assertEqual(f.w.cooldowns,cooldown);self.assertEqual(f.effect.powers[4],xp)
        f.route(2500400,3)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'cooldown')

    def test_original_no_need_learn_secondary_roots_share_the_paid_window(self):
        for level,secondary in ((1,2500402),(2,2500505),(3,2500506),(4,2500508),(20,2500522)):
            with self.subTest(level=level,secondary=secondary):
                x,e,sid=self.case(level)
                self.assertNotIn(secondary,e.profile['skills'])
                self.assertTrue(e.data['entries'][secondary]['intrinsic'])
                raw=x.store.path.read_bytes();x.route(secondary,1)
                self.assertFalse(e.last_result['accepted']);self.assertEqual(x.store.path.read_bytes(),raw)
                self.cast(x,e,sid,2);xp=x.effect.powers[4];cooldowns=x.r.cooldowns.copy()
                x.clock.advance(1);self.cast(x,e,secondary,3)
                self.assertFalse({'199031','199032'} & e.state['buffs'][str(e.actor)].keys())
                self.assertEqual(x.effect.powers[4],xp);self.assertEqual(x.r.cooldowns,cooldowns)
                self.assertAlmostEqual(e.state['buffs'][str(e.actor)]['20756']['until']-x.clock(),4.2,places=3)
                raw=x.store.path.read_bytes();x.route(secondary,4)
                self.assertFalse(e.last_result['accepted']);self.assertEqual(x.store.path.read_bytes(),raw)

    def test_original_secondary_breaks_existing_document_stagger(self):
        x,e,sid=self.case();self.cast(x,e,sid,1);x.clock.advance(6.)
        control=x.r.document_control;control.actor=x.r.boss['actor'];control.stagger_until=x.clock()+10
        self.cast(x,e,2500402,2)
        self.assertEqual(control.stagger_until,0)


if __name__=='__main__':unittest.main()
