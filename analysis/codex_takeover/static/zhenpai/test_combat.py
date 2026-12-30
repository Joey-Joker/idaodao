"""全20阶实放、同一战斗计算器、原控制类别及撤销生命周期。"""
from pathlib import Path
from dataclasses import asdict,replace
import copy,sys,unittest

CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from native_entry_skills import EntrySkills
from native_equipment_effects import project,resources
from native_items import EquipmentItem
from native_equipment_catalog import catalog
from native_skill_entries import entries_for_skills
from native_dungeon_damage import Combatant,CombatStats,quote_player_attack,quote_npc_attack,player_from_profile,npc_from_content,POLICY
from career_profiles import load_profiles


ACTOR=0x1000000001234
NPC=0x2000000002222


class ZeroRoll:
    def random(self):return 0.


class CombatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=load_profiles(150)[0]
        cls.base['skill_entries']=[asdict(e)for e in entries_for_skills(cls.base['skills'],career_resources=cls.base['resources'])]

    def make(self,level=1,awake=False):
        progress={'slots':{str(pos):dict(group=70000+pos,level=level,cuixing=awake)for pos in (0,1)}}
        equipped=[EquipmentItem(tid,8000+pos,pos,catalog().row(tid)['durability'],container=1)
                  for pos,tid in ((0,6501181),(1,6502181))]
        profile=project(self.base,equipped,1,zhenpai=progress)
        self.now=0.
        e=EntrySkills(ACTOR,profile,clock=lambda:self.now)
        context=dict(target=0,target_is_player=False,target_is_boss=False,distance=0,native_height=0,
            powers={0:(100,200),1:(50,100),4:(10,1000)},scope=(ACTOR,10001,'scene',0))
        sid=resources()['rank_skills'][str(level)]
        plan=e.plan(sid,42,0.,context)
        e.state=plan['state'];e.scope=context['scope']
        return e,plan

    def player(self):
        return Combatant(ACTOR,'player',10000,10000,level=150,position=(0,0,0,0),
            stats=CombatStats(external_attack=(100,200),internal_attack=(100,200)))

    def attack(self,caster,target):
        node=dict(id=1,has_logic=False,functions={},selection={'distanceMin':0,'distanceMax':1000},
            fields=dict(m_eLifeDamageType=1,m_nLifeDamageValue=100,m_fLifeDamageFactor=1.,m_fGongLiDamageFactor=0.))
        quote=quote_player_attack if caster.kind=='player'else quote_npc_attack
        return quote(1,replace(caster,learned_skills=(),skill_catalog={'nodes':{'1':node}}),target,
            policy=POLICY,rng=ZeroRoll())

    def test_critical_damage_has_documented_160_percent_floor_after_tenacity(self):
        caster=replace(self.player(),stats=CombatStats(external_attack=(100,200),crit_rate=1,crit_damage=1.5))
        target=Combatant(NPC,'npc',100000,100000,level=150,stats=CombatStats(crit_resist=.2))
        self.assertEqual(self.attack(caster,target)['damage'],400)

    def test_critical_damage_above_floor_keeps_calculated_multiplier(self):
        caster=replace(self.player(),stats=CombatStats(external_attack=(100,200),crit_rate=1,crit_damage=3,town_crit_points=240))
        target=Combatant(NPC,'npc',100000,100000,level=150,stats=CombatStats(crit_resist=.5))
        self.assertEqual(self.attack(caster,target)['damage'],625)

    def test_town_critical_floor_uses_positive_point_difference(self):
        for attack_points,defense_points,expected in ((0,0,400),(50,0,417),(120,0,433),(170,0,441),
                (240,0,450),(290,50,450),(240,240,400),(50,240,400),(0,240,400),(2400,0,490)):
            with self.subTest(attack_points=attack_points,defense_points=defense_points):
                caster=replace(self.player(),stats=CombatStats(external_attack=(100,200),crit_rate=1,
                    crit_damage=2.,town_crit_points=attack_points))
                target=Combatant(NPC,'npc',100000,100000,level=150,
                    stats=CombatStats(crit_resist=.6,town_crit_points=defense_points))
                result=self.attack(caster,target)
                self.assertTrue(result['hits'][0]['critical'])
                self.assertEqual(result['damage'],expected)
                self.assertFalse(result['original_server_formula'])
                if attack_points or defense_points:
                    self.assertTrue(any('镇派会伤采用离线公式' in note for note in result['notes']))

    def test_town_critical_floor_approaches_200_percent_with_diminishing_gain(self):
        caster=replace(self.player(),stats=CombatStats(external_attack=(999900,999900),crit_rate=1,crit_damage=1.5))
        target=Combatant(NPC,'npc',10000000,10000000,level=150)
        damage=[self.attack(replace(caster,stats=replace(caster.stats,town_crit_points=points)),target)['damage']
                for points in (0,240,480,720,10**12)]
        self.assertEqual(damage[:2],[1600000,1800000])
        self.assertTrue(all(a<b for a,b in zip(damage,damage[1:])))
        self.assertGreater(damage[1]-damage[0],damage[2]-damage[1])
        self.assertGreater(damage[2]-damage[1],damage[3]-damage[2])
        self.assertGreater(damage[-1],1999900)
        self.assertLessEqual(damage[-1],2000000)

    def test_town_points_leave_noncritical_and_blocked_damage_unchanged(self):
        caster=replace(self.player(),stats=CombatStats(external_attack=(100,200),town_crit_points=240))
        target=Combatant(NPC,'npc',100000,100000,level=150)
        normal=self.attack(caster,target)
        self.assertFalse(normal['hits'][0]['critical'])
        self.assertEqual(normal['damage'],250)
        blocked=self.attack(replace(caster,stats=replace(caster.stats,crit_rate=1)),
            replace(target,stats=CombatStats(block_rate=1)))
        self.assertTrue(blocked['hits'][0]['blocked'])
        self.assertFalse(blocked['hits'][0]['critical'])
        self.assertEqual(blocked['damage'],125)

    def test_player_and_npc_adapters_feed_town_points_in_both_directions(self):
        profile=copy.deepcopy(self.base)
        profile['fight']=[0]*169
        for index,value in {0:10000,7:150,8:150,37:1000,39:1000,41:1500,168:240}.items():
            profile['fight'][index]=value
        player=player_from_profile(profile,ACTOR)
        row=dict(nMAX_HP=100000,nLevel=150,nWAIGONG_ATK_MIN=150,nWAIGONG_ATK_MAX=150,
            fCriticalHitRate=1,fCriticalHitTimes=1.5,nTotalCritMultipleLowLimit=0)
        npc=npc_from_content(row,NPC,position=(0,0,0,0))
        self.assertEqual(player.stats.town_crit_points,240)
        self.assertEqual(self.attack(player,npc)['damage'],450)
        npc=npc_from_content(dict(row,nTotalCritMultipleLowLimit=480),NPC,position=(0,0,0,0))
        self.assertEqual(npc.stats.town_crit_points,480)
        self.assertEqual(self.attack(npc,player)['damage'],450)
        self.assertEqual(self.attack(player,npc)['damage'],400)

    def test_twenty_ranks_cast_exact_attack_and_level_attributes(self):
        attacks=[(800,1200),(1200,1600),(1600,2400),(1600,2400),(2000,2800),(2200,3000),
            (2400,3200),(2800,3600),(3200,4000),(3600,4400),(3800,4600),(4000,4800),
            (4200,5000),(4400,5200),(4600,5400),(4800,5600),(5000,5800),(5200,6000),(5400,6200),(5600,6400)]
        enhancement=[0,0,0,300,300,450,450,550,650]+[750]*11
        target=Combatant(NPC,'npc',100000,100000,level=150)
        previous=0
        for level in range(1,21):
            with self.subTest(level=level):
                e,plan=self.make(level);player=e.modify_combatant(self.player());buff=199899+level
                self.assertEqual(player.stats.extra_attack,attacks[level-1])
                self.assertEqual(player.stats.damage_enhance_level,enhancement[level-1])
                self.assertEqual(player.stats.external_avoid_level,0 if level<4 else 200 if level<6 else 300)
                self.assertEqual(plan['state']['buffs'][str(ACTOR)][str(buff)]['until'],45.)
                self.assertEqual(plan['costs'][4],(510,1000))
                self.assertFalse(e.handles(2500403))
                damage=self.attack(player,target)['damage']
                self.assertGreater(damage,previous);previous=damage
                self.now=45.
                self.assertEqual(e.modify_combatant(self.player()).stats,self.player().stats)

    def test_soul_and_weather_split_after_defense_crit_and_remaining_hp_cap(self):
        from native_dungeon_damage import damage_row
        target=Combatant(NPC,'npc',10000,10000,level=150,
            stats=CombatStats(external_defense=6200,internal_defense=6200,extra_defense=200))
        stats=CombatStats(external_attack=(300,300),extra_attack=(1000,1000),weather_attack_bonus=400,
            crit_rate=1,crit_damage=2)
        caster=replace(self.player(),stats=stats)
        # 常规与天气分别减半，灼魂只扣灼魂防御。会心后合计 400+1600+400。
        plan=self.attack(caster,target)
        self.assertEqual(damage_row(NPC,plan),(NPC,2400,7600,1,1600,400))
        self.assertEqual(plan['feedback']['event37'],[damage_row(NPC,plan)])
        capped=self.attack(caster,replace(target,hp=60))
        self.assertEqual(damage_row(NPC,capped),(NPC,60,0,1,40,10))
        self.assertEqual(damage_row(NPC,self.attack(caster,replace(target,hp=1))),(NPC,1,0,1,1,0))

    def test_fixed_mechanic_cost_does_not_inflate_soul_or_weather(self):
        from native_dungeon_damage import damage_events
        hit=dict(damage=1500,direct_damage=200,new_hp=10,critical=False,raw_damage=150,mitigation=1,
                 extra_attack_damage=50,weather_attack_damage=20)
        self.assertEqual(damage_events(NPC,[hit]),[(NPC,1500,10,0,50,20)])
        hit['direct_damage']=0
        self.assertEqual(damage_events(NPC,[hit]),[(NPC,1500,10,0)])

    def test_town_cast_splits_basic_native_hit_and_peacock_pulse_until_expiry(self):
        from static.combat.test_basic_attack_real_routes import RouteCase,fixture,watch_numbers,consume_one,fallback_rows
        from native_dungeon_packets import npc_damage_feedback
        from native_shenbing_ground import ground_ranks
        from native_shenbing_ground_damage import pulse
        fixture.RuntimeTests.setUpClass()
        equipped,_=self.make(1)
        c=RouteCase(equipped.profile);self.addCleanup(c.close)
        actor=c.skills.entry_skills.actor;target=c.r.boss['actor']
        c.c.dungeon=c.r;c.r.intros=None
        notices=watch_numbers(c.r,c.r.scene,actor,c.r.context['map_id'])
        c.route(2500400,108);c.drain();c.clock.advance(1.5);notices.clear()
        hp=lambda:c.r.boss['hp'][0]
        before=hp();out,_=consume_one(c.skills,c.clock,c.r.accepted,c.route(18101001,113),hp)
        rows=[hit for packet in out for hit in npc_damage_feedback(packet,actor)]
        self.assertEqual(rows,fallback_rows(notices))
        self.assertEqual(len(rows),1);hit=rows[0]
        self.assertEqual((hit['target'],hit['amount'],hit['current_hp']),(str(target),before-hp(),hp()))
        self.assertTrue(0<hit['extra']<hit['amount']);self.assertEqual(hit['weather'],0)
        summon=dict(scope=(actor,c.r.context['map_id'],c.r.scene,c.r.instance),plan=ground_ranks()[32],
            position=c.r.boss['physical'],actor=(2<<48)|12345,flow=4,direction=0.)
        c.drain()
        for i in range(3):
            if i==1:
                c.clock.advance(18);c.route(2500402,114);c.drain()
                self.assertTrue(c.skills.entry_skills.last_result['accepted']);c.clock.advance(1.5)
            if i==2:c.clock.advance(27)
            notices.clear();before=hp();summon['pulse']=i
            pulse(c.c,summon)
            [hit]=notices[-1]['payload']['hits']
            self.assertEqual((hit['target'],hit['amount']),(str(target),before-hp()))
            if i<2:self.assertTrue(0<hit['extra']<hit['amount'])
            else:self.assertNotIn('extra',hit)

    def test_avoid_level_reduces_actual_incoming_without_granting_immunity(self):
        e,_=self.make(4);player=self.player();enhanced=e.modify_combatant(player)
        npc=Combatant(NPC,'npc',100000,100000,level=150,stats=CombatStats(external_attack=(2000,2000)))
        ordinary=self.attack(npc,player);protected=self.attack(npc,enhanced)
        self.assertGreater(protected['damage'],0)
        self.assertLess(protected['damage'],ordinary['damage'])

    def test_bati_blocks_only_other_control_categories_and_expires(self):
        from native_zhenpai_combat import blocks_buff,immune_control
        e,_=self.make(1,True)
        self.assertTrue(immune_control(e,e.state,7.99));self.assertFalse(immune_control(e,e.state,8.))
        for category in range(7):
            self.assertEqual(blocks_buff(e,e.state,e.actor,{'categories':[category]},999,0.),category in (1,4,5))
        self.assertFalse(blocks_buff(e,e.state,e.actor,{'categories':[1]},e.actor,0.))
        self.assertFalse(blocks_buff(e,e.state,999,{'categories':[1]},999,0.))

    def test_blocked_buff_has_no_packets_or_allocator_changes(self):
        e,_=self.make();before=copy.deepcopy(e.state);serial=e.serial;packets=[]
        from unittest.mock import patch
        with patch('native_career_enhancements.buff_material',return_value={'definition':{'group':9000,'categories':[1],'param':0}}):
            e.add_buff(e.state,e.actor,9000,1000,packets,source=999)
        self.assertEqual(e.state,before);self.assertEqual(e.serial,serial);self.assertEqual(packets,[])

    def test_rank_replacement_never_stacks_and_source_change_clears_native_instances(self):
        e,_=self.make();packets=[]
        e.add_buff(e.state,e.actor,199919,45000,packets)
        self.assertNotIn('199900',e.state['buffs'][str(ACTOR)])
        self.assertEqual(e.modify_combatant(self.player()).stats.extra_attack,(5600,6400))
        plain=project(self.base,[],1)
        e.update_profile(plain)
        self.assertEqual(e.modify_combatant(self.player()).stats,self.player().stats)
        self.assertFalse({'199919','20756','199031'} & e.state['buffs'][str(ACTOR)].keys())
        self.assertTrue(e._career_cleanup)

    def test_clear_and_fresh_scene_do_not_keep_town_effects(self):
        e,_=self.make(20);self.assertTrue(e.clear())
        self.assertEqual(e.modify_combatant(self.player()).stats,self.player().stats)
        self.assertFalse(e.fresh_state((ACTOR,10002,'next-scene',0))['buffs'])

    def test_soul_attack_bypasses_defense_as_current_original_text_promises(self):
        e,_=self.make();base=self.player();enhanced=e.modify_combatant(base)
        for defense in (0,100000):
            target=Combatant(NPC,'npc',100000,100000,level=150,
                stats=CombatStats(external_defense=defense,internal_defense=defense))
            self.assertEqual(self.attack(enhanced,target)['damage']-self.attack(base,target)['damage'],1000)

    def test_original_soul_defense_half_cap_and_level_one_per_mille_ten_percent_cap(self):
        player=replace(self.player(),stats=CombatStats(extra_attack=(1000,1000),extra_level=200))
        for defense,level,expected in ((200,100,880),(10000,0,550),(0,199,1001),(0,201,1000)):
            target=Combatant(NPC,'npc',100000,100000,level=150,stats=CombatStats(extra_defense=defense,extra_level=level))
            self.assertAlmostEqual(self.attack(player,target)['hits'][0]['extra_attack_damage'],expected)


if __name__=='__main__':unittest.main()
