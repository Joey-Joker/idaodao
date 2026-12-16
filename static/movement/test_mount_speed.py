from pathlib import Path
import copy,json,sys,unittest

CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import static.skill_semantics.test_career_speed_owner as fixture
import native_career_speed_owner as speed
from native_mount_status import speed_source
from fashion_protocol import build_set_wire


class MountSpeedTests(unittest.TestCase):
    setUpClass=classmethod(fixture.CareerSpeedTests.setUpClass.__func__)
    start=fixture.CareerSpeedTests.start
    speed_packets=fixture.CareerSpeedTests.speed_packets

    def case(self,mount=4013001,tack=0):
        f,e,c=self.start(5,1108001,movement=True)
        definitions=json.loads((CORE/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())['fashions']
        ids=[0]*35;owned={}
        for position,tid in((13,mount),(14,tack)):
            if tid:
                row=next(r for r in definitions.values()if r['item_id']==tid and position in r['allowed_set_slots'])
                ids[position]=row['fashion_id'];owned[row['fashion_id']]=0
        state=copy.deepcopy(f.store.state);state.fashion_sets={1:build_set_wire(ids).hex()};state.fashion_active=1;state.fashion_owned=owned
        f.store._commit(state);f.r.mall._restore()
        return f,e,c

    def mount(self,f,e):
        out=f.route(1108001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(self.speed_packets(out))
        chant=f.r.accepted(f.skills.poll_replies());self.assertFalse(self.speed_packets(chant))
        f.clock.advance(1.21);return f.r.accepted(f.skills.poll_replies())

    def test_actual_paid_phase_mount_and_dismount_restore_exact_base(self):
        f,e,c=self.case(tack=4017001);out=self.mount(f,e)
        self.assertEqual([(speed.decode(p)['walk'],speed.decode(p)['back'])for p in self.speed_packets(out)],[(1110,666)])
        self.assertEqual(e.state['status'][speed.KEY]['mount']['speed'],610)
        f.drain();f.clock.advance(1);f.route(1108001,3);out=f.r.accepted(f.skills.poll_replies())
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,f.clock()))
        self.assertEqual([(speed.decode(p)['walk'],speed.decode(p)['back'])for p in self.speed_packets(out)],[(500,300)])
        from native_career_speed_runtime import Unavailable,prepare
        state=e.fresh_state(c['scope']);c['now']=e.clock()
        self.assertNotIsInstance(prepare(f.r,e,state,c,f.store.state),Unavailable)

    def test_different_mounts_use_real_attributes_not_tier_or_name(self):
        for tid,amount in((4013001,600),(4013005,860),(4017508,880),(4017517,950)):
            f,e,c=self.case(tid);state=e.fresh_state(c['scope']);e.add_buff(state,e.actor,11017,0,[],lifetime='scene')
            source=speed_source(e,state,c['scope'],e.clock(),f.store.state)
            self.assertEqual(source['speed'],amount)

    def test_mount_ack_reading_and_default_do_not_force_stale_request_facing(self):
        f,e,c=self.case()
        phases=[f.route(1108001,2),f.r.accepted(f.skills.poll_replies())]
        f.clock.advance(1.21);phases.append(f.r.accepted(f.skills.poll_replies()))
        for packets in phases:
            visuals=[p for p in packets if int.from_bytes(p[4:8],'big')==0x15f]
            self.assertTrue(visuals)
            self.assertTrue(all(p[37]==0 for p in visuals))
        from skill_protocol import build_cast_visual_probe
        attack=build_cast_visual_probe(17101001,e.actor,3,routine=1,caster_direction=.5)
        self.assertEqual(attack[37],1);self.assertEqual(attack[38],36)

    def test_horse_saddle_does_not_add_speed_to_incompatible_dragon(self):
        f,e,c=self.case(4017508,4017001);state=e.fresh_state(c['scope'])
        e.add_buff(state,e.actor,11017,0,[],lifetime='scene')
        source=speed_source(e,state,c['scope'],e.clock(),f.store.state)
        self.assertEqual(source['speed'],880);self.assertEqual(len(source['sources']),1)

    def test_cancelled_reading_and_stale_default_publish_neither_ride_nor_speed(self):
        f,e,c=self.case();f.route(1108001,2);f.r.accepted(f.skills.poll_replies());f.clock.advance(1.21)
        default=f.skills.poll_replies();e.cancel('cancel_reading');disk=f.store.path.read_bytes()
        out=f.r.accepted(default)
        self.assertFalse(self.speed_packets(out));self.assertFalse(e.members(e.state,e.actor,'ID',11017,f.clock()))
        self.assertEqual(disk,f.store.path.read_bytes())


if __name__=='__main__':unittest.main()
