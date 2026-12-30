"""Candidate overlay + existing real Entry/Store fixtures; no production writes."""
from pathlib import Path
import copy
import hashlib
import importlib.util
import json
import struct
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode=True
OUT=Path(__file__).resolve().parent
CORE=Path('D:/天涯明月刀/analysis/codex_takeover')
STAGED=OUT/'staged'
sys.path.insert(0,str(CORE))
NAMES=('native_common_skills','native_entry_skills','native_jump_request','native_gameplay',
       'native_entry_runtime','native_entry_world','native_mount_flight')
for name in NAMES:
    spec=importlib.util.spec_from_file_location(name,STAGED/(name+'.py'))
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    if hasattr(module,'HERE'):module.HERE=CORE

from static.movement import test_mount_flight as fixture
import native_common_skills as common
import native_entry_runtime as runtime
import native_mount_flight as flight
import native_career_speed_owner as speed
from skill_protocol import decode_learn_all


class MountCancelTests(unittest.TestCase):
    setUpClass=classmethod(fixture.MountFlightTests.setUpClass.__func__)
    start=fixture.MountFlightTests.start
    case=fixture.MountFlightTests.case
    mount=fixture.MountFlightTests.mount
    launch=fixture.MountFlightTests.launch
    events=fixture.MountFlightTests.events
    speed_packets=fixture.MountFlightTests.speed_packets

    def mounted(self,tid=4013001):
        f,e,c=self.case(tid);self.mount(f,e);f.drain();f.clock.advance(1)
        return f,e,c

    def raw_route(self,f,raw):
        pre=f.r.preflight(0x172,raw)
        return pre if pre is not None else f.r.accepted(f.skills.handle_request(0x172,raw)or[])

    def request33(self,f,flow=10):
        raw=bytearray(fixture.fixture.fixture.audit.fixture.request(1108002,flow,f.r.boss['actor']))
        raw[38]=0;raw[39:39]=b'\x33';struct.pack_into('>I',raw,0,len(raw))
        return bytes(raw)

    def air(self,e,value=True):
        original=e.authority
        def authority(action,proposal):
            result=original(action,proposal)
            if action=='snapshot':result['original_native_is_air']=value
            return result
        e.bind_authority(authority)

    def test_source_flags_are_not_intrinsic_or_learned(self):
        f,e,c=self.mounted()
        row=common.mount_cancel_material()['row']
        self.assertEqual(row['learning_fields']['need_not_learn'],0)
        self.assertFalse(e.data['entries'][1108002].get('intrinsic'))
        self.assertNotIn(1108002,e.profile['skills'])
        self.assertNotIn(1108002,{r.skill_id for r in decode_learn_all(f.skills.learn_packet)[1]})
        self.assertEqual(e.row(1108002)['functions'],row['functions'])

    def test_ground_self33_dismount_finishes_paid_phase_without_damage_or_learning(self):
        f,e,c=self.mounted();hp=copy.deepcopy(f.r.boss['hp']);aggro=f.r.boss.get('aggro')
        out=self.raw_route(f,self.request33(f));self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.handles(1108002));self.assertNotIn('11017',e.state['buffs'][str(e.actor)])
        request=next(v for n,v in reversed(f.events)if n=='skill_cast_request')
        self.assertEqual(request['selected_target_id'],0);self.assertEqual(request['observed_selected_target_id'],f.r.boss['actor'])
        self.assertEqual(request['target_raw'],'33')
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in out))
        phases=f.skills.poll_replies();self.assertTrue(phases)
        paid=f.r.accepted(phases);self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in paid))
        self.assertTrue(any(p['root']==1108002 and p['kind']=='default'and p.get('done')for p in e.issued.values()))
        self.assertEqual(f.r.boss['hp'],hp);self.assertEqual(f.r.boss.get('aggro'),aggro)
        self.assertEqual([(speed.decode(p)['walk'],speed.decode(p)['back'])for p in self.speed_packets(out)],[(500,300)])
        self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x187,0x18d)for p in out+paid))
        again=f.route(1108002,11)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in again))

    def test_unmounted_expired_foreign_and_non_native_sources_are_rejected(self):
        for mode in('missing','expired','foreign','non_native'):
            with self.subTest(mode=mode):
                f,e,c=self.mounted();lease=e.state['buffs'][str(e.actor)]['11017']
                if mode=='missing':del e.state['buffs'][str(e.actor)]['11017']
                elif mode=='expired':lease['until']=f.clock()
                elif mode=='foreign':lease['source']+=1
                else:lease['native']=False
                before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
                self.assertFalse(e.handles(1108002));out=f.route(1108002,10)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
                self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk)

    def test_forged_learned1108002_does_not_bypass_source_or_anchor(self):
        f,e,c=self.mounted();e.profile['skills']=list(e.profile['skills'])+[1108002]
        del e.state['buffs'][str(e.actor)]['11017']
        self.assertFalse(e.handles(1108002))
        e.add_buff(e.state,e.actor,11017,0,[],lifetime='scene')
        e.profile['skills'].remove(1108001);self.assertFalse(e.handles(1108002))

    def test_original_air_without_flight_buff_blocks_and_preserves_mount(self):
        f,e,c=self.mounted();self.air(e);before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
        f.route(1108002,10)
        self.assertFalse(e.last_result['accepted']);self.assertEqual(e.last_result['reason'],'original_NeedsStatusFunc_blocked')
        self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk)

    def test_flight_cancel_orders_end_then_airhorse_then_ride_and_restores_speed(self):
        f,e,c,_,_=self.launch(4017509);f.drain();f.clock.advance(1);self.air(e)
        out=f.route(1108002,12);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(self.events(out),[(1,48)])
        ids=[int.from_bytes(p[-4:],'big')for p in out if int.from_bytes(p[4:8],'big')==0x162]
        self.assertEqual(ids.count(402045),1);self.assertEqual(ids.count(11017),1)
        self.assertLess(ids.index(402045),ids.index(11017))
        event_index=next(i for i,p in enumerate(out)if self.events([p]))
        remove_index=next(i for i,p in enumerate(out)if int.from_bytes(p[4:8],'big')==0x162 and int.from_bytes(p[-4:],'big')==402045)
        self.assertLess(event_index,remove_index)
        self.assertNotIn('mount_flight',e.state['status'])
        self.assertFalse(any(str(b)in e.state['buffs'][str(e.actor)]for b in(11017,402045,*flight.MARKERS)))
        self.assertEqual([(speed.decode(p)['walk'],speed.decode(p)['back'])for p in self.speed_packets(out)],[(500,300)])
        paid=f.r.accepted(f.skills.poll_replies())
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x15f for p in paid))

    def test_original_group_cleanup_and_behavior7001_are_preserved(self):
        f,e,c=self.mounted()
        e.add_buff(e.state,e.actor,11022,0,[],lifetime='scene',group=11017)
        e.add_buff(e.state,e.actor,12080,0,[],lifetime='scene')
        out=f.route(1108002,10);self.assertTrue(e.last_result['accepted'],e.last_result)
        ids=[int.from_bytes(p[-4:],'big')for p in out if int.from_bytes(p[4:8],'big')==0x162]
        self.assertTrue({11017,12080}<=set(ids));self.assertNotIn('11022',e.state['buffs'][str(e.actor)])
        stage=e.pending['plan']['stages'][0]
        self.assertEqual(stage['override'],7001);self.assertEqual(stage['delay'],0)

    def test_writer_failure_preserves_ride_flight_and_speed_state(self):
        f,e,c,_,_=self.launch(4017509);f.drain();f.clock.advance(1)
        before=copy.deepcopy(e.state);store=copy.deepcopy(f.store.state);disk=f.store.path.read_bytes()
        with patch.object(f.store,'_commit',side_effect=OSError('isolated cancel failure'))as writer:
            out=f.route(1108002,12)
        self.assertTrue(writer.called);self.assertFalse(e.last_result['accepted'])
        self.assertEqual(e.state,before);self.assertEqual(f.store.state,store);self.assertEqual(f.store.path.read_bytes(),disk)
        self.assertEqual(self.events(out),[]);self.assertFalse(self.speed_packets(out));self.assertTrue(e.handles(1108002))

    def test_changed_lease_between_plan_and_commit_is_rejected(self):
        f,e,c=self.mounted();original=e.authority;disk=f.store.path.read_bytes()
        def authority(action,proposal):
            if action=='commit':e.state['buffs'][str(e.actor)]['11017']['serial']+=1
            return original(action,proposal)
        e.bind_authority(authority);f.route(1108002,10)
        self.assertFalse(e.last_result['accepted']);self.assertIn('source changed before commit',e.last_result['reason'])
        self.assertEqual(f.store.path.read_bytes(),disk);self.assertIn('11017',e.state['buffs'][str(e.actor)])

    def test_fresh_scene_does_not_reuse_old_mount_lease(self):
        f,e,c=self.mounted();state=e.fresh_state((e.actor,10924,'b'*32,777))
        with self.assertRaisesRegex(ValueError,'not active'):
            common.before_check(e,e.row(1108002),state,dict(c,scope=(e.actor,10924,'b'*32,777)),[])

    def test_invalid_union_cannot_cast_as_selected_boss_attack(self):
        f,e,c=self.mounted();raw=bytearray(fixture.fixture.fixture.audit.fixture.request(1108002,10,f.r.boss['actor']))
        raw[38]=6;before=copy.deepcopy(e.state);disk=f.store.path.read_bytes()
        out=self.raw_route(f,bytes(raw))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x17d for p in out))
        self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk)

    def test_cancelled_paid_phase_is_not_revived_by_observe_only(self):
        f,e,c=self.mounted();f.route(1108002,10);phase=f.skills.poll_replies();self.assertTrue(phase)
        e.cancel('scene_reset');self.assertEqual(f.r.accepted(phase),[])
        self.assertFalse(e.handles(1108002))


if __name__=='__main__':unittest.main(verbosity=2)
