"""Real paid Cast/issued positive Phase and temporary owner Store routes."""
from pathlib import Path
import copy,random,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from static.combat import audit_normal_skill_routes as fixture
import native_career_driver_parent as driver
from native_gameplay import Skills
from native_dungeon_runtime import DungeonRuntime
from skill_protocol import decode_cast_request
from native_knack_effects import expand_groups
from native_zhenwu_shadow import CareerPuppet,shadow_actor_id


def chongying_request(flow,target,actor):
    body=struct.pack('>IIHB',0,18109001,flow,0)+b'\x34'+struct.pack('>ffQB',0.,0.,target,0)
    return struct.pack('>IIQQI',28+len(body),0x172,0,actor,0x172)+body


def arm_chongying(f,flow):
    raw=chongying_request(flow,f.r.boss['actor'],f.skills.actor)
    pre=f.r.preflight(0x172,raw)
    return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])


class DriverParentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.fixture.RuntimeTests.setUpClass();cls.profile=fixture.load_profiles(130)[0]
    def ready(self,group=None):
        profile=copy.deepcopy(self.profile);profile['_description_semantics_enabled']=True
        if group:profile['_knack_deco_groups']=[group];profile['deco_ids']=expand_groups([group])
        f=fixture.RouteCase(profile);self.addCleanup(f.close);r=f.r;e=f.skills.entry_skills
        r.c.shadow=CareerPuppet(dict(actor_id=e.actor,career=0,model='00000000'),lambda *a,**kw:None)
        r.c.shadow.on_ground_sample(f.movement)
        take=f.f.terrain.take
        def ground(rid):
            call=next(c for c in f.f.terrain.calls if c['id']==rid)
            f.f.terrain.results[rid]=dict(scene=call['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in call['points']])
            return take(rid)
        f.f.terrain.take=ground
        # MAIN hooks are integrated. All routing, quotes and installs below
        # execute production source without monkeypatched source authorities.
        return f,r,e
    def prime(self,f,r,e,parent,flow=901):
        f.route(parent,flow)
        for _ in range(16):
            if driver.can_cast(e)and driver._service(e).window.ordinal:return
            if not e.pending:break
            f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001))
            r.accepted(f.skills.poll_replies())
        self.fail(('No actual positive driver parent',parent,f.events[-6:]))
    def drain(self,f,r,e):
        for _ in range(40):
            s=driver._service(e)
            if not s.active:return
            a=s.active;due=a['pending']['retry_at']if a['pending']else a['next_at']
            f.clock.advance(max(.001,due-f.clock()+.00001));r.accepted(f.skills.poll_replies())
    def test_daosheng_real_positive_parent_gives_one_append_hit_knockup_and_yang(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001)
        hp=r.boss['hp'][0];yang=f.effect.powers[10];f.route(18102001,902);self.drain(f,r,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),1);self.assertGreater(events[0]['damage'],0)
        self.assertLess(r.boss['hp'][0],hp)
        self.assertEqual(f.effect.powers[10],(min(yang[1],yang[0]+1),yang[1]))
        self.assertEqual(e.state['status']['career_controls'][str(r.boss['actor'])]['control'],'knockup')
        self.assertTrue(e._buff(e.state,r.boss['actor'],1004,f.clock()))
    def test_daosheng_driver_knocks_up_landed_hit_at_hp_floor(self):
        f,r,e=self.ready()
        self.prime(f,r,e,18105001)
        hp=r.boss['hp']
        r.boss['row']=dict(r.boss['row'],hp_floor=hp[0])
        f.effect.powers[10]=(0,3)
        f.route(18102001,902)
        self.drain(f,r,e)
        self.assertEqual(r.boss['hp'],hp)
        self.assertEqual(f.effect.powers[10],(1,3))
        control=e.state['status'].get('career_controls',{}).get(str(r.boss['actor']),{})
        self.assertEqual(control.get('control'),'knockup')

    def test_daosheng_target_approach_waits_for_ground_and_store_then_issues_once(self):
        from native_dungeon_packets import _cast_layout
        f,r,e=self.ready();x,y,z,layer=f.f.terrain.point
        r.boss['physical']=(x+1000,y,z,layer);r.boss['wire']=(x+1000,y,10,layer)
        f.route(18105001,940);hp=r.boss['hp'];saved=f.store.path.read_bytes()
        raw=f.skills.poll_replies()
        with patch.object(f.f.terrain,'take',return_value=None):self.assertEqual(r.accepted(raw),[])
        self.assertEqual(r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),saved)
        with patch.object(f.store,'_commit',side_effect=OSError('motion and damage Store failure')):
            self.assertEqual(r.accepted(raw),[])
        self.assertEqual(r.boss['hp'],hp);self.assertEqual(f.store.path.read_bytes(),saved)
        f.clock.advance(.31);out=r.accepted(f.skills.poll_replies())
        visuals=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual(sum(_cast_layout(p)[3].count(31)for p in visuals),1)
        self.assertEqual(e.state['status']['career_motion_issued']['endpoint'],(x+800,y,10,layer))
        self.assertLess(r.boss['hp'][0],hp[0]);after=r.boss['hp'];self.assertEqual(r.accepted(raw),[]);self.assertEqual(r.boss['hp'],after)
        self.assertEqual(f.f.terrain.point,(x,y,z,layer))
    def test_daosheng_low_hp_execute_carries_real_kill_event(self):
        from native_dungeon_packets import _cast_layout
        f,r,e=self.ready();r.boss['hp']=(1,r.boss['hp'][1]);s=copy.deepcopy(f.store.state)
        s.travel['instance']['hp'][str(r.boss['actor'])]=list(r.boss['hp']);f.store._commit(s)
        f.route(18105001,941);out=r.accepted(f.skills.poll_replies())
        visuals=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual(sum(_cast_layout(p)[3].count(13)for p in visuals),1)
        self.assertEqual(r.boss['hp'][0],0)
    def test_daosheng_driver_opens_real_wuji_entry(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001);f.route(18102001,923);self.drain(f,r,e)
        f.clock.advance(max(0.,r.casts[(18105001,901)]['created']+1.2-f.clock()))
        f.route(18114001,924)
        self.assertTrue(e.last_result['accepted'],e.last_result)
    def test_wuji_gains_yin_only_after_actual_hit(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001);f.route(18102001,927);self.drain(f,r,e)
        maximum=f.effect.powers[9][1];f.effect.powers[9]=(20,maximum)
        f.clock.advance(max(0.,r.casts[(18105001,901)]['created']+1.2-f.clock()))
        f.route(18114001,928);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.effect.powers[9],(20,maximum))
        f.clock.advance(.01);r.accepted(f.skills.poll_replies())
        self.assertEqual(f.effect.powers[9],(20,maximum)) # 追空起手不提前返阴。
        f.clock.advance(.01);r.accepted(f.skills.poll_replies())
        self.assertEqual(f.effect.powers[9],(30,maximum))
    def test_driver_yin_cost_commits_once_and_insufficient_yin_keeps_window(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001)
        maximum=f.effect.powers[9][1];f.effect.powers[9]=(49,maximum)
        f.route(18102001,925)
        self.assertEqual(f.effect.powers[9],(49,maximum));self.assertTrue(driver.can_cast(e))
        f.effect.powers[9]=(80,maximum);f.route(18102001,926)
        self.assertEqual(f.effect.powers[9],(30,maximum))
        f.route(18102001,926);self.assertEqual(f.effect.powers[9],(30,maximum))
    def test_guixuan_qisha_automatically_drives_five_npc_hits_with_zero_yin_and_store_retry(self):
        from native_skill_cooldowns import binding
        f,r,e=self.ready(18112200);f.effect.powers.update({9:(0,100),10:(0,3)})
        hp=r.boss['hp'][0];now=f.clock();f.route(18103001,981)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(e.last_result['stages'],5)
        self.assertIsNone(e.pending)
        self.assertFalse(driver.can_cast(e))
        self.assertNotIn('18103001',e.state.get('combos',{}))
        self.assertEqual(r.cooldowns[binding(18103001)['cd_id']],now+20)
        self.assertNotIn(binding(18102001)['cd_id'],r.cooldowns)
        raw,=[p for p in f.skills.poll_replies() if driver.owns(r,p)]
        before=copy.deepcopy((r.boss,e.state,r.rng.getstate(),f.effect.powers))
        disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('isolated automatic Weiming Store')):
            self.assertEqual(r.accepted([raw]),[])
        self.assertEqual((r.boss,e.state,r.rng.getstate(),f.effect.powers),before)
        self.assertEqual(r.store.path.read_bytes(),disk)
        visuals=[]
        for _ in range(48):
            f.clock.advance(.2)
            visuals.extend(r.accepted(f.skills.poll_replies()))
            if driver._service(e).active is None:break
        stages=[v for k,v in f.events if k=='career_driver_parent_phase_committed' and v['flow']==981]
        self.assertEqual([v['ordinal'] for v in stages],list(range(1,6)))
        self.assertEqual(hp-r.boss['hp'][0],sum(v['damage'] for v in stages))
        self.assertTrue(all(v['damage']>0 for v in stages))
        self.assertEqual((f.effect.powers[9],f.effect.powers[10]),((0,100),(1,3)))
        shadow=shadow_actor_id(e.actor)
        bodies=[struct.unpack_from('>I',packet,12)[0] for packet in visuals
                if int.from_bytes(packet[4:8],'big')==0x15f and int.from_bytes(packet[16:24],'big')==shadow]
        self.assertEqual(bodies,[18103101,18103201,18103301,18103401,18103501])
        self.assertFalse(any(k=='dungeon_player_hit' and v['spell']==18103001 for k,v in f.events))
        after=r.boss['hp'];r.accepted([raw]);f.route(18103001,981)
        self.assertEqual(r.boss['hp'],after)

    def test_guixuan_qisha_automatic_weiming_keeps_paid_chongying_on_the_ordinary_key(self):
        f,r,e=self.ready(18112200);f.effect.powers.update({9:(0,100),10:(3,3)})
        arm_chongying(f,983)
        while e.pending:
            f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
        f.route(18103001,984)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.effect.powers[10],(0,3))
        quote=driver._phase;factors=[]
        def phase(*args,**kwargs):
            result=quote(*args,**kwargs)
            if result.math:factors.append(result.math.damage_factor)
            return result
        with patch.object(driver,'_phase',side_effect=phase):
            self.drain(f,r,e)
        self.assertEqual(factors,[2.0]*5)
        self.assertEqual((f.effect.powers[9],f.effect.powers[10]),((0,100),(1,3)))

    def original_weiming_specs(self,paid,ordinal):
        from native_career_manual_groups import SPECS
        from native_career_sequence import _stage,_closure
        e=paid.entry;mark=paid.plan.get('original_manual_chain');stages=paid.plan['stages']
        if mark:
            closure=_closure(e,paid.root)
            stages=[_stage(e,paid.root,sid,source_closure=closure)for group in SPECS[(0,paid.root)]['groups'][mark['index']:]for sid in group]
        specs=[]
        for stage in stages[ordinal:]:
            row=copy.deepcopy(stage['row']);row['selection']['distanceMax']=6000
            specs.extend(driver._spec(e,row,stage['hold'],stage['delay']))
        return tuple(specs)
    def test_weiming_rebuild_reuses_only_immutable_base_and_matches_original_specs(self):
        import native_dungeon_damage as damage
        import native_career_phase_sources as sources
        f,r,e=self.ready();f.route(18103001,985);paid=driver._service(e).paid
        profile=copy.deepcopy(e.profile);rows=copy.deepcopy([s['row']for s in paid.plan['stages']])
        for ordinal in(0,1,4,5):
            expected=self.original_weiming_specs(paid,ordinal)
            with patch.object(damage,'_profile_catalog',wraps=damage._profile_catalog)as base,patch.object(sources,'_special_catalog',wraps=sources._special_catalog)as special,patch.object(sources,'_node',wraps=sources._node)as node:
                actual=driver._remaining(paid,ordinal)
            self.assertEqual(actual,expected)
            self.assertEqual(base.call_count,int(ordinal<5))
            self.assertEqual(special.call_count,5-ordinal);self.assertEqual(node.call_count,5-ordinal)
        self.assertEqual(e.profile,profile);self.assertEqual([s['row']for s in paid.plan['stages']],rows)
    def test_weiming_rebuild_catalogs_are_detached_and_each_call_reads_current_profile(self):
        f,r,e=self.ready();f.route(18103001,986);paid=driver._service(e).paid
        specs=driver._remaining(paid,0);remaining=copy.deepcopy(specs[1:])
        self.assertEqual(len({id(s.catalog)for s in specs}),5)
        first=specs[0].catalog['nodes'][str(specs[0].leaf)]
        first['fields']['m_nLifeDamageValue']=987654
        first['selection']['distanceMax']=123
        logic=next(node for node in specs[0].catalog['nodes'].values()if node['functions'])
        logic['functions'].clear();specs[0].catalog['nodes'].pop(str(specs[-1].leaf))
        self.assertEqual(specs[1:],remaining)
        self.assertEqual(driver._remaining(paid,0),self.original_weiming_specs(paid,0))
        row=next(row for row in e.profile['resources']['rows']if row['id']==18101101)
        before=specs[1].catalog['nodes']['18101101']['fields']['m_nLifeDamageValue']
        row['words'][25]=int(row['words'][25])+13
        rebuilt=driver._remaining(paid,1)
        self.assertEqual(rebuilt,self.original_weiming_specs(paid,1))
        self.assertEqual(rebuilt[0].catalog['nodes']['18101101']['fields']['m_nLifeDamageValue'],before+13)
        self.assertEqual(specs[1].catalog['nodes']['18101101']['fields']['m_nLifeDamageValue'],before)
    def test_weiming_rebuild_checks_every_special_source_and_support_authority(self):
        import native_career_phase_sources as sources
        f,r,e=self.ready();f.route(18103001,987);paid=driver._service(e).paid
        original=sources._special_catalog;data={'special':'row-owned mutable catalog'}
        def special(controller,row):
            return(data,(18103301,18103399),())if row['id']==18103301 else original(controller,row)
        with patch.object(sources,'_special_catalog',side_effect=special)as check:
            specs=driver._remaining(paid,0)
        self.assertEqual(check.call_count,5)
        shared=[s for s in specs if s.leaf in(18103301,18103399)]
        self.assertEqual(len(shared),2);self.assertTrue(all(s.catalog is data for s in shared))
        def reject(controller,row):
            if row['id']==18103401:raise ValueError('Current special source revoked')
            return original(controller,row)
        with patch.object(sources,'_special_catalog',side_effect=reject),self.assertRaisesRegex(ValueError,'Current special source revoked'):
            driver._remaining(paid,0)
        stages=[dict(row=copy.deepcopy(s.row),hold=s.hold,delay=s.delay)for s in self.original_weiming_specs(paid,0)]
        stages[2]['row']['_career_current_support_root']=11151101
        forged=driver.replace(paid,plan=dict(paid.plan,stages=stages,original_manual_chain=None))
        with self.assertRaisesRegex(ValueError,'Current utility coefficient override outside exact current support source'):
            driver._remaining(forged,0)
    def test_weiming_payment_and_actual_phase_rebuild_each_take_one_fresh_base(self):
        import native_dungeon_damage as damage
        original=driver._remaining;calls=[]
        def remaining(paid,ordinal):
            with patch.object(damage,'_profile_catalog',wraps=damage._profile_catalog)as base:
                result=original(paid,ordinal)
            calls.append((ordinal,len(result),base.call_count));return result
        f,r,e=self.ready()
        with patch.object(driver,'_remaining',side_effect=remaining):self.prime(f,r,e,18103001,988)
        self.assertEqual(calls,[(0,5,1),(1,4,1)])
    def test_weiming_only_completes_remaining_original_segments(self):
        f,r,e=self.ready();self.prime(f,r,e,18103001)
        s=driver._service(e);expected=[s.leaf for s in s.window.specs]
        self.assertEqual(expected,[18103201,18103301,18103401,18103501])
        self.assertEqual(len(s.paid.plan['stages']),1)
        original=copy.deepcopy(e.profile['skills']);f.route(18102001,903);self.drain(f,r,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),len(expected));self.assertEqual(e.profile['skills'],original)
    def test_heguang_launch_counts_match_knack_and_empowerment(self):
        for group,count in ((None,6),(18108100,9),(18108300,1)):
            with self.subTest(group=group):
                f,r,e=self.ready(group);self.prime(f,r,e,18108001)
                self.assertEqual(len(driver._service(e).window.specs),count)
                f.effect.powers[10]=(0,3);before=f.effect.powers[10];f.route(18102001,904);self.drain(f,r,e)
                events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
                self.assertEqual(len(events),count)
                self.assertEqual(f.effect.powers[10],(0 if group==18108300 else 1,before[1]))
                self.doCleanups()
        f,r,e=self.ready(18108300);f.effect.powers[10]=(3,3);arm_chongying(f,985)
        while e.pending:
            f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
        self.prime(f,r,e,18108001,986)
        self.assertEqual(len(driver._service(e).window.specs),9)
        f.route(18102001,987);self.drain(f,r,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),9)
        self.assertEqual(f.effect.powers[10],(0,3))
    def test_heguang_driver_minimal_catalog_matches_full_quote(self):
        from native_career_phase_sources import catalog
        from native_dungeon_damage import quote_player_attack
        f,r,e=self.ready();self.prime(f,r,e,18108001)
        spec=driver._service(e).window.specs[0];key=str(spec.leaf)
        full,leaves,notes=catalog(e,spec.row)
        self.assertEqual(leaves,(spec.leaf,))
        self.assertEqual(spec.catalog['nodes'],{key:full['nodes'][key]})
        self.assertEqual(spec.catalog.get('source'),full.get('source'))
        from native_dungeon_damage import _resolve
        self.assertEqual(_resolve(spec.leaf,spec.catalog,None,False),
                         _resolve(spec.leaf,full,None,False))
        caster=r._player(f.movement.position)
        target=r._npc()
        from dataclasses import replace
        caster=replace(caster,skill_catalog=full)
        expected=quote_player_attack(spec.leaf,caster,target,policy='offline-dungeon-combat-v1',
                                     rng=random.Random(17),now=f.clock(),aggregate_combo=False)
        candidate=quote_player_attack(spec.leaf,replace(caster,skill_catalog=spec.catalog),target,
                                      policy='offline-dungeon-combat-v1',rng=random.Random(17),
                                      now=f.clock(),aggregate_combo=False)
        self.assertEqual(candidate,expected)
    def test_parent_cast_arms_native_marker_before_damage_and_expiry_rejects(self):
        f,r,e=self.ready();out=f.route(18105001,905);self.assertTrue(driver.can_cast(e))
        marker=[p for p in out if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==180106]
        self.assertEqual(len(marker),1)
        self.prime(f,r,e,18108001,906);self.assertTrue(driver.can_cast(e));f.clock.advance(2)
        self.assertFalse(driver.can_cast(e));before=r.store.path.read_bytes();f.route(18102001,907)
        self.assertEqual(r.store.path.read_bytes(),before)
    def test_missed_parent_keeps_driver_window_without_yang(self):
        f,r,e=self.ready()
        e.profile['fight'][37]=-100000
        e.profile['level']=r._npc().level
        class MissRng(random.Random):
            def random(self):return .999999
        r.rng=MissRng(0)
        hp=r.boss['hp']
        yang=f.effect.powers[10]
        f.route(18105001,920)
        for _ in range(4):
            f.clock.advance(.1);r.accepted(f.skills.poll_replies())
            if driver._service(e).window.ordinal:break
        self.assertTrue(driver.can_cast(e));self.assertEqual(f.effect.powers[10],yang);self.assertEqual(r.boss['hp'],hp)
        f.effect.powers[10]=(0,3)
        f.route(18102001,921)
        self.drain(f,r,e)
        stages=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual([v['damage'] for v in stages],[0])
        self.assertEqual(f.effect.powers[10],(0,3))
        self.assertFalse(e.controlled(r.boss['actor']))
    def test_weiming_final_phase_closes_window_and_removes_marker(self):
        f,r,e=self.ready();out=[]
        for index in range(5):
            f.route(18103001,930+index);self.assertTrue(e.last_result['accepted'],e.last_result)
            for _ in range(30):
                if not e.pending:break
                f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.001));out.extend(r.accepted(f.skills.poll_replies()))
        self.assertFalse(driver.can_cast(e))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 and int.from_bytes(p[-4:],'big')==180101 for p in out))
    def test_weiming_each_input_then_driver_only_owns_unfinished_segments(self):
        import native_changsheng_five_source as chains
        for count in (2,3,4):
            with self.subTest(count=count):
                f,r,e=self.ready()
                for index in range(count):
                    f.route(18103001,950+index);self.assertTrue(e.last_result['accepted'],e.last_result)
                    while e.pending:
                        f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
                self.assertEqual([p['resolved']for k,p in f.events if k=='dungeon_player_hit'],[18103101+100*i for i in range(count)])
                self.assertEqual([p.leaf for p in driver._service(e).window.specs],[18103101+100*i for i in range(count,5)])
                f.route(18102001,960);self.assertIsNone(chains.lease(e,18103001,e.scope,f.clock()));self.drain(f,r,e)
                self.assertEqual(len([p for k,p in f.events if k=='career_driver_parent_phase_committed']),5-count)
                self.doCleanups()
    def test_empowered_weiming_survives_separate_inputs_and_driver_uses_same_bonus(self):
        f,r,e=self.ready();f.effect.powers[10]=(3,f.effect.powers[10][1]);arm_chongying(f,970)
        while e.pending:
            f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
        for index in range(2):
            f.route(18103001,971+index);self.assertTrue(e.last_result['accepted'],e.last_result)
            while e.pending:
                f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));r.accepted(f.skills.poll_replies())
        self.assertEqual(f.effect.powers[10][0],0)
        original=driver._phase;factors=[]
        def phase(*args,**kwargs):
            result=original(*args,**kwargs)
            if result.math:factors.append(result.math.damage_factor)
            return result
        f.route(18102001,973)
        with patch.object(driver,'_phase',side_effect=phase):self.drain(f,r,e)
        self.assertEqual(factors,[2.,2.,2.])
    def test_driver_visuals_use_existing_shadow_and_original_puppet_children(self):
        for parent,skill in ((18103001,18103201),(18105001,18105101),(18108001,18108201)):
            with self.subTest(parent=parent):
                f,r,e=self.ready();self.prime(f,r,e,parent);f.route(18102001,922)
                if parent==18108001:f.clock.advance(1.201)
                out=r.accepted(f.skills.poll_replies())
                actual=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==skill]
                self.assertEqual(len(actual),1)
                caster=int.from_bytes(actual[0][16:24],'big')
                self.assertEqual(caster,shadow_actor_id(e.actor)if parent==18103001 else e.actor)
                self.doCleanups()
    def test_actual_driver_phase_store_failure_is_retryable_without_hp_rng_or_yang_change(self):
        f,r,e=self.ready();self.prime(f,r,e,18108001);f.route(18102001,908)
        f.clock.advance(1.201)
        packets=f.skills.poll_replies();self.assertTrue(any(driver.owns(r,p)for p in packets))
        before=copy.deepcopy((r.boss,r.rng.getstate(),e.state,f.effect.powers));disk=r.store.path.read_bytes()
        with patch.object(r.store,'_commit',side_effect=OSError('temporary driver phase failure')):r.accepted(packets)
        self.assertEqual((r.boss,r.rng.getstate(),e.state,f.effect.powers),before);self.assertEqual(r.store.path.read_bytes(),disk)
        f.clock.advance(.31);r.accepted(f.skills.poll_replies())
        self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),1)
    def test_basic_paid_parent_retains_original181015_only(self):
        f,r,e=self.ready();f.route(18101001,909);f.clock.advance(.001);f.route(18102001,910)
        self.assertTrue(r.casts[(18102001,910)]['description_driver'])
        self.assertEqual([s.leaf for s in driver._service(e).active['window'].specs],[18101501])
        self.assertNotIn(18101501,e.profile['skills'])
    def test_parent_drivers_place_existing_shadow_before_ack(self):
        for parent in sorted(driver.PARENTS):
            with self.subTest(parent=parent):
                f,r,e=self.ready();self.prime(f,r,e,parent)
                expected=driver._context(r,e)['wire_position'];f.movement.position=(1,2,3,0)
                out=f.route(18102001,916)
                updates=[p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9]
                self.assertEqual(len(updates),1)
                state=struct.unpack_from('>QQIBBBiiiB',updates[0],24)
                self.assertEqual(state[0],shadow_actor_id(e.actor))
                self.assertEqual(tuple(state[6:]),expected)
                self.assertLess(out.index(updates[0]),next(i for i,p in enumerate(out)if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==18102001))
                self.doCleanups()
    def test_failed_parent_driver_store_does_not_move_shadow(self):
        f,r,e=self.ready();self.prime(f,r,e,18105001)
        with patch.object(r.store,'_commit',side_effect=OSError('driver visual store failure')):
            out=f.route(18102001,917)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xda3 for p in out))
        self.assertIsNone(driver._service(e).active)
    def retreat_fixture(self,parent):
        f,r,e=self.ready();original=f.f.terrain.player_sample
        from types import SimpleNamespace
        r.c.skill_facts=SimpleNamespace(grounded=lambda *a:True,height=lambda *a:0)
        def sample(*args):
            value=original(*args)
            return dict(value,actor=str(e.actor),map_id=r.context['map_id'],scene=r.c.npcs.scene,
                native_facing=dict(policy='original-owned-actor-direction-read-only',known=True,getter=0x1a91640,
                    component_getter=0x182d6f0,direction_mode=0,vector=(-1,0),physical_vector=(-1,0),unit=(-1,0)))
        f.f.terrain.player_sample=sample;self.prime(f,r,e,parent)
        return f,r,e

    def test_dafa_driver_checks_the_horizontal_and_height_edges_independently(self):
        from math import pi
        from static.world_mobs.test_world_mob_runtime import request

        for distance,height,hit in ((400,300,True),(400,-300,True),(401,300,False),(400,301,False)):
            with self.subTest(distance=distance,height=height):
                f,r,e=self.ready();f.route(18101001,909)
                x,y,z,layer=f.f.terrain.point
                r.boss.update(physical=(x-distance,y,z+height,layer),
                    wire=(x-distance,y,(z+height)//100,layer),step=None)
                before=r.boss['hp'];yang=f.effect.powers[10]
                raw=request(18102001,910,r.boss['actor'],actor=e.actor,direction=pi)
                result=r.preflight(0x172,raw)
                r.accepted(result if result is not None else f.skills.handle_request(0x172,raw)or[])
                self.assertTrue(driver._service(e).active)
                self.drain(f,r,e)
                self.assertEqual(r.boss['hp'][0]<before[0],hit)
                self.assertEqual(e._buff(e.state,r.boss['actor'],1004,f.clock()),hit)
                self.assertEqual(f.effect.powers[10][0],min(yang[1],yang[0]+int(hit)))

    def test_dafa_driver_front_diameter_uses_packed_headings(self):
        from math import pi
        from static.world_mobs.test_world_mob_runtime import request
        for angle,dx,dy,hit in ((pi,0,400,True),(pi/2,400,0,True),(-pi/2,400,0,True),
                                (0,0,-400,True),(pi,1,399,False),(pi/2,399,-1,False)):
            with self.subTest(angle=angle,delta=(dx,dy)):
                f,r,e=self.ready();f.route(18101001,909)
                x,y,z,layer=f.f.terrain.point
                r.boss.update(physical=(x+dx,y+dy,z,layer),wire=(x+dx,y+dy,z//100,layer),step=None)
                hp=r.boss['hp'][0]
                raw=request(18102001,910,r.boss['actor'],actor=e.actor,direction=angle)
                self.assertIsNone(r.preflight(0x172,raw))
                r.accepted(f.skills.handle_request(0x172,raw) or [])
                self.drain(f,r,e)
                self.assertEqual(r.boss['hp'][0]<hp,hit)
                self.assertEqual(e._buff(e.state,r.boss['actor'],1004,f.clock()),hit)
                self.doCleanups()

    def test_dafa_driver_still_hits_front_boss_after_body_kills_selected_add(self):
        from static.world_mobs.test_world_mob_runtime import request
        f,r,e=self.ready()
        x,y,z,layer=f.f.terrain.point
        r.boss.update(physical=(x+100,y,z,layer),wire=(x+100,y,10,layer),step=None)
        add=copy.deepcopy(r.boss)
        add.update(actor=r.boss['actor']+1,target_is_boss=False,aggro=False,hp=(1,1000))
        r.dungeon_units[add['actor']]=add
        draft=copy.deepcopy(f.store.state)
        draft.travel['instance']['hp'][str(add['actor'])]=list(add['hp'])
        r._commit(draft)
        f.effect.powers.update({9:(60,100),10:(0,3)})
        raw=request(18101001,1200,add['actor'],actor=e.actor,direction=0.)
        self.assertIsNone(r.preflight(0x172,raw))
        r.accepted(f.skills.handle_request(0x172,raw) or [])
        r.accepted(f.skills.poll_replies())
        self.assertEqual(add['hp'][0],0)
        self.assertEqual(f.effect.powers[9],(70,100))
        hp=r.boss['hp'][0]
        raw=request(18102001,1201,0,actor=e.actor,direction=0.)
        self.assertIsNone(r.preflight(0x172,raw))
        r.accepted(f.skills.handle_request(0x172,raw) or [])
        self.drain(f,r,e)
        self.assertLess(r.boss['hp'][0],hp)
        self.assertTrue(e._buff(e.state,r.boss['actor'],1004,f.clock()))
        self.assertEqual((f.effect.powers[9],f.effect.powers[10]),((20,100),(1,3)))

    def test_paid_dafa_shadow_exposes_its_deadline_while_ground_is_pending(self):
        f,r,e=self.retreat_fixture(18101001)
        f.route(18102001,941)
        active=driver._service(e).active
        self.assertIn('retreat',active)
        f.clock.advance(.595)
        with patch.object(f.f.terrain,'take',return_value=None):
            for _ in range(2):
                self.assertAlmostEqual(f.skills.next_skill_poll_delay(),.005)
                self.assertIsNone(active['pending'])
            self.assertFalse(driver.poll(e))
            f.clock.now=active['next_at']
            raw,=driver.poll(e)
            self.assertIsNone(f.skills.next_skill_poll_delay())
            r.accepted([raw])
            self.assertEqual(active['index'],1)
            self.assertIsNone(f.skills.next_skill_poll_delay())

    def test_dafa_shadow_reads_three_current_body_rows_and_preserves_projected_damage(self):
        from native_dungeon_damage import node_from_profile
        f,r,e=self.ready()
        body_ids=(18101101,18101301,18101401)
        base=next(row for row in e.profile['resources']['rows'] if row['id']==body_ids[0])
        for flat in (base['words'][25],24):
            base['words'][25]=flat
            with patch('native_career_phase_sources.catalog_from_profile',
                       side_effect=AssertionError('single shadow stage read the entire skill catalog')):
                spec=driver.dafa_spec(e)
            self.assertEqual(set(spec.catalog['nodes']),set(map(str,(*body_ids,18101501))))
            row=copy.deepcopy(spec.row)
            full,=driver._spec(e,row,.6,600)
            self.assertEqual((spec.leaf,spec.row,spec.hold,spec.delay),(full.leaf,full.row,full.hold,full.delay))
            self.assertEqual(spec.catalog['source'],full.catalog['source'])
            for sid in body_ids:
                self.assertEqual(spec.catalog['nodes'][str(sid)],full.catalog['nodes'][str(sid)])
            expected=copy.deepcopy(full.catalog['nodes'][str(full.leaf)])
            for field in ('m_nLifeDamageValue','m_fLifeDamageFactor','m_fLifeDamageParam','m_fGongLiDamageFactor'):
                expected['fields'][field]=sum(full.catalog['nodes'][str(s)]['fields'][field] for s in body_ids)*.5
            self.assertEqual(spec.catalog['nodes'][str(spec.leaf)],expected)
            self.assertEqual(node_from_profile(e.profile,body_ids[0])['fields']['m_nLifeDamageValue'],flat)

    def test_dafa_repeat_only_debounces_same_frame_paid_leaf(self):
        f,r,e=self.ready()
        began=f.clock();accepted=[]
        with patch.object(e,'plan',wraps=e.plan) as plan:
            for flow,ms in enumerate((0,190,420,699,700,899,1199,1200,1390,2000,2299,2300),1200):
                f.clock.now=began+ms/1000
                r.accepted(f.skills.poll_replies())
                f.route(18101001,flow)
                if e.last_result.get('flow')==flow and e.last_result['accepted']:
                    stage,=e.pending['plan']['stages']
                    accepted.append((ms,stage['skill']))
                r.accepted(f.skills.poll_replies())
            self.assertEqual(plan.call_count,len(accepted))
        # 1ms 内的同帧重复仍被防抖拒绝，其余按连招顺序衔接。
        self.assertEqual(accepted,[(0,18101101),(190,18101301),(420,18101401),(699,18101101),
                                  (899,18101301),(1199,18101401),(1390,18101101),(2000,18101301),
                                  (2299,18101401)])

    def test_dafa_continues_after_the_driver_stage_is_issued_while_retreat_pending(self):
        from native_career_driver_parent import _service
        f,r,e=self.retreat_fixture(18101001)
        f.route(18102001,951)
        active=_service(e).active
        self.assertIn('retreat',active)
        f.clock.advance(.8)
        f.skills.poll_replies()
        self.assertTrue(active['pending']is not None,'驱影本段应立即发出')
        f.route(18101001,952)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(e.pending['plan']['spell'],18101001)

    def test_dafa_driver_uses_current_ground_after_body_moves_and_survives_held_input(self):
        from native_career_motion_owner import _events
        from native_skill_facts import SkillFacts
        f,r,e=self.retreat_fixture(18101001)
        # 普攻前移后，角色的上一份后台地面记录失效。
        r.c.skill_facts=SkillFacts(r.c,f.f.terrain,r.emit,clock=f.clock)
        self.assertIsNone(r.c.skill_facts.proof)
        f.clock.advance(.57)
        f.route(18102001,941)
        active=driver._service(e).active
        shadow=active['shadow_wire'];terrain=f.f.terrain
        request=terrain.calls[-1]
        self.assertEqual((request['points'][0]['x'],request['points'][0]['y']),shadow[:2])
        f.clock.advance(.15)
        f.route(18101001,942)
        self.assertFalse(e.last_result['accepted'],e.last_result)
        self.assertIs(driver._service(e).active,active)
        result=r.accepted(f.skills.poll_replies())
        retreat,=[p for p in result if p[4:8]==(0x15f).to_bytes(4,'big') and p[12:16]==(18102201).to_bytes(4,'big')]
        event,=[v for v in _events(retreat) if v[0]==31]
        self.assertTrue(event)
        self.assertEqual((request['points'][-1]['x'],request['points'][-1]['y']),(shadow[0]+300,shadow[1]))
        self.assertEqual(active['shadow_wire'],shadow)
        self.drain(f,r,e)
        self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),1)

    def test_dafa_late_forward_step_rechecks_ground_and_keeps_shadow_ahead(self):
        from native_career_motion_owner import _events
        f,r,e=self.retreat_fixture(18101001)
        f.route(18102001,917)
        active=driver._service(e).active;terrain=f.f.terrain
        shadow=active['shadow_wire'];x,y,z,layer=terrain.point
        deadline=active['retreat']['deadline']
        for advance in (185,248):
            terrain.point=(x-advance,y,z,layer)
            f.clock.advance(.05)
            out=r.accepted(f.skills.poll_replies())
            self.assertFalse([p for p in out if int.from_bytes(p[12:16],'big')==18102201])
            self.assertTrue('retreat' in active,'普攻前移后应等待新起点的后撤地形')
            self.assertEqual(active['retreat']['deadline'],deadline)
            self.assertEqual(terrain.calls[-1]['points'][0]['x'],x-advance)
        result=r.accepted(f.skills.poll_replies())
        retreat,=[p for p in result if int.from_bytes(p[12:16],'big')==18102201]
        event,=[v for v in _events(retreat) if v[0]==31]
        self.assertEqual(event[4],2)
        self.assertEqual(int.from_bytes(event[15:18],'big'),x-248+300)
        self.assertEqual(active['shadow_wire'],shadow)
        self.drain(f,r,e)
        self.assertEqual(sum(k=='career_driver_parent_phase_committed' for k,_ in f.events),1)

    def test_dafa_ground_refresh_excludes_sideways_backward_and_long_displacement(self):
        for dx,dy in ((-185,90),(185,0),(-400,0)):
            with self.subTest(dx=dx,dy=dy):
                f,r,e=self.retreat_fixture(18101001)
                f.route(18102001,917)
                terrain=f.f.terrain;before=len(terrain.calls)
                x,y,z,layer=terrain.point
                terrain.point=(x+dx,y+dy,z,layer)
                f.clock.advance(.05)
                out=r.accepted(f.skills.poll_replies())
                self.assertEqual(len(terrain.calls),before)
                self.assertFalse(any(int.from_bytes(p[12:16],'big')==18102201 for p in out))
                self.assertTrue(any(k=='career_driver_retreat_rejected' for k,_ in f.events))
                self.drain(f,r,e)
                self.assertEqual(sum(k=='career_driver_parent_phase_committed' for k,_ in f.events),1)
                self.doCleanups()

    def test_dafa_and_weiming_retreat_waits_for_ground_and_preserves_original_heading(self):
        from native_career_motion_owner import _events
        from static.combat.audit_normal_skill_routes import fixture as original_fixture
        for parent in (18101001,18103001):
            with self.subTest(parent=parent):
                f,r,e=self.retreat_fixture(parent);wire=tuple(r._sample()[1]);terrain=f.f.terrain
                origin=terrain.point;position=f.skills.movement.position;before=len(terrain.calls)
                skills=copy.deepcopy(e.profile['skills']);yin=f.effect.powers[9][0]
                def retreats(packets):return [p for p in packets if p[4:8]==bytes.fromhex('0000015f') and int.from_bytes(p[12:16],'big')==18102201]
                self.assertFalse(retreats(f.route(18102001,911)))
                self.assertEqual(f.effect.powers[9][0],yin-50)
                self.assertEqual(len(terrain.calls),before+1)
                self.assertEqual([(p['x'],p['y'])for p in terrain.calls[-1]['points']],[(wire[0]+100*i,wire[1])for i in range(4)])
                with patch.object(terrain,'take',return_value=None):
                    f.clock.advance(.7);self.assertFalse(retreats(r.accepted(f.skills.poll_replies())))
                    hits=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
                    self.assertEqual(len(hits),int(parent==18101001))
                out=r.accepted(f.skills.poll_replies());retreat,=retreats(out)
                event,=[v for v in _events(retreat)if v[0]==31]
                self.assertEqual(event[4],2)
                self.assertEqual(tuple(int.from_bytes(event[i:i+3],'big')for i in (15,18)),(wire[0]+300,wire[1]))
                self.assertEqual(int.from_bytes(event[2:4],'big'),31415)
                self.assertEqual(f.skills.movement.position,position);self.assertEqual(terrain.point,origin)
                self.assertEqual(e.profile['skills'],skills);self.assertFalse(r.accepted([retreat]))
                self.drain(f,r,e)
                expected=1 if parent==18101001 else 4
                self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),expected)
                raw=original_fixture.request(18102201,912,r.boss['actor']);pre=r.preflight(0x172,raw)
                out=pre if pre is not None else f.skills.handle_request(0x172,raw)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
                self.doCleanups()
    def test_retreat_ground_denial_drift_and_expiry_keep_original_shadow_hits(self):
        for mode in ('ground','drift','expiry'):
            with self.subTest(mode=mode):
                f,r,e=self.retreat_fixture(18103001);terrain=f.f.terrain
                yin=f.effect.powers[9][0];f.route(18102001,911);call=terrain.calls[-1]
                if mode=='drift':
                    x,y,z,layer=terrain.point;terrain.point=(x+100,y,z,layer)
                f.clock.advance(1.6 if mode=='expiry' else .1)
                answer=dict(scene=call['scene'],points=[dict(p,ok=mode!='ground',wire_z=10,physical_z=1000)for p in call['points']])
                with patch.object(terrain,'take',return_value=answer):out=r.accepted(f.skills.poll_replies())
                self.assertFalse([p for p in out if p[4:8]==bytes.fromhex('0000015f') and int.from_bytes(p[12:16],'big')==18102201])
                self.assertEqual(len([v for k,v in f.events if k=='career_driver_retreat_rejected']),1)
                self.drain(f,r,e)
                self.assertEqual(f.effect.powers[9][0],yin-50)
                self.assertEqual(len([v for k,v in f.events if k=='career_driver_parent_phase_committed']),4)
                self.doCleanups()
    def test_driver_store_failure_does_not_request_retreat_terrain(self):
        f,r,e=self.retreat_fixture(18103001);before=len(f.f.terrain.calls);yin=f.effect.powers[9][0]
        with patch.object(r.store,'_commit',side_effect=OSError('driver payment failed')):f.route(18102001,911)
        self.assertEqual(len(f.f.terrain.calls),before)
        self.assertEqual(f.effect.powers[9][0],yin)
        self.assertIsNone(driver._service(e).active)
    def public(self):
        from static.combat import test_entry_world as public
        public.WorldEntryTests.setUpClass();f=public.WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        w=f.w;profile=copy.deepcopy(self.profile);profile['_description_semantics_enabled']=True
        # Explicit temporary low attack keeps original112HP registered mobs
        # alive for the whole neighborhood/selected-death sequence.
        from native_dungeon_damage import TYPE_WIRES
        for index in (2,3,7,8,91,*[p[0]for p in TYPE_WIRES.values()]):profile['fight'][index]=0
        profile['fight'][39]=0
        from native_item_effects import ItemEffects
        from native_movement_state import MovementState
        from native_entry_world import authority
        effect=ItemEffects(w.mall.actor,{i:(v,v)for i,v in enumerate(profile['powers'])if v>0 or i in(0,1,4)},clock=f.f.clock)
        from native_power4 import aligned_pair
        effect.powers[4]=aligned_pair(profile)
        draft=copy.deepcopy(w.store.state);draft.powers={i:effect.powers[i]for i in(0,1,4)};w.store._commit(draft)
        w.c.profile=profile;w.c.active[1].bag.effect_handler=effect
        w.c.player_combat=None
        s=Skills(ROOT/'player_speed_candidate.dat',lambda kind,**kw:f.events.append((kind,kw)),profile=profile,actor=w.mall.actor,
            movement=MovementState(w.mall.actor,f.f.terrain.pos),clock=f.f.clock)
        s.skillbar.root=Path(f.f.tmp.name);s.skillbar.path=Path(f.f.tmp.name)/'driver.skillbar.json'
        s.bind_power_effect(effect);w.c.active[0]=s;f.skills=s;s.entry_skills.bind_authority(lambda action,p:authority(w,action,p))
        w.c.shadow=CareerPuppet(dict(actor_id=s.actor,career=0,model='00000000'),lambda *a,**kw:None)
        movement=MovementState(s.actor,f.f.terrain.pos);movement.sampled=True
        w.c.shadow.on_ground_sample(movement)
        f.clock=f.f.clock;f.clock.advance=lambda value:setattr(f.clock,'now',f.clock.now+value);f.effect=effect
        return f,w,s.entry_skills
    def public_damage_bridge(self):
        from npc_terrain import TerrainBridge
        f,w,e=self.public()
        w.c.npcs.scene='1'*32;f.f.spawn()
        terrain=TerrainBridge(w.clock);w.terrain=terrain;messages=[]
        terrain.bind(messages.append);self.assertTrue(terrain.activate(w.scene,e.actor,w.map_id))
        x,y,z,layer=f.f.terrain.pos
        def sample():
            self.assertTrue(terrain.receive(dict(terrain.context,kind='npc_player_sample',
                position=[x,y,z//2,layer],physical_position=[x,y,z],z_factor=2)))
        sample()
        return f,w,e,messages,sample
    def test_public_guixuan_and_dafa_show_each_committed_npc_hit(self):
        from native_dungeon_packets import build_unit_powers
        from static.combat.test_basic_attack_real_routes import positive_feedback
        for root,stage_count in ((18101001,1),(18112101,4)):
            with self.subTest(root=root):
                f,w,e,messages,sample=self.public_damage_bridge()
                actors=sorted(w.visible);initial=w.state['mobs']
                before={a:initial[a]['hp'][0]for a in actors}
                f.route(root,983);self.assertTrue(e.last_result['accepted'],e.last_result)
                phases=0
                for _ in range(120):
                    offset=len(messages);f.clock.advance(.05);sample();due=f.skills.poll_replies();out=w.accepted(due)
                    mobs=w.state['mobs'];after={a:mobs[a]['hp'][0]for a in actors}
                    if before!=after:
                        damage={a:before[a]-after[a]for a in actors};self.assertTrue(all(damage.values()))
                        [numbers]=[m['payload']for m in messages[offset:]if m['type']=='npc_damage_numbers']
                        self.assertEqual({int(h['target']):h['amount']for h in numbers['hits']},damage)
                        for a in actors:self.assertIn(build_unit_powers(a,hp=mobs[a]['hp'],dingli=mobs[a]['dingli']),out)
                        native=positive_feedback(out)
                        if phases==0:
                            self.assertTrue(numbers['when_native_record_missing'])
                            self.assertEqual({h['actor']:(h['amount'],h['hp'])for _,h in native},
                                {a:(damage[a],after[a])for a in actors})
                            self.assertEqual({int(h['target']):h['current_hp']for h in numbers['hits']},after)
                        else:
                            self.assertNotIn('when_native_record_missing',numbers);self.assertEqual(native,[])
                        replay_offset=len(messages);self.assertEqual(w.accepted(due),[])
                        self.assertEqual(len(messages),replay_offset)
                        self.assertEqual({a:w.state['mobs'][a]['hp'][0]for a in actors},after)
                        phases+=1;before=after
                    if not e.pending:break
                self.assertEqual(phases,stage_count)
    def test_public_qisha_moved_mob_does_not_delay_other_npc_paths(self):
        from native_career_target_motion_bridge import ATTR
        from static.combat.test_basic_attack_real_routes import positive_feedback
        for after_reply in (False,True):
            with self.subTest(after_reply=after_reply):
                f,w,e,messages,sample=self.public_damage_bridge()
                profile=copy.deepcopy(e.profile)
                profile.update(_knack_deco_groups=[18112200],deco_ids=expand_groups([18112200]))
                f.skills.update_profile(profile);w.c.profile=e.profile
                actors=sorted(w.visible);moved=actors[-1]
                before={actor:w.state['mobs'][actor]['hp'][0]for actor in actors}
                f.route(18112101,984);self.assertTrue(e.last_result['accepted'],e.last_result)
                for _ in range(30):
                    f.clock.advance(.05);sample();w.accepted(f.skills.poll_replies())
                    bridge=getattr(e,ATTR,{}).get(id(w))
                    if bridge is not None and bridge.rows:break
                else:self.fail('归玄没有进入聚怪等待')
                pending,=(row['pending']for row in bridge.rows.values())
                ticket,=(r.ticket for r in pending.job.requests if r.target.actor==moved)
                queries={m['payload']['request_id']:m['payload'] for m in messages if m['type']=='npc_height_query'}
                self.assertEqual(len(queries),2)
                def answer(q):
                    return w.terrain.receive(dict(q,kind='npc_height_result',points=[dict(p,ok=True,
                        wire_z=500,physical_z=1000,z_factor=2)for p in q['points']]))
                for key,q in queries.items():
                    if key!=ticket or after_reply:self.assertTrue(answer(q))
                f.clock.advance(.25);sample()
                if after_reply:due=f.skills.poll_replies()
                node=w.state['mobs'][moved]
                for key in ('physical_position','wire_position'):
                    x,y,z,layer=node[key];node[key]=(x+20,y,z,layer)
                if not after_reply:due=f.skills.poll_replies()
                self.assertTrue(due);self.assertLess(f.clock.now,pending.job.deadline)
                out=w.accepted(due)
                damage={a:before[a]-w.state['mobs'][a]['hp'][0]for a in actors}
                self.assertTrue(all(damage.values()))
                self.assertEqual({h['actor']:h['amount']for _,h in positive_feedback(out)},damage)
                movers={int.from_bytes(p[12:20],'big')for p in out if int.from_bytes(p[4:8],'big')==7 and p[30]==4}
                self.assertEqual(movers,set(actors)-{moved});self.assertFalse(answer(queries[ticket]))
    def test_public_guixuan_qisha_weiming_settles_original_paid_npc_cast_through_shadow(self):
        from math import pi
        from static.world_mobs.test_world_mob_runtime import request
        f,w,e=self.public()
        profile=copy.deepcopy(e.profile)
        profile.update(_knack_deco_groups=[18112200],deco_ids=expand_groups([18112200]))
        f.skills.update_profile(profile);w.c.profile=e.profile
        w.c.npcs.scene='1'*32;f.f.spawn()
        target=f.f.target();x,y,z,layer=w.state['mobs'][target]['physical_position']
        f.f.terrain.pos=(x+150,y,z,layer);f.effect.powers[9]=(0,100)
        raw=request(18103001,982,target,e.actor,direction=pi)
        self.assertIsNone(w.preflight(0x172,raw))
        w.accepted(f.skills.handle_request(0x172,raw) or [])
        self.assertTrue(e.last_result['accepted'],e.last_result)
        hp=w.state['mobs'][target]['hp'][0]
        f.drain(5)
        rows=[v for k,v in f.events if k=='career_driver_parent_phase_committed' and v['flow']==982]
        self.assertEqual([v['ordinal'] for v in rows],list(range(1,6)))
        self.assertGreater(hp,w.state['mobs'][target]['hp'][0])
        self.assertEqual(f.effect.powers[9],(0,100))
        self.assertNotIn((18102001,982),w.casts)

    def test_public_native_weiming_terminal_shadow_applies_original_receiver_statuses(self):
        from math import pi
        from native_career_tick_owner import bind,poll
        from native_changsheng_five_source import _rows
        from native_player_combat_weiming import dispatch
        from static.world_mobs.test_world_mob_runtime import request
        f,w,e=self.public()
        profile=copy.deepcopy(e.profile)
        profile.update(_knack_deco_groups=[18112200],deco_ids=expand_groups([18112200]))
        f.skills.update_profile(profile);w.c.profile=e.profile
        w.c.npcs.scene='1'*32;f.f.spawn();bind(w,e)
        target=f.f.target();mob=w.state['mobs'][target]
        mob['hp']=w.entries[mob['point_id']]['hp']=(2000000,2000000)
        mob['original_definition']=copy.deepcopy(mob['original_definition'])
        mob['original_definition']['attributes']['nMAX_HP']=2000000
        x,y,z,layer=mob['physical_position'];f.f.terrain.pos=(x+150,y,z,layer)
        f.effect.powers[10]=(3,3)
        packets=[]
        def normal(mid,raw):
            pre=w.preflight(mid,raw)
            return pre if pre is not None else w.accepted(f.skills.handle_request(mid,raw) or [])
        def run(seconds):
            for _ in range(round(seconds*10)):
                f.clock.advance(.1)
                packets.extend(w.accepted(f.skills.poll_replies()))
                if f.f.terrain.calls:f.f.terrain.complete()
                packets.extend(poll(e))
        packets.extend(normal(0x172,chongying_request(998,target,e.actor)));run(1.1)
        for flow in range(999,1004):
            raw=request(18104001,flow,target,e.actor,direction=pi)
            packets.extend(dispatch(w.c,0x172,raw,normal))
            self.assertTrue(e.last_result['accepted'],f.events[-9:])
            for _ in range(10):
                run(.1)
                hits=[data for k,data in f.events if k=='career_world_entry_phase_committed' and data['flow']==flow]
                if hits:break
            self.assertEqual([data['reason'] for data in hits],[None],f.events[-10:])
            if flow<1003:
                next_at=max(_rows(e)[18103001].eligible_at,(e.pending or {}).get('next_at',0))
                f.clock.advance(max(0,next_at+.01-f.clock.now))
        before=w.state['mobs'][target]
        self.assertFalse({'1051','1005','1006'}.intersection(before.get('weiming_shadow_control',{})))
        run(1.2)
        after=w.state['mobs'][target];self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(set(after['weiming_shadow_control']),{'1051','1005','1006'})
        self.assertNotIn('weiming_shadow_control',w.state['mobs'][next(a for a in w.state['mobs'] if a!=target)])
        leaf=[int.from_bytes(p[12:16],'big') for p in packets if p[4:8]==bytes.fromhex('0000015f')]
        self.assertEqual([n for n in leaf if 18104101<=n<=18104501],[18104101,18104201,18104301,18104401,18104501])
        self.assertEqual(f.effect.powers[10],(0,3))

    def test_public_daosheng_outside_empowered_range_keeps_yang_and_cooldown(self):
        from math import pi
        from static.world_mobs.test_world_mob_runtime import request
        f,w,e=self.public();w.c.npcs.scene='1'*32;f.f.spawn()
        target=f.f.target();x,y,z,layer=w.state['mobs'][target]['physical_position']
        f.f.terrain.pos=(x+2501,y,z,layer);f.effect.powers[10]=(3,3)
        arm=chongying_request(911,target,e.actor)
        self.assertIsNone(w.preflight(0x172,arm));w.accepted(f.skills.handle_request(0x172,arm))
        f.drain(1.1)
        before=copy.deepcopy(w.cooldowns);saved=w.store.path.read_bytes()
        raw=request(18105001,912,target,e.actor,direction=pi)
        self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw))
        self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_range',spell=18105001,flow=912))
        self.assertFalse(w.casts[18105001,912]['charged'])
        self.assertEqual(f.effect.powers[10],(3,3))
        self.assertIn('chongying_armed',e.state['career_semantics']['0']['statuses'])
        self.assertEqual(w.cooldowns,before)
        self.assertEqual(w.store.path.read_bytes(),saved)

    def test_public_empowered_heguang_outside_range_preserves_charge_and_can_retry(self):
        from math import pi
        from static.world_mobs.test_world_mob_runtime import request
        f,w,e=self.public();w.c.npcs.scene='1'*32;f.f.spawn()
        root=18108001;flow=912;target=f.f.target()
        x,y,z,layer=w.state['mobs'][target]['physical_position']
        f.f.terrain.pos=(x+2001,y,z,layer);f.effect.powers[10]=(3,3)
        arm=chongying_request(911,target,e.actor)
        self.assertIsNone(w.preflight(0x172,arm));w.accepted(f.skills.handle_request(0x172,arm))
        f.drain(1.1)
        cooldowns=dict(w.cooldowns);saved=w.store.path.read_bytes()
        raw=request(root,flow,target,e.actor,direction=pi)
        self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw))
        self.assertEqual(e.last_result,dict(accepted=False,reason='target_out_of_range',spell=root,flow=flow))
        self.assertFalse(w.casts[root,flow]['charged'])
        self.assertEqual(f.effect.powers[10],(3,3))
        self.assertIn('chongying_armed',e.state['career_semantics']['0']['statuses'])
        self.assertEqual(w.cooldowns,cooldowns)
        self.assertEqual(w.store.path.read_bytes(),saved)
        f.f.terrain.pos=(x+2000,y,z,layer);before=w.state['mobs'][target]['hp']
        self.assertIsNone(w.preflight(0x172,raw))
        packets=w.accepted(f.skills.handle_request(0x172,raw))
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(e.last_result['stages'],3)
        packets.extend(f.drain(2))
        slow,=(p for p in packets if p[4:8]==bytes.fromhex('00000161')
               and int.from_bytes(p[12:20],'big')==target and int.from_bytes(p[24:28],'big')==180115)
        self.assertEqual(int.from_bytes(slow[41:45],'big'),2500)
        mob=w.state['mobs'][target]
        self.assertGreater(mob['heguang_slow_until'],f.clock())
        self.assertLess(mob['hp'][0],before[0])
        self.assertAlmostEqual(mob['shangshan_bound_until']-mob['career_control_until'],1.23)
        self.assertGreater(mob['career_control_until'],f.clock())

    def test_public_heguang_requires_a_target_before_charging_and_accepts_same_flow_with_target(self):
        from static.world_mobs.test_world_mob_runtime import request
        root=18108001;flow=917
        for empowered in (False,True):
            with self.subTest(empowered=empowered):
                f,w,e=self.public();w.c.npcs.scene='1'*32;f.f.spawn()
                f.effect.powers[10]=(3,3)
                if empowered:
                    arm=chongying_request(916,0,e.actor)
                    self.assertIsNone(w.preflight(0x172,arm));w.accepted(f.skills.handle_request(0x172,arm))
                    f.drain(1.1)
                    self.assertTrue(e.last_result['accepted'],e.last_result)
                before=copy.deepcopy((e.state,e.generation,w.cooldowns,f.effect.powers))
                saved=w.store.path.read_bytes()
                raw=request(root,flow,0,e.actor,direction=0.)
                self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw))
                self.assertEqual(e.last_result,dict(accepted=False,reason='target_required',spell=root,flow=flow))
                self.assertFalse(w.casts[root,flow]['charged'])
                self.assertEqual((e.state,e.generation,w.cooldowns,f.effect.powers),before)
                self.assertEqual(w.store.path.read_bytes(),saved)
                target=f.f.target();hp=w.state['mobs'][target]['hp']
                raw=request(root,flow,target,e.actor,direction=0.)
                self.assertIsNone(w.preflight(0x172,raw));w.accepted(f.skills.handle_request(0x172,raw))
                self.assertTrue(e.last_result['accepted'],e.last_result)
                self.assertEqual(e.last_result['stages'],3 if empowered else 1)
                self.assertEqual(f.effect.powers[10],(0 if empowered else 3,3))
                f.drain(2.3)
                self.assertLess(w.state['mobs'][target]['hp'][0],hp[0])
                self.doCleanups()

    def test_public_selected_target_death_keeps_unrelated_actual_neighborhood_launches(self):
        f,w,e=self.public();self.prime(f,w,e,18108001);f.route(18102001,913)
        chosen=driver._service(e).active['window'].target
        node=w.state['mobs'][chosen];node['hp']=(0,node['hp'][1]);node['alive']=False
        w.entries[node['point_id']]['hp']=node['hp'];w.entries[node['point_id']]['alive']=False
        others=set(w.state['mobs'])-{chosen};before={a:w.state['mobs'][a]['hp'][0]for a in others}
        self.drain(f,w,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),6)
        self.assertTrue(all(set(v['targets'])<=others for v in events))
        self.assertTrue(any(w.state['mobs'][a]['hp'][0]<before[a]for a in others))
    def test_parent_kill_keeps_committed_heguang_window_and_live_neighborhood(self):
        f,w,e=self.public();self.prime(f,w,e,18108001)
        chosen=driver._service(e).window.target
        node=w.state['mobs'][chosen];node['hp']=(0,node['hp'][1]);node['alive']=False
        w.entries[node['point_id']]['hp']=node['hp'];w.entries[node['point_id']]['alive']=False
        self.assertTrue(driver.can_cast(e));f.route(18102001,929)
        self.assertIsNotNone(driver._service(e).active);self.drain(f,w,e)
        events=[v for k,v in f.events if k=='career_driver_parent_phase_committed']
        self.assertEqual(len(events),6);self.assertTrue(all(chosen not in v['targets']for v in events))
    def test_daosheng_superarmor_resists_local_knockup(self):
        for group in (None,18105200):
            with self.subTest(group=group):
                f,r,e=self.ready(group);r.boss['super_armor']=True;self.prime(f,r,e,18105001)
                f.route(18102001,915);self.drain(f,r,e)
                self.assertFalse(e.controlled(r.boss['actor']))
                self.assertFalse(e._buff(e.state,r.boss['actor'],1004,f.clock()))
                f.clock.advance(1)
                hp=r.boss['hp'][0];f.route(18114001,916)
                self.assertEqual(e.last_result['accepted'],group is not None,e.last_result)
                if group is not None:
                    f.clock.advance(.35);r.accepted(f.skills.poll_replies())
                    f.clock.advance(.35);r.accepted(f.skills.poll_replies())
                    self.assertLess(r.boss['hp'][0],hp)
                self.doCleanups()

if __name__=='__main__':unittest.main()
