"""Original basic attacks through real typed172 -> Skills -> runtime -> Store.

No fabricated accepted15F/damage row is fed into the combat code. Captured
original boss/public NPC definitions and the saved native decoder are used.
Positions and clocks are explicit isolated fixture facts, never live reads.
"""
import copy,sys,unittest
from pathlib import Path
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat'),str(CORE/'static/mall')]
from audit_normal_skill_routes import RouteCase,fixture
from career_profiles import load_profiles
from native_dungeon_packets import _cast_layout
from npc_terrain import TerrainBridge
from emulate_empty_actor import CPU,OUTPUT
from static.combat.test_entry_world import WorldEntryTests
from static.world_mobs.test_world_mob_runtime import request as world_request

# Retained native CastGroup/SN evidence, independent of the runtime-selected
# plan. Gaibang's five native phases form three source-proved manual+auto
# input groups. Its zero-damage manual phases still have to be consumed.
SOURCE_BASIC_CASES=(
    (0,18101001,(18101101,18101301,18101401),18105001),
    (1,16105001,(16105101,16105201,16105301),16108001),
    (2,15306001,(15306101,15306201),15303001),
    (3,13118001,(13118101,13118401,13118501),13106001),
    (5,17100001,(17100101,17100201,17100301),17105001),
    (6,11001001,(11001101,11001201,11001301),11003101),
    (7,12112001,(12112101,12112201,12112301),12110001),
    (8,19107001,(19107101,19107201,19107301),19106001),
    (9,20005001,(20005101,20005201,20005301),20007001),
    (10,11115001,(11115101,11115201,11115301),11119001),
    (11,11141018,(11141019,11141020,11141021),11141007),
    (12,11150001,(11150002,11150003,11150004),11150301),
    (13,11160001,(11160002,11160003,11160004),11160201),
)

def decode_visual(packet, *, include_critical=False):
    if int.from_bytes(packet[4:8],'big')!=0x15f:return None
    cpu=CPU(packet[12:]);result=cpu.run(0x3befef0)
    if result!=(0,len(packet)-12):raise AssertionError(('original15F decoder rejected output',result))
    targets,_,_,tags=_cast_layout(packet);actors=[int.from_bytes(packet[16:24],'big'),int.from_bytes(packet[24:32],'big'),*targets]
    hits=[]
    for n in range(cpu.read(OUTPUT+0x219,1)):
        ev=OUTPUT+0x21a+n*0x111
        if cpu.read(ev,1)!=37:continue
        target_index=cpu.read(ev+1,1)
        if target_index>=len(actors):raise AssertionError('invalid native event37 target actor index')
        for k in range(cpu.read(ev+2,1)):
            p=ev+3+k*18
            hit=dict(actor=actors[target_index],power=cpu.read(p,1),
                amount=int.from_bytes(cpu.bytes(p+1,4),'little',signed=True),hp=cpu.read(p+14,4))
            if include_critical:hit['critical']=bool(cpu.read(p+13,1))
            hits.append(hit)
    return dict(skill=int.from_bytes(packet[12:16],'big'),routine=int.from_bytes(packet[35+8*len(targets):37+8*len(targets)],'big'),
        flow=int.from_bytes(packet[33+8*len(targets):35+8*len(targets)],'big'),targets=targets,tags=tags,hits=hits)

def positive_feedback(packets, *, include_critical=False):
    return [(d,h)for p in packets if(d:=decode_visual(p,include_critical=include_critical))
            for h in d['hits']if h['power']==0 and h['amount']>0]

def watch_numbers(owner,scene,actor,map_id):
    geometry=owner.terrain
    bridge=TerrainBridge(clock=owner.clock)
    bridge.player_sample=geometry.player_sample
    bridge.request=geometry.request
    bridge.take=geometry.take
    notices=[]
    bridge.bind(notices.append)
    bridge.activate(scene,actor,map_id)
    owner.terrain=bridge
    return notices

def fallback_rows(notices):
    return [hit for notice in notices if notice['type']=='npc_damage_numbers'
            and notice['payload'].get('when_native_record_missing') for hit in notice['payload']['hits']]

def decoded_number_rows(packets):
    return [dict(target=str(hit['actor']),amount=hit['amount'],
                 current_hp=hit['hp'],critical=hit['critical'])
            for _,hit in positive_feedback(packets,include_critical=True)]

