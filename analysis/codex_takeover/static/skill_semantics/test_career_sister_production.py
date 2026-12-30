"""Actual Entry/tick/temporary Store/socket, no running client."""
import copy,socket,struct,unittest
from types import SimpleNamespace
from unittest.mock import patch
from static.combat import audit_normal_skill_routes as audit
from native_career_sister_runtime import SisterRuntime
from native_career_tick_owner import prepare,commit
from native_local_server import wire


class ProductionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def ready(self):
        p=copy.deepcopy(self.profiles[11]);p['_description_semantics_enabled']=True
        f=audit.RouteCase(p);self.addCleanup(f.close);e=f.skills.entry_skills;c=f.c
        c.role=dict(actor_id=e.actor,career=11,model='00000002');c.session_nonce='real-sister-production'
        c.dungeon=f.r;c.world_mobs=None;c.npcs.map_id=f.r.context['map_id']
        tx,rx=socket.socketpair();self.addCleanup(tx.close);self.addCleanup(rx.close);rx.settimeout(.05)
        c.connection=tx;c.sister_runtime=SisterRuntime(c,tx,f.emit);c.sister_runtime.scene_loaded(c.npcs.map_id)
        return f,e,c.sister_runtime,tx,rx
    def route(self,f,e,root,flow,*,target=0,point=None):
        data=struct.pack('>4i',point[3],point[0],point[1],-987654)if point else b'';tt=2 if point else 3
        body=struct.pack('>IIHB',root,root,flow,tt)+data+struct.pack('>ffQB',0.,0.,target,0)
        raw=struct.pack('>IIQQI',28+len(body),0x172,0,e.actor,0x172)+body
        pre=f.r.preflight(0x172,raw)
        return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
    def summon(self):
        f,e,r,tx,rx=self.ready()
        with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:initial=self.route(f,e,11141068,711)
        self.assertEqual(saves.call_count,0);self.assertTrue(e.last_result['pending_ground'])
        self.assertFalse(f.r.casts[(11141068,711)]['charged'])
        if initial:
            from native_dungeon_barrier import WALLS,build_map_wall
            key,wall_id=f.r.barrier.active;boss=f.r.boss
            self.assertEqual(key,(f.r.instance,f.r.scene,f.r.context['map_id'],f.r.context['plane_id'],boss['actor'],id(boss)))
            self.assertEqual(wall_id,WALLS[f.r.context['map_id']][1][boss['row']['boss_id']])
            self.assertEqual(initial,[build_map_wall(f.r.context['map_id'],wall_id,True)])
        row=e._career_sister_requests[(11141068,711)];g=row['job']
        f.f.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in g.points])
        with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:out=f.r.accepted(e.poll());self.assertEqual(saves.call_count,1)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        spawn=next(p for p in out if int.from_bytes(p[4:8],'big')==0x58d)
        self.assertFalse(r.service.augment(dict(scope=e.scope))['sister']['exists'])
        self.assertTrue(r.send_owned_response(tx,spawn));self.assertEqual(rx.recv(16384),wire(spawn))
        with patch.object(f.store,'_commit',wraps=f.store._commit)as saves:commit(prepare(e));self.assertEqual(saves.call_count,1)
        self.assertTrue(r.service.augment(dict(scope=e.scope))['sister']['exists'])
        return f,e,r,tx,rx
    def test_real_request_store_transport_then_same_tick_ack_and_no_duplicate_presence(self):
        f,e,r,tx,rx=self.summon();self.assertFalse(r.receipts);self.assertFalse(r.poll())
        self.assertIn('231004',e.state['buffs'][str(e.actor)])
        self.assertFalse(e._career_sister_requests)
    def test_original_summon_finishes_its_stage_with_target_hp_intact(self):
        f,e,r,tx,rx=self.summon();hp=f.r.boss['hp']
        f.clock.advance(.26)
        f.r.accepted(e.poll())
        stages=[row for kind,row in f.events if kind=='career_entry_phase_committed' and row['root']==11141068]
        self.assertEqual([row['reason'] for row in stages],[None])
        self.assertEqual(f.r.boss['hp'],hp)
        self.assertIsNotNone(r.service.ledger()['entity'])
    def test_original_hands_routes_only_to_actual_owned_sister_not_hostile_registry(self):
        f,e,r,tx,rx=self.summon();actor=r.service.ledger()['entity']['actor'];f.clock.advance(.26)
        out=self.route(f,e,11141007,712,target=actor)
        self.assertTrue(e.last_result['accepted'],e.last_result);self.assertTrue(r.service.ledger()['hands'])
        self.assertNotIn(actor,f.r.store.state.travel['instance']['hp']);self.assertTrue(out)
    def test_summon_store_failure_has_no_native_spawn_no_entity_no_cost(self):
        f,e,r,tx,rx=self.ready();self.route(f,e,11141068,713);g=e._career_sister_requests[(11141068,713)]['job']
        f.f.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in g.points])
        before=copy.deepcopy((e.state,e.serial,e.generation,f.effect.powers));disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('sister cast failed')):out=e.poll()
        self.assertFalse(e.last_result['accepted']);self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x58d for p in out))
        self.assertEqual((e.state,e.serial,e.generation,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
        self.assertFalse(r.service.ledger()['pending'])

    def test_unrelated_reply_during_scene_transition_does_not_validate_old_sister_scope(self):
        import native_career_sister_follow as follow

        profile={'_description_semantics_enabled':True}
        entry=SimpleNamespace(profile=profile)
        coordinator=SimpleNamespace(role={'career':11},active=[SimpleNamespace(entry_skills=entry),None,None],
                                    profile=profile,scene_ready=False,npcs=SimpleNamespace(scene='new-scene'))
        connection,peer=socket.socketpair()
        self.addCleanup(connection.close)
        self.addCleanup(peer.close)
        runtime=SisterRuntime(coordinator,connection,lambda *args,**kwargs:None)
        runtime.service=SimpleNamespace(scope=('scope',1,'old-scene',0))
        with patch.object(follow,'driver') as driver:
            self.assertFalse(runtime.send_owned_response(connection,b'unrelated league reply'))
            driver.assert_not_called()
