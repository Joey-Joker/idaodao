"""24种称号世界公告整批；临时存档、原解码器及真实跨场景socket。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,socket,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'static/mall'),str(ROOT/'static/learning')]
from gift_catalog import load_catalog
from native_items import NormalItem,build_used
from achievement_state import ensure
import wardrobe_title as titles
import title_item_catalog as original
import native_title_notice as notices
import emulate_empty_actor as decoder
from emulate_empty_actor import CPU,OUTPUT
from static import test_phase188_batch as prior
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_career_session_integration import partner_request
from static.learning import test_fashion_youyu_peers as peers
from native_raid_team import RaidTeam,MAX_OUTBOX
STAGE=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase202_title_world_batch_20261205'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(json.loads(json.dumps(v)),ensure_ascii=False,sort_keys=True)


def notice_packets(packets):return [p for p in packets if int.from_bytes(p[4:8],'big')==0x1343]


def expected_notice(entry,name,now):
    import re
    parameters={'1':name,'2':entry['title']['szName']}
    text=re.sub(r'#\(([12])\)#',lambda m:parameters[m[1]],entry['title']['szNoticeStr'])
    raw=text.encode('utf8')+b'\0'
    body=struct.pack('>iiIQI',1,33,2,0,len(raw))+raw+struct.pack('>IBBii',0,0,0,int(now),0)
    return struct.pack('>III',12+len(body),0x1343,0x1343)+body


class BatchRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.baseline=read(STAGE/'baseline.json');cls.entries=cls.baseline['entries']

    def test_all24_original233_catalog_two_new_prior6947_and_22_existing_rules_unchanged(self):
        b=self.baseline;catalog=load_catalog();self.assertEqual((len(catalog['items']),len(catalog['unsupported'])),(6949,902))
        self.assertEqual(catalog['unsupported'],b['before_pending']);self.assertEqual(set(catalog['items'])-b['before_rule_hashes'].keys(),set(b['sources']))
        for key,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(catalog['items'][key]).encode()).hexdigest(),h,key)
        self.assertEqual({k:catalog['items'][k]for k in b['sources']},b['expected_rules'])
        data=original.resources();self.assertEqual(data,read(STAGE/'resource.json'));old=b['previous_title_resource']
        for name,value in old.items():
            self.assertEqual({k:data[name][k]for k in value}if name in('items','titles')else data[name],value)
        raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        for key,e in self.entries.items():
            rec=b['source_records'][key];self.assertEqual(len(rec['row']),233);self.assertEqual(sha256(raw[rec['offset']:rec['offset']+rec['size']]).hexdigest(),rec['sha256'])
            self.assertEqual(e['title'],data['actor_titles'][str(e['title_id'])]['definition']);self.assertEqual(e['title']['enNoticeChannel'],1)
            self.assertFalse(any(e['title'][f]for f in('nExpireTime','nExpireDateArray','nSpell_id','nWear_buff_id','nBehaviorId','strLoginImg')))
        proof=read(STAGE/'wire_evidence.json');dump=Path(proof['dump_path']).read_bytes()
        for e in proof['segments'].values():self.assertEqual(sha256(dump[int(e['start'],16)-0x401000:int(e['end'],16)-0x401000]).hexdigest(),e['sha256'])
        print('PHASE202_ORIGINAL233_24_PRIOR6947_UNCHANGED_NEW2_OLD_DEFECT22')

    def test_all24_original_wrapper_fields_actual_type33_branch_and_world_constructor(self):
        for e in self.entries.values():
            packet=expected_notice(e,'临时领取者',1796011200);text=packet[36:-15].decode('utf8')
            self.assertEqual(notices.build_world_notice(text,server_time=1796011200),packet)
            cpu=CPU(packet[8:]);self.assertEqual(cpu.run(0x3b05e80),(0,len(packet)-8));row=OUTPUT+8
            self.assertEqual((cpu.read(OUTPUT,4),cpu.read(OUTPUT+4,4)),(0x1343,1))
            self.assertEqual((cpu.read(row,4),cpu.read(row+4,4),cpu.read(row+8,8)),(33,2,0))
            raw=text.encode('utf8')+b'\0';self.assertEqual(cpu.bytes(row+0x10,len(raw)),raw);self.assertEqual(cpu.read(row+0x3158,4),1796011200)
            branch=CPU(b'');base=OUTPUT+0x10000;branch.reg.update(rbp=base,rcx=33,r15=0)
            branch.write(base+0xf24,cpu.read(row+4,4),4);branch.write(base+0x4078,cpu.read(row+0x3158,4),4)
            instruction=decoder.instruction;ret=next(decoder.m.MD.disasm(b'\xc3',0,count=1))
            with patch.object(decoder,'instruction',side_effect=lambda va:ret if va in(0x18bd470,0x2ca9500,0x2755e07)else instruction(va)):
                branch.run(0x2755524)
            self.assertEqual((branch.read(base+0xb80+0x88,4),branch.read(base+0xb80+0x8c,4),branch.read(base+0xc34,4)),(1,2,1796011200))
            self.assertTrue(any(c[1]=='0x2cad630'for c in branch.calls));self.assertTrue(any(c[1]=='0x2ca9500'for c in branch.calls))
        for value in('', 'a\0b','x'*3500):
            with self.assertRaises(ValueError):notices.build_world_notice(value,server_time=1)
        for value in(True,2**31,1.5):
            with self.assertRaises(ValueError):notices.build_world_notice('世界公告',server_time=value)
        print('PHASE202_NATIVE_WRAPPER24_TYPE33_WORLD_BRANCH24_CONSTRUCTOR24')


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold
    @classmethod
    def setUpClass(cls):cls.baseline=read(STAGE/'baseline.json');cls.entries=cls.baseline['entries']

    def seed(self,f,m,base,key,flags=0,*,deadline=0,count=1):
        f.mono[0]+=1;f.tick+=1;draft=deepcopy(base);draft.items=[NormalItem(int(key),5,count,7,flags=flags,expire_time=deadline)]
        m.store._commit(draft);m._restore();return draft.items[0]

    def test_all24_four_source_variants_atomic_failure_hot_replay_and_segmented_cold_solo_world(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0
        for key,e in self.entries.items():
            for flags in(0,1):
                for batch in(0,1):
                    self.seed(f,m,base,key,flags);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=())
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase202 save'))as failed:rejected=s.handle_request(0x3e80,raw)
                    self.assertLess(result(rejected),0);self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertFalse(notice_packets(rejected))
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(key,f.case.events[-3:]))
                    self.assertEqual(m.store.state.achievements['titles'],{str(e['title_id']):int(f.wall[0])});self.assertEqual(m.store.state.items,[])
                    self.assertEqual(m.store.state.wallets,before.wallets);self.assertEqual(m.store.state.fashion_owned,before.fashion_owned)
                    self.assertIn(build_used(int(key),1,int(bool(flags)or e['policy']['binding']in(1,2))),packets);self.assertIn(titles.acquired(e['title_id'],state=m.store.state),packets)
                    self.assertEqual(notice_packets(packets),[expected_notice(e,s.role['name'],f.wall[0])])
                    expected=deepcopy(m.store.state);saved=m.store.path.read_bytes();replay=s.handle_request(0x3e80,raw)
                    self.assertEqual(result(replay),0);self.assertFalse(notice_packets(replay));self.assertEqual((m.store.state,m.store.path.read_bytes()),(expected,saved));cases+=1
            if cases%24==0:
                expected=deepcopy(m.store.state);s,m=self.cold(f,s);self.assertEqual(m.store.state,expected);self.assertFalse(notice_packets(s.fashion.initial_titles()));colds+=1
        self.assertEqual((cases,colds),(96,4));s.close();print('PHASE202_SOURCE96_SAVE_FAILURE96_HOT96_COLD4_NO_REBROADCAST')

    def test_all24_wear_clear_cold_no_acquisition_announcement_new_two_all_eight_slots(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];selected=0
        for key,e in self.entries.items():
            draft=deepcopy(base);ensure(draft)['titles'][str(e['title_id'])]=int(f.wall[0]);m.store._commit(draft);m._restore()
            for slot in(range(8)if key in self.baseline['sources']else(0,)):
                slots=[0]*8;slots[slot]=e['title_id'];raw=partner_request(0xc1e,f.actor,struct.pack('>8H',*slots))
                packets=s.handle_request(0xc1e,raw);self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),slots);self.assertFalse(notice_packets(packets));selected+=1
            expected=deepcopy(m.store.state);s,m=self.cold(f,s);self.assertEqual(m.store.state,expected);self.assertFalse(notice_packets(s.fashion.initial_titles()))
            self.assertFalse(notice_packets(s.handle_request(0xc1e,partner_request(0xc1e,f.actor,bytes(16)))))
            self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),[0]*8)
        self.assertEqual(selected,38);s.close();print('PHASE202_WEAR38_COLD24_CLEAR24_NO_WORLD_REPEAT')

    def test_all24_invalid_request_exact_item_expiry_duplicate_and_new_two_level_cooldown(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];gates=0
        for key,e in self.entries.items():
            self.seed(f,m,base,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in(dict(batch=2),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                raw=request(tick=f.tick+gates+1,actor=f.actor,**(dict(indices=(),amounts=())|kw));packets=s.gifts.handle_request(0x3e80,raw)
                if packets is not None:self.assertLess(result(packets),0);self.assertFalse(notice_packets(packets))
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));gates+=1
            self.seed(f,m,base,key,deadline=int(f.wall[0]));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.seed(f,m,base,key);self.assertEqual(result(s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0)
            owned=deepcopy(m.store.state);owned.items=[NormalItem(int(key),51,1,7)];m.store._commit(owned);m._restore();f.mono[0]+=1
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();packets=s.gifts.handle_request(0x3e80,request(tick=f.tick+5000,actor=f.actor,indices=(),amounts=()))
            self.assertLess(result(packets),0);self.assertFalse(notice_packets(packets));self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        for key in self.baseline['sources']:
            self.seed(f,m,base,key);s.gifts.role['level']=0;before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
            self.assertLess(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));s.gifts.role['level']=160
            self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0)
            draft=deepcopy(base);draft.items=[NormalItem(int(key),60,1,7)];draft.gift_ready_at=deepcopy(m.store.state.gift_ready_at);m.store._commit(draft);m._restore();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            f.mono[0]+=.1999;f.tick+=6000;raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
            self.assertLess(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));f.mono[0]+=.000101
            self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0)
        self.assertEqual(gates,96);s.close();print('PHASE202_GATES96_EXACT_EXPIRY24_DUPLICATE24_NEW_LEVEL2_COOLDOWN2')

    def test_notice_none_and_existing_lua_personal_notice_unchanged_and_missing_world_context_rejected(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[]
        for key in('2491543','2491813','88088','3000296'):
            self.seed(f,m,base,key);packets=s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()));self.assertEqual(result(packets),0)
            self.assertFalse(any(struct.unpack_from('>iI',p,16)==(33,2)for p in notice_packets(packets)))
            if key=='3000296':self.assertEqual(len(notice_packets(packets)),1);self.assertEqual(struct.unpack_from('>iI',notice_packets(packets)[0],16),(28,0))
        key=self.baseline['sources'][0];self.seed(f,m,base,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.gifts.title_notice_context=None
        packets=s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()));self.assertLess(result(packets),0);self.assertFalse(notice_packets(packets));self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));s.close()
        print('PHASE202_NONE_AND_PERSONAL_NOTICE_PRESERVED_MISSING_CONTEXT_ATOMIC')


class BatchPeers(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    seed=BatchSessions.seed
    @classmethod
    def setUpClass(cls):cls.baseline=read(STAGE/'baseline.json');cls.entries=cls.baseline['entries']

    def online(self):
        f,s,m=self.fixture();registry=peers.Registry(clock=lambda:f.mono[0],wall_clock=lambda:f.wall[0]);service=peers.Peers(registry)
        server,client=socket.socketpair();self.addCleanup(server.close);self.addCleanup(client.close);s.connection=server
        s.team.detach();s.team=RaidTeam(registry,s,s.gifts.emit);s.team._publish()
        a=peers.Owner(service,peers.A);self.addCleanup(a.close);b=peers.Owner(service,peers.B);self.addCleanup(b.close)
        b.publish(replace(b.current,scope=(peers.B,20005,'another:scene',77),position=(999999,999999,100,0)))
        return f,s,m,registry,a,b

    def test_all24_committed_world_across_maps_instances_and_unrelated_teams_real_owner_sockets(self):
        f,s,m,registry,a,b=self.online();base=deepcopy(m.store.state);base.items=[];base.equipped=[];sent=0
        for key,e in self.entries.items():
            self.seed(f,m,base,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase202 world save')):packets=s.gifts.handle_request(0x3e80,raw)
            self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            for owner in(a,b):self.assertEqual(owner.call(lambda owner=owner:registry.poll(owner.lease)),[])
            packets=s.gifts.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);expected=expected_notice(e,s.role['name'],f.wall[0]);self.assertEqual(notice_packets(packets),[expected])
            self.assertEqual(registry.poll(s.team.lease),[])
            for owner in(a,b):
                queued=owner.call(lambda owner=owner:registry.poll(owner.lease));self.assertEqual(queued,[expected]);owner.call(lambda owner=owner:owner.server.sendall(queued[0]))
                actual=b''
                while len(actual)<len(expected):actual+=owner.client.recv(len(expected)-len(actual))
                self.assertEqual(actual,expected);cpu=CPU(actual[8:]);self.assertEqual(cpu.run(0x3b05e80),(0,len(actual)-8));sent+=1
            self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0)
            for owner in(a,b):self.assertEqual(owner.call(lambda owner=owner:registry.poll(owner.lease)),[])
        self.assertEqual(sent,48);s.close();print('PHASE202_WORLD24_REAL_SOCKET48_SAVE_FAILURE24_HOT_NO_REPEAT24')

    def test_all24_full_queue_unready_departing_closed_exclusions_and_stale_sender_atomicity(self):
        f,s,m,registry,a,b=self.online();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0
        for key,e in self.entries.items():
            self.seed(f,m,base,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
            with registry.lock:registry.peers[b.lease.token].outbox.extend([b'occupied']*MAX_OUTBOX)
            self.assertLess(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(a.call(lambda:registry.poll(a.lease)),[])
            self.assertEqual(len(b.call(lambda:registry.poll(b.lease))),MAX_OUTBOX)
            b.publish(b.current,ready=False);packets=s.gifts.handle_request(0x3e80,raw);self.assertEqual(result(packets),0)
            self.assertEqual(a.call(lambda:registry.poll(a.lease)),[expected_notice(e,s.role['name'],f.wall[0])]);self.assertEqual(b.call(lambda:registry.poll(b.lease)),[]);b.publish(b.current);cases+=1
        key=self.baseline['sources'][0]
        for reason in('departing','closed','stale_sender','sender_unready'):
            self.seed(f,m,base,key);raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            if reason=='departing':
                with registry.lock:registry.peers[b.lease.token].departing=True
                self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual(b.call(lambda:registry.poll(b.lease)),[])
                self.assertEqual(len(a.call(lambda:registry.poll(a.lease))),1)
                with registry.lock:registry.peers[b.lease.token].departing=False
            elif reason=='closed':
                c=peers.Owner(a.service,peers.B+1);self.addCleanup(c.close);c.call(c.server.close)
                self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual(list(registry.peers[c.lease.token].outbox),[])
                for owner in(a,b):self.assertEqual(len(owner.call(lambda owner=owner:registry.poll(owner.lease))),1)
                with registry.lock:
                    registry.peers.pop(c.lease.token);registry.actors.pop(c.actor)
                c.close()
            else:
                with registry.lock:
                    own=registry.peers[s.team.lease.token]
                    if reason=='sender_unready':own.ready=False
                    else:registry.peers.pop(s.team.lease.token)
                packets=s.gifts.handle_request(0x3e80,raw);self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                for owner in(a,b):self.assertEqual(owner.call(lambda owner=owner:registry.poll(owner.lease)),[])
                with registry.lock:registry.peers[s.team.lease.token]=own;own.ready=True
        self.assertEqual(cases,24);s.close();print('PHASE202_FULL_QUEUE24_UNREADY24_DEPARTING_CLOSED_STALE_SENDER_ATOMIC')
