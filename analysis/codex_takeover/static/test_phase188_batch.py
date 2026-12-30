"""60种原成就道具整批事务、奖励及真实会话验证。"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace as NS
import json,struct,unittest
from unittest.mock import patch

import achievement_item_catalog as original
from achievement_catalog import catalog as achievement_catalog
from achievement_progress import completed,totals,levels
from achievement_state import initial as achievement_initial
from achievement_protocol import build_achievement_complete
from native_gifts import Gifts
from native_items import NormalItem,build_used
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore,MAX_MONEY,PurchaseError,allocation_slots
from gift_catalog import load_catalog
from static import test_phase114_batch as common
from static import test_phase54_mixed_gender_gift as mixed
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127/phase188_achievement_batch_20261205'
ACTOR=281475032260659
read=lambda p:json.loads(p.read_bytes())
canonical=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)


def manual_reward(state,role,aid,now):
    """按冻结的原定义独立计算，不调用新道具完成函数。"""
    from actor_experience_state import credit
    if not state.achievements:state.achievements=achievement_initial()
    key=str(aid)
    if aid in completed(state):return
    state.achievements['completed'][key]=int(now)
    definition=achievement_catalog()['definitions'][key]
    goods=[];exp=0
    for kind,a,b in definition['rewards']:
        if kind==1:goods.append([a,b,1])
        elif kind==2:state.achievements['titles'].setdefault(str(a),int(now))
        elif kind==5:exp+=b
        elif kind==9:
            currency={1:'bound_silver',2:'bound_points'}[a]
            state.wallets[currency]=state.wallets.get(currency,0)+b
        else:raise AssertionError((aid,kind))
    if goods:
        assert definition['eAchvItemRewardType']==0
        state.achievements['mail'][key]=dict(sent=int(now),read_at=0,claimed=False,taken=0,items=goods)
    if exp:credit(state,role,exp)


class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp

    @classmethod
    def setUpClass(cls):
        cls.baseline=read(OUT/'baseline.json');cls.rules=load_catalog();cls.mall_catalog=MallCatalog()
        cls.entries=original.resources()['items']

    def mall(self,label='batch'):
        effect=NS(powers={0:(100,280),1:(100,500)},ready_at={},clock=lambda:self.mono[0])
        owner=NS(actor=ACTOR,save_path=self.root/(label+'.json'),bag=NS(items={},effect_handler=effect),transfers=NS(stack_limits={}))
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,**(kw|dict(wall_clock=lambda:self.wall[0],mono_clock=lambda:self.mono[0])))):
            mall=Mall(owner,'phase188',lambda *a,**kw:None,catalog=self.mall_catalog)
        role=dict(actor_id=ACTOR,career=5,level=200,model=struct.pack('>I',0).hex())
        gifts=Gifts(mall,role,'1880'*8,lambda e,**kw:self.events.append((e,kw)),catalog=self.rules,clock=lambda:self.mono[0])
        mall.persist()
        return mall,gifts,role

    def seed(self,mall,base,tid,flags=0,*,count=1):
        draft=deepcopy(base);draft.items=[NormalItem(tid,5,count,7,flags=flags)]
        mall.store._commit(draft);mall._restore()
        return draft.items[0]

    def unchanged(self,m,before,saved):
        self.assertEqual(m.store.state,before);self.assertEqual(m.store.path.read_bytes(),saved)

    def test_all60_original_records_rules_and5930_prior_entries(self):
        from native_item_lifetime import rules as lifetimes
        from mall_promotions import reward_item_roots
        b=self.baseline
        self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(5990,965))
        self.assertEqual(set(self.rules['items'])-b['before_rule_hashes'].keys(),set(self.entries))
        self.assertEqual(set(self.rules['unsupported']),set(b['before_pending_ids']))
        self.assertFalse(set(map(int,self.entries))&reward_item_roots(ROOT/'static/mall'))
        for k,h in b['before_rule_hashes'].items():
            self.assertEqual(sha256(canonical(self.rules['items'][k]).encode()).hexdigest(),h,k)
        self.assertEqual(lifetimes(),b['prior_lifetimes'])
        self.assertEqual((len(self.entries),len(set(e['achievement_id']for e in self.entries.values()))),(60,60))
        records=read(OUT/'original_records.json')['records'];self.assertEqual(len(records),71)
        for key,v in records.items():
            self.assertEqual(len(v['row']),233,key)
        for k,e in self.entries.items():
            rule=self.rules['items'][k]
            self.assertEqual(rule['achievement_item'],e['achievement_id'])
            self.assertEqual((rule['script'],rule['binding'],rule['cooldown_ms']),
                             (e['item']['other_effect'],e['policy']['binding'],200))

    def test_resource_original_source_policy_and_achievement_definition_guards(self):
        source=read(original.SOURCE);original.resources.cache_clear();saved=Path.read_bytes
        with patch.object(Path,'read_bytes',lambda p:b'{}'if p==original.SOURCE else saved(p)):
            with self.assertRaisesRegex(ValueError,'resources changed'):original.resources()
        original.resources.cache_clear()
        for field in ('item','policy','definition'):
            changed=deepcopy(source)
            entry=changed['items']['1801325']
            key={'item':'other_effect','policy':'binding','definition':'dwAchvPoint'}[field]
            entry[field][key]='changed'if field=='item'else entry[field][key]+1
            with patch.object(original,'resources',return_value=changed):
                with self.assertRaisesRegex(ValueError,'policy or definition changed'):
                    original.apply_rules(dict(items={},unsupported={}))

    def test_all60_two_flags_default_single_atomic_retry_hot_cold_and_exact_rewards(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            tid=int(k)
            for flags in (0,1):
                for batch in (0,1):
                    self.mono[0]+=1;item=self.seed(m,base,tid,flags,count=2)
                    raw=request(tick=188000+cases,slot=7,actor=ACTOR,batch=batch,indices=(),amounts=())
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    expected=common.expected_gift(m,g,self.rules['items'][k],item,raw,1,[],[])
                    manual_reward(expected,role,e['achievement_id'],self.wall[0])
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase188 full gift save')):
                        self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.unchanged(m,before,saved)
                    packets=g.handle_request(0x3e80,raw)
                    self.assertEqual(result(packets),0,(k,self.events[-2:]))
                    self.assertEqual(m.store.state,expected,k)
                    aid=e['achievement_id'];points,score=totals(expected)
                    self.assertIn(build_achievement_complete(aid,int(self.wall[0]),total_points=points,total_score=score,levels=levels(expected)),packets)
                    self.assertIn(build_used(tid,1,int(bool(flags)or e['policy']['binding']in(1,2))),packets)
                    saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.unchanged(m,expected,saved)
                    cold,h,_=self.mall();self.assertEqual(cold.store.state,expected)
                    self.assertEqual(result(h.handle_request(0x3e80,raw)),0);self.unchanged(cold,expected,saved)
                    m,g=cold,h;cases+=1
        self.assertEqual(cases,240);print('PHASE188_ATOMIC_RETRY_HOT_COLD',cases)

    def test_all60_precompleted_achievements_are_idempotent_without_counter_forgery(self):
        m,g,role=self.mall();base=deepcopy(m.store.state)
        for n,(k,e) in enumerate(self.entries.items()):
            self.mono[0]+=1
            done=deepcopy(base);manual_reward(done,role,e['achievement_id'],self.wall[0])
            self.seed(m,done,int(k),count=2)
            before=deepcopy(m.store.state);raw=request(tick=189000+n,actor=ACTOR,indices=(),amounts=())
            expected=common.expected_gift(m,g,self.rules['items'][k],before.items[0],raw,1,[],[])
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            self.assertEqual(m.store.state,expected)
            self.assertEqual(m.store.state.achievements,before.achievements)
        print('PHASE188_ALREADY_COMPLETED',60)

    def test_batch_action_union_cooldown_wallet_and_experience_edges_are_atomic(self):
        m,g,role=self.mall();base=deepcopy(m.store.state);checks=0
        for n,(k,e) in enumerate(self.entries.items()):
            for kw in (dict(batch=2),dict(action=7),dict(foreign_target=True)):
                self.mono[0]+=1;self.seed(m,base,int(k),count=2)
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                foreign=kw.get('foreign_target',False)
                raw=request(tick=190000+checks,actor=ACTOR,indices=(),amounts=(),**({}if foreign else kw))
                if foreign:
                    raw=bytearray(raw);raw[32]=1;raw[33:37]=struct.pack('>Q',ACTOR)
                    struct.pack_into('>I',raw,0,len(raw));raw=bytes(raw)
                self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved);checks+=1
        money=[(k,e)for k,e in self.entries.items()if any(t==9 for t,a,b in achievement_catalog()['definitions'][str(e['achievement_id'])]['rewards'])]
        self.assertEqual(len(money),11)
        for n,(k,e) in enumerate(money):
            for currency,amount in (('bound_silver',2500),('bound_points',150)):
                for over in (0,1):
                    self.mono[0]+=1;draft=deepcopy(base);draft.wallets[currency]=MAX_MONEY-amount+over
                    self.seed(m,draft,int(k));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    raw=request(tick=191000+checks,actor=ACTOR,indices=(),amounts=())
                    code=result(g.handle_request(0x3e80,raw))
                    if over:self.assertLess(code,0);self.unchanged(m,before,saved)
                    else:self.assertEqual(code,0);self.assertEqual(m.store.state.wallets[currency],MAX_MONEY)
                    checks+=1
        k,e=money[0]
        from gm_online_level import xp_thresholds
        for level in (100,200):
            self.mono[0]+=1;role['level']=level;draft=deepcopy(base)
            draft.actor_experience=dict(level=level,current=xp_thresholds()[(5,level)]-1,extra=0,extra_ratio=0)
            self.seed(m,draft,int(k));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            raw=request(tick=192000+level,actor=ACTOR,indices=(),amounts=())
            self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.unchanged(m,before,saved)
        role['level']=200
        self.mono[0]+=1;self.seed(m,base,1801325,count=2)
        a=request(tick=193001,actor=ACTOR,indices=(),amounts=());self.assertEqual(result(g.handle_request(0x3e80,a)),0)
        before,saved=deepcopy(m.store.state),m.store.path.read_bytes();b=request(tick=193002,actor=ACTOR,indices=(),amounts=())
        self.mono[0]+=.199;self.assertLess(result(g.handle_request(0x3e80,b)),0);self.unchanged(m,before,saved)
        self.mono[0]+=.001001;self.assertEqual(result(g.handle_request(0x3e80,b)),0)
        print('PHASE188_GUARD_CASES',checks+4)

    def test_all11_original_item_mails_full_bag_claim_rollback_retry_and_cold(self):
        import achievement_mail
        m,g,role=self.mall();base=deepcopy(m.store.state);cases=0
        for k,e in self.entries.items():
            definition=achievement_catalog()['definitions'][str(e['achievement_id'])]
            goods=[(a,b)for kind,a,b in definition['rewards']if kind==1]
            if not goods:continue
            self.mono[0]+=1;draft=deepcopy(base);tid=int(k)
            slots=allocation_slots(NormalItem(tid,1,1,0),draft.bag_slots)
            draft.items=[NormalItem(tid,500+p,2,p)for p in slots]
            m.store._commit(draft);m._restore();raw=request(tick=194000+cases,actor=ACTOR,indices=(),amounts=())
            self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            mail,=list(achievement_mail.rows(m.store));self.assertEqual(mail['attachments'],tuple(goods))
            self.assertEqual(mail['attachment_flags'],{a:1 for a,b in goods})
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with self.assertRaises(PurchaseError):achievement_mail.update(m.store,deepcopy(before),mail,int(self.wall[0]),True,None)
            self.unchanged(m,before,saved)
            empty=deepcopy(before);empty.items=[i for i in empty.items if i.position!=slots[-1]];m.store._commit(empty);m._restore()
            mail,=list(achievement_mail.rows(m.store));want=deepcopy(m.store.state)
            _,granted=achievement_mail.update(m.store,want,mail,int(self.wall[0]),True,None);self.assertTrue(granted)
            want.items.sort(key=lambda item:item.position)
            before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch('native_purchase_store.os.replace',side_effect=OSError('phase188 mail save')):
                with self.assertRaises(OSError):m.store._commit(want)
            self.unchanged(m,before,saved);m.store._commit(want);m._restore()
            found=[i for i in m.store.state.items if i.template_id==goods[0][0]]
            self.assertEqual(len(found),1);self.assertEqual(found[0].flags,1)
            cold,h,_=self.mall();self.assertEqual(cold.store.state,m.store.state)
            mail,=list(achievement_mail.rows(cold.store));draft=deepcopy(cold.store.state)
            _,granted=achievement_mail.update(cold.store,draft,mail,int(self.wall[0]),True,None)
            self.assertFalse(granted);self.assertEqual(draft,cold.store.state);m,g=cold,h;cases+=1
        self.assertEqual(cases,11);print('PHASE188_MAIL_REWARDS',cases)


class BatchSessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.entries=original.resources()['items']

    def fixture(self,level=160):
        f=mixed.MixedGenderConsumers();f.setUp();self.addCleanup(f.doCleanups);f.role['level']=level
        s,m=f.enter();return f,s,m

    def cold(self,f,s):
        f.role=dict(s.role);s.close();return f.enter()

    def test_all60_both_flags_real_sessions_completion_wire_titles_native_claim_and_cold(self):
        from static.test_career_session_integration import partner_request
        from wardrobe_title import owned
        f,s,m=self.fixture();base=deepcopy(m.store.state);base.items=[];base.equipped=[];cases=0;cold_count=0
        try:
            for k,e in self.entries.items():
                for flags in (0,1):
                    f.tick+=1;f.mono[0]+=1;draft=deepcopy(base)
                    draft.items=[NormalItem(int(k),5,1,7,flags=flags)];m.store._commit(draft);m._restore()
                    raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=());nonce=s.gifts.nonce
                    packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0,(k,f.case.events[-3:]))
                    aid=e['achievement_id'];self.assertIn(aid,completed(m.store.state));self.assertFalse(m.store.state.items)
                    definition=achievement_catalog()['definitions'][str(aid)]
                    for kind,a,b in definition['rewards']:
                        if kind==2:self.assertIn(a,owned(m.store.state))
                    self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x1d6e for p in packets))
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    f.tick+=1;claim=partner_request(0x1d6d,f.actor,struct.pack('>I',aid))
                    replies=s.handle_request(0x1d6d,claim)
                    response=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x1d6e)
                    self.assertEqual(struct.unpack_from('>Ii',response,12),(aid,0))
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));cases+=1
                    if cases%20==0:
                        s,m=self.cold(f,s);cold_count+=1
                        self.assertEqual(m.store.state.achievements,before.achievements)
                        current=s.gifts.nonce;s.gifts.nonce=nonce
                        self.assertEqual(result(s.handle_request(0x3e80,raw)),0);s.gifts.nonce=current
                        self.assertEqual(m.store.state.achievements,before.achievements)
            self.assertEqual((cases,cold_count),(120,6));print('PHASE188_REAL_CASES',cases,'COLD',cold_count)
        finally:s.close()

    def test_all11_experience_real_level_publication_and_one_pending_role_save_recovery(self):
        from gm_online_level import xp_thresholds
        from native_role_store import load_roles
        f,s,m=self.fixture(100);cases=0
        f.wall[0]=max(f.wall[0],m.store.state.daily_calendar['day']+3600)
        try:
            entries=[(k,e)for k,e in self.entries.items()if any(kind==5 for kind,a,b in achievement_catalog()['definitions'][str(e['achievement_id'])]['rewards'])]
            self.assertEqual(len(entries),11)
            for k,e in entries:
                f.mono[0]+=1;f.tick+=1;old=s.role['level'];draft=deepcopy(m.store.state)
                draft.items=[NormalItem(int(k),5,1,7)];draft.equipped=[]
                draft.actor_experience=dict(level=old,current=xp_thresholds()[(5,old)]-1,extra=0,extra_ratio=0)
                m.store._commit(draft);m._restore();raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
                before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase188 precommit')):
                    self.assertLess(result(s.gifts.handle_request(0x3e80,raw)),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                if cases==0:
                    with patch('actor_experience_rewards.save_roles',side_effect=OSError('phase188 role publication')):
                        self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0)
                    self.assertTrue(s.experience.pending);self.assertEqual(s.role['level'],old)
                    self.assertFalse(m.store.state.items);saved=m.store.path.read_bytes()
                    self.assertEqual(result(s.gifts.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.path.read_bytes(),saved)
                    s.experience.recover()
                else:self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(k,f.case.events[-3:]))
                self.assertEqual((s.role['level'],m.store.state.actor_experience['level'],m.store.state.actor_experience['current']),(old+1,old+1,999))
                self.assertEqual(m.store.state.wallets['bound_silver'],before.wallets.get('bound_silver',0)+2500)
                self.assertEqual(m.store.state.wallets['bound_points'],before.wallets.get('bound_points',0)+150)
                self.assertIn(e['achievement_id'],completed(m.store.state));self.assertFalse(s.experience.pending)
                saved_roles=load_roles(f.case.root/'offline_roles.json');self.assertEqual(saved_roles[0]['level'],old+1)
                self.assertFalse(any(v['result'].get('_pending_role_write')for v in m.store.state.gm_history.values()))
                cases+=1
            before=deepcopy(m.store.state)
            from achievement_state import record_login
            record_login(before,f.wall[0])
            s,m=self.cold(f,s)
            self.assertEqual(m.store.state.actor_experience,before.actor_experience)
            self.assertEqual(m.store.state.achievements,before.achievements)
            self.assertEqual(cases,11);print('PHASE188_REAL_LEVELS',cases,'PENDING_RECOVERED',1)
        finally:s.close()

    def test_all22_titles_select_and_all11_mail_rewards_claim_real_rollback_replay_and_cold(self):
        import achievement_mail
        import family_drunk_mail_protocol as mail
        import wardrobe_title as titles
        from static.test_career_session_integration import partner_request
        f,s,m=self.fixture();title_count=0;mail_count=0;claims=[];owned_titles=set()
        try:
            for k,e in self.entries.items():
                rewards=achievement_catalog()['definitions'][str(e['achievement_id'])]['rewards']
                if not any(kind in (1,2)for kind,a,b in rewards):continue
                f.tick+=1;f.mono[0]+=1;draft=deepcopy(m.store.state)
                draft.items=[NormalItem(int(k),5,1,7)];draft.equipped=[]
                m.store._commit(draft);m._restore()
                raw=request(tick=f.tick,actor=f.actor,indices=(),amounts=())
                self.assertEqual(result(s.handle_request(0x3e80,raw)),0,(k,f.case.events[-3:]))
                for kind,a,b in rewards:
                    if kind==2:
                        slots=[0]*8;slots[title_count%8]=a
                        select=partner_request(titles.SELECT,f.actor,struct.pack('>8H',*slots))
                        before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                        with patch('native_purchase_store.os.replace',side_effect=OSError('phase188 title save')):
                            self.assertEqual(s.handle_request(titles.SELECT,select),[])
                        self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                        replies=s.handle_request(titles.SELECT,select)
                        self.assertIn(titles.SELECTED,[int.from_bytes(p[4:8],'big')for p in replies])
                        self.assertEqual(titles.selected(m.store.state),slots)
                        saved=m.store.path.read_bytes();s.handle_request(titles.SELECT,select)
                        self.assertEqual(m.store.path.read_bytes(),saved);owned_titles.add(a);title_count+=1
                goods=[(a,b)for kind,a,b in rewards if kind==1]
                if goods:
                    row=next(v for v in achievement_mail.rows(m.store)if v['achievement']==str(e['achievement_id']))
                    claim=partner_request(mail.CLAIM_REQ,f.actor,struct.pack('>iQQi',1,0,row['id'],mail.CLAIM_ITEMS))
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase188 native mail save')):
                        replies=s.handle_request(mail.CLAIM_REQ,claim)
                    reply=next(p for p in replies if int.from_bytes(p[4:8],'big')==mail.CLAIM_RSP)
                    self.assertLess(struct.unpack_from('>i',reply,20)[0],0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    replies=s.handle_request(mail.CLAIM_REQ,claim)
                    reply=next(p for p in replies if int.from_bytes(p[4:8],'big')==mail.CLAIM_RSP)
                    self.assertEqual(struct.unpack_from('>i',reply,20)[0],0)
                    self.assertEqual(sorted((i.template_id,i.count if isinstance(i,NormalItem)else 1,i.flags)for i in m.store.state.items),
                                     sorted((a,b,1)for a,b in goods))
                    self.assertTrue(m.store.state.achievements['mail'][str(e['achievement_id'])]['claimed'])
                    saved=m.store.path.read_bytes();s.handle_request(mail.CLAIM_REQ,claim)
                    self.assertEqual(m.store.path.read_bytes(),saved);claims.append(claim);mail_count+=1
            before=deepcopy(m.store.state);s,m=self.cold(f,s)
            self.assertEqual(m.store.state.achievements,before.achievements)
            self.assertTrue(owned_titles<=titles.owned(m.store.state))
            self.assertEqual(titles.selected(m.store.state),titles.selected(before))
            saved=m.store.path.read_bytes()
            for claim in claims:s.handle_request(mail.CLAIM_REQ,claim)
            self.assertEqual(m.store.path.read_bytes(),saved)
            self.assertEqual((title_count,mail_count),(22,11))
            print('PHASE188_REAL_TITLES',title_count,'REAL_MAIL_CLAIMS',mail_count,'COLD',1)
        finally:s.close()
