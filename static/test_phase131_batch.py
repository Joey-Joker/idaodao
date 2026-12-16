from copy import deepcopy
from dataclasses import asdict,replace
from functools import cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json,struct,unittest
from unittest.mock import Mock,call,patch
import family_contribution_item as contribution
from family_protocol import build_self_contribution
from gift_catalog import load_catalog,reward_grants
from gift_simple_rules import compile_simple,compile_mixed_xiuwei,XIUWEI_LIMIT_SOURCE
from gift_weighted_rules import compile_weighted,draw_weighted
from native_items import NormalItem,build_result,build_used
from native_mall_catalog import MallCatalog
from native_purchase_store import Offer,PurchaseStore,MAX_MONEY
from native_social import _family_contribution
from achievement_events import record_changes
from role_fashion_projection import project_role_fashion
from fashion_protocol import build_set_wire
from static import test_phase114_batch as common
from static import test_phase130_batch as prior
from static.mall import test_contribution_five_agents_20261125 as legacy
from static.test_native_select_gifts import request
from static.test_phase49_original_fixed_bindings import result

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT.parent/'mall_purchase_repair_nine_agents_20261127'
read=lambda p:json.loads(Path(p).read_bytes())
NEW_TOKENS={2002048:(50,200)}

@cache
def resources():return read(OUT/'phase131_batch_baseline_20261203.json'),load_catalog(),MallCatalog()

def planned(rule,batch=1,index=0,edge=False):
    weighted=rule['mode']=='native_weighted_normal'
    grants=[(g,batch if not weighted or g['batch_scaled']else 1)for g in rule['grants']]
    wallets=[dict(currency=g['currency'],count=g['count']*(batch if not weighted or g['batch_scaled']else 1))for g in rule.get('wallet_grants',[])]
    tickets=[];sizes=[];outcomes=[]
    for draw in rule.get('weighted_draws',[]):
        choice=draw['choices'][index];ticket=sum(c['weight']for c in draw['choices'][:index])+(choice['weight']-1 if edge else 0)
        for _ in range(batch if draw['batch_scaled']else 1):
            tickets.append(ticket);sizes.append(draw['total_weight']);grants.extend((g,1)for g in choice['grants']);outcomes.append(dict(control_id=draw['control_id'],drop_id=choice['drop_id'],reward_id=choice['reward_id']))
    return grants,wallets,tickets,sizes,outcomes

def expected(m,g,rule,item,raw,batch,grants,wallets):
    before=m.store.state;draft=deepcopy(before);draft.items.remove(item)
    if item.count>batch:draft.items.append(replace(item,count=item.count-batch))
    bound=int(bool(item.flags&1)or rule['binding']in(1,2));entries=[]
    for i,(grant,quantity)in enumerate(grants):
        flags=bound if grant['bound']is None else grant['bound'];flags=int(bool(flags)or grant['binding']==2);offer=Offer(f'use.{item.template_id}.{bound}.{i}',grant['template_id'],grant['count'],'points',0,flags);m.store._deliver(draft,offer,quantity);entries.append(dict(asdict(offer),quantity=quantity))
    for w in wallets:draft.wallets[w['currency']]=draft.wallets.get(w['currency'],0)+w['count']
    marker=dict(asdict(Offer(f'use.{item.template_id}.{bound}.0',item.template_id,1,'points',0,bound)),quantity=batch)
    draft.receipts[g._request_token(raw)]=dict(lines=entries or[marker]);draft.gift_ready_at={k:v for k,v in draft.gift_ready_at.items()if v>g.clock()}
    if rule['cooldown_ms']:draft.gift_ready_at[item.template_id]=g.clock()+rule['cooldown_ms']/1000
    record_changes(before,draft,m.store);return draft

