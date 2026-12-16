"""Portable shop through the real role, pet, inventory, and wallet handlers."""
from copy import deepcopy
import json
import struct
import unittest
from unittest.mock import patch

from native_items import NormalItem
from native_pet_shop import OPEN_ATTRIBUTE, shelves
from static import test_career_session_integration as roles
from static import test_native_gifts as gifts
from static import test_sisi_niuyin_gifts as fixtures
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


class PetShopTests(unittest.TestCase):
    def setUp(self):
        enter = self.enter

        def enable_and_enter():
            (self.case.root / 'offline_identity_rules.json').write_text(json.dumps({
                'version': 1, 'enabled': True, 'policy': 'offline-original-cost-identity-v1',
            }), encoding='utf-8')
            enter()

        self.enter = enable_and_enter
        fixtures.SisiNiuyinTests.setUp(self)
        self.enter = enter
        self.sequence = 6000
        self.scene_ready()

    enter = fixtures.SisiNiuyinTests.enter

    def request(self, mid, body):
        self.sequence += 1
        return struct.pack('>IIQQI', 28 + len(body), mid, self.sequence, self.actor, mid) + body

    def send(self, mid, body):
        return self.session.handle_request(mid, self.request(mid, body))

    def scene_ready(self):
        return self.send(0xd47, struct.pack('>III', self.session.travel.location['map_id'], 0, 0))

    def seed(self, *items, clear_bag=False, **balances):
        proposed = deepcopy(self.store.state)
        if clear_bag:
            proposed.items.clear()
        proposed.items.extend(items)
        proposed.wallets.update(balances)
        self.store._commit(proposed)
        self.session.active[2]._restore()

    def adopt_shop_pet(self):
        cage = NormalItem(30101251, 0x7788, 1, 0, flags=1)
        self.seed(cage, clear_bag=True)
        replies = self.session.handle_request(0x3e80, gifts.request(self.sequence + 1, 0, self.actor))
        self.sequence += 1
        self.assertEqual(self.item_error(replies), 0)
        pet, = self.session.identity.pets.state['owned'].values()
        self.assertIn({'skill_id': 10061, 'max_level': 1}, pet['common_skills'])
        return pet['rid']

    def enable_shop_pet(self):
        rid = self.adopt_shop_pet()
        replies = self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))
        self.assertEqual(self.entitlement(replies), 1)
        return rid

    def entitlement(self, replies):
        packet = next(p for p in replies if roles.op(p) == 0xc63)
        return struct.unpack_from('>i', packet, 12 + 4 * OPEN_ATTRIBUTE)[0]

    def item_error(self, replies, action=3):
        reply = next(p for p in replies if roles.op(p) == 0x3e81 and p[12] == action)
        return struct.unpack_from('>i', reply, 13)[0]

    def shop_open(self):
        return self.send(0x37de, struct.pack('>BQI', 1, 0, 10))

    def buy_request(self, shelf, count=1):
        return self.request(0x37de, struct.pack('>BQIiI', 2, 0, 10, shelf, count))

    def error(self, packets, action=2):
        reply = next(p for p in packets if roles.op(p) == 0x37dd and p[12] == action)
        return struct.unpack_from('>i', reply, 25 if action == 1 else 41)[0]

    def assert_lantern_pet_mall_chain(self, choice, template, name):
        from static import test_native_mall as mall_wire
        from static import test_native_select_gifts as select_wire
        from static.test_inventory_discard import request as discard
        from native_purchase_store import Offer

        def count(tid):
            return sum(item.count for item in self.store.state.items if item.template_id==tid)

        self.sequence += 1
        checkout = mall_wire.request([(9389,2,41600,1),(124,1,50,1)],
                                     tick=self.sequence,actor=self.actor)
        wallet = self.store.state.wallets['bound_points']
        packets = self.session.handle_request(0x3a6b,checkout)
        ack = next(p for p in packets if roles.op(p)==0x3a6c)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
        self.assertEqual(self.store.state.wallets['bound_points'],wallet-41650)
        self.assertEqual((count(1801423),count(30105002)),(2,1))
        for _ in range(2):
            self.sequence += 1
            fixtures.SisiNiuyinTests.open(self,self.sequence,1801423)
        self.assertEqual((count(1801423),count(1801418)),(0,104))
        self.send(0x37de,struct.pack('>BQI',1,0,4259))
        exchange = self.request(0x37de,struct.pack('>BQIiI',2,0,4259,14399,1))
        self.assertEqual(self.error(self.session.handle_request(0x37de,exchange)),0)
        self.assertEqual((count(1801418),count(3000326)),(29,1))
        before = self.store.path.read_bytes()
        self.assertEqual(self.error(self.session.handle_request(0x37de,exchange)),0)
        self.assertEqual(self.store.path.read_bytes(),before)
        draft = deepcopy(self.store.state)
        self.store._deliver(draft,Offer('fixture.second.lantern.order',1801418,75,'points',0,1),1)
        self.store._commit(draft)
        self.session.active[2]._restore()
        before = self.store.path.read_bytes()
        self.assertLess(self.error(self.send(0x37de,struct.pack('>BQIiI',2,0,4259,14399,1))),0)
        self.assertEqual(self.store.path.read_bytes(),before)

        box = next(item for item in self.store.state.items if item.template_id==3000326)
        self.sequence += 1
        choose = select_wire.request(self.sequence,box.position,self.actor,indices=(choice,))
        self.assertEqual(self.item_error(self.session.handle_request(0x3e80,choose)),0)
        cage = next(item for item in self.store.state.items if item.template_id==template)
        self.assertEqual((cage.count,cage.flags),(1,1))
        self.sequence += 1
        use = gifts.request(self.sequence,cage.position,self.actor)
        born = self.session.handle_request(0x3e80,use)
        self.assertEqual(self.item_error(born),0)
        self.assertTrue(any(roles.op(p)==0x48dd and p[12]==3 for p in born))
        self.assertEqual((count(template),count(3000326)),(0,0))
        pet, = self.session.identity.pets.state['owned'].values()
        self.assertEqual((pet['type_id'],pet['name'],pet['gender']),(template,name,1))
        self.assertEqual({s['skill_id'] for s in pet['common_skills']},{10061,10602})
        rid = pet['rid']
        before = self.store.path.read_bytes()
        replay = self.session.handle_request(0x3e80,use)
        self.assertEqual(self.item_error(replay),0)
        self.assertTrue(any(roles.op(p)==0x48dd and p[12]==1 for p in replay))
        self.assertEqual(self.store.path.read_bytes(),before)

        ordinary = self.store.state.bag_slots
        enable = self.request(0x48db,struct.pack('>BQiB',9,rid,1,1))
        enabled = self.session.handle_request(0x48db,enable)
        self.assertEqual(self.entitlement(enabled),1)
        self.assertEqual(self.store.state.bag_slots,ordinary+8)
        self.assertEqual(next(p[20:24] for p in enabled if roles.op(p)==0x6f5),struct.pack('>i',ordinary+308))
        saved = self.store.path.read_bytes()
        replay = self.session.handle_request(0x48db,enable)
        self.assertEqual(next(p[20:24] for p in replay if roles.op(p)==0x6f5),struct.pack('>i',ordinary+308))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.error(self.shop_open(),1),0)
        clock = [int(self.session.identity.clock())]
        self.session.identity.clock = lambda:clock[0]
        follow = struct.pack('>BiQiiiQ',4,1,rid,0,90011,0,self.actor)
        ack = next(p for p in self.send(0x48db,follow) if roles.op(p)==0x48dc)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
        clock[0] += 60
        self.session.identity.pets.poll_replies()
        def vitality():
            return self.session.identity.pets.state['owned'][str(rid)]['vitality']['current']
        self.assertEqual(vitality(),355)
        feed = self.request(0x48db,struct.pack('>BQii',10,rid,30105002,1))
        ack = next(p for p in self.session.handle_request(0x48db,feed) if roles.op(p)==0x48dc)
        self.assertEqual(struct.unpack_from('>i',ack,12)[0],0)
        self.assertEqual((vitality(),count(30105002)),(360,0))
        before = self.store.path.read_bytes()
        self.session.handle_request(0x48db,feed)
        self.assertEqual(self.store.path.read_bytes(),before)
        from native_identity import Identity
        with patch('native_identity.Identity', lambda *args, **kwargs: Identity(
                *args, **kwargs, clock=lambda:clock[0])):
            self.enter()
        self.assertEqual(self.entitlement(self.scene_ready()),1)
        self.assertEqual(self.error(self.shop_open(),1),0)
        self.assertEqual(vitality(),360)
        pet, = self.session.identity.pets.state['owned'].values()
        self.assertEqual((pet['rid'],pet['type_id'],pet['name']),(rid,template,name))
        self.assertEqual(self.store.state.bag_slots,ordinary+8)

        occupied = {item.position for item in self.store.state.items}
        self.seed(*(NormalItem(1001913,0x8100+slot,1,slot,flags=1)
                    for slot in range(ordinary) if slot not in occupied),
                  NormalItem(2220250,0x9000,1,ordinary+8,flags=1))
        self.sequence += 1
        cart = mall_wire.request([(128,1,4800,1)],tick=self.sequence,actor=self.actor)
        replies = self.session.handle_request(0x3a6b,cart)
        self.assertEqual(next(p[12:16] for p in replies if roles.op(p)==0x3a6c),bytes(4))
        bag, = (i for i in self.store.state.items if i.template_id==9554009)
        self.assertEqual(bag.position,ordinary)
        disable = struct.pack('>BQiB',9,rid,1,0)
        saved = self.store.path.read_bytes()
        failed = self.send(0x48db,disable)
        self.assertEqual(next(p[12:16] for p in failed if roles.op(p)==0x48dc),struct.pack('>i',-120008))
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.store.state.bag_slots,ordinary+8)

        filler = next(i for i in self.store.state.items if i.template_id==1001913)
        self.sequence += 1
        deleted = self.session.handle_request(0x3e80,discard(position=filler.position,tick=self.sequence,actor=self.actor))
        self.assertEqual(self.item_error(deleted,action=2),0)
        replies = self.send(0x48db,disable)
        self.assertEqual(next(p[12:16] for p in replies if roles.op(p)==0x48dc),bytes(4))
        self.assertEqual(self.store.state.bag_slots,ordinary)
        self.assertEqual({item.guid:item.position for item in self.store.state.items if item.guid in (bag.guid,0x9000)},
                         {bag.guid:filler.position,0x9000:ordinary})
        self.sequence += 1
        installed = self.session.handle_request(0x3e80,gifts.request(self.sequence,filler.position,self.actor))
        self.assertEqual(self.item_error(installed),0)
        self.assertEqual(self.store.state.bag_slots,ordinary+18)
        self.send(0x48db,struct.pack('>BQiB',9,rid,1,1))
        self.assertEqual(self.store.state.bag_slots,ordinary+26)

    def test_mall_coin_lantern_tiger_adoption_and_use(self):
        self.assert_lantern_pet_mall_chain(0,30108030,'灯魁·寿桃老虎')

    def test_mall_coin_lantern_lion_adoption_and_use(self):
        self.assert_lantern_pet_mall_chain(1,30108031,'灯魁·莲花狮子')

    def test_paid_gongsun_uses_native_ground_show_and_costs_five_pet_vitality(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from native_identity import Identity

        self.seed(bound_points=60000,clear_bag=True)
        self.sequence += 1
        self.assertEqual(fixtures.SisiNiuyinTests.buy(self,self.sequence,[(2051,1,58800,1)]),0)
        cage, = [i for i in self.store.state.items if i.template_id==30101331]
        self.sequence += 1
        birth = self.session.handle_request(0x3e80,gifts.request(self.sequence,cage.position,self.actor))
        self.assertEqual(self.item_error(birth),0)
        puppet, = self.session.identity.pets.state['owned'].values()
        rid = puppet['rid']
        key = str(rid)
        clock = [int(self.session.identity.clock())]
        self.session.identity.clock = lambda:clock[0]
        location = self.session.travel.current_location()
        position = (location['x']+100,location['y'],location['z'],0)

        def request(point=position, skill=90002):
            return self.request(0x48db,struct.pack('>BiQiii4i',4,1,rid,0,skill,1,*point))

        def result(packets):
            reply = next(p for p in packets if roles.op(p)==0x48dc)
            return struct.unpack_from('>iBQii4i',reply,12)

        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.session.handle_request(0x48db,request()))[0],-120008)
        self.assertEqual(self.store.path.read_bytes(),saved)
        change = self.send(0x48db,struct.pack('>BQiB',9,rid,2,1))
        status = next(p for p in change if roles.op(p)==0x48dc)
        self.assertEqual(struct.unpack_from('>iBQiB',status,12),(0,9,rid,2,1))
        self.assertEqual(self.session.identity.pets.state['owned'][key]['status_mask'] & 2,2)
        saved = self.store.path.read_bytes()
        for invalid in (request((position[0]+1000,*position[1:])),request(skill=90001)):
            self.assertEqual(result(self.session.handle_request(0x48db,invalid))[0],-120008)
        self.assertEqual(self.store.path.read_bytes(),saved)

        raw = request()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):
                self.session.handle_request(0x48db,raw)
        self.assertEqual(self.store.path.read_bytes(),saved)
        player = deepcopy(self.store.state.identity['vitality'])
        packets = self.session.handle_request(0x48db,raw)
        self.assertEqual(result(packets),(0,4,rid,90002,1,*position))
        vitality = next(p for p in packets if roles.op(p)==0x48dd and p[12]==12)
        self.assertEqual(struct.unpack_from('>Qii',vitality,13),(rid,355,360))
        self.assertEqual(self.store.state.identity['vitality'],player)
        saved = self.store.path.read_bytes()
        repeated = self.session.handle_request(0x48db,raw)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertFalse(any(roles.op(p)==0x48dc for p in repeated))
        self.assertEqual(self.session.identity.pets.state['owned'][key]['vitality']['current'],355)

        clock[0] += 19
        with patch('native_identity.Identity',side_effect=lambda *a,**kw:Identity(*a,clock=lambda:clock[0],**kw)):
            self.enter()
        timers = [row for p in self.scene_ready() if roles.op(p)==0x4269
                  for row in decode_cooldown(p)[1] if row.id==2125001]
        self.assertEqual(timers,[CooldownRow(5,2125001,1000,20000)])
        stored = self.session.identity.pets.state['owned'][key]
        self.assertEqual((stored['vitality']['current'],stored['status_mask'] & 2),(355,2))
        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.session.handle_request(0x48db,request()))[0],-120008)
        self.assertEqual(self.store.path.read_bytes(),saved)
        clock[0] += 1
        self.assertEqual(result(self.session.handle_request(0x48db,request()))[0],0)
        self.assertEqual(self.session.identity.pets.state['owned'][key]['vitality']['current'],350)

        clock[0] += 20
        draft = deepcopy(self.store.state)
        exhausted = draft.identity['activities']['pets']['owned'][key]['vitality']
        exhausted.update(current=4,last_update=clock[0],next_restore=clock[0]+60)
        self.store._commit(draft)
        saved = self.store.path.read_bytes()
        self.assertEqual(result(self.session.handle_request(0x48db,request()))[0],-120008)
        self.assertEqual(self.store.path.read_bytes(),saved)

    def test_mall_gongsun_puppet_enables_extra_slots_and_original_portable_shop(self):
        self.seed(bound_points=60000,bound_silver=500,clear_bag=True)
        self.sequence += 1
        self.assertEqual(fixtures.SisiNiuyinTests.buy(self,self.sequence,[(2051,1,58800,1)]),0)
        self.assertEqual(self.store.state.wallets['bound_points'],1200)
        cage, = [i for i in self.store.state.items if i.template_id==30101331]
        self.sequence += 1
        birth = self.session.handle_request(0x3e80,gifts.request(self.sequence,cage.position,self.actor))
        self.assertEqual(self.item_error(birth),0)
        puppet, = self.session.identity.pets.state['owned'].values()
        self.assertEqual({skill['skill_id'] for skill in puppet['common_skills']},{10001,10061,90002})
        self.assertEqual(self.store.state.bag_slots,32)
        enabled = self.send(0x48db,struct.pack('>BQiB',9,puppet['rid'],1,1))
        self.assertEqual(self.entitlement(enabled),1)
        self.assertEqual(self.store.state.bag_slots,36)
        self.enter()
        self.scene_ready()
        self.assertEqual(self.store.state.bag_slots,36)
        self.assertEqual(self.error(self.shop_open(),1),0)
        self.assertEqual(self.error(self.session.handle_request(0x37de,self.buy_request(3003))),0)
        self.assertTrue(any(i.template_id==30102001 for i in self.store.state.items))
        self.assertEqual(self.store.state.wallets['bound_silver'],0)
        disabled = self.send(0x48db,struct.pack('>BQiB',9,puppet['rid'],1,0))
        self.assertEqual(self.entitlement(disabled),0)
        self.assertEqual(self.store.state.bag_slots,32)
        self.assertEqual(self.error(self.shop_open(),1),-1)

    def test_mall_wolf_shortens_original_map_teleport_cooldown(self):
        from cooldown_protocol import CooldownRow, decode_cooldown
        from native_purchase_store import PurchaseStore
        from native_travel_catalog import route

        self.seed(bound_points=40000,bound_silver=1000)
        self.sequence += 1
        self.assertEqual(fixtures.SisiNiuyinTests.buy(self,self.sequence,[(212,2,19600,1)]),0)
        self.assertEqual(self.store.state.wallets['bound_points'],20400)
        for _ in range(2):
            cage = next(item for item in self.store.state.items if item.template_id==30101231)
            self.sequence += 1
            replies = self.session.handle_request(0x3e80,gifts.request(self.sequence,cage.position,self.actor))
            self.assertEqual(self.item_error(replies),0)
        wolves = list(self.session.identity.pets.state['owned'].values())
        self.assertEqual(len(wolves),2)
        self.assertTrue(all(10051 in {skill['skill_id'] for skill in pet['common_skills']} for pet in wolves))
        clock = [int(self.store.wall_clock())]
        self.store.wall_clock = lambda:clock[0]
        travel_clock = [0]
        self.session.travel.clock = lambda:travel_clock[0]

        def teleport(point, error=0):
            packets = self.send(0x4e25,struct.pack('>Ii',point,0))
            ack = next(p for p in packets if roles.op(p)==0x4e26)
            self.assertEqual(struct.unpack_from('>Ii',ack,12),(point,error))
            self.assertEqual(0x3fd in [roles.op(p) for p in packets],error==0)
            return packets

        def assert_timer(packets, remaining, total):
            timers = [row for p in packets if roles.op(p)==0x4269
                      for row in decode_cooldown(p)[1] if row.id==2105001]
            self.assertEqual(timers,[CooldownRow(1,2105001,remaining,total)])

        teleport(39)
        self.assertNotIn('map_teleport_cooldown',self.store.state.travel)
        assert_timer(self.scene_ready(),780000,780000)
        self.assertEqual(self.store.state.travel['location'],route(39)['location'])
        self.assertEqual(self.store.state.wallets['bound_silver'],925)

        for wolf in wolves:
            packets = self.send(0x48db,struct.pack('>BQiB',9,wolf['rid'],1,1))
            reply = next(p for p in packets if roles.op(p)==0x48dc)
            self.assertEqual(struct.unpack_from('>iBQiB',reply,12),(0,9,wolf['rid'],1,1))
        clock[0] += 779
        before = self.store.path.read_bytes()
        assert_timer(teleport(1,-129009),1000,780000)
        self.assertEqual(self.store.path.read_bytes(),before)
        clock[0] += 1

        teleport(1)
        self.assertEqual(self.store.state.travel['pending']['map_teleport_cooldown']['duration_ms'],720000)
        travel_clock[0] += 60
        self.assertTrue(self.session.travel.poll_replies())
        self.scene_ready()
        self.assertEqual(self.store.state.travel['location'],route(39)['location'])
        self.assertEqual(self.store.state.wallets['bound_silver'],925)
        self.assertEqual(self.store.state.travel['map_teleport_cooldown']['duration_ms'],780000)

        teleport(1)
        assert_timer(self.scene_ready(),720000,720000)
        self.assertEqual(self.store.state.travel['location'],route(1)['location'])
        self.assertEqual(self.store.state.wallets['bound_silver'],924)
        clock[0] += 719
        before = deepcopy(self.store.state.travel['map_teleport_cooldown'])
        with patch('native_mall.PurchaseStore',side_effect=lambda *a,**kw:PurchaseStore(*a,wall_clock=lambda:clock[0],**kw)):
            self.enter()
        assert_timer(self.scene_ready(),1000,720000)
        self.assertEqual(self.store.state.travel['map_teleport_cooldown'],before)
        assert_timer(teleport(39,-129009),1000,720000)
        self.assertEqual(self.store.state.wallets['bound_silver'],924)
        clock[0] += 1
        teleport(39)
        assert_timer(self.scene_ready(),720000,720000)
        self.assertEqual(self.store.state.wallets['bound_silver'],849)

    def test_mall_snow_deer_shugu_restores_vitality_at_the_original_daily_event(self):
        from datetime import datetime, timedelta
        from native_identity import Identity
        from vitality_protocol import CHANGE, SYNC, decode_change, decode_sync
        from vitality_state import SHANGHAI

        self.sequence += 1
        self.assertEqual(fixtures.SisiNiuyinTests.buy(self,self.sequence,[(211,2,13600,1)]),0)
        for _ in range(2):
            cage = next(item for item in self.store.state.items if item.template_id==30101221)
            self.sequence += 1
            birth = self.session.handle_request(0x3e80,gifts.request(self.sequence,cage.position,self.actor))
            self.assertEqual(self.item_error(birth),0)
        pets = self.session.identity.pets.state['owned'].values()
        first, second = [pet['rid'] for pet in pets if 10081 in {s['skill_id'] for s in pet['common_skills']}]
        current_time = datetime.fromtimestamp(self.session.identity.clock(),SHANGHAI)
        noon = int((current_time + timedelta(days=1)).replace(hour=12,minute=0,second=0,microsecond=0).timestamp())
        clock = [noon-1]
        self.session.identity.clock = lambda:clock[0]
        maximum = self.store.state.identity['vitality']['maximum']
        bonus = maximum//100

        def prepare(current, tick):
            proposed = deepcopy(self.store.state)
            proposed.identity['vitality'].update(current=current,last_update=tick-1,next_restore=tick+60)
            self.store._commit(proposed)
            self.session.active[2]._restore()
            clock[0] = tick-1

        def enable(rid, flag):
            replies = self.send(0x48db,struct.pack('>BQiB',9,rid,1,int(flag)))
            reply = next(p for p in replies if roles.op(p)==0x48dc)
            self.assertEqual(struct.unpack_from('>iBQiB',reply,12),(0,9,rid,1,int(flag)))
            return replies

        def assert_credit(replies, change, expected):
            self.assertEqual(decode_change(next(p for p in replies if roles.op(p)==CHANGE)),change)
            frame = decode_sync(next(p for p in replies if roles.op(p)==SYNC))
            self.assertEqual((frame['current'],frame['maximum']),(expected,maximum))
            self.assertEqual(self.store.state.identity['vitality']['current'],expected)

        prepare(1000,noon)
        clock[0] = noon+1
        assert_credit(enable(first,True),14,1014)
        enable(second,True)

        next_noon = noon+86400
        prepare(1000,next_noon)
        clock[0] = next_noon
        self.assertFalse(any(roles.op(p)==CHANGE for p in self.session.identity.poll_replies()))
        clock[0] = next_noon+1
        assert_credit(self.session.identity.poll_replies(),14+bonus,1014+bonus)
        before = deepcopy(self.store.state.identity['vitality'])
        with patch('native_identity.Identity', side_effect=lambda *a,**kw:Identity(*a,clock=lambda:clock[0],**kw)):
            self.enter()
            self.scene_ready()
        self.assertEqual(self.store.state.identity['vitality'],before)
        self.assertFalse(any(roles.op(p)==CHANGE for p in self.session.identity.poll_replies()))

        third_noon = next_noon+86400
        prepare(maximum-15,third_noon)
        clock[0] = third_noon+1
        assert_credit(self.session.identity.poll_replies(),15,maximum)

        fourth_noon = third_noon+86400
        prepare(1000,fourth_noon)
        enable(first,False)
        enable(second,False)
        clock[0] = fourth_noon+1
        assert_credit(self.session.identity.poll_replies(),14,1014)

    def test_paid_pet_ningxin_increases_xiuwei_at_the_highest_enabled_rate(self):
        from native_bag_expansion import capacity
        from pet_passive import max_effect

        pets = (
            (210,4800,1,30101211),
            (211,6800,1,30101221),
            (98,9800,0,30101231),
            (213,18800,1,30101241),
            (114,8800,0,30101251),
            (219,28888,2,30101261),
            (311,680000,2,30101291),
        )
        self.seed(points=500000,bound_points=500000,score=1000000,xiuwei=0)
        self.sequence += 1
        cart = [(product,1,price,currency) for product,price,currency,_ in pets]
        cart.append((10653,1,20800,1))
        self.assertEqual(fixtures.SisiNiuyinTests.buy(self,self.sequence,cart),0)
        self.sequence += 1
        fixtures.SisiNiuyinTests.open(self,self.sequence,2491281)
        self.send(0x37de,struct.pack('>BQI',1,0,4278))
        self.assertEqual(self.error(self.send(0x37de,struct.pack('>BQIiI',2,0,4278,16165,12))),0)

        def use(expected):
            self.sequence += 1
            before = self.store.state.wallets.get('xiuwei',0)
            request, replies = fixtures.SisiNiuyinTests.open(self,self.sequence,18023000)
            self.assertEqual(self.store.state.wallets['xiuwei']-before,expected)
            sync = next(p for p in replies if roles.op(p)==0xd39)
            self.assertEqual(struct.unpack_from('>Q',sync,12)[0],before+expected)
            return request

        def enable(rid, flag):
            replies = self.send(0x48db,struct.pack('>BQiB',9,rid,1,int(flag)))
            reply = next(p for p in replies if roles.op(p)==0x48dc)
            self.assertEqual(struct.unpack_from('>iBQiB',reply,12),(0,9,rid,1,int(flag)))

        use(3000000)
        ids = {}
        for *_,tid in pets:
            self.sequence += 1
            cage = next(item for item in self.store.state.items if item.template_id==tid)
            birth = self.session.handle_request(0x3e80,gifts.request(self.sequence,cage.position,self.actor))
            self.assertEqual(self.item_error(birth),0)
            self.assertFalse(any(item.template_id==tid for item in self.store.state.items))
            pet = next(p for p in self.session.identity.pets.state['owned'].values() if p['type_id']==tid)
            self.assertIn(10101,{entry['skill_id'] for entry in pet['common_skills']})
            ids[tid] = pet['rid']
            ordinary = self.store.state.bag_slots
            enable(pet['rid'],True)
            self.assertEqual(max_effect(self.store.state,'PST_XIUWEI_ADD_RATE'),1)
            if tid == 30101211:
                self.assertEqual(self.store.state.bag_slots,ordinary+4)
                self.assertEqual(capacity(self.store.state),ordinary+4)
            if tid == 30101251:
                self.assertEqual(self.error(self.shop_open(),1),0)
                before = self.store.state.wallets['bound_silver']
                self.assertEqual(self.error(self.session.handle_request(0x37de,self.buy_request(3003))),0)
                self.assertEqual(self.store.state.wallets['bound_silver'],before-500)
                self.assertTrue(any(item.template_id==30102001 for item in self.store.state.items))
            use(3030000)
            enable(pet['rid'],False)
            self.assertEqual(self.store.state.bag_slots,ordinary)

        first, second = ids[30101211], ids[30101261]
        enable(first,True)
        enable(second,True)
        last = use(3030000)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.item_error(self.session.handle_request(0x3e80,last)),0)
        self.assertEqual(self.store.path.read_bytes(),saved)

        state = deepcopy(self.store.state)
        pet = state.identity['activities']['pets']['owned'][str(second)]
        skill = next(row for row in pet['common_skills'] if row['skill_id']==10101)
        skill['skill_id'] = 10102
        self.store._commit(state)
        self.session.active[2]._restore()
        self.enter()
        self.scene_ready()
        self.assertEqual(max_effect(self.store.state,'PST_XIUWEI_ADD_RATE'),2)
        use(3060000)

        self.seed(xiuwei=30000000000-3000000)
        dose = next(item for item in self.store.state.items if item.template_id==18023000)
        self.sequence += 1
        request = gifts.request(self.sequence,dose.position,self.actor)
        saved = self.store.path.read_bytes()
        self.assertLess(self.item_error(self.session.handle_request(0x3e80,request)),0)
        self.assertEqual(self.store.path.read_bytes(),saved)
        enable(second,False)
        enable(first,False)
        use(3000000)
        self.assertEqual(self.store.state.wallets['xiuwei'],30000000000)

    def test_lantern_bag_effect_uses_max_and_migrates_older_active_pet(self):
        from native_purchase_store import PurchaseStore

        self.seed(NormalItem(30108030,0x7901,1,0,flags=1),
                  NormalItem(30108031,0x7902,1,1,flags=1),
                  NormalItem(2220250,0x7903,1,32,flags=1),clear_bag=True)
        for slot in (0,1):
            self.sequence += 1
            replies = self.session.handle_request(0x3e80,gifts.request(self.sequence,slot,self.actor))
            self.assertEqual(self.item_error(replies),0)
        first, second = sorted(int(k) for k in self.session.identity.pets.state['owned'])

        enable = self.request(0x48db,struct.pack('>BQiB',9,first,1,1))
        saved = self.store.path.read_bytes()
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('fixture disk')):
            with self.assertRaises(OSError):
                self.session.handle_request(0x48db,enable)
        self.assertEqual(self.store.path.read_bytes(),saved)
        self.assertEqual(self.store.state.bag_slots,32)
        committed = self.session.handle_request(0x48db,enable)
        self.assertEqual(next(p[12:16] for p in committed if roles.op(p)==0x48dc),bytes(4))
        self.assertEqual(self.store.state.bag_slots,40)

        self.send(0x48db,struct.pack('>BQiB',9,second,1,1))
        self.assertEqual(self.store.state.bag_slots,40)
        self.send(0x48db,struct.pack('>BQiB',9,first,1,0))
        self.assertEqual(self.store.state.bag_slots,40)
        self.assertEqual(next(i.position for i in self.store.state.items if i.guid==0x7903),40)

        old = json.loads(self.store.path.read_bytes())
        old.update(version=220,bag_slots=32)
        old.pop('achievements')  # v220 尚无 v248 引入的成就字段。
        food, = old['items']
        food['position'] = 32
        path = self.case.root/'pre_pet_capacity.mall.json'
        path.write_text(json.dumps(old),encoding='utf8')
        saved = path.read_bytes()
        loaded = PurchaseStore(path,self.actor,self.store.policies)
        self.assertEqual(loaded.state.bag_slots,40)
        self.assertEqual(next(i.position for i in loaded.state.items if i.guid==0x7903),40)
        self.assertEqual(path.read_bytes(),saved)

    def test_adopt_select_open_original_shelves_and_explicit_revoke(self):
        rid = self.adopt_shop_pet()
        self.assertEqual(self.error(self.shop_open(), 1), -1)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3003))), -1)
        enable = self.request(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))
        replies = self.session.handle_request(0x48db, enable)
        self.assertEqual(self.entitlement(replies), 1)
        reply, = self.shop_open()
        self.assertEqual(self.error([reply], 1), 0)
        cpu = CPU(reply[12:])
        cpu.reg.update(rdx=0x37dd, r8=STREAM)
        self.assertEqual(cpu.run(0x3a66cf0), (0, len(reply)-12))
        self.assertEqual(cpu.read(OUTPUT + 31, 4), 22)
        for index, (shelf, (_, costs)) in enumerate(shelves().items()):
            start = OUTPUT + 35 + 42 * index
            self.assertEqual(cpu.read(start, 4), shelf)
            self.assertEqual([cpu.read(start + 14 + 4*i, 4) for i in range(3)],
                             [price for _, price, _ in costs])
        sold, = self.send(0x37e3, b'\0')
        self.assertEqual((roles.op(sold), sold[12:]), (0x37e4, struct.pack('>iBi', 0, 0, 0)))
        replies = self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 0))
        self.assertEqual(self.entitlement(replies), 0)
        saved = self.store.path.read_bytes()
        self.assertEqual(self.entitlement(self.session.handle_request(0x48db, enable)), 0)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3003))), -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.entitlement(self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))), 1)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3003))), -1)

    def test_barriers_and_bag_exchange_equip_replay_and_reload(self):
        self.enable_shop_pet()
        self.assertEqual(self.error(self.shop_open(), 1), 0)
        self.seed(NormalItem(9554051, 0x8899, 1, 17, flags=1), bound_points=10000)
        for shelf, tid, consumed, balance in ((8603, 9554069, 9554051, 5200),
                                                (8613, 9554077, 9554069, 200)):
            raw = self.buy_request(shelf)
            self.assertEqual(self.error(self.session.handle_request(0x37de, raw)), 0)
            self.assertEqual(self.store.state.wallets['bound_points'], balance)
            self.assertFalse(any(i.template_id == consumed for i in self.store.state.items))
            item, = (i for i in self.store.state.items if i.template_id == tid)
            self.assertEqual((item.count, item.flags), (1, 1))
            saved = self.store.path.read_bytes()
            self.assertEqual(self.error(self.session.handle_request(0x37de, raw)), 0)
            self.assertEqual(self.store.path.read_bytes(), saved)
            if tid == 9554069:
                use = gifts.request(self.sequence+1, item.position, self.actor)
                self.sequence += 1
                self.assertEqual(self.item_error(self.session.handle_request(0x3e80, use)), 0)
                self.assertEqual(self.store.state.bag_slots, 62)
                bag, = self.store.state.installed_bags
                self.assertEqual(bag.guid, item.guid)
                replies = self.send(0x3e80, struct.pack('>BBHBHHi', 1, 3, bag.position, 2, item.position, 0, 77))
                self.assertEqual(self.item_error(replies, 1), 0)
                self.assertEqual(self.store.state.bag_slots, 32)
        self.assertEqual(self.item_error(self.session.handle_request(0x3e80, gifts.request(
            self.sequence+1, item.position, self.actor))), 0)
        self.assertEqual(self.store.state.bag_slots, 72)
        self.assertTrue(any(i.template_id == 9554077 for i in self.store.state.installed_bags))
        self.enter()
        self.assertEqual(self.entitlement(self.scene_ready()), 1)
        self.assertEqual(self.store.state.bag_slots, 72)
        self.assertEqual(self.store.state.wallets['bound_points'], 200)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3003))), -1)

    def test_correct_wallets_locked_conditions_and_no_partial_payment(self):
        self.enable_shop_pet()
        self.shop_open()
        self.seed(bound_silver=1500, native_money_11=50000, bound_points=5000)
        for shelf, tid, amount, wallet in ((3003, 30102001, 3, 'bound_silver'),
                                             (3922, 560001, 1, 'native_money_11')):
            replies = self.session.handle_request(0x37de, self.buy_request(shelf, amount))
            self.assertEqual(self.error(replies), 0)
            self.assertEqual(self.store.state.wallets[wallet], 0)
            self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == tid), amount)
        saved = self.store.path.read_bytes()
        for shelf in (3003, 3922, 8603, 3135, 4959, 4960, 4970, 5010, 5011, 5012, 5013, 9):
            replies = self.session.handle_request(0x37de, self.buy_request(shelf))
            self.assertEqual(self.error(replies), -1)
            self.assertEqual(self.store.path.read_bytes(), saved)

    def test_save_failure_and_full_bag_keep_original_wallet_and_item(self):
        self.enable_shop_pet()
        self.shop_open()
        self.seed(*(NormalItem(9554051, 0x889900+slot, 1, slot, flags=1)
                    for slot in range(self.store.state.bag_slots)), bound_points=5000)
        saved = self.store.path.read_bytes()
        raw = self.buy_request(8603)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture write failure')):
            self.assertEqual(self.error(self.session.handle_request(0x37de, raw)), -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3003))), -1)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.error(self.session.handle_request(0x37de, raw)), 0)
        self.assertEqual(self.store.state.wallets['bound_points'], 200)
        self.assertEqual(len(self.store.state.items), self.store.state.bag_slots)

    def test_every_unconditional_original_shelf_delivers_bound_item(self):
        self.enable_shop_pet()
        self.shop_open()
        self.seed(NormalItem(9554051, 0x8899, 1, 17, flags=1),
                  bound_silver=20000000, bound_points=10000, native_money_11=200000)
        for shelf, (row, costs) in shelves().items():
            if row['buyCondition']:
                continue
            with self.subTest(shelf=shelf):
                saved_wallets = dict(self.store.state.wallets)
                replies = self.session.handle_request(0x37de, self.buy_request(shelf))
                self.assertEqual(self.error(replies), 0)
                for kind, price, materials in costs:
                    if kind in (2, 3, 21):
                        wallet = {2: 'bound_silver', 3: 'bound_points', 21: 'native_money_11'}[kind]
                        saved_wallets[wallet] -= price
                    elif kind == 7:
                        self.assertTrue(all(i.template_id not in materials for i in self.store.state.items))
                self.assertEqual(self.store.state.wallets, saved_wallets)
                item, = (i for i in self.store.state.items if i.template_id == row['dwItemID'])
                self.assertEqual((item.count, item.flags), (1, 1))

    def test_chef_talent_unlocks_mingyu_box_and_original_selection(self):
        from identity_cooking_protocol import OPEN_BOX_REQ, OPEN_BOX_RSP, open_box_request, parse_open_box_response

        self.enable_shop_pet()
        self.shop_open()
        self.seed(bound_silver=100000)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3135))), -1)
        self.send(0xc27, bytes((11, 1)))
        proposed = deepcopy(self.store.state)
        proposed.identity['core']['talent_exp']['exp'] = 15500
        self.store._commit(proposed)
        self.send(0xc4f, bytes((11, 10, 1)))
        self.assertEqual(self.store.state.identity['core']['talent_exp']['exp'], 0)
        chef, = (record for record in self.store.state.identity['core']['identities']
                 if record['identity_id'] == 11)
        self.assertIn({'talent_id': 10, 'talent_level': 1}, chef['talents'])
        balance = self.store.state.wallets['bound_silver']
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3135))), 0)
        self.assertEqual(self.store.state.wallets['bound_silver'], balance - 100000)
        box, = (i for i in self.store.state.items if i.template_id == 2220157)
        replies = self.send(OPEN_BOX_REQ, open_box_request(2220157, box.position, 1, (2210001,)))
        result = parse_open_box_response(next(p[12:] for p in replies if roles.op(p) == OPEN_BOX_RSP))
        self.assertEqual(result['ret'], 0)
        self.assertIn(box, self.store.state.items)
        material, = (item for item in self.store.state.items if item.template_id == 2210001)
        self.assertEqual((material.count, material.flags), (18, 1))

    def test_mall_book_learns_and_opens_original_shop_after_reload(self):
        cage = NormalItem(30101161, 0x771061, 1, 0, flags=1)
        self.seed(cage, clear_bag=True, points=10000, bound_points=10000, bound_silver=1000)
        self.sequence += 1
        replies = self.session.handle_request(0x3e80, gifts.request(self.sequence, 0, self.actor))
        self.assertEqual(self.item_error(replies), 0)
        pet, = self.session.identity.pets.state['owned'].values()
        rid = pet['rid']
        self.assertNotIn(10061, {item['skill_id'] for item in pet['common_skills']})
        self.assertEqual(self.error(self.shop_open(), 1), -1)

        for product, currency in ((256, 0), (299, 1)):
            self.sequence += 1
            purchase = fixtures.mall.request([(product, 1, 6800, currency)], tick=self.sequence, actor=self.actor)
            replies = self.session.handle_request(0x3a6b, purchase)
            result = next(p for p in replies if roles.op(p) == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', result, 12)[0], 0)
        self.assertEqual(self.store.state.wallets['points'], 3200)
        self.assertEqual(self.store.state.wallets['bound_points'], 3200)
        books = [item for item in self.store.state.items if item.template_id == 30106010]
        self.assertEqual(sum(item.count for item in books), 2)

        request = self.request(0x48db, struct.pack('>BQi', 3, rid, 10061))
        replies = self.session.handle_request(0x48db, request)
        reply = next(p for p in replies if roles.op(p) == 0x48dc)
        self.assertEqual(struct.unpack('>iBQi', reply[12:]), (0, 3, rid, 10061))
        cpu = CPU(reply[12:])
        cpu.reg.update(rdx=0x48dc, r8=STREAM)
        self.assertEqual(cpu.run(0x39a39b0), (0, 17))
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 30106010), 1)
        saved = self.store.path.read_bytes()
        self.session.handle_request(0x48db, request)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.error(self.shop_open(), 1), -1)
        replies = self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))
        self.assertEqual(self.entitlement(replies), 1)
        self.assertEqual(self.error(self.shop_open(), 1), 0)
        self.enter()
        self.scene_ready()
        self.assertEqual(self.error(self.shop_open(), 1), 0)
        self.assertEqual(self.error(self.session.handle_request(0x37de, self.buy_request(3003))), 0)
        self.assertEqual(self.store.state.wallets['bound_silver'], 500)
        self.assertTrue(any(item.template_id == 30102001 for item in self.store.state.items))

    def test_mall_mail_book_learns_and_transfers_a_paid_attachment_after_reload(self):
        import family_drunk_mail_protocol as mail
        from native_role_store import save_roles
        from static.social.test_personal_mail_protocol import write_body

        cage = NormalItem(30101161, 0x771021, 1, 0, flags=1)
        attachment = NormalItem(2002063, 0x771022, 7, 5)
        self.seed(cage, attachment, clear_bag=True, points=30000, bound_points=30000, silver=1000)
        self.sequence += 1
        self.assertEqual(self.item_error(self.session.handle_request(
            0x3e80, gifts.request(self.sequence, 0, self.actor))), 0)
        pet, = self.session.identity.pets.state['owned'].values()
        rid = pet['rid']
        self.assertNotIn(10021, {item['skill_id'] for item in pet['common_skills']})

        clock = self.store.wall_clock
        for product, currency in ((370, 0), (371, 1)):
            self.sequence += 1
            purchase = fixtures.mall.request([(product, 1, 25800, currency)], tick=self.sequence, actor=self.actor)
            reply = next(p for p in self.session.handle_request(0x3a6b, purchase) if roles.op(p) == 0x3a6c)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
        self.store.wall_clock = clock
        self.assertEqual([self.store.state.wallets[key] for key in ('points', 'bound_points')], [4200, 4200])
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 30106009), 2)
        learn = self.request(0x48db, struct.pack('>BQi', 3, rid, 10021))
        reply = next(p for p in self.session.handle_request(0x48db, learn) if roles.op(p) == 0x48dc)
        self.assertEqual(struct.unpack('>iBQi', reply[12:]), (0, 3, rid, 10021))
        cpu = CPU(reply[12:])
        cpu.reg.update(rdx=0x48dc, r8=STREAM)
        self.assertEqual(cpu.run(0x39a39b0), (0, 17))
        self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 30106009), 1)
        self.assertEqual(self.store.state.wallets['silver'], 1000)
        saved = self.store.path.read_bytes()
        self.session.handle_request(0x48db, learn)
        self.assertEqual(self.store.path.read_bytes(), saved)

        peer = dict(self.role, actor_id=self.actor+11, name='邮件验收')
        save_roles(self.case.root/'offline_roles.json', [self.role, peer])
        other = self.case.fresh()
        self.case.login(other)
        self.case.select(other, peer)

        def receiver(mid, body):
            self.sequence += 1
            return other.handle_request(mid, struct.pack('>IIQQI', 28+len(body), mid, self.sequence,
                                                         peer['actor_id'], mid) + body)

        receiver(0xd47, struct.pack('>III', other.travel.location['map_id'], 0, 0))
        peer_mall = other.active[2]
        state = deepcopy(peer_mall.store.state)
        state.items = [NormalItem(30101171, 0x771023, 1, 0, flags=1)]
        state.wallets['silver'] = 1000
        peer_mall.store._commit(state)
        peer_mall._restore()
        self.sequence += 1
        self.assertEqual(self.item_error(other.handle_request(
            0x3e80, gifts.request(self.sequence, 0, peer['actor_id']))), 0)
        pet, = other.identity.pets.state['owned'].values()
        receiver(0x48db, struct.pack('>BQiB', 9, pet['rid'], 1, 1))

        body = write_body(3, [5], charge=(0, 625), sender=(self.actor, self.role['name']),
                          receiver=(peer['actor_id'], peer['name']))
        result = next(p for p in self.send(mail.WRITE_REQ, body) if roles.op(p) == mail.WRITE_RSP)
        self.assertEqual(struct.unpack('>Qi', result[12:]), (0, -1))
        self.send(0x48db, struct.pack('>BQiB', 9, rid, 1, 1))
        self.enter()
        self.scene_ready()
        result = next(p for p in self.send(mail.WRITE_REQ, body) if roles.op(p) == mail.WRITE_RSP)
        mail_id, error = struct.unpack('>Qi', result[12:])
        self.assertGreater(mail_id, 0)
        self.assertEqual(error, 0)
        self.assertNotIn(attachment, self.store.state.items)
        self.assertEqual(self.store.state.wallets['silver'], 800)
        packets = receiver(mail.CLAIM_REQ, struct.pack('>iQQi', 2, 0, mail_id, mail.CLAIM_ITEMS))
        self.assertIn(mail.claim_result(mail_id), packets)
        self.assertEqual([self.store.state.wallets['silver'], peer_mall.store.state.wallets['silver']], [1425, 375])
        self.assertTrue(any((item.guid, item.count) == (attachment.guid, attachment.count)
                            for item in peer_mall.store.state.items))
