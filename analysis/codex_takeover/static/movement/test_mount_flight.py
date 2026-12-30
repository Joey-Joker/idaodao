"""真实Entry/Store/Phase链，临时存档；不控制客户端。"""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import static.movement.test_mount_speed as fixture
import native_mount_flight as flight
from common_motion_protocol import build_airhorse_event,_one


class MountFlightTests(unittest.TestCase):
    setUpClass=classmethod(fixture.MountSpeedTests.setUpClass.__func__)
    start=fixture.MountSpeedTests.start;case=fixture.MountSpeedTests.case;mount=fixture.MountSpeedTests.mount
    speed_packets=fixture.MountSpeedTests.speed_packets

    def launch(self,tid):
        f,e,c=self.case(tid);self.mount(f,e);f.drain();f.clock.advance(1)
        ack=f.route(flight.ROOT,10);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertNotIn('mount_flight',e.state['status'])
        packets=f.r.accepted(f.skills.poll_replies())
        self.assertTrue(self.events(packets));return f,e,c,ack,packets

    def events(self,packets):
        out=[]
        for p in packets:
            if int.from_bytes(p[4:8],'big')!=0x15f:continue
            data=p[38:-8];off=0
            for _ in range(p[37]):
                end=_one(data,off)
                if data[off]==68:out.append((data[off+1],struct.unpack_from('>i',data,off+2)[0]))
                off=end
        return out

    def test_all62_catalog_exactly_seven_original_airhorse_descriptions(self):
        data=flight.resources()['catalog'];self.assertEqual(len(data['rows']),62)
        selected={r['id']for r in data['rows'].values()if r['airhorse']}
        self.assertEqual(selected,{4017486,4017487,4017508,4017509,4017519,4017520,4017523})
        for row in data['rows'].values():self.assertEqual(row['airhorse'],'在高空进入战斗状态'in row['explain'])
        self.assertIn('离线',data['binding_policy'])

    def test_original68_exact_bigendian_and_status62_source(self):
        from native_mount_status import source_status_parameters
        self.assertEqual(build_airhorse_event(0,48),b'\x44\x00\x00\x00\x00\x30')
        self.assertEqual(source_status_parameters(402045,flight.buff_definition(402045)),((62,1),))
        for bad in((2,48),(0,0),(0,57)):
            with self.assertRaises(ValueError):build_airhorse_event(*bad)

    def test_seven_mounts_paid_default_starts_native_and_original_R_lands(self):
        for tid,row in flight.resources()['catalog']['rows'].items():
            if not row['airhorse']:continue
            with self.subTest(tid=tid):
                f,e,c,ack,packets=self.launch(int(tid))
                self.assertEqual(self.events(ack),[])
                self.assertEqual(self.events(packets),[(0,row['config'])])
                self.assertEqual(e.state['status']['mount_flight']['template'],int(tid))
                self.assertTrue(e.members(e.state,e.actor,'ID',402045,f.clock()))
                f.drain();f.clock.advance(1);f.route(flight.STOP,11)
                self.assertTrue(e.last_result['accepted'],e.last_result)
                down=f.r.accepted(f.skills.poll_replies())
                self.assertEqual(self.events(down),[(1,row['config'])])
                self.assertNotIn('mount_flight',e.state['status'])
                self.assertFalse(e.members(e.state,e.actor,'ID',402045,f.clock()))
                self.assertTrue(e.members(e.state,e.actor,'ID',11017,f.clock()))

    def test_ordinary_mount_refuses_flight_without_store_mutation(self):
        for tid in(4013001,4017517,4017518,4017522):
            f,e,c=self.case(tid);self.mount(f,e);f.drain();f.clock.advance(1)
            disk=f.store.path.read_bytes();packets=f.route(flight.ROOT,10)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(self.events(packets),[])
            self.assertEqual(f.store.path.read_bytes(),disk)

    def test_repeat_launch_and_airborne_dismount_refused_then_clear_ends_first(self):
        f,e,c,_,_=self.launch(4017509);f.drain();f.clock.advance(1)
        for sid,flow in((flight.ROOT,11),(1108001,12)):
            disk=f.store.path.read_bytes();out=f.route(sid,flow)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(self.events(out),[])
            self.assertEqual(f.store.path.read_bytes(),disk)
        cleared=e.clear();self.assertEqual(self.events(cleared),[(1,48)])
        ids=[int.from_bytes(p[-4:],'big')for p in cleared if int.from_bytes(p[4:8],'big')==0x162]
        self.assertLess(ids.index(402045),ids.index(11017));self.assertIsNone(e.state)
        self.assertEqual(e.clear(),[])

    def test_cancelled_or_failed_default_cannot_start_or_leave_flight_marker(self):
        f,e,c=self.case(4017509);self.mount(f,e);f.drain();f.clock.advance(1)
        f.route(flight.ROOT,10);pending=f.skills.poll_replies();e.cancel('test_cancel')
        out=f.r.accepted(pending);self.assertEqual(self.events(out),[])
        self.assertNotIn('mount_flight',e.state['status'])
        f.clock.advance(1);f.route(flight.ROOT,11);pending=f.skills.poll_replies();before=copy.deepcopy(e.state)
        with patch.object(f.store,'_commit',side_effect=OSError('isolated failure'))as write:
            rejected=f.r.accepted(pending)
        self.assertTrue(write.called);self.assertEqual(self.events(rejected),[])
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in rejected))
        self.assertEqual(e.state,before);self.assertFalse(e.members(e.state,e.actor,'ID',402045,f.clock()))

    def test_combat_dismount_cleanup_orders_native_end_then62_then23(self):
        from native_buff_protocol import build_buff_remove
        f,e,c,_,_=self.launch(4017509);state=copy.deepcopy(e.state)
        old=state['buffs'][str(e.actor)].pop('11017');packets=[build_buff_remove(e.actor,11017,old['serial'])]
        flight.sync_equipment(e,state,c,packets)
        self.assertEqual(self.events(packets[:1]),[(1,48)])
        ids=[int.from_bytes(p[-4:],'big')for p in packets if int.from_bytes(p[4:8],'big')==0x162]
        self.assertLess(ids.index(402045),ids.index(11017))
        self.assertNotIn('mount_flight',state['status'])

    def test_wardrobe_change_same_speed_transaction_revokes_original_controller(self):
        import json,native_career_speed_owner as speed
        from fashion_protocol import build_set_wire
        f,e,c,_,_=self.launch(4017509);draft=copy.deepcopy(f.store.state)
        catalog=json.loads((CORE/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['fashions']
        row=next(r for r in catalog.values()if r['item_id']==4013001 and 13 in r['allowed_set_slots'])
        ids=[0]*35;ids[13]=row['fashion_id'];draft.fashion_sets={1:build_set_wire(ids).hex()}
        draft.fashion_owned[row['fashion_id']]=0
        state=e.fresh_state(c['scope']);c['now']=e.clock()
        proposed=speed.prepare(f.r,e,state,c,store_draft=draft,pursuit=True)
        self.assertEqual(self.events(proposed.packets),[(1,48)])
        self.assertNotIn('mount_flight',proposed.state['status'])
        self.assertNotIn('402045',proposed.state['buffs'][str(e.actor)])
        self.assertIn('mount_flight',e.state['status'])

    def test_three_original_forbidden_maps_reject_before_store(self):
        for map_id in(10030,11600,11601):
            f,e,c=self.case(4017509);self.mount(f,e);f.drain();f.clock.advance(1)
            scope=(e.actor,map_id,c['scope'][2],c['scope'][3]);original=e.authority
            def authority(action,proposal):
                result=original(action,proposal)
                if action=='snapshot':result['scope']=scope
                return result
            e.scope=scope;e.bind_authority(authority)
            disk=f.store.path.read_bytes();out=f.route(flight.ROOT,10)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'original_NeedsStatusFunc_blocked')
            self.assertEqual(self.events(out),[]);self.assertEqual(f.store.path.read_bytes(),disk)

    def test_selected_enemy_projects_to_self_and_wrong_union_fails_real_route(self):
        f,e,c,_,_=self.launch(4017509)
        request=next(v for name,v in reversed(f.events)if name=='skill_cast_request'and v['spell_id']==flight.ROOT)
        self.assertEqual(request['selected_target_id'],0)
        self.assertEqual(request['observed_selected_target_id'],f.r.boss['actor'])
        other,entry,context=self.case(4017509);self.mount(other,entry);other.drain();other.clock.advance(1)
        raw=bytearray(fixture.fixture.audit.fixture.request(flight.ROOT,10,other.r.boss['actor']))
        raw[38]=6;raw=bytes(raw)
        disk=other.store.path.read_bytes();out=other.r.accepted(other.skills.handle_request(0x172,raw)or[])
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
        self.assertEqual(self.events(out),[]);self.assertNotIn('mount_flight',entry.state['status'])
        self.assertEqual(other.store.path.read_bytes(),disk)


if __name__=='__main__':unittest.main()
