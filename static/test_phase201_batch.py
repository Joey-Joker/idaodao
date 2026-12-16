"""29种非商城称号的整批事务、原协议解码和真实旁观发送。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,sys,unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'static/mall'),str(ROOT/'static/learning')]
from gift_catalog import load_catalog
from native_items import NormalItem,build_used
from achievement_state import ensure
import wardrobe_title as titles
import title_item_catalog as original
import title_actor_protocol as wire
from emulate_empty_actor import CPU,OUTPUT
from static import test_phase188_batch as prior
from static import test_phase194_batch as lifetime
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_career_session_integration import partner_request
from static.learning import test_fashion_youyu_peers as peers

STAGE=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase201_title_actor_batch_20261205'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


class BatchRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline=read(STAGE/'baseline.json');cls.entries=cls.baseline['entries'];cls.catalog=load_catalog()

    def test_all29_original_records_catalog_delta_prior6918_and_notice_semantics(self):
        b=self.baseline;self.assertEqual((len(self.catalog['items']),len(self.catalog['unsupported'])),(6947,902))
        self.assertEqual(self.catalog['unsupported'],b['before_pending'])
        self.assertEqual(set(self.catalog['items'])-b['before_rule_hashes'].keys(),set(b['sources']))
        self.assertEqual({k:self.catalog['items'][k]for k in b['sources']},b['expected_rules'])
        for k,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(json.loads(json.dumps(self.catalog['items'][k]))).encode()).hexdigest(),h,k)
        resource=original.resources();self.assertEqual(resource,read(STAGE/'resource.json'))
        old=b['previous_title_resource']
        for name,value in old.items():
            if name in('items','titles'):self.assertEqual({k:resource[name][k]for k in value},value)
            else:self.assertEqual(resource[name],value)
        raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        for key,record in b['source_records'].items():
            self.assertEqual(len(record['row']),233);self.assertEqual(sha256(raw[record['offset']:record['offset']+record['size']]).hexdigest(),record['sha256'])
            title=self.entries[key]['title'];self.assertEqual(title,resource['actor_titles'][str(title['nTitle_id'])]['definition'])
            self.assertEqual(title['enNoticeChannel'],0);self.assertFalse(title['nSpell_id']or title['nWear_buff_id']or title['nExpireTime'])
        self.assertEqual(sum(bool(e['title']['nBehaviorId'])for e in self.entries.values()),26)
        notice=read(STAGE.parent/'phase201_title_notice_enum_20261205.json');self.assertEqual(notice['notice_channels']['0'],'NOTICE_NONE')
        dump=Path(read(STAGE/'wire_evidence.json')['dump_path']).read_bytes()
        for value in read(STAGE/'wire_evidence.json')['segments'].values():self.assertEqual(sha256(dump[int(value['start'],16)-0x401000:int(value['end'],16)-0x401000]).hexdigest(),value['sha256'])
        print('PHASE201_NEW29_PRIOR6918_ORIGINAL233_29_NOTICE_NONE3')

    def test_all29_every_slot_original_title_and_da3_decoders_native579_with_variable_social(self):
        from actor_detail_protocol import social_fields
        count=0;enters=0
        for entry in self.entries.values():
            for slot in range(8):
                slots=[0]*8;slots[slot]=entry['title_id'];raw=wire.encode(slots,entry['title']['szName'])
                cpu=CPU(raw);code,used=cpu.run(0x3ac15e0)
                self.assertEqual((code,used),(0,len(raw)));self.assertEqual(struct.unpack('<8H',cpu.bytes(OUTPUT+25,16)),tuple(slots))
                self.assertEqual(cpu.bytes(OUTPUT,25).split(bytes(1))[0].decode('utf8'),entry['title']['szName'])
                packet=wire.update(peers.A,raw);cpu=CPU(packet[12:]);code,used=cpu.run(0x3ade570)
                self.assertEqual((code,used),(0,len(packet)-12));self.assertTrue(any(c[1]=='0x3ac15e0'for c in cpu.calls));count+=1
            slots=[entry['title_id']]+[0]*7;raw=wire.encode(slots,entry['title']['szName'])
            for social in(None,social_fields(dict(family_name='测试长帮派',family_word='甲',union_name='测试联盟名称',union_word='乙'))):
                view=peers.view(peers.A,title_info=raw,social=social);packet=view.enter;cpu=CPU(packet[12:]);code,used=cpu.run(0x3ac6c70)
                self.assertEqual((code,used),(0,len(packet)-12));self.assertEqual(struct.unpack('<8H',cpu.bytes(OUTPUT+0x5ca6+25,16)),tuple(slots))
                self.assertEqual(cpu.bytes(OUTPUT+0x5ca6,25).split(bytes(1))[0].decode('utf8'),entry['title']['szName']);enters+=1
        mixed=wire.encode(tuple(e['title_id']for e in list(self.entries.values())[:8]),'风潮之星·总排铜'*8)
        self.assertLessEqual(len(wire.decode(mixed)[0].encode('utf8')),24);self.assertEqual(len(wire.decode(mixed)[1]),8)
        for raw in(struct.pack('>I',0)+bytes(16),struct.pack('>I',26)+b'a'*25+bytes(17),wire.encode([0]*8,'')[:-1]):
            with self.assertRaises((ValueError,AssertionError,struct.error)):wire.decode(raw)
        self.assertEqual((count,enters),(232,58));print('PHASE201_ORIGINAL_TITLE_AND_DA3_232_NATIVE579_58')


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold

    @classmethod
    def setUpClass(cls):cls.baseline=read(STAGE/'baseline.json');cls.entries=cls.baseline['entries']

    def seed(self,f,m,base,key,flags=0,*,deadline=0,count=1):
        f.mono[0]+=1;f.tick+=1;draft=deepcopy(base);draft.items=[NormalItem(int(key),5,count,7,flags=flags,expire_time=deadline)]
        m.store._commit(draft);m._restore();return draft.items[0]

    def test_all29_both_flags_default_single_atomic_failure_retry_hot_replay_and_segmented_cold(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0
        for key,e in self.entries.items():
            for flags in(0,1):
                for batch in(0,1):
                    item=self.seed(f,m,base,key,flags);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=())
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase201 source'))as failed:rejected=s.handle_request(0x3e80,raw)
                    self.assertLess(result(rejected),0);self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0xc1d,0xc1f)for p in rejected))
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(key,f.case.events[-3:]))
                    self.assertEqual(m.store.state.achievements['titles'],{str(e['title_id']):int(f.wall[0])});self.assertEqual(m.store.state.items,[])
                    self.assertEqual(m.store.state.wallets,before.wallets);self.assertEqual(m.store.state.fashion_owned,before.fashion_owned)
                    self.assertIn(build_used(int(key),1,int(bool(flags)or e['policy']['binding']in(1,2))),packets)
                    self.assertIn(titles.acquired(e['title_id'],state=m.store.state),packets)
                    self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x110 for p in packets))
                    expected=deepcopy(m.store.state);saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved));cases+=1
            if cases%20==0 or cases==116:
                expected=deepcopy(m.store.state);s,m=self.cold(f,s);self.assertEqual(m.store.state,expected);colds+=1
        self.assertEqual((cases,colds),(116,6));s.close();print('PHASE201_REAL_ATOMIC116_COLD6')

    def test_all29_eight_wear_slots_clear_save_failure_selection_failures_and_cold_actor_projection(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];cases=0
        for key,e in self.entries.items():
            draft=deepcopy(base);ensure(draft)['titles'][str(e['title_id'])]=int(f.wall[0]);m.store._commit(draft);m._restore()
            for slot in range(8):
                slots=[0]*8;slots[slot]=e['title_id'];raw=partner_request(0xc1e,f.actor,struct.pack('>8H',*slots))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase201 wear'))as failed:self.assertEqual(s.handle_request(0xc1e,raw),[])
                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                packets=s.handle_request(0xc1e,raw);self.assertEqual([int.from_bytes(p[4:8],'big')for p in packets],[0xda3,0xc21])
                self.assertEqual(wire.decode(packets[0][23:])[1],tuple(slots));self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),slots);cases+=1
            expected=deepcopy(m.store.state);s,m=self.cold(f,s);self.assertEqual(m.store.state,expected)
            packets=s.fashion.initial_titles();self.assertEqual([int.from_bytes(p[4:8],'big')for p in packets],[0xda3,0xc1f])
            self.assertEqual(wire.decode(packets[0][23:])[1],tuple(slots))
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for bad in(struct.pack('>8H',e['title_id'],e['title_id'],0,0,0,0,0,0),struct.pack('>8H',1119,0,0,0,0,0,0,0),bytes(15)):
                self.assertEqual(s.handle_request(0xc1e,partner_request(0xc1e,f.actor,bad)),[]);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            cleared=s.handle_request(0xc1e,partner_request(0xc1e,f.actor,bytes(16)));self.assertEqual(wire.decode(cleared[0][23:]),('',(0,)*8))
        self.assertEqual(cases,232);s.close();print('PHASE201_WEAR232_COLD29_CLEAR29')

    def test_all29_source_gates_duplicate_ownership_exact_expiry_and_cooldown(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];checks=0;cooldowns=0
        for key,e in self.entries.items():
            self.seed(f,m,base,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in(dict(batch=2),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                raw=request(tick=f.tick+checks+1,actor=f.actor,**(dict(indices=(),amounts=())|kw));packets=s.gifts.handle_request(0x3e80,raw)
                if packets is not None:self.assertLess(result(packets),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));checks+=1
            self.seed(f,m,base,key,deadline=int(f.wall[0]));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.seed(f,m,base,key);self.assertEqual(result(s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0)
            acquired=deepcopy(m.store.state);acquired.items=[NormalItem(int(key),51,1,7)];m.store._commit(acquired);m._restore();f.mono[0]+=.2
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=f.tick+5000,actor=f.actor,indices=(),amounts=())
            self.assertLess(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            clean=deepcopy(m.store.state);clean.achievements['titles'].clear();m.store._commit(clean);m._restore()
            # 再次成功后的原200毫秒门槛。
            f.tick+=6000;raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0)
            clean=deepcopy(m.store.state);clean.items=[NormalItem(int(key),52,1,7)];clean.achievements['titles'].clear();m.store._commit(clean);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            f.tick+=1;raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());f.mono[0]+=.1999
            self.assertLess(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));f.mono[0]+=.000101
            self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0);cooldowns+=1
        self.assertEqual((checks,cooldowns),(116,29));s.close();print('PHASE201_GATES116_COOLDOWN29_EXPIRY29_DUPLICATE29')

    def test_timed_title_expiry_clears_actor_and_keeps_new_permanent_behavior_in_both_ordinary_and_action_paths(self):
        f,s,m=self.fixture();draft=deepcopy(m.store.state);progress=ensure(draft);timed=next(iter(original.resources()['title_lifetimes']));seconds=original.resources()['title_lifetimes'][timed]
        permanent=list(self.entries.values())[0]['title_id'];progress['titles']={timed:int(f.wall[0])-seconds+1,str(permanent):int(f.wall[0])};progress['selected_titles']=[int(timed),permanent]+[0]*6
        m.store._commit(draft);m._restore();s.fashion.title_expiry_seen=set();f.wall[0]+=1;packets=s.fashion.expire()
        actor=next(p for p in packets if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==19)
        self.assertEqual(wire.decode(actor[23:])[1],(0,permanent,0,0,0,0,0,0));self.assertEqual(s.fashion.expire(),[]);s.close()
        boundary=lifetime.boundary;native_case=boundary.AzhuCase
        def initialized(*args,**kwargs):
            prepare=kwargs['prepare_before_mechanic']
            def setup(x):
                commit=x.store._commit
                with patch.object(x.store,'_commit',side_effect=lambda d:x.r.document_mechanics.initializing_request(commit,d)):prepare(x)
            return native_case(*args,**(kwargs|dict(prepare_before_mechanic=setup)))
        helper=lifetime.BatchActions();self.addCleanup(helper.doCleanups)
        with patch.object(boundary,'AzhuCase',side_effect=initialized):x=helper.case()
        helper.after_deadline(x);helper.queue(x);packets=x.c.poll_azhu_actions();actor=next(p for p in packets if int.from_bytes(p[4:8],'big')==0xda3 and p[22]==19)
        self.assertEqual(wire.decode(actor[23:]),('',(0,)*8));self.assertEqual(len(x.c.fashion.title_expiry_seen),11)
        print('PHASE201_ORDINARY_MIXED_AND_ACTION11_EXPIRY_NATIVE_CLEAR')


class BatchPeers(unittest.TestCase):
    def test_all29_two_owner_socket_enter_switch_clear_stale_frame_and_failed_send_receipts(self):
        entries=read(STAGE/'baseline.json')['entries'];now=[100.];registry=peers.Registry(clock=lambda:now[0]);service=peers.Peers(registry)
        a=peers.Owner(service,peers.A);self.addCleanup(a.close);b=peers.Owner(service,peers.B);self.addCleanup(b.close)
        a.flush();b.flush();delivered=0
        for e in entries.values():
            slots=(e['title_id'],0,0,0,0,0,0,0);info=wire.encode(slots,e['title']['szName']);a.publish(replace(a.current,title_info=info))
            frame,=[f for f in b.frames()if f.kind=='title'];key=frame.subject_key
            with patch('socket.socket.sendall',side_effect=OSError('phase201 send')):
                with self.assertRaises(OSError):b.send(frame)
            self.assertNotEqual(service.shown_titles[b.lease.token].get(key),info);self.assertTrue(b.send(frame));self.assertEqual(service.shown_titles[b.lease.token][key],info)
            self.assertFalse(b.send(frame));self.assertEqual(wire.decode(frame.packet[23:])[1],slots)
            a.publish(replace(a.current,title_info=wire.encode([0]*8,'')));stale,=[f for f in b.frames()if f.kind=='title']
            a.publish(replace(a.current,title_info=info));self.assertFalse(b.send(stale))
            a.publish(replace(a.current,title_info=wire.encode([0]*8,'')));cleared,=[f for f in b.flush()if f.kind=='title'];self.assertEqual(wire.decode(cleared.packet[23:])[1],(0,)*8);delivered+=2
        self.assertEqual(delivered,58);print('PHASE201_REAL_OWNER_TITLE_SEND58_FAILED29_STALE29')

    def test_real_ordinary_owner_publication_reads_persisted_title_state_and_enters_native_snapshot(self):
        from static.learning import test_fashion_youyu_cast as cast
        cast.YouyuCastTests.setUpClass();f=cast.YouyuCastTests();f.setUp();self.addCleanup(f.doCleanups)
        e=next(iter(read(STAGE/'baseline.json')['entries'].values()));owner=f.a;store=owner.speed_owner.store
        def publish():
            draft=deepcopy(store.state);progress=ensure(draft);progress['titles'][str(e['title_id'])]=int(store.wall_clock());progress['selected_titles']=[e['title_id']]+[0]*7
            store._commit(draft);self.assertTrue(owner.tx.publish_current());return f.service._view(owner.lease)
        view=owner.call(publish);self.assertEqual(wire.decode(view.title_info)[1],(e['title_id'],0,0,0,0,0,0,0))
        cpu=CPU(view.enter[12:]);code,used=cpu.run(0x3ac6c70);self.assertEqual((code,used),(0,len(view.enter)-12));self.assertEqual(cpu.read(OUTPUT+0x5ca6+25,2),e['title_id'])
        print('PHASE201_REAL_CAST_OWNER_STORE_TO_VIEW_TO_NATIVE579')