class BatchRules(unittest.TestCase):
    setUp=common.BatchRules.setUp
    connect=common.BatchRules.connect
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_five_exact_original_rules32_records_and4336_prior_hashes(self):
        b=self.baseline;self.assertEqual((len(self.rules['items']),len(self.rules['unsupported'])),(4341,2127));self.assertEqual(len(b['original_rows']),32)
        self.assertEqual(set(self.rules['items'])-set(b['existing_rule_sha256']),set(b['expected_rules']));self.assertEqual(set(self.rules['unsupported']),set(b['prior_unsupported_ids'])-set(b['expected_rules']))
        for k,v in b['expected_rules'].items():self.assertEqual(self.rules['items'][k],v,k);self.assertEqual(v['script'],b['original_rows'][k]['row']['OtherEffect'])
        for k,v in b['existing_rule_sha256'].items():self.assertEqual(sha256(json.dumps(self.rules['items'][k],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),v,k)
        for k,v in b['original_rows'].items():
            self.assertEqual(len(v['row']),233);self.assertFalse(v['policy']['count_limit_id'])
            if k in b['expected_rules']:self.assertFalse(any(v['row']['nGCDGroupIDArray'])or any(v['row']['fGCDLengthArray']))
        self.assertEqual(contribution.rule(2002048),read(ROOT/'static/gifts/item_gift_rows.json')['items']['2002048'])
        self.assertTrue({'1001338','1001339','1001340'}<=self.rules['unsupported'].keys())

    def test_all_sources_both_flags_default_single_max_full_state_rollback_hot_cold(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                for batch in sorted({0,1,r['batch_max']}):
                    quantity=batch or 1;label=f'full-{tid}-{flags}-{batch}';m,g,_=self.connect(tid,flags=flags,count=quantity,label=label);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();raw=request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,sizes,_=planned(r,quantity);want=expected(m,g,r,before.items[0],raw,quantity,grants,wallets)
                    g.randbelow=Mock(side_effect=tickets)
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase131 grouped save'))as failed:self.assertLess(result(g.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0,self.events[-3:]);self.assertEqual(m.store.state,want);self.assertEqual(g.randbelow.call_args_list,[call(n)for n in sizes]);saved=m.store.path.read_bytes()
                    with patch.object(g,'randbelow',side_effect=AssertionError('receipt drew')):self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
                    self.assertEqual((m.store.state,m.store.path.read_bytes()),(want,saved));cold,h,_=self.connect(tid,flags=flags,count=quantity,label=label);want.items.sort(key=lambda i:i.position);self.assertEqual(cold.store.state,want)
                    with patch.object(h,'randbelow',side_effect=AssertionError('cold receipt drew')):self.assertEqual(result(h.handle_request(0x3e80,raw)),0)
                    self.assertEqual(cold.store.path.read_bytes(),saved)

    def test_all_weight_intervals_both_ends_and_every_actual_branch_both_flags(self):
        ends=0
        for tid in(2220428,2490963):
            r=self.rules['items'][str(tid)];draw,=r['weighted_draws']
            for index in range(len(draw['choices'])):
                for edge in(False,True):
                    grants,_,tickets,sizes,outcomes=planned(r,index=index,edge=edge);rng=Mock(side_effect=tickets);self.assertEqual(draw_weighted(r,1,{},rng),(grants,outcomes));self.assertEqual(rng.call_args_list,[call(n)for n in sizes]);ends+=1
                for flags in(0,1):
                    m,g,_=self.connect(tid,flags=flags,label=f'branch-{tid}-{index}-{flags}');raw=request(slot=7,actor=m.actor,indices=(),amounts=());grants,wallets,tickets,_,_=planned(r,index=index);want=expected(m,g,r,m.store.state.items[0],raw,1,grants,wallets);g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0);self.assertEqual(m.store.state,want)
        self.assertEqual(ends,14)

    def test_all_levels_batches_capacity_and_exact_cooldown_boundaries(self):
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for label,level,batch in(('level',r['min_level']-1,1),('batch',150,r['batch_max']+1)):
                m,g,_=self.connect(tid,label=f'{label}-{tid}',level=level);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                with patch.object(g,'randbelow',side_effect=AssertionError('invalid drew')):self.assertLess(result(g.handle_request(0x3e80,request(slot=7,batch=batch,actor=m.actor,indices=(),amounts=()))),0)
                self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))
            self.mono[0]=100.;limit=self.mall_catalog.policies[tid].stack_limit;m,g,_=self.connect(tid,count=min(2,limit),label=f'cd-{tid}')
            if limit==1:
                draft=deepcopy(m.store.state);m.store._deliver(draft,Offer(f'cd.{tid}',tid,1,'points',0,0),1);m.store._commit(draft);m._restore()
            _,_,tickets,_,_=planned(r);g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0);slot=next(i.position for i in m.store.state.items if i.template_id==tid);raw=request(tick=2,slot=slot,actor=m.actor,indices=(),amounts=());cd=r['cooldown_ms']/1000
            self.mono[0]=100.+cd-.001;before,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertLess(result(g.handle_request(0x3e80,raw)),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved));self.mono[0]=100.+cd;g.randbelow=Mock(side_effect=tickets);self.assertEqual(result(g.handle_request(0x3e80,raw)),0)
            grants=planned(r)[0];totals={}
            for grant,count in grants:totals[grant['template_id']]=totals.get(grant['template_id'],0)+grant['count']*count
            slots=sum((n+self.mall_catalog.policies[k].stack_limit-1)//self.mall_catalog.policies[k].stack_limit for k,n in totals.items())
            if slots>1:
                m,g,_=self.connect(tid,label=f'bag-{tid}',free=[p for p in range(32)if p!=7][:slots-2]);m.persist();before,saved=deepcopy(m.store.state),m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets);self.assertLess(result(g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(before,saved))

    def test_all_wallet_caps_and_xiuwei_passive_complete_credit_and_original_notice(self):
        from native_system_chat import build_system_chat
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)];_,wallets,tickets,_,_=planned(r);caps={v['currency']:v['maximum']for v in r.get('wallet_capacity_checks',[])};caps['bound_points']=MAX_MONEY
            for w in wallets:
                currency,credit=w['currency'],w['count']
                for over in(0,1):
                    m,g,_=self.connect(tid,label=f'cap-{tid}-{currency}-{over}');draft=deepcopy(m.store.state);draft.wallets[currency]=caps[currency]-credit+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes();g.randbelow=Mock(side_effect=tickets);packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                    if over:
                        self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                        if currency=='xiuwei':self.assertIn(build_system_chat('空余修为槽不足1000000。',server_time=int(self.wall[0])),packets)
                    else:self.assertEqual((result(packets),m.store.state.wallets[currency]),(0,caps[currency]))
        for tid in(1200031,1200032):
            r=self.rules['items'][str(tid)];maximum=next(v['maximum']for v in r['wallet_capacity_checks']if v['currency']=='xiuwei')
            for over in(0,1):
                m,g,_=self.connect(tid,label=f'passive-{tid}-{over}');draft=deepcopy(m.store.state);draft.wallets['xiuwei']=maximum-1250000+over;m.store._commit(draft);m._restore();saved=m.store.path.read_bytes()
                with patch('pet_passive.max_effect',return_value=25):packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()))
                if over:self.assertLess(result(packets),0);self.assertEqual((m.store.state,m.store.path.read_bytes()),(draft,saved))
                else:self.assertEqual((result(packets),m.store.state.wallets['xiuwei']),(0,maximum))

    def test_money38_fields_and_separate_xiuwei_notification(self):
        from money_protocol import build_money_sync
        from jingmai_protocol import build_xiuwei_sync
        from gift_simple_rules import MONEY
        kinds={v:k for k,v in MONEY.items()}
        for tid in self.baseline['candidate_ids']:
            r=self.rules['items'][str(tid)]
            for flags in(0,1):
                m,g,_=self.connect(tid,flags=flags,label=f'wire-{tid}-{flags}');m.money_template=build_money_sync(m.actor,range(1000,1038),negative=range(38),weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],accumulated=[(i,i+6,0,i+7,0)for i in range(38)]);wire=bytearray(m.money());_,wallets,tickets,_,_=planned(r)
                for w in wallets:
                    if w['currency']!='xiuwei':struct.pack_into('>Q',wire,20+kinds[w['currency']]*8,m.store.state.wallets.get(w['currency'],0)+w['count'])
                g.randbelow=Mock(side_effect=tickets);packets=g.handle_request(0x3e80,request(slot=7,actor=m.actor,indices=(),amounts=()));self.assertEqual(result(packets),0)
                if wallets:self.assertIn(bytes(wire),packets)
                for w in wallets:
                    if w['currency']=='xiuwei':self.assertIn(build_xiuwei_sync(m.store.state.wallets['xiuwei']),packets)

    def test_exact_compiler_scripts_conditions_costs_and_weighted_controls_stay_guarded(self):
        rows=read(ROOT/'static/gifts/item_gift_rows.json')['items'];pol=read(ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json');bindings={int(k):v['binding']for k,v in pol.items()};audit=read(ROOT/'static/mall/original_resource_audit_20261111.json');audit['item_policies']=pol;limits=read(XIUWEI_LIMIT_SOURCE)['tables']['xiuwei_limits']
        for tid in self.baseline['candidate_ids']:
            row=rows[str(tid)]
            for change in(dict(condition='return UnknownCondition()'),dict(other_effect=row['other_effect']+'UnknownCall()'),dict(cost_item=1),dict(other_batch_effect='UnknownCall()')):
                with self.assertRaises(ValueError):
                    if tid in(1200031,1200032):compile_mixed_xiuwei(dict(row,**change),self.mall_catalog.items,bindings,audit['money_limits'],limits)
                    elif tid in(2220428,2490963):compile_weighted(dict(row,**change),self.mall_catalog.items,audit)
                    else:compile_simple(dict(row,**change),self.mall_catalog.items,bindings,money_limits=audit['money_limits'])
        for tid in(2220428,2490963):
            bad=deepcopy(audit);control=self.rules['items'][str(tid)]['weighted_draws'][0]['control_id'];next(v for v in bad['controls']if v['id']==control)['type']=5
            with self.assertRaises(ValueError):compile_weighted(rows[str(tid)],self.mall_catalog.items,bad)

class BatchSessions(unittest.TestCase):
    make_fixture=prior.BatchSessions.make_fixture
    enter=prior.BatchSessions.enter
    packet=prior.BatchSessions.packet
    cold=prior.BatchSessions.cold
    advance=prior.BatchSessions.advance
    unchanged=prior.BatchSessions.unchanged
    replay=prior.BatchSessions.replay
    source=prior.BatchSessions.source
    gift=prior.BatchSessions.gift
    move_raw=prior.BatchSessions.move_raw
    wear=prior.BatchSessions.wear
    collect=prior.BatchSessions.collect
    ack=prior.BatchSessions.ack
    @classmethod
    def setUpClass(cls):cls.baseline,cls.rules,cls.mall_catalog=resources()

    def test_actual_parent_four_appearances_mount_collection_and_new_contribution_token_cold(self):
        from timed_fashion_catalog import aliases
        for flags in(0,1):
            f,s,m,base=self.make_fixture(family=True)
            try:
                history=[self.source(f,s,m,3000207,flags)];owned={};ids=[0]*35
                for item in[i for i in m.store.state.items if str(i.template_id)in self.baseline['original_equipment']]:
                    row=self.baseline['original_equipment'][str(item.template_id)];alias=aliases()[str(item.template_id)];slot=row['positions'][0];self.assertEqual((alias['positions'],alias['duration']),(row['positions'],row['expire_duration']));end=int(f.wall[0])+alias['duration'];raw=self.move_raw(f,(2,item.position),((1,8)[flags],slot));before,saved=deepcopy(m.store.state),m.store.path.read_bytes()
                    with patch('native_purchase_store.os.replace',side_effect=OSError('phase131 legacy collection'))as failed:self.assertLess(self.ack(s.handle_request(0x3e80,raw)),0)
                    self.assertTrue(failed.called);self.unchanged(m,before,saved);packets=s.handle_request(0x3e80,raw);self.assertEqual((self.ack(packets),result(packets)),(0,0));self.assertNotIn(item.guid,{i.guid for i in m.store.state.items});self.assertEqual(m.store.state.fashion_owned[alias['fashion_id']],end);self.assertEqual(m.store.state.wallets,before.wallets);after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,after,saved);owned[alias['fashion_id']]=(alias,end);ids[slot-16]=alias['fashion_id']
                self.assertEqual(len(owned),4);item=next(i for i in m.store.state.items if i.template_id==4013105);_,_,alias,end=self.collect(f,s,m,item,legacy=bool(flags),failure=True);owned[alias['fashion_id']]=(alias,end);ids[alias['positions'][0]-16]=alias['fashion_id'];s.fashion.commit(sets={1:build_set_wire(ids).hex()},active=1)
                token=next(i for i in m.store.state.items if i.template_id==2002048);self.assertEqual(token.count,3);self.advance(f);f.tick+=1;raw=request(tick=f.tick,slot=token.position,batch=3,actor=f.actor,indices=(),amounts=());before,saved=deepcopy(m.store.state),m.store.path.read_bytes();family=s.social.family_for(m.actor);key=f"{family['id']:016x}";credit=_family_contribution(before.social,key)
                with patch('native_purchase_store.os.replace',side_effect=OSError('phase131 actual token'))as failed:
                    with self.assertRaises(OSError):s.handle_request(0x3e80,raw)
                self.assertTrue(failed.called);self.unchanged(m,before,saved);packets=s.handle_request(0x3e80,raw);self.assertEqual(result(packets),0);self.assertIn(build_self_contribution(credit+150,notify=True),packets);self.assertEqual(_family_contribution(m.store.state.social,key),credit+150);self.assertFalse(any(i.guid==token.guid for i in m.store.state.items));after,saved=deepcopy(m.store.state),m.store.path.read_bytes();self.assertEqual(result(s.handle_request(0x3e80,raw)),0);self.unchanged(m,after,saved)
                s,m=self.cold(f,s,m);self.replay(s,m,history);self.assertEqual(m.store.state.fashion_owned[alias['fashion_id']],end);self.assertEqual(_family_contribution(m.store.state.social,key),credit+150)
                for fid,(alias,end)in owned.items():
                    self.assertEqual(m.store.state.fashion_owned[fid],end)
                    for slot in alias['positions']:
                        self.assertEqual(project_role_fashion(m.store.state,now=end-1)['equipment'][slot],alias['canonical_template']);self.assertEqual(project_role_fashion(m.store.state,now=end)['equipment'][slot],0)
            finally:s.close()

