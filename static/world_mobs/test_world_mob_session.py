"""Real Coordinator/Skills/public-map flows on temporary role saves only."""
import copy,json,math,random,struct,sys,unittest
from unittest.mock import patch
from pathlib import Path
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static')]
import test_career_session_integration as fixtures
from test_career_session_integration import CANDIDATE,captured,request,op
from static.world_mobs.test_world_mob_runtime import Terrain,Clock,request as cast_request
from career_session import create_career_handlers
from native_dungeon_damage import POLICY
from native_dungeon_damage import skill_metadata
from native_dungeon_packets import _cast_layout
from native_role_store import save_roles
from static.world_mobs.native_world_mob_catalog import catalog
from camp_protocol import decode_camp_info_body

class WorldSessionTests(fixtures.CareerSessionTests):
    def setUp(self):
        self.terrain=Terrain();super().setUp()
    def fresh(self):
        (self.root/'offline_world_mob_rules.json').write_text(json.dumps(dict(version=1,enabled=True,policy=POLICY,spawns='original-fixed-auto')))
        return create_career_handlers(CANDIDATE,lambda *a,**kw:self.events.append((a,kw)),terrain=self.terrain)[0]
    def enter_world(self, *, career=5, level=130):
        scene=catalog().map(10011);p=next(p for p in scene['points'] if p['point_id']==888)
        self.terrain.pos=(p['x']-100,p['y'],1000,0)
        role=dict(self.session.roles.roles[0],career=career,level=level,map_id=10011)
        save_roles(self.root/'offline_roles.json',[role]);self.session=self.fresh();self.login(self.session)
        self.select(self.session,role)
        self.combat_clock() # 首次场景轮询前统一时钟，避免职业 tick 游标随后倒退。
        raw=struct.pack('>IIQQIIII',40,0xd47,1,role['actor_id'],0xd47,10011,0,0)
        initial=self.session.handle_request(0xd47,raw)
        self.session.poll_replies();self.terrain.complete();spawn=self.session.poll_replies()
        return role,initial,spawn
    def combat_clock(self):
        clock=Clock();clock.now=100.
        world=self.session.world_mobs;skills=self.session.active[0]
        world.clock=skills.clock=skills.entry_skills.clock=clock
        world.rng=random.Random(0)
        if skills.wudu_advanced is not None:
            skills.wudu_advanced.clock=clock
        return clock,world,skills.wudu_advanced
    def real_pair(self,world):
        return [next((a,m) for a,m in world.state['mobs'].items() if m['point_id']==str(point)) for point in (888,930)]
    def test_public_map_spawn_after_service_camp_init_and_real_skill_damage(self):
        role,initial,spawn=self.enter_world();world=self.session.world_mobs
        camps=[decode_camp_info_body(p[12:]) for p in initial if op(p)==0x100f]
        self.assertTrue(camps);self.assertEqual(camps[-1].prestige_values[9],-1200)
        self.assertTrue(any(op(p)==0x58d for p in spawn));self.assertTrue(world.visible)
        target=next(a for a,m in world.state['mobs'].items() if m['point_id']=='888')
        spell=17106001;self.assertIn(spell,self.session.active[0].spells)
        clock,_,_=self.combat_clock()
        before=world.state['mobs'][target]['hp'][0]
        raw=cast_request(spell,401,target,actor=role['actor_id'])
        with patch('child_combined_combat.stage_bindings',
                   side_effect=AssertionError('ordinary skill loaded the combined stage table')):
            result=self.session.handle_request(0x172,raw)
        self.assertTrue(any(op(p)==0x15f for p in result))
        self.assertEqual(world.state['mobs'][target]['hp'][0],before)
        from native_gameplay import POSTPONE_MS
        clock.now=100.+POSTPONE_MS[spell]/1000+.001
        result+=self.session.poll_replies()
        clock.now=101.
        result+=self.session.poll_replies()
        self.assertLess(world.state['mobs'][target]['hp'][0],before)
        after=copy.deepcopy(world.state);self.assertEqual(self.session.handle_request(0x172,raw),[])
        self.assertEqual(world.state,after)
    def test_role_reentry_and_private_map_cannot_reuse_old_wild_targets(self):
        role,_,_=self.enter_world();world=self.session.world_mobs;old=set(world.visible)
        self.session.activate(role,self.uid)
        self.assertFalse(world.visible);self.assertFalse(world.active())
        self.assertFalse(self.session.scene_ready)
        self.session.npcs.scene='private-scene';self.session.travel.location['map_id']=10940
        world.store.state.travel['instance']={'id':123} # 内存私图上下文，与地图切换一并建立。
        self.session.scene_ready=True;self.assertEqual(world.scene_loaded(10940),[])
        self.assertFalse(world.active());self.assertFalse(old & world.visible)
    def test_real_coordinator_unselected_delayed_lingshe_hits_two_native_points_once(self):
        role,_,_=self.enter_world();clock,world,w=self.combat_clock();pair=self.real_pair(world)
        x,y,z,_=pair[1][1]['physical_position'];px,py,_,_=self.terrain.pos
        direction=math.atan2(y-py,x-px)
        before={a:m['hp'][0] for a,m in pair}
        raw=cast_request(17106001,501,0,actor=role['actor_id'],direction=direction)
        opening=self.session.handle_request(0x172,raw)
        self.assertTrue(any(op(p)==0x15f for p in opening));self.assertEqual({a:world.state['mobs'][a]['hp'][0] for a in before},before)
        from native_gameplay import POSTPONE_MS
        # 当前 Entry 由首次轮询发出读条，再等待原始 300ms DEFAULT。
        opened=self.session.poll_replies()
        self.assertTrue(any(op(p)==0x15f for p in opened))
        self.assertFalse(any(op(p)==0x15f and 37 in _cast_layout(p)[3] for p in opened))
        clock.now=100.+POSTPONE_MS[17106001]/1000-.001
        early=self.session.poll_replies()
        self.assertFalse(any(op(p)==0x15f and 37 in _cast_layout(p)[3] for p in early))
        self.assertEqual({a:world.state['mobs'][a]['hp'][0] for a in before},before)
        from native_career_primary_batch import quote

        deepcopy=copy.deepcopy
        world_copies=0;caster_builds=[]
        def count_world(value,*args,**kwargs):
            nonlocal world_copies
            if isinstance(value,dict) and 'mobs'in value and value.get('scene')==world.scene:
                world_copies+=1
            return deepcopy(value,*args,**kwargs)

        def observe_quote(*args,**kwargs):
            with (patch.object(copy,'deepcopy',count_world),
                  patch.object(world,'_caster',wraps=world._caster)as caster):
                result=quote(*args,**kwargs)
            caster_builds.append(caster.call_count)
            return result

        clock.now=100.+POSTPONE_MS[17106001]/1000+.001
        with patch('native_career_primary_batch.quote',side_effect=observe_quote):
            out=self.session.poll_replies()
        self.assertEqual(caster_builds,[1])
        self.assertEqual(world_copies,1)
        casts=[p for p in out if op(p)==0x15f and 37 in _cast_layout(p)[3]]
        self.assertEqual(len(casts),1);self.assertEqual(_cast_layout(casts[0])[3].count(37),2)
        self.assertEqual(set(_cast_layout(casts[0])[0]),set(before))
        self.assertTrue(all(world.state['mobs'][a]['hp'][0]<before[a] for a in before))
        # 当前职业群伤保留每目标 CAS 回执及唯一阶段回执。
        receipt='entry:'+world.casts[(17106001,501)]['entry_prefix']+':1:17106001'
        self.assertCountEqual(world.state['receipts'],[receipt,*[f'{receipt}:primary:{a}' for a in before]])
        after=copy.deepcopy(world.state);self.assertEqual(self.session.handle_request(0x172,raw),[]);self.session.poll_replies()
        self.assertEqual(world.state,after)
    def test_real_coordinator_no_target_feique_has_no_early_damage_and_two_landing_hits(self):
        role,_,_=self.enter_world();clock,world,w=self.combat_clock();pair=self.real_pair(world)
        p,q=(m['physical_position'] for _,m in pair)
        self.terrain.pos=((p[0]+q[0])/2,(p[1]+q[1])/2,1000,0)
        effect=self.session.active[1].bag.effect_handler;power=effect.powers[9];before=copy.deepcopy(world.state)
        raw=cast_request(17104001,502,0,actor=role['actor_id'],target_type=0,target_raw=b'\x33')
        out=self.session.handle_request(0x172,raw)
        self.assertEqual(w.last_result['visual_branch'],17104101);self.assertEqual(world.state,before)
        self.assertEqual(len(world.landings),1);self.assertEqual(effect.powers[9],(power[0]-power[1]//2,power[1]))
        self.assertEqual(self.session.handle_request(0x172,raw),[])
        clock.now=100.899;self.session.poll_replies();self.assertEqual(world.state,before)
        clock.now=100.9;out=self.session.poll_replies()
        hit=[p for p in out if op(p)==0x15f and int.from_bytes(p[12:16],'big')==17104301]
        self.assertEqual(len(hit),1);self.assertEqual(_cast_layout(hit[0])[3].count(37),2)
        self.assertEqual(len(world.state['receipts']),1);self.assertEqual(len(world.state['deaths']),2)
        self.assertTrue(all(world.state['mobs'][a]['hp'][0]<before['mobs'][a]['hp'][0] for a,_ in pair))
        after=copy.deepcopy(world.state);self.session.poll_replies();self.assertEqual(world.state,after)
    def test_real_coordinator_owned_buff_clear_cancels_landing_after_natural_expiry_time(self):
        role,_,_=self.enter_world();clock,world,w=self.combat_clock();before=copy.deepcopy(world.state)
        raw=cast_request(17104001,503,0,actor=role['actor_id'],target_type=0,target_raw=b'\x33')
        self.session.handle_request(0x172,raw);self.assertEqual(len(world.landings),1)
        self.session.active[0].clear_wudu_state();clock.now=101.2
        self.session.poll_replies();self.assertFalse(world.landings);self.assertEqual(world.state,before)
    def test_real_coordinator_feique_io_failure_rolls_back_custom0_marker_and_batch(self):
        role,_,_=self.enter_world();clock,world,w=self.combat_clock();before=copy.deepcopy(world.state)
        effect=self.session.active[1].bag.effect_handler;power=effect.powers[9];saved=world.store.path.read_bytes()
        raw=cast_request(17104001,504,0,actor=role['actor_id'],target_type=0,target_raw=b'\x33')
        original=skill_metadata
        # 专用职业桥从伤害模块读取元数据；实际持久化成本触发原子写入。
        with patch('native_dungeon_damage.skill_metadata',side_effect=lambda s,p:dict(original(s,p),mp_cost=1)):
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')) as replace:
                failed=self.session.handle_request(0x172,raw)
                self.assertEqual(replace.call_count,1)
        from skill_support import build_cast_failure
        self.assertEqual(failed,[build_cast_failure(17104001,504)])
        self.assertFalse(w.last_result['accepted']);self.assertTrue(w.last_result['retryable'])
        self.assertEqual(w.last_result['reason'],'disk unavailable')
        self.assertEqual(world.state,before);self.assertEqual(effect.powers[9],power);self.assertFalse(world.landings)
        self.assertNotIn(171041,w._buffs);self.assertNotIn((17104001,504),w._seen)
        self.assertEqual(world.store.path.read_bytes(),saved)
        # The unsent failed entry must not poison either owner's replay guard.
        # A genuine retry can authorize once after storage becomes writable.
        retry=self.session.handle_request(0x172,raw)
        self.assertTrue(any(op(p)==0x15f for p in retry));self.assertEqual(len(world.landings),1)
    def test_real_coordinator_feique_ignores_a_new_spawn_generation_inside_landing_window(self):
        role,_,_=self.enter_world();clock,world,w=self.combat_clock();pair=self.real_pair(world)
        p,q=(m['physical_position'] for _,m in pair)
        self.terrain.pos=((p[0]+q[0])/2,(p[1]+q[1])/2,1000,0)
        raw=cast_request(17104001,505,0,actor=role['actor_id'],target_type=0,target_raw=b'\x33')
        self.session.handle_request(0x172,raw);old,mob=pair[0];point=mob['point_id']
        # Simulate an independent generation replacement while this accepted
        # cast is pending. The shortened deadline is a race-test fixture only;
        # production still reads the original placement's15-second interval.
        mob.update(hp=(0,mob['hp'][1]),alive=False)
        world.entries[point].update(hp=mob['hp'],alive=False,dead_at=100.,respawn_at=100.5)
        clock.now=100.5;self.session.poll_replies();fresh=world.entries[point]['actor']
        self.assertNotEqual(fresh,old);self.assertEqual(world.entries[point]['generation'],2)
        maximum=world.state['mobs'][fresh]['hp']
        clock.now=100.9;self.session.poll_replies()
        self.assertEqual(world.state['mobs'][fresh]['hp'],maximum)
        self.assertLess(world.state['mobs'][pair[1][0]]['hp'][0],pair[1][1]['hp'][1])
        self.assertEqual(len(world.state['receipts']),1)

if __name__=='__main__':unittest.main()
