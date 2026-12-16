"""Exercise funded child skill training and breakthroughs through native requests."""

from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import child_protocol as p
from additional_attributes import normalize
from native_purchase_store import Offer
from native_role_store import save_roles
from static import test_career_session_integration as roles
from static import test_mall_voucher_exchange as wire
from static import test_native_mall as mall
from static.companions.test_child_protocol import OUTPUT, child, decode


class ChildSkillProgressionTests(unittest.TestCase):
    def test_mall_materials_train_break_and_persist(self):
        fixture = roles.CareerSessionTests()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        role = dict(fixture.session.roles.roles[0], career=5, level=160)
        save_roles(fixture.root/'offline_roles.json', [role])
        actor = role['actor_id']

        def enter():
            current = fixture.fresh()
            fixture.login(current)
            fixture.select(current, role)
            return current, current.active[2].store

        session, store = enter()
        stock = lambda tid: sum(item.count for item in store.state.items if item.template_id == tid)
        proposed = deepcopy(store.state)
        owner = child()
        proposed.children['children'] = [owner]
        from child_care import settle
        settle(proposed.children, int(store.wall_clock()))
        entries = [[skill, 0, 0] for skill in range(40101, 40602, 100)]
        proposed.children['skills'].update(entries=entries, collect_value=234)
        proposed.wallets.update(silver=30_000_000, bound_silver=42000)
        for tid in (1084401, 1084402, 1084403, 1084404, 1084406):
            store._deliver(proposed, Offer(f'fixture.child.material.{tid}', tid, 2, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()

        def check_ack(packets, op, status):
            packet = next(packet for packet in packets if roles.op(packet) == op)
            body = packet[12:]
            cpu, error, consumed = decode(op, body)
            self.assertEqual((error, consumed, cpu.read(OUTPUT, 4)), (0, len(body), status & 0xffffffff))
            return body

        def buy(product, quantity, price, tick):
            cost = quantity * price
            before = store.state.wallets['bound_points']
            raw = mall.request([(product, quantity, cost, 1)], tick=tick, actor=actor)
            self.assertEqual(wire.result(session.handle_request(0x3a6b, raw), 0x3a6c), 0)
            self.assertEqual(store.state.wallets['bound_points'], before - cost)

        buy(9676, 3, 800, 72)
        self.assertEqual(stock(1084405), 3)
        for mid, rsp, body in ((p.PRACTICE_REQ, p.PRACTICE_RSP, struct.pack('>i', owner['index'])),
                               (p.SKILL_LOAD_REQ, p.SKILL_LOAD_RSP, struct.pack('>4i', owner['index'], 1, 0, 40501))):
            check_ack(session.handle_request(mid, wire.request(actor, mid, 90 + mid, body)), rsp, 0)
        baseline = tuple(session.profile['fight'])
        baseline_primary = session.profile['primary']

        def packet(mid, seq, *args, who=actor):
            body = struct.pack('>' + 'i' * len(args), *args)
            return wire.request(who, mid, seq, body)

        def train(raw, status=0):
            packets = session.handle_request(p.SKILL_UPGRADE_REQ, raw)
            body = check_ack(packets, p.SKILL_UPGRADE_RSP, status)
            outcomes = list(struct.iter_unpack('>5i', body[8:]))
            self.assertEqual(struct.unpack_from('>i', body, 4)[0], len(outcomes))
            return outcomes

        def unlock(raw, status=0):
            packets = session.handle_request(p.SKILL_BREAK_REQ, raw)
            return check_ack(packets, p.SKILL_BREAK_RSP, status)

        upgrade = p.SKILL_UPGRADE_REQ
        breaking = p.SKILL_BREAK_REQ
        first = packet(upgrade, 100, 40101, 2)
        before = store.path.read_bytes()
        self.assertEqual(session.handle_request(upgrade, first[:-1]), [])
        self.assertEqual(session.handle_request(upgrade, packet(upgrade, 100, 40101, 2, who=actor+1)), [])
        with patch('native_children.randbelow') as roll:
            self.assertEqual(train(packet(upgrade, 99, 40101, 11), -120008), [])
            roll.assert_not_called()
        self.assertEqual(store.path.read_bytes(), before)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture upgrade write failure')) as write:
            self.assertEqual(train(first, -120008), [])
            write.assert_called_once()
        self.assertEqual(store.path.read_bytes(), before)
        for seq, skill in enumerate(range(40101, 40602, 100), 100):
            request = packet(upgrade, seq, skill, 2)
            with patch('native_children.randbelow', side_effect=(9000,9999)) as draw:
                self.assertEqual(train(request), [(0,skill,4,skill,4), (0,skill,4,skill+1,2)])
                self.assertEqual(draw.call_count, 2)
            if skill == 40501:
                old_attributes = normalize(88040501)['fight']
                new_attributes = normalize(88040502)['fight']
                for index in (2,3,7,8,39):
                    self.assertEqual(session.profile['fight'][index]-baseline[index],
                                     new_attributes[index]-old_attributes[index])
            saved = store.path.read_bytes()
            with patch('native_children.randbelow') as roll:
                self.assertEqual(train(request), [])
                roll.assert_not_called()
            self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(store.state.children['skills']['collect_value'], 240)
        self.assertEqual(store.state.children['skills']['entries'],
                         [[skill+1,2,0] for skill in range(40101,40602,100)])
        self.assertEqual(store.state.wallets['silver'], 22_800_000)
        self.assertEqual(store.state.wallets['bound_silver'], 42000)
        self.assertEqual([stock(tid) for tid in range(1084401,1084407)], [0,0,0,0,1,0])
        self.assertEqual([a-b for a,b in zip(session.profile['primary'],baseline_primary,strict=True)],
                         [1,1,1,1,1,0])
        self.assertEqual(store.state.children['skills']['pages'][0]['children'][0]['passive'][0],40502)

        buy(6611, 1, 8000, 73)
        proposed = deepcopy(store.state)
        skills = proposed.children['skills']
        skills['entries'][4] = [40504, 7, 0]
        skills['pages'][0]['children'][0]['passive'][0] = 40504
        skills['pages'][1]['children'][0].update(index=owner['index'],passive=[40504,0,0,0,0])
        store._deliver(proposed, Offer('fixture.child.extra.gold',1084405,10,'points',0,1),1)
        store._commit(proposed)
        session.active[2]._restore()
        request = packet(upgrade, 310, 40504, 10)
        with patch('native_children.randbelow', return_value=9000) as roll:
            self.assertEqual(train(request), [(0,40504,4,40505,3),(-120008,40505,0,40505,3)])
            roll.assert_called_once_with(10000)
        saved = store.path.read_bytes()
        self.assertEqual(train(packet(upgrade, 311, 40505, 1), -120008), [])
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(stock(1084405),8)
        self.assertEqual(stock(1083004),1)
        self.assertEqual(store.state.wallets['silver'],22_200_000)
        breakthrough = packet(breaking,315,40505)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('fixture breakthrough write failure')) as write:
            self.assertEqual(struct.unpack('>2i', unlock(breakthrough, -120008)), (-120008, 40505))
            write.assert_called_once()
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(struct.unpack('>2i', unlock(breakthrough)),(0,40505))
        self.assertEqual(store.state.children['skills']['entries'][4],[40505,3,1])
        self.assertEqual(stock(1083004),0)
        self.assertEqual(store.state.wallets['silver'],22_200_000)
        saved = store.path.read_bytes()
        unlock(breakthrough)
        unlock(packet(breaking,316,40505),-120008)
        self.assertEqual(store.path.read_bytes(), saved)

        with patch('native_children.randbelow', side_effect=(4999,5000)):
            self.assertEqual(train(packet(upgrade,317,40505,2)),
                             [(0,40505,1,40505,4),(0,40505,2,40505,6)])
        self.assertEqual(stock(1084405),0)
        self.assertEqual(store.state.wallets['silver'],20_600_000)
        before = deepcopy(store.state.children)
        session, store = enter()
        self.assertEqual(store.state.children,before)
        self.assertEqual([page['children'][0]['passive'][0] for page in before['skills']['pages'][:2]],[40505,40505])
        self.assertEqual(store.state.children['skills']['entries'][4],[40505,6,1])
        self.assertEqual(stock(1083004),0)
        self.assertEqual(store.state.wallets['silver'],20_600_000)

        buy(10083, 1, 1350, 74)
        buy(6611, 1, 8000, 75)
        proposed = deepcopy(store.state)
        skills = proposed.children['skills']
        skills['entries'].append([30120,14,0])
        skills['entries'][5] = [40649,23,0]
        store._deliver(proposed, Offer('fixture.child.final.gold',1084406,14,'points',0,1),1)
        store._deliver(proposed, Offer('fixture.child.final.scroll',1083004,12,'points',0,1),1)
        store._commit(proposed)
        session.active[2]._restore()
        unlock(packet(breaking,320,30120))
        with patch('native_children.randbelow',return_value=0):
            self.assertEqual(train(packet(upgrade,321,30120,1)),[(0,30120,1,30121,0)])
        self.assertEqual(stock(1083002),2)
        unlock(packet(breaking,322,40649))
        self.assertEqual(stock(1083004),0)
        with patch('native_children.randbelow',return_value=8999) as roll:
            self.assertEqual(train(packet(upgrade,323,40649,10)),
                             [(0,40649,2,40650,0),(-120008,40650,0,40650,0)])
            roll.assert_called_once_with(10000)
        self.assertEqual(stock(1084406),0)
        self.assertEqual(store.state.wallets['silver'],14_250_000)
        saved=store.path.read_bytes()
        with patch('native_children.randbelow') as roll:
            self.assertEqual(train(packet(upgrade,324,40650,1),-120008),[])
            self.assertEqual(train(packet(upgrade,325,30121,1),-120008),[])
            roll.assert_not_called()
        self.assertEqual(store.path.read_bytes(),saved)

    def test_request_and_response_field_boundaries_match_original_layouts(self):
        actor = 0x100000010001
        for mid, values in ((p.SKILL_UPGRADE_REQ,(40101,10)), (p.SKILL_BREAK_REQ,(40105,))):
            body=struct.pack('>'+'i'*len(values),*values)
            cpu,error,consumed=decode(mid,body)
            self.assertEqual((error,consumed),(0,len(body)))
            self.assertEqual(tuple(cpu.read(OUTPUT+4*i,4) for i in range(len(values))),values)
            self.assertEqual(tuple(p.decode_request(mid,wire.request(actor,mid,1,body),actor).values()),values)
        outcomes=[(0,40101,1,40101,1)]*10
        packet=p.build_skill_upgrade(0,outcomes)
        cpu,error,consumed=decode(p.SKILL_UPGRADE_RSP,packet[12:])
        self.assertEqual((error,consumed,cpu.read(OUTPUT+4,4)),(0,208,10))
        for index,row in enumerate(outcomes):
            self.assertEqual(tuple(cpu.read(OUTPUT+8+20*index+4*i,4) for i in range(5)),row)
        with self.assertRaises(ValueError):
            p.build_skill_upgrade(0, [*outcomes,outcomes[-1]])
