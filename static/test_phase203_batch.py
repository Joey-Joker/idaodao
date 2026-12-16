"""称号期限、原邮件生日与佩戴属性整批验证；不修改正式存档。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json,struct,sys,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'static/mall'),str(ROOT/'static/learning')]
from gift_catalog import load_catalog
from native_items import NormalItem,build_used,item_wire
from native_item_lifetime import initial_fields,activate
from achievement_state import ensure
from native_purchase_store import Offer,PurchaseError
from skill_protocol import response
import title_item_catalog as original
import wardrobe_title as titles
from static import test_phase188_batch as prior
from static.test_phase194_batch import decode_initial
from static.test_phase202_batch import expected_notice,notice_packets
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result
from static.test_career_session_integration import partner_request
STAGE=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase203_title_consumers_batch_20261205'
read=lambda p:json.loads(Path(p).read_bytes())
canonical=lambda v:json.dumps(json.loads(json.dumps(v)),ensure_ascii=False,sort_keys=True)


class BatchRules(unittest.TestCase):
    def test_all28_original233_catalog_delta_prior6949_and_complete_title_resources(self):
        b=read(STAGE/'baseline.json');catalog=load_catalog();data=original.resources()
        self.assertEqual((len(catalog['items']),len(catalog['unsupported'])),(6977,902))
        self.assertEqual(catalog['unsupported'],b['before_pending'])
        self.assertEqual(set(catalog['items'])-b['before_rule_hashes'].keys(),set(b['sources']))
        self.assertEqual({k:catalog['items'][k]for k in b['sources']},b['expected_rules'])
        for key,h in b['before_rule_hashes'].items():self.assertEqual(sha256(canonical(catalog['items'][key]).encode()).hexdigest(),h,key)
        self.assertEqual(data,read(STAGE/'resource.json'))
        for name,value in b['previous_title_resource'].items():
            self.assertEqual({k:data[name][k]for k in value}if isinstance(value,dict)else data[name],value,name)
        raw=(ROOT/'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').read_bytes()
        self.assertEqual(len(b['sources']),28)
        for key,entry in b['entries'].items():
            rec=b['source_records'][key];self.assertEqual(len(rec['row']),233)
            self.assertEqual(sha256(raw[rec['offset']:rec['offset']+rec['size']]).hexdigest(),rec['sha256'])
            self.assertEqual(entry['title'],data['actor_titles'][str(entry['title_id'])]['definition'])
            self.assertEqual(data['lifetimes'][key],{f:entry['policy'][f]for f in ('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes')})
        self.assertEqual((len(b['wear_sources']),len(b['world_duration_sources']),len(b['calendar_sources'])),(13,4,11))
        self.assertEqual(len(data['title_calendars']),82)
        for key in b['wear_sources']:
            entry=b['entries'][key];self.assertTrue(b['source_records'][key]['row']['bIsInMailBeginExpire'])
            self.assertTrue(entry['title']['bResetTimingOnReobtain'])
            self.assertEqual(data['title_lifetimes'][str(entry['title_id'])],14*86400)
        print('PHASE203_ORIGINAL28_PRIOR6949_CALENDAR82_WEAR13_FIXED4')


class BatchSessions(unittest.TestCase):
    fixture=prior.BatchSessions.fixture
    cold=prior.BatchSessions.cold
    @classmethod
    def setUpClass(cls):cls.baseline=read(STAGE/'baseline.json');cls.entries=cls.baseline['entries']

    def seed(self,f,m,base,key,flags=0,*,count=1,deadline=None):
        f.mono[0]+=1;f.tick+=1;draft=deepcopy(base);expiry,duration=initial_fields(int(key),f.wall[0])
        item=NormalItem(int(key),5,count,7,flags=flags,expire_time=expiry if deadline is None else deadline,expire_duration=duration)
        draft.items=[item];m.store._commit(draft);m._restore();return item

    def test_all28_four_variants_atomic_retry_hot_segmented_cold_and_original_announcements(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;colds=0
        for key,e in self.entries.items():
            for flags in (0,1):
                for batch in (0,1):
                    self.seed(f,m,base,key,flags);raw=request(tick=f.tick,actor=f.actor,batch=batch,indices=(),amounts=())
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase203 source'))as failed:
                        rejected=s.handle_request(0x3e80,raw)
                    self.assertLess(result(rejected),0);self.assertTrue(failed.called)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0xc1d,0xc1f,0x1343)for p in rejected))
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(key,f.case.events[-3:]))
                    self.assertEqual(m.store.state.achievements['titles'],{str(e['title_id']):int(f.wall[0])})
                    self.assertFalse(m.store.state.items);self.assertEqual(m.store.state.wallets,before.wallets)
                    self.assertIn(build_used(int(key),1,int(bool(flags)or e['policy']['binding']in(1,2))),packets)
                    self.assertIn(response(0xc1d,struct.pack('>HI',e['title_id'],int(f.wall[0]))),packets)
                    slots,owned,stamps=decode_initial(next(p for p in packets if int.from_bytes(p[4:8],'big')==0xc1f))
                    self.assertEqual((slots,owned,stamps[e['title_id']]),([0]*8,{e['title_id']},int(f.wall[0])))
                    self.assertEqual(notice_packets(packets),[expected_notice(e,s.role['name'],f.wall[0])]if e['title']['enNoticeChannel']==1 else[])
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();nonce=s.gifts.nonce
                    f.wall[0]+=1;replay=s.handle_request(0x3e80,raw)
                    self.assertEqual(result(replay),0);self.assertFalse(notice_packets(replay))
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));cases+=1
            if cases%16==0 or cases==112:
                before=deepcopy(m.store.state);s,m=self.cold(f,s)
                self.assertEqual((m.store.state.achievements,m.store.state.items,m.store.state.wallets,m.store.state.receipts),
                                 (before.achievements,before.items,before.wallets,before.receipts))
                before=deepcopy(m.store.state)
                current=s.gifts.nonce;s.gifts.nonce=nonce;saved=m.store.path.read_bytes()
                self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));colds+=1
        self.assertEqual((cases,colds),(112,7));s.close()
        print('PHASE203_REAL_SOURCE112_FAILURE112_HOT112_COLD7_WORLD_PRESERVED')

    def test_all28_source_get_birth_exact_deadline_request_gates_and_cooldowns(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];gates=0
        for key,e in self.entries.items():
            start=f.wall[0];duration=e['policy']['expire_duration']
            self.assertEqual(initial_fields(int(key),start),(int(start)+duration,0))
            item=self.seed(f,m,base,key,deadline=0);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            with self.assertRaisesRegex(ValueError,'legacy_get_birth_time_missing'):activate(item,start)
            for offset in (-1,0,1):
                self.seed(f,m,base,key,deadline=int(start)+10);f.wall[0]=start+10+offset
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                packets=s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))
                if offset<0:self.assertEqual(result(packets),0,(key,f.case.events[-3:]))
                else:
                    self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            f.wall[0]=start;self.seed(f,m,base,key);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            for kw in (dict(batch=2),dict(action=7),dict(reward=1),dict(indices=(0,),amounts=(1,))):
                packets=s.gifts.handle_request(0x3e80,request(tick=f.tick+gates+1,actor=f.actor,**(dict(indices=(),amounts=())|kw)))
                if packets is not None:self.assertLess(result(packets),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));gates+=1
            raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0)
            draft=deepcopy(base);expiry,_=initial_fields(int(key),start);draft.items=[NormalItem(int(key),51,1,7,expire_time=expiry)]
            draft.gift_ready_at=deepcopy(m.store.state.gift_ready_at);m.store._commit(draft);m._restore()
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();f.mono[0]+=.1999;f.tick+=7000
            raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());self.assertLess(result(s.gifts.handle_request(0x3e80,raw)),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));f.mono[0]+=.000101
            self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0,(key,f.case.events[-3:]))
        self.assertEqual(gates,112);s.close();print('PHASE203_GET_MISSING28_EXACT84_GATES112_COOLDOWN28')

    def test_all13_mail_sent_clock_claim_failure_exact_deadline_and_cold_no_renewal(self):
        import achievement_mail
        from achievement_catalog import catalog
        from family_drunk_mail_protocol import read_mail
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[]
        aid=next(iter(catalog()['definitions']));cases=0
        for key in self.baseline['wear_sources']:
            sent=int(f.wall[0])-86400;deadline=sent+3*86400
            for offset in (-1,0,1):
                f.wall[0]=deadline+offset;draft=deepcopy(base)
                ensure(draft)['mail'][aid]=dict(sent=sent,read_at=0,claimed=False,taken=0,items=[[int(key),1,1]])
                m.store._commit(draft);m._restore();row=next(r for r in achievement_mail.rows(m.store)if r['achievement']==aid)
                attachment,=row['exact_attachments'];self.assertEqual((attachment.expire_time,attachment.expire_duration),(deadline,0))
                self.assertIn(item_wire(attachment),read_mail(m.actor,s.role['name'],row))
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase203 mail')):
                    with self.assertRaises(OSError):s.family_drunk.mailbox._update(row,int(f.wall[0]),claim=True)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                s.family_drunk.mailbox._update(row,int(f.wall[0]),claim=True);item,=m.store.state.items
                self.assertEqual((item.expire_time,item.expire_duration),(deadline,0))
                if offset<0:self.assertEqual(activate(item,f.wall[0]),item)
                else:
                    with self.assertRaisesRegex(ValueError,'item_expired'):activate(item,f.wall[0])
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.family_drunk.mailbox._update(row,int(f.wall[0]),claim=True)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));cases+=1
            s,m=self.cold(f,s);self.assertTrue(m.store.state.achievements['mail'][aid]['claimed'])
            self.assertTrue(all(i.expire_time==deadline for i in m.store.state.items if i.template_id==int(key)))
        s.close();self.assertEqual(cases,39);print('PHASE203_MAIL39_SENT_CLOCK_FAILURE39_DEADLINE39_COLD13')

    def test_all13_all8_slots_save_failure_fresh_profile_515_combat_cold_and_clear(self):
        from native_dungeon_damage import player_from_profile
        from build_full_attr_cache_probe import build_cache_sync
        values={20251031:(300,100),20251032:(200,50),20251033:(100,30)}
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0
        for key in self.baseline['wear_sources']:
            e=self.entries[key];tid=e['title_id'];buff=e['title']['nWear_buff_id'];rate,mul=values[buff]
            draft=deepcopy(base);ensure(draft)['titles'][str(tid)]=int(f.wall[0])
            m.store._commit(draft);m._restore();s.sync_shenbing_profile(s.compose_live_profile(m.store.state,fashion_now=f.wall[0]))
            baseline=deepcopy(s.profile);basic=player_from_profile(baseline,f.actor)
            for slot in range(8):
                slots=[0]*8;slots[slot]=tid;raw=partner_request(0xc1e,f.actor,struct.pack('>8H',*slots))
                before,saved,profile=deepcopy(m.store.state),m.store.path.read_bytes(),s.profile
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase203 wear'))as failed:
                    self.assertEqual(s.handle_request(0xc1e,raw),[])
                self.assertTrue(failed.called);self.assertIs(s.profile,profile)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                packets=s.handle_request(0xc1e,raw);self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),slots)
                self.assertEqual(s.profile['_title_wear_buffs'],{str(buff):[tid]})
                self.assertEqual((s.profile['fight'][39]-baseline['fight'][39],s.profile['fight'][41]-baseline['fight'][41]),(rate,mul))
                actual=player_from_profile(s.profile,f.actor)
                self.assertAlmostEqual(actual.stats.crit_rate-basic.stats.crit_rate,rate/1000)
                self.assertAlmostEqual(actual.stats.crit_damage-basic.stats.crit_damage,mul/1000)
                self.assertEqual(s.profile,s.compose_live_profile(m.store.state,fashion_now=f.wall[0]))
                self.assertIs(s.active[0].profile,s.profile)
                if slot==0:self.assertIn(build_cache_sync(s.profile['primary_cache'],s.profile['fight']),packets)
                else:self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x515 for p in packets))
                self.assertFalse(notice_packets(packets));cases+=1
            expected=deepcopy(s.profile);s,m=self.cold(f,s);self.assertEqual(s.profile,expected)
            before,saved,profile=deepcopy(m.store.state),m.store.path.read_bytes(),s.profile
            raw=partner_request(0xc1e,f.actor,bytes(16))
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase203 clear')):
                self.assertEqual(s.handle_request(0xc1e,raw),[])
            self.assertIs(s.profile,profile);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            packets=s.handle_request(0xc1e,raw);self.assertFalse(s.profile.get('_title_wear_buffs'))
            self.assertEqual(s.profile['fight'],baseline['fight']);self.assertIn(build_cache_sync(s.profile['primary_cache'],s.profile['fight']),packets)
        s.close();self.assertEqual(cases,104);print('PHASE203_WEAR104_SAVE_FAILURE117_515_COMBAT_COLD13_CLEAR13')

    def test_distinct_buff_ids_once_all_refs_same_buff_partial_removal_and_fresh_no_accumulation(self):
        from native_title_attributes import references
        f,s,m=self.fixture();draft=deepcopy(m.store.state);draft.items=[];draft.equipped=[];progress=ensure(draft)
        entries=[self.entries[k]for k in self.baseline['wear_sources']]
        progress['titles'].update({str(e['title_id']):int(f.wall[0])for e in entries})
        m.store._commit(draft);m._restore();s.sync_shenbing_profile(s.compose_live_profile(m.store.state,fashion_now=f.wall[0]));base=deepcopy(s.profile)
        ids=[e['title_id']for e in entries];paths=[ids[:8],ids[1:8],[ids[2]],[ids[0],ids[1],ids[2]],[ids[0]],[]]
        for chosen in paths:
            slots=chosen+[0]*(8-len(chosen));packets=s.handle_request(0xc1e,partner_request(0xc1e,f.actor,struct.pack('>8H',*slots)))
            self.assertTrue(packets);refs=references(m.store.state,f.wall[0])
            rate=sum({'20251031':300,'20251032':200,'20251033':100}[buff]for buff in refs)
            mul=sum({'20251031':100,'20251032':50,'20251033':30}[buff]for buff in refs)
            self.assertEqual((s.profile['fight'][39]-base['fight'][39],s.profile['fight'][41]-base['fight'][41]),(rate,mul))
            self.assertEqual(s.profile.get('_title_wear_buffs',{}),refs)
            for _ in range(3):self.assertEqual(s.profile,s.compose_live_profile(m.store.state,fashion_now=f.wall[0]))
            if len(chosen)>3:self.assertEqual((rate,mul),(600,180))
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();hooks=s.fashion.title_profile_hooks;s.fashion.title_profile_hooks=None
        self.assertEqual(s.handle_request(0xc1e,partner_request(0xc1e,f.actor,struct.pack('>8H',ids[0],0,0,0,0,0,0,0))),[])
        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));s.fashion.title_profile_hooks=hooks
        s.close();print('PHASE203_DISTINCT_BUFF3_REFERENCE_RETENTION6_FRESH18_MISSING_HOOK_ATOMIC')

    def test_all13_reset_reobtain_preserves_worn_slot_atomic_hot_cold_then_expired_reacquire(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0
        for key in self.baseline['wear_sources']:
            e=self.entries[key];tid=e['title_id'];self.seed(f,m,base,key)
            first=request(tick=f.tick,actor=f.actor,indices=(),amounts=());self.assertEqual(result(s.handle_request(0x3e80,first)),0)
            slots=[tid]+[0]*7;self.assertTrue(s.handle_request(0xc1e,partner_request(0xc1e,f.actor,struct.pack('>8H',*slots))))
            f.wall[0]+=3600;draft=deepcopy(m.store.state);expiry,_=initial_fields(int(key),f.wall[0]);draft.items=[NormalItem(int(key),51,1,7,expire_time=expiry)]
            m.store._commit(draft);m._restore();f.mono[0]+=1;f.tick+=1;raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
            before,saved,profile=deepcopy(m.store.state),m.store.path.read_bytes(),s.profile
            import native_purchase_store as purchase
            replace_file=purchase.os.replace;rejected_saves=[]
            def reject_role_save(source,target):
                if Path(target)==m.store.path:
                    rejected_saves.append(target)
                    raise OSError('phase203 reset')
                return replace_file(source,target)
            with patch('native_purchase_store.os.replace',side_effect=reject_role_save):
                self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertEqual(len(rejected_saves),1)
            self.assertIs(s.profile,profile);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.assertEqual(result(s.handle_request(0x3e80,raw)),0);stamp=int(f.wall[0])
            self.assertEqual(m.store.state.achievements['titles'][str(tid)],stamp);self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),slots)
            f.wall[0]+=1;saved=m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
            self.assertEqual(m.store.path.read_bytes(),saved);self.assertEqual(m.store.state.achievements['titles'][str(tid)],stamp)
            before=deepcopy(m.store.state);nonce=s.gifts.nonce;s,m=self.cold(f,s)
            self.assertEqual((m.store.state.achievements['titles'],m.store.state.achievements['selected_titles'],
                              m.store.state.items,m.store.state.wallets,m.store.state.receipts),
                             (before.achievements['titles'],before.achievements['selected_titles'],
                              before.items,before.wallets,before.receipts))
            self.assertEqual(m.store.state.achievements['titles'][str(tid)],stamp)
            self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),slots)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes();current=s.gifts.nonce;s.gifts.nonce=nonce
            self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            f.wall[0]=stamp+14*86400;s.fashion.expire();self.assertFalse(s.profile.get('_title_wear_buffs'))
            draft=deepcopy(m.store.state);expiry,_=initial_fields(int(key),f.wall[0]);draft.items=[NormalItem(int(key),61,1,7,expire_time=expiry)]
            m.store._commit(draft);m._restore();f.mono[0]+=1;f.tick+=1
            self.assertEqual(result(s.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0)
            self.assertEqual(m.store.state.achievements['titles'][str(tid)],int(f.wall[0]))
            self.assertEqual(titles.selected(m.store.state,now=f.wall[0]),[0]*8);self.assertFalse(s.profile.get('_title_wear_buffs'));cases+=1
        s.close();self.assertEqual(cases,13);print('PHASE203_RESET13_PRESERVE_SLOT_FAILURE_HOT_COLD_EXPIRED_REACQUIRE13')

    def test_partial_same_buff_expiry_retry_keeps_other_reference_then_removes_last_and_old_duplicates_reject(self):
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[]
        a,b=(self.entries[key]['title_id']for key in ('2491759','2491762'));start=int(f.wall[0]);draft=deepcopy(base)
        progress=ensure(draft);progress['titles']={str(a):start-14*86400+1,str(b):start}
        progress['selected_titles']=[a,b]+[0]*6;m.store._commit(draft);m._restore()
        s.sync_shenbing_profile(s.compose_live_profile(m.store.state,fashion_now=f.wall[0]));before_profile=deepcopy(s.profile)
        f.wall[0]+=1;before,saved=deepcopy(m.store.state),m.store.path.read_bytes();seen=set(s.fashion.title_expiry_seen)
        with patch.object(s.fashion,'post_commit',side_effect=OSError('phase203 expiry profile')):
            with self.assertRaisesRegex(OSError,'phase203 expiry profile'):s.fashion.expire()
        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(s.profile,before_profile)
        self.assertEqual(s.fashion.title_expiry_seen,seen);packets=s.fashion.expire()
        self.assertEqual(s.profile['_title_wear_buffs'],{'20251031':[b]});self.assertEqual(s.profile['fight'],before_profile['fight'])
        self.assertIn(response(0xc20,struct.pack('>H',a)),packets);self.assertEqual(s.fashion.expire(),[])
        f.wall[0]=start+14*86400;s.fashion.expire();self.assertFalse(s.profile.get('_title_wear_buffs'))
        for key in ('40103036','2490927','2491543'):
            item=self.seed(f,m,base,key);e=original.resources()['items'][key];draft=deepcopy(m.store.state)
            ensure(draft)['titles'][str(e['title_id'])]=int(f.wall[0]);m.store._commit(draft);m._restore()
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            self.assertLess(result(s.gifts.handle_request(0x3e80,request(tick=f.tick,actor=f.actor,indices=(),amounts=()))),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
        s.close();print('PHASE203_PARTIAL_SAME_BUFF_EXPIRY_PROFILE_RETRY_LAST_REMOVE_OLD_DUPLICATES3')


class BatchActions(unittest.TestCase):
    from static.test_phase194_batch import boundary
    clocked=boundary.FashionExpiryBoundaryTests.clocked
    queue=boundary.FashionExpiryBoundaryTests.queue
    after_deadline=boundary.FashionExpiryBoundaryTests.after_deadline
    relayed=boundary.FashionExpiryBoundaryTests.relayed

    def case(self,chosen):
        boundary=self.boundary;native_case=boundary.AzhuCase
        entries=read(STAGE/'baseline.json')['entries']
        def initialized(*args,**kw):
            prepare=kw['prepare_before_mechanic']
            def setup(x):
                commit=x.store._commit
                with patch.object(x.store,'_commit',side_effect=lambda draft:x.r.document_mechanics.initializing_request(commit,draft)):
                    prepare(x);draft=deepcopy(x.store.state);progress=ensure(draft)
                    progress['titles']={str(entries[key]['title_id']):int(x.deadline)-14*86400 for key in chosen}
                    progress['selected_titles']=[entries[key]['title_id']for key in chosen]+[0]*(8-len(chosen))
                    draft.fashion_owned={key:0 for key in draft.fashion_owned}
                    x.r._commit(draft);x.c.active[2]._restore()
                    x.c.sync_shenbing_profile(x.c.compose_live_profile(x.store.state,fashion_now=x.wall()))
                    x.title_stamps={(int(key),stamp)for key,stamp in progress['titles'].items()}
            return native_case(*args,**(kw|dict(prepare_before_mechanic=setup)))
        with patch.object(boundary,'AzhuCase',side_effect=initialized):
            return boundary.FashionExpiryBoundaryTests.case(self,book=False)

    def test_all13_title_only_original_action_receipts_revoke_profile_515_once_keep_history(self):
        keys=read(STAGE/'baseline.json')['wear_sources'];cases=0
        for chosen in (keys[:8],keys[8:]):
            x=self.case(chosen);self.assertTrue(x.c.profile.get('_title_wear_buffs'))
            old=self.queue(x);self.after_deadline(x);x.c.poll_azhu_actions()
            self.assertFalse(old.completed[1].action.fashion_expiries);self.assertTrue(x.c.profile.get('_title_wear_buffs'))
            row=self.queue(x)
            before,saved=deepcopy(x.store.state),x.store.path.read_bytes();revision=x.entry._row_profile_revision
            expire=self.boundary.expiry.expire
            def audit_expire(fashion,action):
                state,snapshot=deepcopy(x.store.state),x.store.path.read_bytes()
                value=expire(fashion,action)
                self.assertEqual((x.store.state,x.store.path.read_bytes()),(state,snapshot))
                return value
            with self.relayed(x)as records,patch.object(self.boundary.expiry,'expire',side_effect=audit_expire)as called:
                packets=x.c.poll_azhu_actions()
            self.assertEqual(called.call_count,1)
            self.assertEqual(len(records),1);receipt,relay,following=records[0]
            self.assertFalse(receipt.committed);self.assertIsNone(receipt.effects.stage)
            self.assertIsNotNone(receipt.profile_install);self.assertIs(receipt.profile,x.c.profile)
            self.assertFalse(x.c.profile.get('_title_wear_buffs'));self.assertIs(x.entry.profile,x.c.profile)
            self.assertEqual(x.entry._row_profile_revision,revision+1)
            self.assertIs(receipt.after,receipt.action.before.before_store)
            self.assertEqual((x.store.state.achievements['titles'],x.store.state.achievements['selected_titles']),
                             (before.achievements['titles'],before.achievements['selected_titles']))
            self.assertEqual(receipt.prepared.titles,frozenset(x.title_stamps))
            self.assertEqual({struct.unpack_from('>H',p,12)[0]for p in packets if int.from_bytes(p[4:8],'big')==0xc20},{tid for tid,_ in x.title_stamps})
            self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x515 for p in packets))
            self.assertIs(following.read.before_store,receipt.after);self.assertEqual(relay.outcome,'entry-only')
            revision=x.entry._row_profile_revision;seen=set(x.c.fashion.title_expiry_seen)
            again=self.queue(x);packets=x.c.poll_azhu_actions()
            self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0xc20,0xc1f,0x515)for p in packets))
            self.assertEqual(x.entry._row_profile_revision,revision)
            self.assertEqual(x.c.fashion.title_expiry_seen,seen)
            self.assertFalse(again.completed[1].action.fashion_expiries);cases+=len(chosen)
        self.assertEqual(cases,13);print('PHASE203_ACTION_TITLE_ONLY13_OLD_BOUNDARY_PROFILE_REVOKE2_NO_STORE_WRITE')
