"""收获及风水礼集中验收；原脚本独立解释，角色写入仅系统Temp。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import json,re,struct,unittest
from unittest.mock import Mock,call,patch

from gift_catalog import load_catalog,reward_grants
from gift_cached_random_rules import draw_cached
from gift_farm_rules import DEFINITIONS,compile_farm
from native_mall_catalog import MallCatalog
from gm_core import execute
from static import test_phase114_batch as common
from static import test_phase146_batch as previous
from static import test_phase126_batch as dyes
from static import test_phase116_batch as shops
from static import test_phase65_specific_xinfa_bundles as pages
from static import test_phase57_craft_bundles as crafts
from static import test_phase81_flower_bundles as flowers
from static import test_phase67_retired_appraisal_bundles as retired
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
HELD={'40102054','40102057','40102060','40102063'}
ACCEPTED=tuple(sorted(map(str,DEFINITIONS)))
COVERAGE=Counter()
CONSUMERS=[]
read=lambda p:json.loads(Path(p).read_bytes())

@cache
def resources():
    return read(OUT/'phase153_farm_baseline_20261204.json'),load_catalog(),MallCatalog()

@cache
def policies():
    return read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json')

def original_draws(tid):
    """按原脚本行提取独立抽取范围与分支边界，不读取编译产物。"""
    row=resources()[0]['original_rows'][str(tid)];draws=[]
    for line in row['other_effect'].splitlines():
        line=line.strip()
        if 'LuaRandomInt' in line:
            size=int(line.split('LuaRandomInt(')[1].split(')')[0]);draws.append([size,[]])
        elif line.startswith(('if ','elseif ')):
            draws[-1][1].append(int(line.split('<=')[1].split('then')[0]))
    return draws

def vectors(tid):
    draws=original_draws(tid);default=[n-1 for n,_ in draws];seen=set()
    for vec in [default,[0]*len(draws)]:
        key=tuple(vec)
        if key not in seen:seen.add(key);yield list(vec)
    for gi,(n,thresholds) in enumerate(draws):
        for v in sorted({0,n-1,*(x for t in thresholds for x in(t-1,t,t+1)if 0<=x<n)}):
            vec=default.copy();vec[gi]=v;key=tuple(vec)
            if key not in seen:seen.add(key);yield vec

def oracle(tid,tickets):
    """仅解释已冻结原行中的赋值、if链和两个字面奖励函数。"""
    row=resources()[0]['original_rows'][str(tid)];grants=[];wallets=[];random_goods=[];random_money=[]
    draw=-1;active=True;matched=False;branch=-1;outcomes=[]
    for source_line in row['other_effect'].splitlines():
        line=source_line.strip()
        if not line:continue
        if 'LuaRandomInt' in line:
            assert re.fullmatch(r'(?:local )?a\s*=\s*LuaRandomInt\(\d+\)',line),line
            draw+=1;active=True;matched=False;branch=-1;continue
        if line=='end':
            if not matched:outcomes.append(dict(pool_id=0,parcel_index=0,group_index=draw,item_index=branch+1))
            active=True;continue
        if line.startswith(('if ','elseif ')):
            condition,line=line.split('then',1);threshold=int(condition.split('<=')[1]);branch+=1
            active=not matched and tickets[draw]<=threshold
            if active:matched=True;outcomes.append(dict(pool_id=0,parcel_index=0,group_index=draw,item_index=branch))
        elif line.startswith('else '):
            line=line[5:];branch+=1;active=not matched
            if active:matched=True;outcomes.append(dict(pool_id=0,parcel_index=0,group_index=draw,item_index=branch))
        calls=list(re.finditer(r'(AddGoods|LuaAddActorMoney)\(\s*(\d+)\s*,\s*(\d+)\s*\)',line))
        assert not re.sub(r'(AddGoods|LuaAddActorMoney)\(\s*\d+\s*,\s*\d+\s*\)','',line).strip(),line
        if not active:continue
        for entry in calls:
            fn,target,count=entry[1],int(entry[2]),int(entry[3])
            if fn=='AddGoods':
                grant=dict(template_id=target,count=count,bound=None,binding=policies()[str(target)]['binding'])
                grants.append(grant)
                if draw>=0:random_goods.append(grant)
            else:
                assert target==1;wallet=dict(currency='bound_silver',count=count);wallets.append(wallet)
                if draw>=0:random_money.append(wallet)
    assert draw+1==len(tickets)
    return grants,wallets,random_goods,random_money,outcomes

def target_vector(target):
    for tid in ACCEPTED:
        for vec in vectors(tid):
            if any(g['template_id']==target for g in oracle(tid,vec)[0]):return int(tid),vec
    raise AssertionError('本批无原奖励：'+str(target))

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_catalog_prior4662_exact_and19_pending_repairs_plus_one_consumer(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4682,1806))
        self.assertEqual(set(ACCEPTED),set(b['candidate_ids'])-HELD)
        self.assertEqual(set(self.rules['items'])-b['existing_rule_sha256'].keys(),set(ACCEPTED)|{'40103330'})
        self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(ACCEPTED))
        for key,h in b['existing_rule_sha256'].items():
            self.assertEqual(sha256(json.dumps(self.rules['items'][key],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),h,key)
        for key in HELD|set(b['excluded_ids']):self.assertIn(key,self.rules['unsupported'])
        audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=policies()
        rows=read(ROOT/'static/gifts/item_gift_rows.json')['items']
        for key in ACCEPTED:
            row=b['original_rows'][key];self.assertEqual(rows[key],row)
            for change in(dict(condition='return Unknown()'),dict(other_effect=row['other_effect']+'Unknown()'),dict(batch_max=2),dict(skill=1)):
                with self.assertRaisesRegex(ValueError,'definition changed'):compile_farm(dict(row,**change),self.mall_catalog.items,audit)
            for target in {key,*(str(g['template_id'])for g in reward_grants(self.rules['items'][key]))}:
                changed=deepcopy(audit);changed['item_policies'][target]['expire_type']=1
                with self.assertRaisesRegex(ValueError,'lifetime'):compile_farm(row,self.mall_catalog.items,changed)
        COVERAGE['catalog_prior_rules']=len(b['existing_rule_sha256'])

    def test_original_threshold_edges_independent_draws_full_state_both_flags(self):
        for tid in map(int,ACCEPTED):
            r=self.rules['items'][str(tid)]
            for vec in vectors(tid):
                grants,wallets,random_goods,random_money,outcomes=oracle(tid,vec);sizes=[n for n,_ in original_draws(tid)]
                rng=Mock(side_effect=vec);self.assertEqual(draw_cached(r,rng,include_wallets=True),([(g,1)for g in grants],outcomes,random_money))
                self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);COVERAGE['oracle_vectors']+=1
                for flags in(0,1):
                    m,g,_=self.connect(tid,flags=flags,label=f'edge-{tid}-{flags}-'+'.'.join(map(str,vec)))
                    raw=request(slot=7,actor=m.actor,indices=(),amounts=());want=common.expected_gift(m,g,r,m.store.state.items[0],raw,1,grants,wallets)
                    rng=Mock(side_effect=vec)
                    with patch.object(g,'randbelow',rng):self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-2:])
                    self.assertEqual(m.store.state,want);self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);COVERAGE['branch_states_both_flags']+=1

    def test_all19_default_single_failed_save_retry_hot_cold(self):
        for tid in map(int,ACCEPTED):
            r=self.rules['items'][str(tid)];vec=next(vectors(tid));grants,wallets,*_=oracle(tid,vec)
            for flags in(0,1):
                for batch in(0,1):
                    label=f'atomic-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,label=label);m.persist()
                    before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=());want=common.expected_gift(m,g,r,before.items[0],raw,1,grants,wallets)
                    with patch.object(g,'randbelow',Mock(side_effect=vec)),patch('native_purchase_store.os.replace',side_effect=OSError('phase153 save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                    with patch.object(g,'randbelow',Mock(side_effect=vec)):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('hot draw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));m,g,_=self.connect(tid,flags=flags,label=label);want.items.sort(key=lambda i:i.position)
                    with patch.object(g,'randbelow',side_effect=AssertionError('cold draw')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));COVERAGE['atomic_hot_cold']=COVERAGE['atomic_hot_cold']+1

    def test_all19_level_batch_cooldown_bag_and_wallet_exact_bounds(self):
        for tid in map(int,ACCEPTED):
            r=self.rules['items'][str(tid)];self.assertEqual((r['min_level'],r['batch_max'],r['cooldown_ms']),(30,1,200));vec=next(vectors(tid));grants,wallets,*_=oracle(tid,vec)
            for label,level,batch in(('level',29,1),('batch',150,2)):
                m,g,_=self.connect(tid,label=f'{label}-{tid}',level=level);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('guard draw')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));COVERAGE['level_batch_guards']+=1
            self.mono[0]=100.;m,g,_=self.connect(tid,label=f'cooldown-{tid}');draft=deepcopy(m.store.state);draft.items.append(replace(draft.items[0],guid=m.store.allocate_guid(draft,{i.guid for i in draft.items}),position=8));m.store._commit(draft);m._restore()
            with patch.object(g,'randbelow',Mock(side_effect=vec)):self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0)
            raw=request(tick=2,slot=8,actor=m.actor,indices=(),amounts=());self.mono[0]=100.199;before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
            with patch.object(g,'randbelow',side_effect=AssertionError('cooldown draw')):self.assertLess(result(g.handle_request(0x3e80,raw)),0)
            self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=100.2
            with patch.object(g,'randbelow',Mock(side_effect=vec)):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            COVERAGE['exact_cooldown']+=1
            bag_vec=max(vectors(tid),key=lambda v:len({g['template_id']for g in oracle(tid,v)[0]}));bag_grants=oracle(tid,bag_vec)[0];slots=len({g['template_id']for g in bag_grants})
            for over in(0,1):
                m,g,_=self.connect(tid,label=f'bag-{tid}-{over}',count=2 if over else 1,free=list(range(8,8+max(0,slots-1))));m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',Mock(side_effect=bag_vec)):code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                if over and slots:self.assertLess(code,0,tid);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
                else:self.assertEqual(code,0,(tid,self.events[-2:]))
                COVERAGE['bag_bounds']+=1
            for vi,vec in enumerate(vectors(tid)):
                grants,wallets,*_=oracle(tid,vec);total=sum(w['count']for w in wallets)
                if not total:continue
                cap=r['wallet_capacity_checks'][0]['maximum']
                for over in(0,1):
                    m,g,_=self.connect(tid,label=f'wallet-{tid}-{vi}-{over}');draft=deepcopy(m.store.state);draft.wallets['bound_silver']=cap-total+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',Mock(side_effect=vec)):code=result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=())))
                    if over:self.assertLess(code,0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                    else:self.assertEqual((code,m.store.state.wallets['bound_silver']),(0,cap))
                    COVERAGE['wallet_branch_bounds']+=1

    def test_song14000_batch_money_profit_caps_week_reset_atomic_and_cold(self):
        from weekly_calendar_state import week_start
        from island_profit_state import detail
        r=self.rules['items']['40103330'];self.assertEqual((r['min_level'],r['batch_max'],r['cooldown_ms']),(1,9999,20))
        for flags in(0,1):
            for batch in(0,1,3,9999):
                n=batch or 1;label=f'song-{flags}-{batch}';m,g,_=self.connect(40103330,flags=flags,count=n,label=label,level=90);g.island_profit_limit=lambda:200000000
                m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=())
                if batch==9999:
                    self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));COVERAGE['song_capacity_reject']+=1;continue
                want=common.expected_gift(m,g,r,before.items[0],raw,n,[],r['wallet_grants']);want.island_profit=dict(total=n*14000,weekly=n*14000,updated=int(self.wall[0]))
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase153 song save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want)
                saved=m.store.path.read_bytes();self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved))
                m,g,_=self.connect(40103330,flags=flags,count=n,label=label,level=90);g.island_profit_limit=lambda:200000000
                self.assertEqual(result(g.handle_request(0x3e80,raw)),0);want.items.sort(key=lambda i:i.position);self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));COVERAGE['song_atomic_hot_cold']+=1
        for field in('balance','profit'):
            for over in(0,1):
                m,g,_=self.connect(40103330,count=3,label=f'{field}-{over}',level=90);g.island_profit_limit=lambda:900000
                draft=deepcopy(m.store.state);draft.wallets['native_money_11']=100000000-42000+over if field=='balance' else 0;draft.island_profit=dict(total=2000000,weekly=900000-42000+(over if field=='profit'else 0),updated=int(self.wall[0]));m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();raw=request(slot=7,batch=3,actor=m.actor,indices=(),amounts=());replies=g.handle_request(0x3e80,raw)
                if over:
                    self.assertLess(result(replies),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved));notice='宋钱已达上限无法使用。'if field=='balance'else r['island_profit_notice'];self.assertTrue(any(notice.encode()in p for p in replies))
                else:self.assertEqual(result(replies),0);self.assertEqual(m.store.state.island_profit['weekly'],900000)
                COVERAGE['song_exact_bounds']+=1
        m,g,_=self.connect(40103330,count=3,label='week-reset',level=90);g.island_profit_limit=lambda:900000;draft=deepcopy(m.store.state);draft.island_profit=dict(total=2000000,weekly=900000,updated=int(self.wall[0]));m.store._commit(draft);m._restore();self.wall[0]=week_start(self.wall[0])+7*86400
        self.assertEqual(detail(draft.island_profit,self.wall[0])[1],0);self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,batch=3,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual(m.store.state.island_profit,dict(total=2042000,weekly=42000,updated=int(self.wall[0])));COVERAGE['song_week_reset']+=1

class BatchSessions(unittest.TestCase):
    enter=previous.BatchSessions.enter
    packet=previous.BatchSessions.packet
    cold=previous.BatchSessions.cold
    advance=previous.BatchSessions.advance
    unchanged=previous.BatchSessions.unchanged
    replay=previous.BatchSessions.replay
    make_fixture=previous.BatchSessions.make_fixture
    stock=previous.BatchSessions.stock
    material=previous.BatchSessions.material
    dye=dyes.BatchSessions.dye
    buy=shops.BatchSessions.buy
    craft_request=crafts.CraftBundleSessionTests.craft_request
    exchange_request=pages.SpecificXinfaBundleSessions.exchange_request
    exchange=pages.SpecificXinfaBundleSessions.exchange
    ack=pages.SpecificXinfaBundleSessions.ack
    mail_request=retired.RetiredAppraisalSessions.mail_request
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def grant(self,f,m,tid,count=1,flags=1):
        f.tick+=1;execute(m,dict(action='grant',template_id=tid,count=count,bound=flags),f'{15300000000000+f.tick:032x}')

    def gift(self,f,s,m,tid,vec,*,failure=False):
        r=self.rules['items'][str(tid)];item=next(i for i in m.store.state.items if i.template_id==tid);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,actor=f.actor,indices=(),amounts=());grants,wallets,*_=oracle(tid,vec);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();want=common.expected_gift(m,s.gifts,r,item,raw,1,grants,wallets)
        if failure:
            with patch.object(s.gifts,'randbelow',Mock(side_effect=vec)),patch('native_purchase_store.os.replace',side_effect=OSError('phase153 actual gift'))as failed:self.assertLess(result(s.handle_request(0x3e80,raw)),0)
            self.assertTrue(failed.called);self.unchanged(m,before,saved)
        with patch.object(s.gifts,'randbelow',Mock(side_effect=vec)):self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:])
        self.assertEqual(m.store.state,want);saved=m.store.path.read_bytes()
        with patch.object(s.gifts,'randbelow',side_effect=AssertionError('actual replay drew')):self.assertEqual(result(s.handle_request(0x3e80,raw)),0)
        self.unchanged(m,want,saved);return s.gifts.nonce,raw

    def harvest(self,f,s,m,target,*,flags=1,count=1):
        tid,vec=target_vector(target);history=[]
        for _ in range(count):self.grant(f,m,tid,flags=flags);history.append(self.gift(f,s,m,tid,vec))
        self.assertGreaterEqual(self.stock(m,target),count);return tid,history

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_all19_actual_career_sources_both_flags_and_cold_receipts(self):
        for flags in(0,1):
            f,s,m,base=self.make_fixture(family=False)
            try:
                history=[]
                for tid in map(int,ACCEPTED):
                    self.grant(f,m,tid,flags=flags);vec=next(vectors(tid));history.append(self.gift(f,s,m,tid,vec,failure=True));COVERAGE['actual_sources_both_flags']+=1
                s,m=self.cold(f,s,m);self.replay(s,m,history)
            finally:s.close()

    @patch.dict('native_welfare.Welfare.__init__.__kwdefaults__',clock=lambda:1796011200.)
    def test_real_rewards_nine_xinfa_two_jades_growth_dye_two_recipes_song_shop(self):
        from fashion_protocol import build_set_wire
        from xinfa_catalog import rows,integer
        from identity_craft_catalog import catalog
        from static.test_native_market import error as market_error
        from static.test_npc_shops import req
        from housing_legacy_bookshelf import SONG_SHOP
        page_ids=(16313,16317,16327,16328,16329,16330,16331,16332,16338)
        for flags in(0,1):
            f,s,m,base=self.make_fixture(family=False)
            try:
                for target in page_ids:
                    m.store._commit(deepcopy(base));m._restore();tid,history=self.harvest(f,s,m,target,flags=flags)
                    from xinfa_items import book_rules
                    source,=[r for r in rows('XinFaExchangeTable')if integer(r,'m_nItemID')==target];heart=integer(source,'m_nXinFaID');book,=[k for k,v in book_rules().items()if v['xinfa_id']==heart];self.grant(f,m,book);self.advance(f);f.use(s,m,book)
                    before=self.stock(m,target);self.exchange(f,s,m,item_id=target);self.assertEqual((self.stock(m,target),m.store.state.cultivation['xinfa']['bag']['0']['peiyang_value']),(before-1,integer(source,'m_nValue')));s,m=self.cold(f,s,m);self.replay(s,m,history);CONSUMERS.append(dict(source=tid,flags=flags,reward=target,consumer='xinfa_exchange',career_session=True))
                for target,shelf in((150246,4423),(150247,4469)):
                    m.store._commit(deepcopy(base));m._restore();tid,history=self.harvest(f,s,m,target,flags=flags);before=self.stock(m,target);self.buy(f,s,m,4078,shelf);self.assertEqual(self.stock(m,target),before-1);s,m=self.cold(f,s,m);self.replay(s,m,history);CONSUMERS.append(dict(source=tid,flags=flags,reward=target,consumer='original_jade_shelf',shelf=shelf,career_session=True))
                import meridian_item_compensation as compensation
                import family_drunk_mail_protocol as mail
                m.store._commit(deepcopy(base));m._restore();tid,history=self.harvest(f,s,m,180901,flags=flags);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();poll=self.mail_request(f,mail.LIST_REQ);want=deepcopy(before);want.items=[i for i in want.items if i.template_id!=180901];count=self.stock(m,180901);want.meridian_compensation_mail.append(dict(item=180901,count=count,sent=int(f.wall[0]),read_at=0,claimed=False))
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase153 retired recovery'))as failed:s.handle_request(mail.LIST_REQ,poll)
                self.assertTrue(failed.called);self.unchanged(m,before,saved);s.handle_request(mail.LIST_REQ,poll);self.assertEqual(m.store.state,want);row,=[r for r in compensation.incoming(m.store.state.meridian_compensation_mail,f.actor)if r.get('item')==180901];self.assertEqual((row['mail_template'],row['money_attachments']),(10001,((1,count*1000),)));claim=self.mail_request(f,mail.CLAIM_REQ,row,mail.CLAIM_MONEY);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase153 retired claim'))as failed:self.assertNotIn(mail.claim_result(row['id']),s.handle_request(mail.CLAIM_REQ,claim))
                self.assertTrue(failed.called);self.unchanged(m,before,saved);self.assertIn(mail.claim_result(row['id']),s.handle_request(mail.CLAIM_REQ,claim));self.assertEqual(m.store.state.wallets['bound_silver'],before.wallets['bound_silver']+count*1000);s,m=self.cold(f,s,m);self.replay(s,m,history);before,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(mail.CLAIM_REQ,claim);self.unchanged(m,before,saved);CONSUMERS.append(dict(source=tid,flags=flags,reward=180901,consumer='original_retired_compensation',career_session=True))
                draft=deepcopy(base);draft.fashion_owned[386]=0;draft.fashion_sets={1:build_set_wire([386]+[0]*34).hex()};draft.fashion_active=1;m.store._commit(draft);m._restore();tid,history=self.harvest(f,s,m,2490092,flags=flags);dye=read(OUT/'phase61_pet_life_bundles_baseline_20261201.json')['original_dye_consumers']['2490092'];self.dye(f,s,m,dye);s,m=self.cold(f,s,m);self.replay(s,m,history);CONSUMERS.append(dict(source=tid,flags=flags,reward=2490092,consumer='fashion_dye',career_session=True))
                for rid,plant,output in((16016,40102078,576001),(16017,40102079,576002)):
                    m.store._commit(deepcopy(base));m._restore();tid,h1=self.harvest(f,s,m,plant,flags=flags,count=5);color,h2=self.harvest(f,s,m,40102077,flags=flags);materials=[dict(template_id=40102077,amount=1),dict(template_id=plant,amount=5)];raw=self.craft_request(f,m,rid,materials);before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch.object(s.identity.rng,'randrange',return_value=0),patch('native_purchase_store.os.replace',side_effect=OSError('phase153 craft'))as failed:
                        with self.assertRaises(OSError):s.handle_request(0x45cf,raw)
                    self.assertTrue(failed.called);self.unchanged(m,before,saved)
                    with patch.object(s.identity.rng,'randrange',return_value=0):replies=s.handle_request(0x45cf,raw)
                    ack=next(p for p in replies if int.from_bytes(p[4:8],'big')==0x45d0);self.assertEqual(struct.unpack_from('>i',ack,16)[0],0,f.case.events[-3:]);self.assertEqual(self.stock(m,output),1)
                    for target,amount in((40102077,1),(plant,5)):self.assertEqual(self.stock(m,target),sum(i.count for i in before.items if i.template_id==target)-amount)
                    self.assertEqual((m.store.state.wallets['silver'],m.store.state.wallets['bound_silver']),(before.wallets['silver']-5000,before.wallets['bound_silver']));after,saved=deepcopy(m.store.state),m.store.path.read_bytes();s.handle_request(0x45cf,raw);self.unchanged(m,after,saved);s,m=self.cold(f,s,m);self.replay(s,m,h1+h2)
                    for target in(40102077,plant):CONSUMERS.append(dict(source=color if target==40102077 else tid,flags=flags,reward=target,consumer='original_recipe',recipe=rid,career_session=True))
                m.store._commit(deepcopy(base));m._restore();tid,history=self.harvest(f,s,m,40103330,flags=flags,count=4);item=next(i for i in m.store.state.items if i.template_id==40103330);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=item.position,batch=4,actor=f.actor,indices=(),amounts=());self.assertEqual(result(s.handle_request(0x3e80,raw)),0,f.case.events[-3:]);self.assertEqual((m.store.state.wallets['native_money_11'],m.store.state.island_profit['weekly']),(56000,56000));history.append((s.gifts.nonce,raw))
                s.handle_request(0x37de,self.packet(f,0x37de,struct.pack('>BQI',1,0,SONG_SHOP)));raw=req(2,0,SONG_SHOP,5400,1,sequence=f.tick+1);raw=raw[:16]+struct.pack('>Q',f.actor)+raw[24:];self.assertEqual(market_error(s.handle_request(0x37de,raw)),0);self.assertEqual((m.store.state.wallets['native_money_11'],self.stock(m,231001)),(6000,1));s,m=self.cold(f,s,m);self.replay(s,m,history);CONSUMERS.append(dict(source=tid,flags=flags,reward=40103330,consumer='song_profit_and_original_bookshelf',career_session=True))
            finally:s.close()

class FlowerSessions(unittest.TestCase):
    setUp=flowers.FlowerBundleSessions.setUp
    reset=flowers.FlowerBundleSessions.reset
    advance=flowers.FlowerBundleSessions.advance
    unchanged=flowers.FlowerBundleSessions.unchanged
    raw_use=flowers.FlowerBundleSessions.raw_use
    send_raw=flowers.FlowerBundleSessions.send_raw
    expected_delivery=flowers.FlowerBundleSessions.expected_delivery
    deliver=flowers.FlowerBundleSessions.deliver
    cold_pair=flowers.FlowerBundleSessions.cold_pair
    @classmethod
    def setUpClass(cls):cls.baseline=read(OUT/'phase81_flower_bundles_baseline_20261201.json')
    def test_actual_farm_flowers_both_flags_two_role_delivery_cold(self):
        from native_flower_gifts import SEND
        for flags in(0,1):
            self.reset();g=self.g;m=g.left.active[2];tid,vec=target_vector(40103033);execute(m,dict(action='grant',template_id=tid,count=1,bound=flags),f'{153810000+flags:032x}');item=next(i for i in g.source.state.items if i.template_id==tid);self.advance(1);raw=self.raw_use(g.src,item);rule=resources()[1]['items'][str(tid)];grants,wallets,*_=oracle(tid,vec);want=common.expected_gift(m,g.left.gifts,rule,item,raw,1,grants,wallets)
            with patch.object(g.left.gifts,'randbelow',Mock(side_effect=vec)):self.assertEqual(result(g.left.handle_request(0x3e80,raw)),0)
            self.assertEqual(g.source.state,want);self.assertGreaterEqual(sum(i.count for i in g.source.state.items if i.template_id==40103033),1);delivery=self.deliver([(40103033,1)]);nonce=g.left.active[2].nonce;self.cold_pair();before,disk=[deepcopy(st.state)for st in(g.source,g.dest)],[st.path.read_bytes()for st in(g.source,g.dest)]
            with patch.object(g.left.active[2],'nonce',nonce):self.assertEqual(g.result(g.left.handle_request(SEND,delivery)),(1,0,g.dst))
            self.unchanged(before,disk);CONSUMERS.append(dict(source=tid,flags=flags,reward=40103033,consumer='two_role_flower_delivery',career_session=True));COVERAGE['two_role_flower']+=1

if __name__=='__main__':unittest.main()