def consume_one(skills,clock,accept,packets,hp):
    """Stop at the actual consumed DEFAULT, intentionally before generic hold.

    Advancing a fixed800ms after every press could hide the lost-input bug.
    """
    before=hp();out=list(packets);issued=[]
    for _ in range(12):
        if hp()<before:return out,issued
        p=skills.entry_skills.pending
        if not p:break
        clock.now=max(clock.now,p['next_at'])+.00001
        raw=skills.poll_replies();issued.extend(raw);out.extend(accept(raw))
    return out,issued

class BasicPrivateRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(130)
    def case(self,career=5):
        c=RouteCase(self.profiles[career]);self.addCleanup(c.close);return c
    def one(self,c,root,flow,expected):
        if root==18101001:
            c.clock.now=max(c.clock.now,c.skills.entry_skills._dafa_repeat_at)
        elif root==16105001:
            c.clock.now=max(c.clock.now,c.skills.entry_skills._yuntai_repeat_at)
        before=c.r.boss['hp'][0];start=c.route(root,flow)
        self.assertTrue(c.skills.entry_skills.last_result['accepted'],c.skills.entry_skills.last_result)
        roots=[decode_visual(p)for p in start if int.from_bytes(p[4:8],'big')==0x15f and int.from_bytes(p[12:16],'big')==root]
        self.assertTrue(roots)
        self.assertTrue(all(not r['hits'] and not(r['routine']&0x100)for r in roots),roots)
        out,issued=consume_one(c.skills,c.clock,c.r.accepted,start,lambda:c.r.boss['hp'][0])
        hits=positive_feedback(out);self.assertEqual(len(hits),1,[(d['skill'],h)for d,h in hits])
        d,h=hits[0];self.assertEqual(d['skill'],expected);self.assertEqual(d['flow'],flow)
        self.assertEqual(h['actor'],c.r.boss['actor']);self.assertTrue(d['routine']&0x100)
        self.assertEqual(before-c.r.boss['hp'][0],h['amount']);self.assertEqual(h['hp'],c.r.boss['hp'][0])
        saved=c.store.path.read_bytes();after=c.r.boss['hp'][0]
        self.assertFalse(positive_feedback(c.r.accepted(issued)))
        self.assertEqual(c.r.boss['hp'][0],after);self.assertEqual(saved,c.store.path.read_bytes())
        return out
    def test_wudu_three_fresh_presses_each_own_child_feedback_no_root_double_damage(self):
        c=self.case()
        for flow,child in enumerate((17100101,17100201,17100301),101):
            self.one(c,17100001,flow,child)
        saved=c.store.path.read_bytes();before=c.r.boss['hp'][0]
        self.assertEqual(c.route(17100001,103),[])
        self.assertEqual(before,c.r.boss['hp'][0]);self.assertEqual(saved,c.store.path.read_bytes())
    def test_next_fresh_press_immediately_after_consumed_default_advances_segment(self):
        c=self.case();self.one(c,17100001,111,17100101)
        pending=c.skills.entry_skills.pending;self.assertIsNotNone(pending)
        self.assertLess(c.clock(),pending['next_at'],'test must stay inside generic fallback hold')
        self.one(c,17100001,112,17100201)
    def test_zhenwu_repeat_respects_group_zero_gcd(self):
        c=self.case(0);entry=c.skills.entry_skills;root=18101001
        started=c.clock()
        self.one(c,root,113,18101101)
        self.assertAlmostEqual(entry._dafa_repeat_at,started+.7)
        c.clock.now=started+.7-.00001
        hp=c.r.boss['hp'][0]
        self.assertFalse(positive_feedback(c.route(root,114)))
        self.assertEqual(entry.last_result['reason'],'offline_action_hold')
        self.assertEqual(c.r.boss['hp'][0],hp)
        c.clock.now=started+.7
        self.one(c,root,115,18101301)
    def test_taibai_yuntai_repeat_respects_group_zero_gcd(self):
        c=self.case(1);entry=c.skills.entry_skills;root=16105001
        for flow,child,gcd in((213,16105101,.6),(214,16105201,.66),(215,16105301,.8)):
            started=c.clock()
            self.one(c,root,flow,child)
            self.assertAlmostEqual(entry._yuntai_repeat_at,started+gcd)
            c.clock.now=started+gcd-.00001
            hp=c.r.boss['hp'][0]
            self.assertFalse(positive_feedback(c.route(root,flow+10)))
            self.assertEqual(entry.last_result['reason'],'offline_action_hold')
            self.assertEqual(c.r.boss['hp'][0],hp)
            c.clock.now=started+gcd
    def test_fresh_flow_cannot_replace_an_issued_but_unconsumed_default(self):
        c=self.case();before=c.r.boss['hp'][0]
        self.assertFalse(positive_feedback(c.route(17100001,115)))
        p=c.skills.entry_skills.pending;c.clock.now=max(c.clock.now,p['next_at'])+.00001
        issued=c.skills.poll_replies();self.assertTrue(issued)
        self.assertFalse(positive_feedback(c.route(17100001,116)))
        self.assertFalse(c.skills.entry_skills.last_result['accepted'])
        self.assertEqual(c.r.boss['hp'][0],before)
        hits=positive_feedback(c.r.accepted(issued));self.assertEqual(len(hits),1)
        self.assertEqual(hits[0][0]['skill'],17100101)
        self.one(c,17100001,117,17100201)
    def test_zhenwu_taibai_shenwei_and_gaibang_use_original_numbered_children(self):
        # Only source-confirmed ordinary roots/stages. Shenwei is two-press
        # Fulong, not its separate five-hit Yunlong skill.
        cases=((0,18101001,(18101101,18101301,18101401)),
               (1,16105001,(16105101,16105201,16105301)),
               (2,15306001,(15306101,15306201)),
               (3,13118001,(13118101,)))
        for career,root,stages in cases:
            with self.subTest(career=career):
                c=self.case(career)
                for flow,child in enumerate(stages,121):self.one(c,root,flow,child)
    def test_tangmen_authored_direct_attack_remains_single_not_invented_combo(self):
        c=self.case(4);root=14119001
        notices=watch_numbers(c.r,c.c.npcs.scene,c.skills.entry_skills.actor,c.c.npcs.map_id)
        for flow in(131,132):
            before=c.r.boss['hp'][0];packets=c.route(root,flow);c.drain();packets=c.outputs[:];c.outputs.clear()
            hits=positive_feedback(packets);self.assertEqual(len(hits),1)
            d,h=hits[0];self.assertEqual(d['skill'],root);self.assertEqual(d['flow'],flow)
            self.assertEqual(before-c.r.boss['hp'][0],h['amount'])
            self.assertEqual(fallback_rows(notices),decoded_number_rows(packets))
            notices.clear()
    def test_unconsumed_phase_cannot_be_replaced_or_replayed_after_cancel_scene_death(self):
        for mode in('cancel','scene','death'):
            with self.subTest(mode=mode):
                c=self.case();before=c.r.boss['hp'][0];start=c.route(17100001,141)
                self.assertFalse(positive_feedback(start));p=c.skills.entry_skills.pending;self.assertIsNotNone(p)
                c.clock.now=max(c.clock.now,p['next_at'])+.00001;issued=c.skills.poll_replies()
                self.assertTrue(issued,'must exercise a real issued but not consumed phase')
                if mode=='cancel':c.skills.entry_skills.cancel('fixture_cancel')
                elif mode=='scene':c.c.scene_ready=False
                else:
                    q=copy.deepcopy(c.store.state);q.powers[0]=(0,q.powers[0][1]);c.store._commit(q)
                packets=c.r.accepted(issued)
                self.assertFalse(positive_feedback(packets));self.assertEqual(before,c.r.boss['hp'][0])
                self.assertFalse(positive_feedback(c.r.accepted(issued)));self.assertEqual(before,c.r.boss['hp'][0])

class BasicPublicRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):WorldEntryTests.setUpClass()
    def test_original_public_npc_hp_has_feedback_on_actual_child_only(self):
        f=WorldEntryTests();f.setUp();self.addCleanup(f.doCleanups)
        notices=watch_numbers(f.w,f.w.scene,f.w.mall.actor,f.w.map_id)
        target=f.f.target();hp=lambda:f.w.state['mobs'][target]['hp'][0]
        before=hp();raw=world_request(17100001,151,target)
        self.assertIsNone(f.w.preflight(0x172,raw))
        start=f.w.accepted(f.skills.handle_request(0x172,raw)or[])
        self.assertTrue(f.skills.entry_skills.last_result['accepted'],f.skills.entry_skills.last_result)
        out,issued=consume_one(f.skills,f.f.clock,f.w.accepted,start,hp)
        hits=positive_feedback(out);self.assertEqual(len(hits),1)
        d,h=hits[0];self.assertEqual(d['skill'],17100101);self.assertEqual(h['actor'],target)
        self.assertEqual(before-hp(),h['amount']);self.assertEqual(h['hp'],hp())
        self.assertTrue(all(not d['hits']for p in out if(d:=decode_visual(p))and d['skill']==17100001))
        after=copy.deepcopy(f.w.state);saved=f.f.store.path.read_bytes()
        self.assertFalse(positive_feedback(f.w.accepted(issued)));self.assertEqual(after,f.w.state)
        self.assertEqual(saved,f.f.store.path.read_bytes())
        self.assertEqual(fallback_rows(notices),decoded_number_rows(out))

class AllSourceBasicRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RuntimeTests.setUpClass();cls.profiles=load_profiles(130)
    case=BasicPrivateRouteTests.case
    one=BasicPrivateRouteTests.one
    def test_all_thirteen_numbered_roots_source_stages_and_wrap_are_real_inputs(self):
        for career,root,stages,_ in SOURCE_BASIC_CASES:
            with self.subTest(career=career,root=root):
                c=self.case(career);meta=c.skills.entry_skills.data['entries'][root]
                notices=watch_numbers(c.r,c.c.npcs.scene,c.skills.entry_skills.actor,c.c.npcs.map_id)
                self.assertTrue(meta.get('basic_attack'),('fusion overrode numbered-basic ownership',career,meta))
                if career==3:
                    self.assertFalse(meta.get('input_mapping_unproved'))
                    self.assertEqual(meta['mode'],'combo')
                    self.assertEqual(meta['stages'],[13118101,13118201,13118401,13118301,13118501])
                    self.assertEqual(meta['input_groups'],[[13118101],[13118201,13118401],[13118301,13118501]])
                else:
                    self.assertEqual(meta['mode'],'combo');self.assertEqual(meta['stages'],list(stages))
                for flow,child in enumerate((*stages,stages[0]),201):
                    with self.subTest(career=career,root=root,flow=flow,child=child):
                        packets=self.one(c,root,flow,child)
                        before=c.r.boss['hp'][0];saved=c.store.path.read_bytes()
                        self.assertEqual(c.route(root,flow),[])
                        self.assertEqual(c.r.boss['hp'][0],before);self.assertEqual(saved,c.store.path.read_bytes())
                        self.assertEqual(fallback_rows(notices),decoded_number_rows(packets))
                        notices.clear()
    def test_all_numbered_roots_expired_continuation_restarts_first_source_segment(self):
        for career,root,stages,_ in SOURCE_BASIC_CASES:
            with self.subTest(career=career,root=root):
                c=self.case(career);self.one(c,root,221,stages[0])
                cursor=c.skills.entry_skills.state['combos'].get(str(root))
                # The clock crosses the actual authorized continuation deadline;
                # no cursor/state is edited and no fake child is submitted.
                c.clock.now=max(c.clock.now,cursor['until']if cursor else c.clock.now+10)+.00001
                self.one(c,root,222,stages[0])
    def test_all_numbered_roots_other_accepted_skill_restarts_first_source_segment(self):
        for career,root,stages,other in SOURCE_BASIC_CASES:
            with self.subTest(career=career,root=root,other=other):
                c=self.case(career);self.one(c,root,231,stages[0])
                out=c.route(other,232)
                # Require actual accepted cast bytes from the real Skills path,
                # so a rejected/missing other spell cannot fake a reset test.
                accepted=[d for p in out if(d:=decode_visual(p))and d['skill']==other and d['routine']&1]
                self.assertTrue(accepted,(career,other,c.events[-5:]))
                self.one(c,root,233,stages[0])
    def test_taibai_third_segment_native_postpone_chant_waits_300ms_before_default_damage(self):
        c=self.case(1);root=16105001
        self.one(c,root,241,16105101);self.one(c,root,242,16105201)
        c.clock.now=max(c.clock.now,c.skills.entry_skills._yuntai_repeat_at)
        before=c.r.boss['hp'][0];start=c.route(root,243)
        self.assertTrue(c.skills.entry_skills.last_result['accepted'],c.skills.entry_skills.last_result)
        self.assertFalse(positive_feedback(start));p=c.skills.entry_skills.pending
        c.clock.now=max(c.clock.now,p['next_at'])+.00001;opened=c.clock.now
        raw=c.skills.poll_replies();out=c.r.accepted(raw)
        visuals=[d for packet in out if(d:=decode_visual(packet))and d['skill']==16105301]
        self.assertEqual(len(visuals),1);self.assertEqual(visuals[0]['routine'],0x21)
        self.assertEqual(p['plan']['stages'][0]['row']['words'][21],2) # original CT_POSTPONE
        self.assertFalse(positive_feedback(out));self.assertEqual(before,c.r.boss['hp'][0])
        self.assertEqual(p['mode'],'default');self.assertAlmostEqual(p['next_at']-opened,.3,places=6)
        c.clock.now=p['next_at']-.00001;self.assertEqual(c.skills.poll_replies(),[])
        c.clock.now=p['next_at']+.00001;raw=c.skills.poll_replies();out=c.r.accepted(raw)
        hits=positive_feedback(out);self.assertEqual(len(hits),1);d,h=hits[0]
        self.assertEqual(d['skill'],16105301);self.assertEqual(d['routine'],0x101)
        self.assertEqual(h['actor'],c.r.boss['actor']);self.assertEqual(h['amount'],before-c.r.boss['hp'][0])
        self.assertEqual(h['hp'],c.r.boss['hp'][0]);self.assertFalse(positive_feedback(c.r.accepted(raw)))
    def test_gaibang_original_manual_auto_groups_are_three_inputs_with_one_damage_each(self):
        # Native reflected m_bAutoCast at+0x40: SN1/2/4 manual, SN3/5 auto.
        # A five-key loop or skipping zero-damage phases is not a substitute
        # for the original three input groups.
        from native_basic_attacks import resources
        observed=resources()['rows'];root=13118001
        groups=((13118101,),(13118201,13118401),(13118301,13118501))
        damage_children=(13118101,13118401,13118501)
        for sid,expected in((13118101,0),(13118201,0),(13118401,1),(13118301,0),(13118501,1)):
            self.assertEqual(bytes.fromhex(observed[sid]['raw_hex'])[0x40],expected)
        c=self.case(3)
        for flow,group,damage_child in zip(range(251,254),groups,damage_children):
            out=self.one(c,root,flow,damage_child);seen=[]
            for packet in out:
                visual=decode_visual(packet)
                if visual and visual['skill']!=root:
                    if not seen or seen[-1]!=visual['skill']:seen.append(visual['skill'])
                    if visual['skill']!=damage_child:self.assertFalse(visual['hits'])
            self.assertEqual(seen,list(group))
            before=c.r.boss['hp'][0];saved=c.store.path.read_bytes()
            self.assertEqual(c.route(root,flow),[])
            self.assertEqual(c.r.boss['hp'][0],before);self.assertEqual(saved,c.store.path.read_bytes())
        self.one(c,root,254,13118101)
    def gaibang_second_manual_issued(self):
        c=self.case(3);root=13118001;self.one(c,root,261,13118101)
        self.assertFalse(positive_feedback(c.route(root,262)))
        p=c.skills.entry_skills.pending;c.clock.now=max(c.clock.now,p['next_at'])+.00001
        raw=c.skills.poll_replies();self.assertEqual([decode_visual(q)['skill']for q in raw],[13118201])
        return c,raw
    def test_gaibang_unconsumed_manual_cannot_open_auto_and_expiry_revokes_followup(self):
        c,manual=self.gaibang_second_manual_issued();before=c.r.boss['hp'][0]
        p=c.skills.entry_skills.pending;c.clock.now=p['next_at']+.00001
        self.assertEqual(c.skills.poll_replies(),[])
        c.clock.now+=10;self.assertEqual(c.skills.poll_replies(),[])
        self.assertIsNone(c.skills.entry_skills.pending)
        self.assertFalse(positive_feedback(c.r.accepted(manual)));self.assertEqual(c.r.boss['hp'][0],before)
        self.one(c,13118001,263,13118101)
    def test_gaibang_unconsumed_auto_cannot_be_replaced_then_cancel_or_replay_never_hits(self):
        for past_hold in(False,True):
            with self.subTest(past_hold=past_hold):
                c,manual=self.gaibang_second_manual_issued();before=c.r.boss['hp'][0]
                self.assertFalse(positive_feedback(c.r.accepted(manual)))
                p=c.skills.entry_skills.pending;c.clock.now=p['next_at']+.00001
                auto=c.skills.poll_replies();self.assertEqual([decode_visual(q)['skill']for q in auto],[13118401])
                self.assertEqual(c.r.boss['hp'][0],before)
                if past_hold:c.clock.now=c.skills.entry_skills.pending['next_at']+.00001
                self.assertFalse(positive_feedback(c.route(13118001,263)))
                self.assertFalse(c.skills.entry_skills.last_result['accepted'],'issued but unconsumed auto cannot be replaced after hold either')
                c.skills.entry_skills.cancel('fixture_cancel_auto')
                self.assertFalse(positive_feedback(c.r.accepted(auto)));self.assertEqual(c.r.boss['hp'][0],before)
                self.one(c,13118001,264,13118101)
                after=c.r.boss['hp'][0];self.assertFalse(positive_feedback(c.r.accepted(auto)))
                self.assertEqual(c.r.boss['hp'][0],after)
    test_tangmen_direct_authored_single_remains_single=BasicPrivateRouteTests.test_tangmen_authored_direct_attack_remains_single_not_invented_combo

if __name__=='__main__':unittest.main()
