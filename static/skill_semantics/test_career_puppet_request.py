"""Actual point172 -> Entry -> original Store/socket -> placed puppet."""
import copy,struct,unittest
from unittest.mock import patch
from static.skill_semantics.test_career_puppet_runtime import RuntimeTests
from native_skill_target_point import decode
from native_local_server import wire


class PlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):RuntimeTests.setUpClass()
    def ready(self):
        fixture=RuntimeTests();self.addCleanup(fixture.doCleanups)
        return fixture.ready()
    def route(self,f,e,flow=772,*,target_type=2,encoded_z=-999999):
        p=f.f.terrain.point
        data=struct.pack('>4i',p[3],round(p[0]+500),round(p[1]),encoded_z)if target_type==2 else b''
        body=struct.pack('>IIHB',14110001,14110001,flow,target_type)+data+struct.pack('>ffQB',0.,0.,0,0)
        raw=struct.pack('>IIQQI',28+len(body),0x172,0,e.actor,0x172)+body
        pre=f.r.preflight(0x172,raw)
        return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])
    def answer(self,f,e,flow=772):
        row=e._career_puppet_requests[(14110001,flow)];job=row['job']
        f.f.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
    def test_actual_point_awaits_ground_then_single_cast_store_and_transport(self):
        f,e,r,tx,rx,events=self.ready();before=copy.deepcopy(f.effect.powers)
        with patch.object(f.store,'_commit',wraps=f.store._commit)as save:
            self.assertEqual(self.route(f,e),[]);self.assertTrue(e.last_result['pending_ground']);self.assertEqual(save.call_count,0)
            self.answer(f,e);out=f.r.accepted(e.poll());self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(save.call_count,1)
        packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9)
        self.assertTrue(r.send_owned_response(tx,packet));self.assertEqual(rx.recv(4096),wire(packet))
        snap=r.augment(dict(scope=e.scope))['puppet'];self.assertEqual(snap['mode'],'placed');self.assertTrue(snap['arrived'])
        self.assertEqual(snap['position'][0],f.f.terrain.point[0]+500);self.assertEqual(snap['position'][2],1000)
        self.assertEqual(f.effect.powers[9],before[9]);self.assertFalse(e._career_puppet_requests)
    def test_point_cost_store_failure_never_places_or_consumes_and_can_retry(self):
        f,e,r,tx,rx,events=self.ready();self.route(f,e);self.answer(f,e);before=copy.deepcopy((e.state,e.generation,f.effect.powers));disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('placement cast failed')):self.assertTrue(e.poll())
        self.assertEqual((e.state,e.generation,f.effect.powers),before);self.assertEqual(f.store.path.read_bytes(),disk)
        self.assertFalse(r.bridge.pending_outbox())
        # Failed cast is not an accepted replay: the same authenticated point
        # can be quoted afresh without borrowing an old resource proposal.
        self.route(f,e,773);self.answer(f,e,773);self.assertTrue(e.poll());self.assertTrue(e.last_result['accepted'])
    def test_empty_selector_is_not_fabricated_destination(self):
        f,e,r,tx,rx,events=self.ready();self.route(f,e,target_type=3)
        self.assertFalse(e.last_result['accepted']);self.assertIn('targetPosition',e.last_result['reason'])
        self.assertFalse(getattr(e,'_career_puppet_requests',{}))
    def test_layout_signed_xy_and_opaque_encoded_z(self):
        p=decode(dict(target_type=2,target_raw=struct.pack('>4i',3,-500,777,-11).hex()))
        self.assertEqual((p['terrain_layer'],p['x'],p['y'],p['encoded_z']),(3,-500,777,-11));self.assertFalse(p['physical_z_verified'])
    def test_qianji_recast_uses_physical_owned_anchor_and_waits_new_ground(self):
        f,e,r,tx,rx,events=self.ready();self.route(f,e);self.answer(f,e)
        out=f.r.accepted(e.poll());packet=next(p for p in out if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==9)
        r.send_owned_response(tx,packet);rx.recv(4096)
        f.clock.advance(.26);f.r.accepted(f.skills.poll_replies())
        f.route(14122001,774);self.assertTrue(e.last_result['accepted'])
        hp=f.r.boss['hp'];physical=f.f.terrain.point
        f.route(14122001,775);self.assertTrue(e.last_result['accepted'])
        f.clock.advance(.01);f.r.accepted(f.skills.poll_replies());bridge=e._career_motion_bridge
        self.assertEqual(len(bridge.rows),1);job=next(iter(bridge.rows.values()))['pending'].job
        self.assertEqual(job.points[-1]['x'],physical[0]+500)
        f.f.terrain.results[job.ticket]=dict(scene=job.authority.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
        with patch.object(f.store,'_commit',wraps=f.store._commit)as save:out=f.r.accepted(f.skills.poll_replies());self.assertEqual(save.call_count,1)
        self.assertTrue(out);self.assertFalse(bridge.rows);self.assertEqual(f.r.boss['hp'],hp)
        self.assertEqual(f.f.terrain.point,physical)
        self.assertTrue(e.state['status']['career_motion_receipts'])
        record=next(v for k,v in reversed(f.events)if k=='career_description_phase_committed')
        self.assertTrue(record['motion_issued'])