class ContributionToken(unittest.TestCase):
    setUp=legacy.ContributionTests.setUp
    fixture=legacy.ContributionTests.fixture
    @classmethod
    def setUpClass(cls):cls.catalog=MallCatalog()

    def raw(self, mall, *, position=0, tick=1, batch=1, **kwargs):
        return request(actor=mall.actor, slot=position, tick=tick, batch=batch, indices=(), amounts=(), **kwargs)

    def unchanged(self, mall, before, saved):
        self.assertEqual(mall.store.state, before)
        self.assertEqual(mall.store.path.read_bytes(), saved)

    def paid(self, owner, mall, raw, item, quantity):
        before = deepcopy(mall.store.state)
        expected = deepcopy(before)
        points, cooldown = NEW_TOKENS[item.template_id]
        expected.social['item_contributions'][legacy.KEY] = expected.social['item_contributions'].get(legacy.KEY, 0) + points * quantity
        expected.items.remove(item)
        if item.count > quantity:
            expected.items.append(replace(item, count=item.count - quantity))
        token = f'familycont.{owner.session_nonce}.{sha256(raw).hexdigest()}'
        offer = Offer(f'familycont.{item.template_id}', item.template_id, 1, 'points', 0, item.flags & 1)
        expected.receipts[token] = dict(lines=[dict(asdict(offer), quantity=quantity)])
        expected.gift_ready_at[item.template_id] = mall.store.mono_clock() + cooldown / 1000
        packets = contribution.handle(owner, 0x3e80, raw)
        self.assertEqual(mall.store.state, expected)
        self.assertIn(build_result(3, 0, item.template_id, 99), packets)
        self.assertIn(build_used(item.template_id, quantity, item.flags & 1), packets)
        self.assertIn(build_self_contribution(_family_contribution(expected.social, legacy.KEY), notify=True), packets)
        saved = mall.store.path.read_bytes()
        self.assertEqual(contribution.handle(owner, 0x3e80, raw), packets)
        self.unchanged(mall, expected, saved)
        return packets

    def test_three_tiers_both_flags_default_single_and999_exact_complete_state(self):
        for tid in NEW_TOKENS:
            for flags in (0, 1):
                for batch in (0, 1, 999):
                    with self.subTest(tid=tid, flags=flags, batch=batch):
                        item = NormalItem(tid, 100, 999, 0, flags=flags)
                        mall, owner, _ = self.fixture([item], name=f'{tid}-{flags}-{batch}')
                        self.paid(owner, mall, self.raw(mall, batch=batch), item, batch or 1)

    def test_no_guild_duel_and_each_original_restricted_buff_reject_atomically(self):
        for tid in NEW_TOKENS:
            mall, owner, _ = self.fixture([NormalItem(tid, 100, 1, 0, flags=1)], name=str(tid))
            mall.persist()
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            owner.social.family_for = lambda actor: None
            self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
            owner.social.family_for = lambda actor: dict(id=legacy.FAMILY)
            owner.player_combat = SimpleNamespace(lease=SimpleNamespace(token='phase80-duel'),
                manager=SimpleNamespace(relations=SimpleNamespace(members={'phase80-duel'})))
            self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
            owner.player_combat = None
            for restricted in (30001, 30002, 3401):
                buff = Mock(side_effect=lambda state, actor, tid, now: tid == restricted)
                owner.active[0].entry_skills = SimpleNamespace(state={}, clock=lambda: 100., _buff=buff)
                self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
                self.assertIn(restricted, [call.args[2] for call in buff.call_args_list])
                self.unchanged(mall, before, saved)
            owner.active[0].entry_skills = None
            self.paid(owner, mall, self.raw(mall), before.items[0], 1)

    def test_independent50_and200ms_cooldowns_exact_boundary_and_reload(self):
        items = [NormalItem(tid, 100 + n, 3, n, flags=1) for n, tid in enumerate(NEW_TOKENS)]
        mall, owner, _ = self.fixture(items)
        for item in items:
            self.paid(owner, mall, self.raw(mall, position=item.position, tick=item.position + 1), item, 1)
        loaded, cold, _ = self.fixture(nonce='phase80-cold')
        self.assertEqual(loaded.store.state, mall.store.state)
        for n, (tid, (_, cooldown)) in enumerate(NEW_TOKENS.items()):
            self.now[1] = 100. + cooldown / 1000 - .001
            self.now[0] = 1795579200. + cooldown / 1000 - .001
            before, saved = deepcopy(loaded.store.state), loaded.store.path.read_bytes()
            raw = self.raw(loaded, position=n, tick=100+n)
            self.assertEqual(result(contribution.handle(cold, 0x3e80, raw)), -120008)
            self.unchanged(loaded, before, saved)
            self.now[1] = 100. + cooldown / 1000
            self.now[0] = 1795579200. + cooldown / 1000
            item = next(i for i in loaded.store.state.items if i.template_id == tid)
            self.paid(cold, loaded, raw, item, 1)

    def test_combined_personal_int32_exact_cap_and_one_over_without_seniority(self):
        for tid, (points, _) in NEW_TOKENS.items():
            for extra in (0, 1):
                mall, owner, _ = self.fixture([NormalItem(tid, 100, 1, 0, flags=1)], name=f'{tid}-{extra}')
                draft = deepcopy(mall.store.state)
                from actor_activity_state import day_start
                draft.social['salary_day'] = day_start(self.now[0])
                draft.social['salary_contributions'][legacy.KEY] = 12
                draft.social['item_contributions'][legacy.KEY] = 2**31 - 1 - 12 - points + extra
                mall.store._commit(draft); mall._restore()
                before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
                if extra:
                    self.assertEqual(result(contribution.handle(owner, 0x3e80, self.raw(mall))), -120008)
                    self.unchanged(mall, before, saved)
                else:
                    self.paid(owner, mall, self.raw(mall), before.items[0], 1)
                    self.assertEqual(_family_contribution(mall.store.state.social, legacy.KEY), 2**31 - 1)

    def test_all_three_write_failures_stale_new_and_replay_template_identity(self):
        import native_inventory_store
        for tid in NEW_TOKENS:
            name = str(tid)
            mall, owner, _ = self.fixture([NormalItem(tid, 100, 2, 0, flags=1)], name=name)
            mall.persist()
            stale, other, _ = self.fixture(name=name, nonce='stale')
            before, saved = deepcopy(mall.store.state), mall.store.path.read_bytes()
            raw = self.raw(mall)
            with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('phase80 contribution failure')) as fail:
                with self.assertRaisesRegex(OSError, 'phase80 contribution failure'):
                    contribution.handle(owner, 0x3e80, raw)
            fail.assert_called_once()
            self.unchanged(mall, before, saved)
            self.paid(owner, mall, raw, before.items[0], 1)
            latest = mall.store.path.read_bytes()
            self.assertEqual(result(replies := contribution.handle(other, 0x3e80, raw)), -120008)
            self.assertIn(build_result(3, -120008, tid, 99), replies)
            self.assertEqual(stale.store.path.read_bytes(), latest)
            # A stale receipt still carries its own template even after the old bag slot changes.
            reader, replay_owner, _ = self.fixture(name=name, nonce=owner.session_nonce)
            draft = deepcopy(mall.store.state)
            draft.items = [replace(i, template_id=9554005) if i.template_id == tid else i for i in draft.items]
            mall.store._commit(draft); mall._restore()
            snapshot = deepcopy(reader.store.state)
            replies = contribution.handle(replay_owner, 0x3e80, raw, replay_only=True)
            self.assertIn(build_result(3, -120008, tid, 99), replies)
            self.assertEqual(reader.store.state, snapshot)
            self.assertEqual(reader.store.path.read_bytes(), mall.store.path.read_bytes())
