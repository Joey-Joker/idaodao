"""Real mall purchases and the original two independent hair dye pity pools."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import struct
import unittest

from fashion_dye_catalog import catalog as dye_catalog
from fashion_protocol import build_set_wire
from gift_pity_rules import QUERY, draw
from native_fashion import Fashion
from native_purchase_store import Offer
from native_role_store import save_roles
from role_fashion_projection import project_role_fashion
from static import test_career_session_integration as roles
from static import test_huanyi_pity_gift as pity_wire
from static import test_native_fashion_advance as fashion_wire
from static import test_native_gifts as gifts
from static import test_native_mall as mall_requests
from static import test_native_select_gifts as select_wire
from static.mall.emulate_empty_actor import CPU, OUTPUT


class QingsiGiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        gifts.GiftTests.setUpClass()

    def test_original_shop_both_thresholds_relogin_and_select_bound_dyes(self):
        case = roles.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], career=5, level=150)
        actor = role['actor_id']
        save_roles(case.root/'offline_roles.json', [role])
        tick = [0.]

        def enter():
            session = case.fresh()
            case.login(session)
            case.select(session, role)
            store = session.active[2].store
            tick[0] = max(tick[0], store.mono_clock()) + 1
            store.mono_clock = session.gifts.clock = lambda: tick[0]
            return session, store

        session, store = enter()
        before = dict(store.state.wallets)
        raw = mall_requests.request([(5700, 100, 66000, 1), (20527, 200, 132000, 0)], actor=actor)
        result = next(x for x in session.handle_request(0x3a6b, raw) if roles.op(x)==0x3a6c)
        self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
        self.assertEqual(store.state.wallets, before | {
            'points':before['points']-132000, 'bound_points':before['bound_points']-66000,
        })
        previous = json.loads(store.path.read_bytes())
        previous['gift_pity'] = {'10635':[40,1]}
        store.path.write_text(json.dumps(previous), encoding='utf8')
        session, store = enter()
        slots = {i.template_id:i.position for i in store.state.items if i.template_id in (2490699,1801586)}
        self.assertEqual(pity_wire.stock(store.state)[2490699], 100)
        self.assertEqual(pity_wire.stock(store.state)[1801586], 200)
        session.gifts.randbelow = lambda size: 2
        for attempt in range(199):
            for index, tid in enumerate((2490699,1801586)):
                if tid==2490699 and attempt>=99:
                    continue
                tick[0] += .25
                request = gifts.request(100+attempt*2+index, slots[tid], actor)
                self.assertEqual(gifts.error(session.handle_request(0x3e80, request)), 0)
        self.assertEqual(store.state.gift_pity, {'10178':[99,0], '10343':[199,0], '10635':[40,1]})
        session, store = enter()
        wire = pity_wire.progress(session.handle_request(QUERY, pity_wire.query(actor, 1)))
        cpu = CPU(wire)
        self.assertEqual(cpu.run(0x3c579d0), (0, len(wire)))
        self.assertEqual(cpu.read(OUTPUT+4,4), 3)
        self.assertEqual(list(struct.iter_unpack('>HHH', wire[8:])), [(10178,99,0),(10343,199,0),(10635,40,1)])
        session.gifts.randbelow = lambda n: self.fail('guaranteed opening called random generator')
        for index, (tid, drop, prize, chosen) in enumerate(((2490699,10178,2490946,2490689),
                                                           (1801586,10343,1801585,2490880))):
            request = gifts.request(900+index, slots[tid], actor)
            packets = session.handle_request(0x3e80, request)
            self.assertEqual(gifts.error(packets), 0)
            self.assertEqual((pity_wire.stock(store.state)[tid],store.state.gift_pity[str(drop)]),(0,[0,1]))
            saved = store.path.read_bytes()
            self.assertEqual(gifts.error(session.handle_request(0x3e80, request)), 0)
            self.assertEqual(store.path.read_bytes(), saved)
            item = next(i for i in store.state.items if i.template_id==prize)
            self.assertEqual(item.flags & 1, 1)
            choice = select_wire.request(tick=910+index, slot=item.position, actor=actor)
            self.assertEqual(gifts.error(session.handle_request(0x3e80, choice)), 0)
            self.assertEqual(pity_wire.stock(store.state)[chosen], 1)
        session, store = enter()
        self.assertEqual(store.state.gift_pity, {'10178':[0,1], '10343':[0,1], '10635':[40,1]})
        self.assertEqual(pity_wire.stock(store.state)[2490683], 298)

    def test_original_weight_boundaries_and_all_rare_choice_dyes_on_wardrobe(self):
        case = gifts.GiftTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        sources = json.loads((Path(__file__).resolve().parents[1]/
                              'static/mall/original_resource_audit_20261111.json').read_bytes())
        controls = {r['id']:r for r in sources['controls']}
        drops = {r['id']:r for r in sources['drops']}
        for tid, control in ((2490699,1014),(1801586,1030)):
            rule = case.gifts['items'][str(tid)]
            offset = 0
            for drop_id in controls[control]['drop_ids']:
                drop = drops[drop_id]
                original = sources['rewards'][str(drop['reward_id'])]
                for ticket in (offset,offset+drop['prob']-1):
                    granted, events, wallets = draw(rule,1,{},lambda size:ticket)
                    self.assertEqual(events[0]['drop_id'], drop_id)
                    self.assertEqual([(g['template_id'],g['count'],g['bound'],q) for g,q in granted],
                                     [(i,n,bool(b),1) for i,n,b in zip(
                                         original['item_ids'],original['item_counts'],original['item_bind'],strict=True)])
                    self.assertEqual(wallets, [])
                offset += drop['prob']
            self.assertEqual(offset,1000)
        mall = case.mall
        store = mall.store
        role = dict(gifts.ROLE, level=150, model='00000000')
        handler = case.handler_for(mall,role)
        wardrobe = Fashion(mall,role,lambda *a,**kw:None)
        dyes = dye_catalog()
        fid = 4047
        outfit = [0]*35
        outfit[17] = fid
        wardrobe.commit(owned={fid:0},sets={1:build_set_wire(outfit).hex()},active=1)
        seen = Counter()
        for prize in (2490946,1801585):
            choices = case.gifts['items'][str(prize)]['choices']
            for choice in choices:
                tick = 1100+sum(seen.values())*2
                selected, = choice['grants']
                dye_id = selected['template_id']
                state = deepcopy(store.state)
                store._deliver(state,Offer(f'fixture.box.{prize}',prize,1,'points',0,1),1)
                price = 10
                store._deliver(state,Offer(f'fixture.dye.{dye_id}',dye_id,price-1,'points',0,1),1)
                store._commit(state)
                mall._restore()
                item = next(i for i in store.state.items if i.template_id==prize)
                case.now[0] += 1
                request = select_wire.request(tick=tick,slot=item.position,indices=(choice['index'],))
                self.assertEqual(gifts.error(handler.handle_request(0x3e80, request)), 0)
                color, = [cid for cid in dyes['basic'][(fid,0)]['configs'] if dyes['colors'][cid]['item']==dye_id]
                dye = struct.pack('>Bi',2,color)+bytes(33)
                body = struct.pack('>iiiBB',1,fid,0,0,1)+dye+struct.pack('>i',77)
                result = wardrobe.handle_request(0x48a, fashion_wire.wardrobe_request(mall.actor,5,body,tick+1))
                self.assertEqual(struct.unpack_from('>i',next(p for p in result if roles.op(p)==0x48b),12)[0], 0)
                self.assertEqual(pity_wire.stock(store.state)[dye_id], 0)
                self.assertIn(dye,[entry[2] for entry in project_role_fashion(store.state)['equip_dyes']])
                seen[dye_id] += 1
        self.assertEqual(len(seen),7)
        self.assertEqual(case.attach().store.state.fashion_dyes,store.state.fashion_dyes)
