"""已有付费骑乘阶段与衣柜时效清理共用Store，全部临时角色档。"""
from pathlib import Path
import copy,struct,sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import static.movement.test_mount_speed as fixture
import static.movement.test_mount_flight as flight_tests
import static.skill_semantics.test_career_speed_owner as speed_tests
from native_fashion import Fashion
from native_fashion_mount import prepare
from native_career_speed_owner import KEY,decode
from fashion_protocol import build_set_wire
from role_fashion_projection import project_role_fashion

def op(p):return int.from_bytes(p[4:8],'big')

class TimedMountFashionTests(unittest.TestCase):
    setUpClass=classmethod(fixture.MountSpeedTests.setUpClass.__func__)
    start=fixture.MountSpeedTests.start;case=fixture.MountSpeedTests.case;mount=fixture.MountSpeedTests.mount
    speed_packets=fixture.MountSpeedTests.speed_packets
    launch=flight_tests.MountFlightTests.launch;events=flight_tests.MountFlightTests.events

    def wardrobe(self,f):
        from native_mall import Mall
        items=SimpleNamespace(actor=f.r.mall.actor,save_path=f.store.path.with_name('isolated.json'),
            bag=SimpleNamespace(items={(i.container,i.position):i for i in f.store.state.items},effect_handler=f.effect),
            equipment=f.store.state.equipped,transfers=SimpleNamespace(stack_limits={}))
        mall=Mall(items,'timed-mount',f.emit);f.store=mall.store
        f.c.active[1]=items;f.c.active[2]=mall
        self.now=1000;f.store.wall_clock=lambda:self.now
        return Fashion(mall,dict(actor_id=mall.actor,career=5,level=130),f.emit,
            prepare_effects=lambda draft:prepare(f.c,draft))

    def timed(self,f,*,mount=True,tack=False,deadline=1001):
        state=copy.deepcopy(f.store.state)
        from fashion_protocol import decode_set_wire
        ids=decode_set_wire(bytes.fromhex(state.fashion_sets[1]))['fashion_ids']
        for selected,slot in((mount,13),(tack,14)):
            if selected:state.fashion_owned[ids[slot]]=deadline
        f.store._commit(state);f.r.mall._restore()

    def speeds(self,packets):return [(decode(p)['walk'],decode(p)['back'])for p in self.speed_packets(packets)]

    def test_expired_horse_removes_original_ride_and_restores_speed_in_one_store(self):
        f,e,c=self.case(4013005);fashion=self.wardrobe(f);self.timed(f);self.mount(f,e)
        self.assertEqual(e.state['status'][KEY]['effective'],(1360,816));self.now=1001
        seen=[];writer=f.store._commit
        def commit(state):
            seen.append('11017'in e.state['buffs'][str(e.actor)])
            return writer(state)
        with patch.object(f.store,'_commit',side_effect=commit)as wrapped:packets=fashion.expire()
        self.assertEqual(wrapped.call_count,1);self.assertEqual(seen,[True])
        self.assertNotIn('11017',e.state['buffs'][str(e.actor)])
        self.assertEqual(self.speeds(packets),[(500,300)])
        self.assertTrue(any(op(p)==0x162 and int.from_bytes(p[-4:],'big')==11017 for p in packets))
        self.assertEqual(project_role_fashion(f.store.state,now=self.now)['equipment'][29],0)
        self.assertEqual(fashion.expire(),[])

    def test_expired_tack_only_preserves_horse_and_recomputes_original_speed(self):
        f,e,c=self.case(4013005,4017001);fashion=self.wardrobe(f);self.timed(f,mount=False,tack=True);self.mount(f,e)
        self.assertEqual(e.state['status'][KEY]['effective'],(1370,822));self.now=1001
        packets=fashion.expire();self.assertEqual(self.speeds(packets),[(1360,816)])
        self.assertIn('11017',e.state['buffs'][str(e.actor)])
        self.assertFalse(any(op(p)==0x162 and int.from_bytes(p[-4:],'big')==11017 for p in packets))

    def test_expiry_disk_failure_preserves_live_effects_and_retries_without_partial_cleanup(self):
        f,e,c=self.case(4013005);fashion=self.wardrobe(f);self.timed(f);self.mount(f,e);self.now=1001
        before=copy.deepcopy(e.state);disk=f.store.path.read_bytes();store=copy.deepcopy(f.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):fashion.expire()
        self.assertEqual(e.state,before);self.assertEqual(f.store.state,store)
        self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(fashion.expiry_seen,set())
        self.assertEqual(self.speeds(fashion.expire()),[(500,300)])

    def test_expired_mount_preserves_independent_original_speed_lease(self):
        f,e,c=self.case(4013005);fashion=self.wardrobe(f);self.timed(f);self.mount(f,e)
        c=dict(c,now=e.clock())
        fx,p=speed_tests.CareerSpeedTests.prepare(self,f,e,c,dict(kind='stat_lease',target='self',tag='test',seconds=10,
            modifiers={'speed_multiplier':1.5}))
        speed_tests.CareerSpeedTests.commit(self,f,e,fx,p)
        leases=copy.deepcopy(e.state['status']['career_effect_leases']);self.now=1001
        packets=fashion.expire();self.assertEqual(self.speeds(packets),[(750,450)])
        self.assertEqual(e.state['status']['career_effect_leases'],leases)

    def test_wardrobe_removing_airhorse_clears_flight_event_markers_and_ride(self):
        f,e,c,ack,out=self.launch(4017508);fashion=self.wardrobe(f)
        self.assertIn('mount_flight',e.state['status'])
        packets=fashion.commit(sets={1:build_set_wire().hex()})
        self.assertEqual(self.events(packets),[(1,flight_tests.flight.resources()['catalog']['rows']['4017508']['config'])])
        self.assertNotIn('mount_flight',e.state['status'])
        self.assertNotIn('11017',e.state['buffs'][str(e.actor)])
        self.assertNotIn('402045',e.state['buffs'][str(e.actor)])
        self.assertEqual(self.speeds(packets),[(500,300)])

    def test_missing_actual_speed_baseline_rejects_before_store_or_effects_change(self):
        f,e,c=self.case(4013005);fashion=self.wardrobe(f);self.timed(f);self.mount(f,e);self.now=1001
        disk=f.store.path.read_bytes();before=copy.deepcopy(e.state);f.c.roles.scene_packets=[]
        with self.assertRaisesRegex(ValueError,'baseline'):fashion.expire()
        self.assertEqual(f.store.path.read_bytes(),disk);self.assertEqual(e.state,before)

    def test_expiry_crossing_shared_write_does_not_fail_after_commit_and_next_poll_cleans(self):
        f,e,c=self.case(4013005);fashion=self.wardrobe(f);self.timed(f);self.mount(f,e)
        writer=f.store._commit
        def cross(state):writer(state);self.now=1001
        with patch.object(f.store,'_commit',side_effect=cross):fashion.commit()
        self.assertEqual(self.speeds(fashion.expire()),[(500,300)])

    def test_expiry_during_original_mount_reading_cannot_install_stale_ride(self):
        f,e,c=self.case(4013005);fashion=self.wardrobe(f);self.timed(f)
        f.route(1108001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        f.r.accepted(f.skills.poll_replies());self.now=1001;fashion.expire();f.clock.advance(1.21)
        packets=f.r.accepted(f.skills.poll_replies())
        self.assertNotIn('11017',e.state.get('buffs',{}).get(str(e.actor),{}))
        self.assertEqual(self.speeds(packets),[])

    def test_failed_change_to_airhorse_keeps_buff_instance_allocator(self):
        f,e,c=self.case(4013005);fashion=self.wardrobe(f);self.mount(f,e)
        from role_fashion_projection import _catalog
        row=next(r for r in _catalog()['fashions'].values()if r['item_id']==4017508 and 13 in r['allowed_set_slots'])
        owned=dict(f.store.state.fashion_owned);owned[row['fashion_id']]=0
        ids=[0]*35;ids[13]=row['fashion_id'];before=copy.deepcopy(e.state);serial=e.serial;disk=f.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):fashion.commit(sets={1:build_set_wire(ids).hex()},owned=owned)
        self.assertEqual(e.serial,serial);self.assertEqual(e.state,before);self.assertEqual(f.store.path.read_bytes(),disk)
        packets=fashion.commit(sets={1:build_set_wire(ids).hex()},owned=owned)
        self.assertGreater(e.serial,serial);self.assertTrue(any(op(p)==0x161 for p in packets))

    def test_all_timed_mount_materials_deliver_collect_ride_expire_and_cold_reload(self):
        from timed_fashion_catalog import aliases
        from native_mount_speed_resources import resources
        from native_purchase_store import Offer,PurchaseStore
        from fashion_protocol import decode_set_wire
        rows=[r for r in aliases().values()if r['kind'] in ('mount','tack')];self.assertEqual(len(rows),25)
        originals=resources()['items']
        for row in rows:
            with self.subTest(template=row['template_id']):
                original=originals[str(row['canonical_template'])]
                mount=row['canonical_template']if row['kind']=='mount'else next(int(k)for k,r in originals.items()
                    if 29 in r['positions']and(set(r['categories'])&set(original['categories'])-{20000}))
                tack=row['canonical_template']if row['kind']=='tack'else 0
                f,e,c=self.case(mount,tack);fashion=self.wardrobe(f)
                state=copy.deepcopy(f.store.state);state.wallets=dict(points=1000000,bound_points=1000000,score=1000000)
                ids=list(decode_set_wire(bytes.fromhex(state.fashion_sets[1]))['fashion_ids'])
                position=row['positions'][0];fid=row['fashion_id'];ids[position-16]=0
                state.fashion_sets[1]=build_set_wire(ids).hex();state.fashion_owned.pop(fid)
                f.store._commit(state);f.r.mall._restore()
                f.store.purchase(Offer('timed.mount',row['template_id'],1,'points',1),1,'acquire');f.r.mall._restore()
                source=next(i for i in f.store.state.items if i.template_id==row['template_id'])
                self.assertEqual((source.expire_time,source.expire_duration),(0,row['duration']))
                body=struct.pack('>BBHi',1,2,source.position,0)
                raw=struct.pack('>IIQQI',28+len(body),0x48a,1,e.actor,0x48a)+body
                result=fashion.handle_request(0x48a,raw)
                self.assertEqual(int.from_bytes(result[-1][12:16],'big',signed=True),0)
                deadline=1000+row['duration'];self.assertEqual(f.store.state.fashion_owned[fid],deadline)
                self.assertEqual(f.store.state.wallets['points'],999999)
                ids[position-16]=fid;fashion.commit(sets={1:build_set_wire(ids).hex()})
                self.mount(f,e);self.assertIn('11017',e.state['buffs'][str(e.actor)])
                mount_speed=sum(a['speed']for a in originals[str(mount)]['attributes'])
                total=mount_speed+(sum(a['speed']for a in original['attributes'])if tack else 0)
                self.assertEqual(e.state['status'][KEY]['effective'],(500+total,round((500+total)*.6)))
                self.now=deadline;packets=fashion.expire()
                expected=500 if row['kind']=='mount'else 500+mount_speed
                self.assertEqual(self.speeds(packets),[(expected,round(expected*.6))])
                self.assertEqual('11017'in e.state['buffs'][str(e.actor)],row['kind']=='tack')
                loaded=PurchaseStore(f.store.path,e.actor,f.store.policies,wall_clock=lambda:self.now)
                self.assertEqual(loaded.state.fashion_owned[fid],deadline)
                self.assertEqual(project_role_fashion(loaded.state,now=self.now)['equipment'][position],0)

if __name__=='__main__':unittest.main()
