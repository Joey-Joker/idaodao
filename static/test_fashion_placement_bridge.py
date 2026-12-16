"""真实TerrainBridge的角色/场景、原false和缺失事实边界。"""
from pathlib import Path
import copy,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_terrain import TerrainBridge,route_bridge_message,build_hook


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.now=10;self.sent=[];self.actor=281475032260659
        self.terrain=TerrainBridge(clock=lambda:self.now);self.terrain.bind(self.sent.append)
        self.terrain.activate('a'*32,self.actor,10001);self.bridge=self.terrain.enable_fashion_placement()

    def request(self):return self.bridge.request('a'*32,self.actor,10001,20200822,[100,200,400.25])
    def reply(self,**changes):
        q=copy.deepcopy(self.sent[-1]['payload'])
        return dict(q,kind='fashion_placement_result',known=True,cylinder_ok=True,summon_ok=True,**changes)

    def test_actual_original_false_and_query_unknown_remain_distinct(self):
        for fields in(dict(cylinder_ok=False),dict(summon_ok=False),dict(known=False,cylinder_ok=None,summon_ok=None,reason='source unavailable')):
            key=self.request();reply=self.reply();reply.update(fields)
            self.assertTrue(route_bridge_message(self.terrain,dict(type='send',payload=reply)))
            self.assertEqual(self.bridge.take(key),reply);self.assertIsNone(self.bridge.take(key))

    def test_matching_role_map_point_skill_and_boolean_types_required(self):
        self.request();valid=self.reply()
        for fields in(dict(scene='b'*32),dict(actor=str(self.actor+1)),dict(map_id=10002),dict(skill_id=20200823),
                dict(position=[100,201,400.25]),dict(request_id=[]),dict(known=1),dict(cylinder_ok=1),dict(summon_ok=None),
                dict(known=False,cylinder_ok=False,summon_ok=False,reason='missing')):
            self.assertFalse(self.bridge.receive(dict(valid,**fields)),fields)
        self.assertTrue(self.bridge.receive(valid));self.assertFalse(self.bridge.receive(valid))

    def test_expiry_is_unknown_not_original_false(self):
        key=self.request();self.now+=3
        self.assertFalse(self.bridge.receive(self.reply()));result=self.bridge.take(key)
        self.assertFalse(result['known']);self.assertIsNone(result['cylinder_ok']);self.assertIn('timeout',result['reason'])

    def test_old_observation_in_same_scene_is_not_current_placement_permission(self):
        key=self.request();self.assertTrue(self.bridge.receive(self.reply()));self.now+=.5
        result=self.bridge.take(key);self.assertFalse(result['known']);self.assertIn('stale',result['reason'])

    def test_scene_actor_and_sender_changes_invalidate_answers(self):
        for mode in('scene','actor','sender','deactivate'):
            self.setUp();key=self.request();reply=self.reply()
            if mode=='scene':self.terrain.activate('b'*32,self.actor,10001)
            elif mode=='actor':self.terrain.activate('a'*32,self.actor+1,10001)
            elif mode=='sender':self.terrain.bind([].append)
            else:self.terrain.deactivate()
            self.assertFalse(self.bridge.receive(reply));result=self.bridge.take(key)
            self.assertFalse(result['known']);self.assertIsNone(result['summon_ok'])

    def test_unbound_or_wrong_context_never_enqueues(self):
        before=len(self.sent)
        self.assertIsNone(self.bridge.request('b'*32,self.actor,10001,20200822,[1,2,3]));self.assertEqual(len(self.sent),before)
        self.terrain.bind(None);self.assertIsNone(self.request())

    def test_numeric_source_bounds_and_supported_root(self):
        for point in([True,2,3],[float('nan'),2,3],[1,2],[(2**31)-1,2,3]):
            with self.assertRaises(ValueError):self.bridge.request('a'*32,self.actor,10001,20200822,point)
        with self.assertRaises(ValueError):self.bridge.request('a'*32,self.actor,10001,20200823,[1,2,3])
        self.bridge.request('a'*32,self.actor,10001,20200822,[.1,2,3])
        self.assertEqual(self.sent[-1]['payload']['position'][0],0.10000000149011612)

    def test_source_task_limit_and_reclaimed_old_scope(self):
        self.assertTrue(all(self.request()for _ in range(16)));self.assertIsNone(self.request())
        self.terrain.bind(self.sent.append);self.assertIsNotNone(self.request())

    def test_hook_contains_original_reader_and_single_existing_tick_extension(self):
        hook=build_hook();self.assertEqual(hook.count("recv('fashion_placement_query'"),1)
        self.assertIn('__offlineNpcTerrainPlacementContext',hook)
        self.assertNotIn('setInterval',hook[hook.index('// Original two predicates only'):])

    def test_six_self_predicates_require_cylinder_boolean_and_no_summon_answer(self):
        from fashion_spatial_skills import SPECS
        for spell in SPECS:
            key=self.bridge.request('a'*32,self.actor,10001,spell,[100,200,3000])
            reply=self.reply();reply.update(summon_ok=None,sample_sequence=2)
            self.assertFalse(self.bridge.receive(dict(reply,summon_ok=True)))
            self.assertTrue(self.bridge.receive(reply));self.assertEqual(self.bridge.take(key),reply)

    def test_wenxin_ground_position_requires_only_original_cylinder_answer(self):
        from fashion_placement_bridge import WENXIN_GROUND_SKILLS
        from native_fashion_summons import GROUND_SKILLS as fashion_ground

        self.assertTrue(WENXIN_GROUND_SKILLS.isdisjoint(fashion_ground))
        for spell in WENXIN_GROUND_SKILLS:
            for allowed in (False, True):
                key = self.bridge.request('a'*32, self.actor, 10001, spell, [100, 200, 3000])
                reply = dict(self.reply(), summon_ok=None, cylinder_ok=allowed)
                self.assertFalse(self.bridge.receive(dict(reply, summon_ok=True)))
                self.assertTrue(self.bridge.receive(reply))
                self.assertEqual(self.bridge.take(key), reply)

    def test_duet_cylinder_answer_preserves_the_exact_owned_target_and_point(self):
        args=('a'*32,self.actor,10001,20182663,[220,350,3000])
        for target in (None,self.actor,(2<<48)|1):
            with self.assertRaises(ValueError):
                self.bridge.request(*args,target_actor=target)
        target=self.actor+1
        key=self.bridge.request(*args,target_actor=target)
        self.assertEqual(self.sent[-1]['payload']['target_actor'],str(target))
        reply=self.reply(sample_sequence=2);reply['summon_ok']=None
        self.assertFalse(self.bridge.receive(dict(reply,target_actor=str(target+1))))
        self.assertFalse(self.bridge.receive(dict(reply,position=[221,350,3000])))
        self.assertTrue(self.bridge.receive(reply));self.assertEqual(self.bridge.take(key),reply)


if __name__=='__main__':unittest.main()
