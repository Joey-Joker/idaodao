"""两条真实离线会话串联签到、制作、公摊方案和跨成员回收；只用临时档。"""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OBSERVED = {}


class VillaDailyCobuildJourneyTests(unittest.TestCase):
    def test_daily_growth_craft_scheme_new_provider_and_partner_recycle(self):
        from static import test_career_session_integration as fixtures
        from static.mall.test_housing_placement_protocol import native_decode
        from static.mall.test_housing_villa_auction import native
        from housing_placement_protocol import EntityCreate, pack_create_entity
        import housing_furniture as furniture
        import housing_villa_auction as auction
        import housing_villa_catalog as catalog
        import housing_villa_placement as placement
        import housing_villa_progression as growth
        import housing_villa_scheme_apply as scheme_apply
        import housing_villa_schemes as schemes
        import housing_villa_shared_water as shared
        import native_purchase_store as saves
        from native_role_store import save_roles
        import welfare_protocol as welfare
        import welfare_state

        fixture = fixtures.CareerSessionTests()
        fixture.setUp()
        try:
            first = dict(fixture.session.roles.roles[0], career=5, level=150)
            second = dict(first, actor_id=first['actor_id']+1, name='共建验证角色乙')
            save_roles(fixture.root/'offline_roles.json', [first, second])
            now = int(datetime(2026, 12, 4, 12, tzinfo=welfare_state.ZONE).timestamp())
            sessions, stores = [], []
            for role in (first, second):
                session = fixture.fresh()
                fixture.login(session)
                fixture.select(session, role)
                session.scene_ready = True
                store = session.active[2].store
                store.wall_clock = session.welfare.clock = lambda: now
                draft = deepcopy(store.state)
                draft.wallets['silver'] = 10000
                store._commit(draft)
                sessions.append(session)
                stores.append(store)
            left, right = sessions
            actor, partner = (store.actor for store in stores)
            home, other = tuple(catalog.local_lands())[0:3:2]
            public = 0x7300000000000021
            world = auction.world_state(stores[0], open_today=True)
            begin = now+catalog.bid_terms()['iShowTime']*60
            end = begin+catalog.bid_terms()['iFreeBidTime']*60
            world['lots'].update({str(land): [who, 500000, begin, end, True]
                                 for land, who in ((home, actor), (other, partner))})
            world['formal_unions'] = [dict(members=[actor, partner], created=now)]
            saves._replace_purchase_bytes(fixture.root/auction.WORLD_FILE, auction.encode_world(world))

            def frame(mid, body, who=actor):
                return struct.pack('>IIQQI', 28+len(body), mid, 1, who, mid)+body

            def snapshot():
                return tuple(store.path.read_bytes() for store in stores)+(
                    (fixture.root/auction.WORLD_FILE).read_bytes(),)

            def check_native(packets):
                for packet in packets:
                    mid = fixtures.op(packet)
                    if mid in (0x71ae, 0x71b2, 0x7211, 0x7212, 0x7303, 0x72c0, 0x727a):
                        self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
                    elif mid in (0x72cf, schemes.SAVE_REPLY, scheme_apply.APPLY_REPLY):
                        self.assertEqual(native(mid, packet[12:]), (0, len(packet)-12))

            signin_frames, craft_frames = [], []
            for session, store, amount in zip(sessions, stores, (2, 1)):
                session.welfare.initial()
                request = struct.pack('>IIIIQIi', 32, welfare.SIGNIN, 0, 1, store.actor, welfare.SIGNIN, 0)
                replies = session.handle_request(welfare.SIGNIN, request)
                ack, = [p for p in replies if fixtures.op(p) == welfare.SIGNIN_RSP]
                self.assertEqual(struct.unpack_from('>i', ack, 12), (0,))
                self.assertEqual(growth.view(auction.world_state(store), home if store is stores[0] else other), (2, 400))
                self.assertEqual(store.state.furniture[801], 0)
                check_native(replies)
                signin_frames.append(request)
                money = store.state.wallets.get('silver', 0)+store.state.wallets.get('bound_silver', 0)
                body = struct.pack('>III', 1, 801, amount)+bytes(1)
                command = frame(furniture.CRAFT_REQUEST, body, store.actor)
                replies = session.handle_request(furniture.CRAFT_REQUEST, command)
                ack, = [p for p in replies if fixtures.op(p) == 0x727a]
                self.assertEqual(struct.unpack_from('>i', ack, 12), (0,))
                self.assertEqual(store.state.furniture[801], amount)
                self.assertEqual(money-store.state.wallets.get('silver', 0)-store.state.wallets.get('bound_silver', 0), amount*120)
                check_native(replies)
                craft_frames.append(command)

            heights = {home: 50118.25, other: 50117.375, public: 50117.75}
            travel = []
            for session, store, land in zip(sessions, stores, (home, other)):
                origin = session.travel.current_location()
                attributes = catalog.lands()[catalog.local_lands()[land][2]]
                target = dict(origin, map_id=catalog.MAP, x=int(attributes['iPosX'])+1000,
                              y=int(attributes['iPosY'])+1000, z=int(heights[land]))
                draft = deepcopy(store.state)
                draft.travel.update(location=target, pending=None, instance=dict(id=land,
                    plane_id=catalog.PLANE, map_id=catalog.MAP, origin=origin, location=target,
                    created=now, phase='active', session=session.session_nonce, hp={}, dead=[], casts=[]))
                store._commit(draft)
                terrain = SimpleNamespace(player_sample=lambda *args: {'position': (86400, 316800, 50118)},
                    request=lambda *args: 'journey-terrain',
                    take=lambda *args: {'points': [dict(key=str(rid), ok=True, physical_z=z) for rid, z in heights.items()]})
                view_travel = SimpleNamespace(scene='journey-'+str(store.actor), terrain=terrain)
                session.housing.villa.loaded(None)
                self.assertEqual(session.housing.villa.poll(view_travel), [])
                self.assertTrue(session.housing.villa.poll(view_travel))
                travel.append(view_travel)

            def public_layout():
                state = auction.world_state(stores[0])
                return shared.layout(state, public, shared.eligible(state, actor)[public])

            attributes = catalog.lands()[catalog.local_areas()[public][2]]
            preview = EntityCreate(0x7500000000012345, 801, placement.floor_rid(public),
                (int(attributes['iPosX'])+800., int(attributes['iPosY'])+200., heights[public]),
                (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))
            body = (struct.pack('>ii', 7, 1)+pack_create_entity(preview)+struct.pack('>BHBH', 2, 801, 0, 1)
                    +bytes(6)+struct.pack('>BQi', 1, public, public_layout()['version']))
            created = right.handle_request(0x71ad, frame(0x71ad, body, partner))
            self.assertEqual(struct.unpack_from('>ii', created[0], 12), (7, 0))
            row, = placement.entities(public_layout()).values()
            self.assertEqual(public_layout()['contributors'], {str(row.rid): partner})
            self.assertEqual([store.state.furniture[801] for store in stores], [2, 0])
            check_native(created)
            self.assertTrue(left.housing.villa.poll(travel[0]))

            description = b'daily co-build journey\0'
            client = struct.pack('>II', 0, len(description))+description+struct.pack('>ii', now, 0)
            saved = left.handle_request(schemes.SAVE, frame(schemes.SAVE,
                struct.pack('>iii2Q', 0, 0, 2, home, other)+client))
            self.assertEqual(struct.unpack_from('>i', saved[0], 12), (0,))
            check_native(saved)
            command = frame(scheme_apply.APPLY, struct.pack('>iQi2QI', 0, 1, 2, home, other, 6)+b'local\0'+bytes(4))
            applied = left.handle_request(scheme_apply.APPLY, command)
            self.assertEqual(struct.unpack_from('>i', applied[0], 12), (0,))
            changed, = placement.entities(public_layout()).values()
            self.assertNotEqual(changed.rid, row.rid)
            self.assertEqual(public_layout()['contributors'], {str(changed.rid): actor})
            self.assertEqual([store.state.furniture[801] for store in stores], [1, 1])
            check_native(applied)
            self.assertTrue(right.housing.villa.poll(travel[1]))
            before = snapshot()
            self.assertEqual(left.handle_request(scheme_apply.APPLY, command), [applied[0]])
            self.assertEqual(snapshot(), before)

            body = struct.pack('>iiQiBQi', 9, 1, changed.rid, 0, 1, public, public_layout()['version'])
            recycled = right.handle_request(0x71b1, frame(0x71b1, body, partner))
            self.assertEqual(struct.unpack_from('>ii', recycled[0], 12), (9, 0))
            self.assertFalse(placement.entities(public_layout()))
            self.assertEqual([store.state.furniture[801] for store in stores], [2, 1])
            check_native(recycled)
            self.assertTrue(left.housing.villa.poll(travel[0]))
            before = snapshot()
            for session, signin, craft in zip(sessions, signin_frames, craft_frames):
                session.handle_request(welfare.SIGNIN, signin)
                session.handle_request(furniture.CRAFT_REQUEST, craft)
            self.assertEqual(snapshot(), before)
            for store in stores:
                reopened = saves.PurchaseStore(store.path, store.actor, store.policies, wall_clock=lambda: now)
                self.assertEqual(reopened.state.furniture, store.state.furniture)
                self.assertEqual(reopened.state.welfare, store.state.welfare)
                self.assertEqual(reopened.state.villa_furniture, store.state.villa_furniture)
            OBSERVED.update(real_career_sessions=2, actual_original_signin_catalog=True,
                growth=[2, 400], recipe=801, crafted=[2, 1],
                stock_after_original_provider_placement=[2, 0], stock_after_scheme=[1, 1],
                stock_after_partner_recycle=[2, 1], recipe_fee=120,
                scheme_transfers_public_contribution_to_applying_actor=True,
                refunds_each_original_provider=True, observers_received_updates=True,
                signin_craft_and_scheme_replays_preserve_all_saves=True,
                both_stores_reopened=True, selected_villa_packets_fully_decoded=True,
                fixture_boundaries=['土地权属和正式共建关系为临时夹具', '进场旅行状态和地表为夹具；没有游戏进程'],
                game_started=False, gpu_verified=False)
        finally:
            fixture.tearDown()
        OBSERVED['temporary_directory_removed'] = not fixture.root.exists()


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(VillaDailyCobuildJourneyTests))
    if result.wasSuccessful():
        print('VILLA_DAILY_COBUILD_EVIDENCE='+json.dumps(OBSERVED, ensure_ascii=False))
    raise SystemExit(not result.wasSuccessful())
