"""别业图纸、方案和本地重建模板在真实会话中的临时存档验证。"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
OBSERVED = {}


class VillaTemplateApplicationTests(unittest.TestCase):
    def test_original_book_consumption_and_application_route_observation(self):
        from static import test_career_session_integration as roles
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from static.test_native_gifts import request as use_request
        from housing_template_books import ORIGINAL, PARENTS, QUERY, SYNC
        from housing_villa_catalog import local_lands
        from native_items import NormalItem
        from native_role_store import save_roles
        import current_listen_static as client

        decoder = client.rd(0x3ba1290, 555)
        self.assertEqual(hashlib.sha256(decoder).hexdigest(),
                         'b26735667eb7634df6253312ed42eedb0917adc2cac1f8329def04c80b6b3328')
        original = json.loads(ORIGINAL.read_bytes())['items']
        fixture = roles.CareerSessionTests()
        fixture.setUp()
        try:
            role = dict(fixture.session.roles.roles[0], career=5, level=150)
            save_roles(fixture.root / 'offline_roles.json', [role])
            session = fixture.fresh()
            fixture.login(session)
            fixture.select(session, role)
            mall = session.active[2]
            store = mall.store
            actor = role['actor_id']
            self.assertTrue(store.path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
            OBSERVED['temporary_store'] = str(store.path)
            OBSERVED['seed_method'] = 'fixture-only six unbound NormalItem instances; no mall purchase rerun'

            def frame(mid, body):
                return struct.pack('>IIQQI', 28 + len(body), mid, 1, actor, mid) + body

            def template_ids(packets):
                packet, = [p for p in packets if roles.op(p) == SYNC]
                payload = packet[12:]
                cpu = CPU(payload)
                cpu.reg.update(rdx=SYNC, r8=STREAM)
                self.assertEqual(cpu.run(0x3bac610), (0, len(payload)))
                self.assertEqual(cpu.read(OUTPUT, 4), 0)
                self.assertEqual(cpu.read(OUTPUT + 248, 4), 0)
                return [cpu.read(OUTPUT + 88 + i * 8, 8)
                        for i in range(cpu.read(OUTPUT + 84, 4))]

            query = frame(QUERY, bytes(4))
            self.assertEqual(template_ids(session.handle_request(QUERY, query)), [])
            proposed = deepcopy(store.state)
            occupied = {i.position for i in proposed.items if i.container == 2}
            slots = [i for i in range(proposed.bag_slots) if i not in occupied]
            self.assertGreaterEqual(len(slots), len(PARENTS))
            for tid, slot in zip(PARENTS, slots):
                proposed.items.append(NormalItem(tid, proposed.next_guid, 1, slot))
                proposed.next_guid += 1
            store._commit(proposed)
            mall._restore()

            OBSERVED['books'] = []
            expected_templates = set()
            expected_children = Counter()
            for tick, tid in enumerate(PARENTS, 600):
                with self.subTest(book=tid):
                    source, = [i for i in store.state.items if i.template_id == tid]
                    self.assertEqual(source.flags & 1, 0)
                    script = original[str(tid)]['other_effect']
                    template = int(re.search(r'LuaVillaUnlockTemplate\((\d+)\)', script)[1])
                    children = [int(i) for i in re.findall(r'AddGoods\((\d+),1\)', script)]
                    command = use_request(tick=tick, slot=source.position, actor=actor)
                    replies = session.handle_request(0x3e80, command)
                    ack, = [p for p in replies if roles.op(p) == 0x3e81 and p[12] == 3]
                    self.assertEqual(struct.unpack_from('>i', ack, 13)[0], 0)
                    self.assertFalse(any(i.guid == source.guid for i in store.state.items))
                    expected_templates.add(template)
                    expected_children.update(children)
                    self.assertEqual(template_ids(replies), sorted(expected_templates))
                    for child in children:
                        reward, = [i for i in store.state.items if i.template_id == child]
                        self.assertEqual((reward.count, reward.flags & 1), (1, 1))
                    record = dict(item=tid, name=original[str(tid)]['name'], script=script,
                                  template=template, children=children, error=0,
                                  source_removed=True, rewards_bound=True,
                                  templates=sorted(expected_templates),
                                  mids=[f'0x{roles.op(p):04X}' for p in replies])
                    if tick == 600:
                        saved = store.path.read_bytes()
                        replay = session.handle_request(0x3e80, command)
                        replay_ack, = [p for p in replay if roles.op(p) == 0x3e81 and p[12] == 3]
                        self.assertEqual(struct.unpack_from('>i', replay_ack, 13)[0], 0)
                        self.assertEqual(template_ids(replay), [5])
                        self.assertEqual(store.path.read_bytes(), saved)
                        record['replay_save_unchanged'] = True
                        record['replay_mids'] = [f'0x{roles.op(p):04X}' for p in replay]
                    OBSERVED['books'].append(record)
            actual = Counter()
            for item in store.state.items:
                if item.template_id in expected_children:
                    actual[item.template_id] += item.count
            self.assertEqual(actual, expected_children)
            self.assertEqual(len(actual), 18)
            self.assertEqual(store.state.villa_templates, [5, 6, 7])
            OBSERVED['gift_events'] = [dict(args=args, fields=fields)
                                       for args, fields in fixture.events
                                       if args and args[0] == 'gift_opened'
                                       and fields.get('template_id') in PARENTS]
            self.assertEqual(len(OBSERVED['gift_events']), 6)

            reloaded = fixture.fresh()
            fixture.login(reloaded)
            fixture.select(reloaded, role)
            reloaded_store = reloaded.active[2].store
            self.assertTrue(reloaded_store.path.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()))
            self.assertEqual(template_ids(reloaded.handle_request(QUERY, query)), [5, 6, 7])
            self.assertEqual(Counter({i.template_id: i.count for i in reloaded_store.state.items
                                      if i.template_id in expected_children}), expected_children)
            OBSERVED['reload'] = dict(templates=[5, 6, 7], child_templates=18, persisted=True)

            # Reconstructed template detail remains native-decodable and local to this save.
            detail_body = struct.pack('>iiQ', 1, 1, 5)
            cpu = CPU(detail_body)
            cpu.reg.update(rdx=0x728D, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(detail_body)))
            detail = reloaded.handle_request(0x728D, frame(0x728D, detail_body))
            detail_reply, = detail
            self.assertEqual(roles.op(detail_reply), 0x728E)
            self.assertEqual(struct.unpack_from('>ii', detail_reply, 12), (0, 1))
            cpu = CPU(detail_reply[12:])
            cpu.reg.update(rdx=0x728E, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(detail_reply)-12))

            # The client sender uses iPtype=1, one land RID, an access C-string, and a rotation.
            land = next(iter(local_lands()))
            body = struct.pack('>iQiQ', 1, 5, 1, land) + struct.pack('>I', 1) + b'\0' + struct.pack('>i', 0)
            cpu = CPU(body)
            cpu.reg.update(rdx=0x7291, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(body)))
            self.assertEqual((cpu.read(OUTPUT, 4), cpu.read(OUTPUT + 4, 8),
                              cpu.read(OUTPUT + 12, 4), cpu.read(OUTPUT + 16, 8),
                              cpu.read(OUTPUT + 168, 4)), (1, 5, 1, land, 0))
            saved = reloaded_store.path.read_bytes()
            result = reloaded.handle_request(0x7291, frame(0x7291, body))
            apply_reply, apply_notice = result
            self.assertEqual(roles.op(apply_reply), 0x7292)
            self.assertEqual(struct.unpack_from('>iiQ', apply_reply, 12), (-1, 1, 5))
            cpu = CPU(apply_reply[12:])
            cpu.reg.update(rdx=0x7292, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(apply_reply)-12))
            self.assertIn('请进入本人别业后应用本地重建模板'.encode(), apply_notice)
            self.assertEqual(reloaded_store.path.read_bytes(), saved)
            OBSERVED['application_probe'] = dict(
                detail_request=dict(mid='0x728D', body_hex=detail_body.hex(), reply_mid='0x728E',
                                    reply_body_hex=detail_reply[12:].hex(), decoded=True),
                request_mid='0x7291', body_hex=body.hex(), body_bytes=len(body),
                values=dict(iPtype=1, ullParam=5, land_rid=[land], szAccesscode='', iRotate_idx=0),
                reply_mid='0x7292', reply_body_hex=apply_reply[12:].hex(), reply_decoded=True,
                user_notice='请进入本人别业后应用本地重建模板。', save_unchanged=True,
                scope='query returns local reconstructed metadata; application is rejected because this isolated probe has no owned loaded land')

            # A player scheme captures the actual persisted layout through the real session routes.
            import housing_villa_auction as auction
            import housing_villa_catalog as villa_catalog
            import housing_villa_schemes as schemes
            from housing_placement_protocol import EntityCreate, pack_create_entity

            now = [int(reloaded_store.wall_clock())]
            reloaded_store.wall_clock = lambda: now[0]
            draft = deepcopy(reloaded_store.state)
            draft.wallets['silver'] = 10_000_000
            reloaded_store._commit(draft)
            auction.world_state(reloaded_store, open_today=True)
            now[0] += 600
            self.assertEqual(auction.bid(reloaded.active[2], land, 500_000, level=150), 0)
            now[0] = auction.world_state(reloaded_store)['lots'][str(land)][3]
            self.assertIn(land, auction.owned(reloaded_store))
            draft = deepcopy(reloaded_store.state)
            origin = dict(map_id=10010, x=165600, y=66883, z=300, layer=0, direction=0.)
            target = dict(origin, map_id=villa_catalog.MAP, x=87000, y=317000, z=23000)
            draft.travel.update(location=origin, instance=dict(id=land, plane_id=villa_catalog.PLANE,
                map_id=villa_catalog.MAP, origin=origin, location=target, created=now[0], phase='active',
                session='scheme-integration-fixture', hp={}, dead=[], casts=[]))
            draft.furniture[3021] = 2
            row = EntityCreate(0x7500000000000001, 3021, land, (87000., 317000., 23000.),
                               (0., 0., 0., 1.), 0, 10, 0, 0, 0, bytes(4))
            draft.villa_furniture = dict(land=land, version=1,
                entities=[pack_create_entity(row).hex()], receipts={})
            reloaded_store._commit(draft)
            source_terrain = SimpleNamespace(player_sample=lambda *args: {'position': (87000, 317000, 23000)},
                request=lambda *args: 'source-measured-terrain',
                take=lambda *args: {'points': [dict(key=str(land), ok=True, physical_z=22900.125)]})
            villa = reloaded.housing.villa
            source_travel = SimpleNamespace(scene='source-integration-scene', terrain=source_terrain)
            self.assertEqual(villa.poll(source_travel), [])
            self.assertTrue(villa.poll(source_travel))
            self.assertEqual(villa.surface_z, 22900.125)
            inventory = deepcopy(reloaded_store.state.items), deepcopy(reloaded_store.state.furniture)
            desc = '临溪旧筑'.encode()+b'\0'
            client_info = struct.pack('>II', 0, len(desc))+desc+struct.pack('>ii', now[0], 0)
            save_body = struct.pack('>iiiQ', 0, 0, 1, land)+client_info
            saved_scheme = reloaded.handle_request(schemes.SAVE, frame(schemes.SAVE, save_body))
            ack, = [p for p in saved_scheme if roles.op(p) == schemes.SAVE_REPLY]
            self.assertEqual(struct.unpack_from('>iiiiQQ', ack, 12), (0, 0, 1, 1, land, 1))
            scheme_query = struct.pack('>iiQ', 0, 1, 1)
            scheme_reply, = reloaded.handle_request(schemes.DETAIL, frame(schemes.DETAIL, scheme_query))
            cpu = CPU(scheme_reply[12:])
            cpu.reg.update(rdx=schemes.DETAIL_REPLY, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(scheme_reply)-12))
            self.assertEqual(cpu.read(OUTPUT+8, 8), 1)
            renamed = '新名'.encode()+b'\0'
            rename_body = (struct.pack('>iQII', 0, 1, 0, len(renamed))+renamed+bytes(8))
            rename_replies = reloaded.handle_request(schemes.RENAME, frame(schemes.RENAME, rename_body))
            self.assertEqual(struct.unpack_from('>iiQ', rename_replies[0], 12), (0, 0, 1))
            self.assertEqual((reloaded_store.state.items, reloaded_store.state.furniture), inventory)
            OBSERVED['scheme_routes'] = dict(saved_mid='0x728F', save_ack=ack[12:].hex(),
                detail_mid='0x728D', detail_reply='0x728E', original_decoder_consumed=len(scheme_reply)-12,
                renamed_mid='0x728B', inventory_unchanged=True,
                stored_layout=deepcopy(reloaded_store.state.villa_schemes['slots']['0']['layout']))

            # Apply the saved pose after a later edit, through the actual 7291 session route.
            import housing_villa_placement as placement
            import housing_villa_scheme_apply as scheme_apply

            draft = deepcopy(reloaded_store.state)
            draft.villa_furniture.update(version=2, entities=[pack_create_entity(replace(row,
                position=(88000., 318000., 23000.))).hex()])
            reloaded_store._commit(draft)
            apply_body = struct.pack('>iQiQ', 0, 1, 1, land)+struct.pack('>I', 1)+bytes(1)+struct.pack('>i', 0)
            cpu = CPU(apply_body)
            cpu.reg.update(rdx=scheme_apply.APPLY, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(apply_body)))
            command = frame(scheme_apply.APPLY, apply_body)
            applied = reloaded.handle_request(scheme_apply.APPLY, command)
            self.assertEqual([roles.op(p) for p in applied], [0x7292, 0x7212, 0x7211, 0x7303, 0x72C0])
            self.assertEqual(struct.unpack_from('>iiQ', applied[0], 12), (0, 0, 1))
            for packet in applied:
                cpu = CPU(packet[12:])
                mid = roles.op(packet)
                cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
                decoder = 0x3bba900 if mid in (0x7211, 0x7212) else 0x3bac610
                self.assertEqual(cpu.run(decoder), (0, len(packet)-12))
            restored, = placement.entities(reloaded_store.state.villa_furniture).values()
            self.assertEqual((restored.template, restored.parent, restored.position, restored.rotation),
                             (row.template, land, row.position, row.rotation))
            self.assertNotEqual(restored.rid, row.rid)
            self.assertEqual(reloaded_store.state.villa_furniture['version'], 3)
            self.assertEqual((reloaded_store.state.items, reloaded_store.state.furniture), inventory)
            before_replay = reloaded_store.path.read_bytes()
            self.assertEqual(reloaded.handle_request(scheme_apply.APPLY, command), [applied[0]])
            self.assertEqual(reloaded_store.path.read_bytes(), before_replay)
            self.assertEqual(reloaded_store.state.villa_schemes['slots']['0']['layout'],
                             OBSERVED['scheme_routes']['stored_layout'])
            OBSERVED['scheme_routes']['application'] = dict(request_mid='0x7291', ptype=0,
                body_hex=apply_body.hex(), reply_mid='0x7292', reply_hex=applied[0].hex(),
                all_native_replies_decoded=True, mids=[hex(roles.op(p)) for p in applied],
                restored_position=restored.position, restored_parent=str(restored.parent),
                new_entity_rid=str(restored.rid), version=3, inventory_unchanged=True,
                replay_save_unchanged=True, saved_layout_unchanged=True)

            # Enter a different owned plot with its own terrain measurement, then apply the same scheme.
            new_land = list(local_lands())[2]
            world = auction.world_state(reloaded_store)
            world['lots'][str(new_land)] = world['lots'].pop(str(land))
            from native_purchase_store import _replace_purchase_bytes

            _replace_purchase_bytes(reloaded_store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
            draft = deepcopy(reloaded_store.state)
            placement.recycle(reloaded_store, draft, placement.entities(draft.villa_furniture))
            draft.villa_furniture = {}
            draft.travel['instance']['id'] = new_land
            reloaded_store._commit(draft)
            villa.loaded(None)
            self.assertIsNone(villa.surface_z)
            target_terrain = SimpleNamespace(player_sample=source_terrain.player_sample,
                request=lambda *args: 'target-measured-terrain',
                take=lambda *args: {'points': [dict(key=str(new_land), ok=True, physical_z=50117.375)]})
            target_travel = SimpleNamespace(scene='target-integration-scene', terrain=target_terrain)
            self.assertEqual(villa.poll(target_travel), [])
            self.assertTrue(villa.poll(target_travel))
            cross_body = struct.pack('>iQiQ', 0, 1, 1, new_land)+struct.pack('>I', 1)+bytes(1)+struct.pack('>i', 0)
            cross_command = frame(scheme_apply.APPLY, cross_body)
            cross_replies = reloaded.handle_request(scheme_apply.APPLY, cross_command)
            self.assertEqual([roles.op(p) for p in cross_replies], [0x7292, 0x7211, 0x7303, 0x72C0])
            self.assertEqual(struct.unpack_from('>iiQ', cross_replies[0], 12), (0, 0, 1))
            for packet in cross_replies:
                cpu = CPU(packet[12:])
                mid = roles.op(packet)
                cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
                self.assertEqual(cpu.run(0x3bba900 if mid == 0x7211 else 0x3bac610), (0, len(packet)-12))
            row, = placement.entities(reloaded_store.state.villa_furniture).values()
            attributes = villa_catalog.lands()[local_lands()[new_land][2]]
            expected = (int(attributes['iPosX'])+int(attributes['iLengthX'])/2+600.,
                        int(attributes['iPosY'])+int(attributes['iLengthY'])/2+200., 50217.25)
            self.assertEqual((row.parent, row.position), (new_land, expected))
            self.assertEqual((reloaded_store.state.items, reloaded_store.state.furniture), inventory)
            self.assertEqual(reloaded_store.state.villa_schemes['slots']['0']['surface_z'], 22900.125)
            before_replay = reloaded_store.path.read_bytes()
            self.assertEqual(reloaded.handle_request(scheme_apply.APPLY, cross_command), [cross_replies[0]])
            self.assertEqual(reloaded_store.path.read_bytes(), before_replay)
            OBSERVED['scheme_routes']['cross_plot_application'] = dict(source_land=str(land), target_land=str(new_land),
                source_surface_z=22900.125, target_surface_z=50117.375, expected_position=expected,
                restored_position=row.position, restored_parent=str(row.parent), all_native_replies_decoded=True,
                inventory_unchanged=True, replay_save_unchanged=True,
                measurement_scope='isolated terrain fixture drives real VillaScene.poll; no new live client measurement')

            # Save a two-owner formal-union snapshot through the same actual scheme routes.
            from native_purchase_store import PurchaseStore
            from role_appearance_store import store_path

            partner_actor = actor+1
            partner = PurchaseStore(store_path(reloaded_store.path.parent, partner_actor), partner_actor,
                                    reloaded_store.policies, wall_clock=lambda: now[0])
            draft = deepcopy(partner.state)
            partner_row = replace(row, rid=row.rid+100, parent=land, position=(86400., 316800., 50117.375))
            draft.furniture = {3021: 1}
            draft.villa_furniture = dict(land=land, version=4,
                entities=[pack_create_entity(partner_row).hex()], receipts={})
            partner._commit(draft)
            world = auction.world_state(reloaded_store)
            world['lots'][str(land)] = [partner_actor, *world['lots'][str(new_land)][1:]]
            world['formal_unions'] = [dict(members=[actor, partner_actor], created=now[0])]
            _replace_purchase_bytes(reloaded_store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
            group_heights = {new_land: 50117.375, land: 50000.}
            target_terrain.take = lambda *args: {'points': [
                dict(key=str(rid), ok=True, physical_z=height) for rid, height in group_heights.items()]}
            villa.loaded(None)
            self.assertEqual(villa.poll(target_travel), [])
            self.assertTrue(villa.poll(target_travel))
            self.assertEqual(villa.surfaces, group_heights)
            partner_before = partner.path.read_bytes()
            multi_body = struct.pack('>iii2Q', 0, 1, 2, new_land, land)+client_info
            multi_replies = reloaded.handle_request(schemes.SAVE, frame(schemes.SAVE, multi_body))
            self.assertEqual(struct.unpack_from('>iiii3Q', multi_replies[0], 12), (0, 0, 2, 2, new_land, land, 2))
            multi_record = deepcopy(reloaded_store.state.villa_schemes['slots']['1'])
            self.assertEqual(multi_record['pattern_type'], 2)
            self.assertEqual(multi_record['owners'], [actor, partner_actor])
            self.assertEqual([layout['version'] for layout in multi_record['layouts']], [1, 4])
            self.assertEqual(multi_record['surfaces'], {str(rid): height for rid, height in group_heights.items()})
            self.assertEqual((reloaded_store.state.items, reloaded_store.state.furniture), inventory)
            self.assertEqual(partner.path.read_bytes(), partner_before)
            query_body = struct.pack('>iiQ', 0, 1, 2)
            queried, = reloaded.handle_request(schemes.DETAIL, frame(schemes.DETAIL, query_body))
            cpu = CPU(queried[12:])
            cpu.reg.update(rdx=schemes.DETAIL_REPLY, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(queried)-12))
            self.assertEqual((cpu.read(OUTPUT+32, 4), cpu.read(OUTPUT+36, 4)), (2, 2))
            multi_rename = struct.pack('>iQII', 0, 2, 0, len(renamed))+renamed+bytes(8)
            renamed_multi = reloaded.handle_request(schemes.RENAME, frame(schemes.RENAME, multi_rename))
            self.assertEqual(struct.unpack_from('>iiQ', renamed_multi[0], 12), (0, 0, 2))
            self.assertEqual(reloaded_store.state.villa_schemes['slots']['1']['layouts'], multi_record['layouts'])
            unsupported_body = struct.pack('>iQi2Q', 0, 2, 2, new_land, land)+struct.pack('>I', 1)+bytes(1)+struct.pack('>i', 1)
            before_unsupported = reloaded_store.path.read_bytes()
            unsupported = reloaded.handle_request(scheme_apply.APPLY, frame(scheme_apply.APPLY, unsupported_body))
            self.assertEqual(struct.unpack_from('>iiQ', unsupported[0], 12), (auction.SAVE_FAILED, 0, 2))
            self.assertEqual(reloaded_store.path.read_bytes(), before_unsupported)
            self.assertEqual(partner.path.read_bytes(), partner_before)
            OBSERVED['scheme_routes']['multi_plot_save'] = dict(lands=[str(new_land), str(land)],
                owners=[str(actor), str(partner_actor)], shape=2, source_versions=[1, 4],
                save_reply=multi_replies[0].hex(), detail_bytes=len(queried)-12,
                native_detail_decoded=True, renamed=True, source_layouts_unchanged=True,
                inventory_unchanged=True, partner_save_unchanged=True,
                mismatched_rotated_shape_explicit_failure=True, unavailable_apply_save_unchanged=True)

            partner_inventory = deepcopy(partner.state.items), deepcopy(partner.state.furniture)
            for source_store in (reloaded_store, partner):
                draft = deepcopy(source_store.state)
                current, = placement.entities(draft.villa_furniture).values()
                moved = replace(current, position=(current.position[0]+50, *current.position[1:]))
                draft.villa_furniture.update(version=draft.villa_furniture['version']+1,
                    entities=[pack_create_entity(moved).hex()], receipts={})
                source_store._commit(draft)
            multi_apply_body = (struct.pack('>iQi2Q', 0, 2, 2, new_land, land)
                                +struct.pack('>I', 1)+bytes(1)+struct.pack('>i', 0))
            cpu = CPU(multi_apply_body)
            cpu.reg.update(rdx=scheme_apply.APPLY, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(multi_apply_body)))
            multi_command = frame(scheme_apply.APPLY, multi_apply_body)
            multi_applied = reloaded.handle_request(scheme_apply.APPLY, multi_command)
            self.assertEqual([roles.op(p) for p in multi_applied], [0x7292]+[0x7212, 0x7211, 0x7303]*2+[0x72C0])
            self.assertEqual(struct.unpack_from('>iiQ', multi_applied[0], 12), (0, 0, 2))
            for packet in multi_applied:
                cpu = CPU(packet[12:])
                mid = roles.op(packet)
                cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
                self.assertEqual(cpu.run(0x3bba900 if mid in (0x7211, 0x7212) else 0x3bac610), (0, len(packet)-12))
            for source_store, saved in zip((reloaded_store, partner), multi_record['layouts']):
                current, = placement.entities(source_store.state.villa_furniture).values()
                original, = placement.entities(saved).values()
                self.assertEqual(replace(current, rid=original.rid), original)
                self.assertEqual(source_store.state.villa_furniture['version'], saved['version']+2)
                fresh_store = PurchaseStore(source_store.path, source_store.actor, source_store.policies)
                self.assertEqual(fresh_store.state.villa_furniture, source_store.state.villa_furniture)
            self.assertEqual((reloaded_store.state.items, reloaded_store.state.furniture), inventory)
            self.assertEqual((partner.state.items, partner.state.furniture), partner_inventory)
            before_multi_replay = reloaded_store.path.read_bytes(), partner.path.read_bytes()
            self.assertEqual(reloaded.handle_request(scheme_apply.APPLY, multi_command), [multi_applied[0]])
            self.assertEqual((reloaded_store.path.read_bytes(), partner.path.read_bytes()), before_multi_replay)
            self.assertEqual(reloaded_store.state.villa_schemes['slots']['1']['layouts'], multi_record['layouts'])
            OBSERVED['scheme_routes']['multi_plot_restore'] = dict(lands=[str(new_land), str(land)],
                owners=[str(actor), str(partner_actor)], source_versions=[1, 4], restored_versions=[3, 6],
                request_body=multi_apply_body.hex(), reply=multi_applied[0].hex(),
                all_native_replies_decoded=True, both_layouts_restored=True, original_orientation=True,
                both_inventories_unchanged=True, both_reopened_layouts_match=True,
                replay_both_saves_unchanged=True, saved_scheme_unchanged=True)

            rotated_body = multi_apply_body[:-4]+struct.pack('>i', 2)
            cpu = CPU(rotated_body)
            cpu.reg.update(rdx=scheme_apply.APPLY, r8=STREAM)
            self.assertEqual(cpu.run(0x3bac610), (0, len(rotated_body)))
            rotated_command = frame(scheme_apply.APPLY, rotated_body)
            rotated = reloaded.handle_request(scheme_apply.APPLY, rotated_command)
            self.assertEqual([roles.op(p) for p in rotated], [0x7292]+[0x7212, 0x7211, 0x7303]*2+[0x72C0])
            self.assertEqual(struct.unpack_from('>iiQ', rotated[0], 12), (0, 0, 2))
            for packet in rotated:
                cpu = CPU(packet[12:])
                mid = roles.op(packet)
                cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
                self.assertEqual(cpu.run(0x3bba900 if mid in (0x7211, 0x7212) else 0x3bac610), (0, len(packet)-12))
            for source_store, saved in zip((partner, reloaded_store), multi_record['layouts']):
                current, = placement.entities(source_store.state.villa_furniture).values()
                original, = placement.entities(saved).values()
                target = source_store.state.villa_furniture['land']
                x, y, z = original.position
                expected_pose = (172800.-x, 614400.-y,
                                 z+group_heights[target]-group_heights[saved['land']])
                self.assertEqual(current, replace(original, rid=current.rid, parent=target,
                    position=expected_pose, rotation=(0., 0., -1., 0.)))
                self.assertEqual(PurchaseStore(source_store.path, source_store.actor,
                    source_store.policies).state.villa_furniture, source_store.state.villa_furniture)
            self.assertEqual((reloaded_store.state.items, reloaded_store.state.furniture), inventory)
            self.assertEqual((partner.state.items, partner.state.furniture), partner_inventory)
            before_rotated_replay = reloaded_store.path.read_bytes(), partner.path.read_bytes()
            self.assertEqual(reloaded.handle_request(scheme_apply.APPLY, rotated_command), [rotated[0]])
            self.assertEqual((reloaded_store.path.read_bytes(), partner.path.read_bytes()), before_rotated_replay)
            OBSERVED['scheme_routes']['multi_plot_rotation'] = dict(rotation=2,
                source_lands=[str(new_land), str(land)], mapped_lands=[str(land), str(new_land)],
                measured_heights={str(rid): height for rid, height in group_heights.items()},
                request_body=rotated_body.hex(), reply=rotated[0].hex(),
                all_native_replies_decoded=True, both_world_poses_match=True,
                both_inventories_unchanged=True, both_reopened_layouts_match=True,
                replay_both_saves_unchanged=True,
                measurement_scope='isolated terrain fixture drives real VillaScene.poll; no new live client measurement')

            from housing_template_books import TEMPLATE_RULES
            from housing_villa_scene import VillaScene

            # 临时补齐本地配方库存，保留已经解锁的原图纸及真实请求分发链。
            draft = deepcopy(reloaded_store.state)
            draft.furniture.update({tid: 1 for rule in TEMPLATE_RULES.values() for tid in rule['furniture']})
            reloaded_store._commit(draft)
            draft = deepcopy(partner.state)
            draft.travel = deepcopy(reloaded_store.state.travel)
            draft.travel['instance']['id'] = land
            partner._commit(draft)
            partner_housing = SimpleNamespace(store=partner, nonce='partner-template-scene',
                                               emit=lambda *args, **kwargs: None)
            partner_villa = VillaScene(partner_housing)
            partner_travel = SimpleNamespace(scene='partner-template-scene', terrain=target_terrain)
            self.assertEqual(partner_villa.poll(partner_travel), [])
            partner_snapshot = partner_villa.poll(partner_travel)
            self.assertEqual([roles.op(p) for p in partner_snapshot],
                             [0x72F6, 0x71B6, 0x7211, 0x71B6, 0x7211, 0x72C0, 0x7304])
            from static.mall.inspect_villa_edit_access_20261202 import decode_rows, permission_probe
            access_frame, = [p for p in partner_snapshot if roles.op(p) == 0x7304]
            status, consumed, access_rows = decode_rows(access_frame[12:])
            self.assertEqual((status, consumed), (0, len(access_frame)-12))
            self.assertEqual({row[0]:row[1] for row in access_rows}, {new_land:actor, land:partner_actor})
            self.assertTrue(permission_probe(new_land, actor, partner_actor,
                                             tuple(row[0] for row in access_rows))['permitted'])
            OBSERVED['edit_access'] = dict(message='0x7304', measured_lands=2,
                real_owners_preserved=True, original_decoder_full_consumption=True,
                original_native_partner_gate_permits=True)
            partner_before = partner.path.read_bytes()
            bags, wallets = deepcopy(reloaded_store.state.items), deepcopy(reloaded_store.state.wallets)
            total = Counter(reloaded_store.state.furniture)+scheme_apply.source_counts(reloaded_store.state.villa_furniture)[0]
            rebuilt = []
            for rotation, template in enumerate((1, 5, 6, 7)):
                version = reloaded_store.state.villa_furniture['version']
                template_body = (struct.pack('>iQiQ', 1, template, 1, new_land)
                                 +struct.pack('>I', 1)+bytes(1)+struct.pack('>i', rotation))
                template_command = frame(0x7291, template_body)
                applied = reloaded.handle_request(0x7291, template_command)
                self.assertEqual(struct.unpack_from('>iiQ', applied[0], 12), (0, 1, template))
                self.assertEqual([roles.op(p) for p in applied[:4]], [0x7292, 0x7212, 0x7211, 0x7303])
                for packet in applied[:5]:
                    mid = roles.op(packet)
                    cpu = CPU(packet[12:])
                    cpu.reg.update(rdx=mid, r8=STREAM, r9=1)
                    self.assertEqual(cpu.run(0x3bba900 if mid in (0x7211, 0x7212) else 0x3bac610),
                                     (0, len(packet)-12))
                current = reloaded_store.state.villa_furniture
                self.assertEqual(current['version'], version+1)
                self.assertEqual({row.template for row in placement.entities(current).values()},
                                 set(TEMPLATE_RULES[template]['furniture']))
                self.assertEqual(Counter(reloaded_store.state.furniture)+scheme_apply.source_counts(current)[0], total)
                self.assertEqual((reloaded_store.state.items, reloaded_store.state.wallets), (bags, wallets))
                self.assertEqual(PurchaseStore(reloaded_store.path, actor, reloaded_store.policies).state.villa_furniture, current)
                self.assertEqual(partner_villa.poll(partner_travel),
                                 [*applied[1:4], placement.warehouse_snapshot(partner.state)])
                self.assertEqual(partner_villa.poll(partner_travel), [])
                expected_visible = ({placement.floor_rid(new_land), placement.floor_rid(land)}
                                    | placement.entities(current).keys()
                                    | placement.entities(partner.state.villa_furniture).keys())
                self.assertEqual(set(villa.entities), expected_visible)
                self.assertEqual(set(partner_villa.entities), expected_visible)
                saved = reloaded_store.path.read_bytes()
                self.assertEqual(reloaded.handle_request(0x7291, template_command), [applied[0]])
                self.assertEqual(reloaded_store.path.read_bytes(), saved)
                self.assertEqual(partner.path.read_bytes(), partner_before)
                rebuilt.append(dict(template=template, rotation=rotation, version=version+1,
                                    inventory_conserved=True, partner_notified_once=True,
                                    native_replies_decoded=True, persisted=True, replay_ack_only=True))
            OBSERVED['reconstructed_templates'] = rebuilt

            from housing_placement_protocol import MOVE_ROW, MERGE_ROW, VILLA_MOVE
            from static.mall.test_housing_villa_merged import merged_rows
            from static.mall.test_housing_placement_protocol import native_decode

            current = reloaded_store.state.villa_furniture
            row = next(iter(placement.entities(current).values()))
            override = (row.rid, row.template, 0., 0., 1., 0.)
            merged_body = (struct.pack('>ii', 7, 1)
                +MOVE_ROW.pack(row.rid, *row.position, *row.rotation, placement.floor_rid(new_land),
                               row.mask, row.scale, row.attach_index, row.mirror, row.color)
                +struct.pack('>i', 1)+MERGE_ROW.pack(*override)
                +struct.pack('>BQi', 1, new_land, current['version']))
            self.assertEqual(native_decode(VILLA_MOVE, merged_body), (0, len(merged_body)))
            merged_command = frame(VILLA_MOVE, merged_body)
            merged_replies = reloaded.handle_request(VILLA_MOVE, merged_command)
            self.assertEqual([roles.op(p) for p in merged_replies], [0x71B0, 0x7213, 0x7303, 0x72C0])
            self.assertEqual(struct.unpack_from('>ii', merged_replies[0], 12), (7, 0))
            self.assertEqual(merged_rows(merged_replies[1]), (override,))
            for packet in merged_replies:
                mid = roles.op(packet)
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*merged_replies[1:3], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            self.assertEqual(PurchaseStore(reloaded_store.path, actor, reloaded_store.policies)
                             .state.villa_furniture['merged'], [list(override)])
            total_after = (Counter(reloaded_store.state.furniture)
                           +scheme_apply.source_counts(reloaded_store.state.villa_furniture)[0])
            self.assertEqual(total_after, total)
            saved = reloaded_store.path.read_bytes()
            self.assertEqual(reloaded.handle_request(VILLA_MOVE, merged_command), [merged_replies[0]])
            self.assertEqual(reloaded_store.path.read_bytes(), saved)
            self.assertEqual(partner.path.read_bytes(), partner_before)
            originals = list(reloaded_store.state.villa_furniture['entities'])
            reset = (row.rid, 0, 0., 0., 0., 1.)
            merge_only_body = (struct.pack('>iii', 8, 0, 1)+MERGE_ROW.pack(*reset)
                +struct.pack('>BQi', 1, new_land, reloaded_store.state.villa_furniture['version']))
            self.assertEqual(native_decode(VILLA_MOVE, merge_only_body), (0, len(merge_only_body)))
            merge_only_command = frame(VILLA_MOVE, merge_only_body)
            merge_only_replies = reloaded.handle_request(VILLA_MOVE, merge_only_command)
            self.assertEqual(struct.unpack_from('>ii', merge_only_replies[0], 12), (8, 0))
            self.assertEqual(merged_rows(merge_only_replies[1]), (reset,))
            for packet in merge_only_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*merge_only_replies[1:3], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            self.assertEqual(reloaded_store.state.villa_furniture['entities'], originals)
            self.assertEqual(PurchaseStore(reloaded_store.path, actor, reloaded_store.policies)
                             .state.villa_furniture['merged'], [list(reset)])
            saved = reloaded_store.path.read_bytes()
            self.assertEqual(reloaded.handle_request(VILLA_MOVE, merge_only_command), [merge_only_replies[0]])
            self.assertEqual(reloaded_store.path.read_bytes(), saved)
            OBSERVED['merged_edit'] = dict(native_request_and_replies_decoded=True,
                owner_saved_merge=True, partner_notified_once=True, materials_conserved=True,
                replay_ack_only=True, partner_save_unchanged=True, merge_only_refresh=True,
                merge_only_base_layout_unchanged=True)

            neighbor = next(iter(placement.entities(partner.state.villa_furniture).values()))
            cross_merged = ((row.rid, row.template, 0., 0., 1., 0.),
                            (neighbor.rid, neighbor.template, 0., 0., 1., 0.))
            versions = ((new_land, reloaded_store.state.villa_furniture['version']),
                        (land, partner.state.villa_furniture['version']))
            inventories = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                           for s in (reloaded_store, partner)]
            original_entities = [list(s.state.villa_furniture['entities']) for s in (reloaded_store, partner)]
            cross_body = (struct.pack('>iii', 9, 0, len(cross_merged))
                +b''.join(MERGE_ROW.pack(*entry) for entry in cross_merged)+bytes([len(versions)])
                +b''.join(struct.pack('>Qi', *entry) for entry in versions))
            self.assertEqual(native_decode(VILLA_MOVE, cross_body), (0, len(cross_body)))
            cross_command = frame(VILLA_MOVE, cross_body)
            cross_replies = reloaded.handle_request(VILLA_MOVE, cross_command)
            self.assertEqual([roles.op(packet) for packet in cross_replies],
                             [0x71B0, 0x7213, 0x7303, 0x7213, 0x7303, 0x72C0])
            self.assertEqual(struct.unpack_from('>ii', cross_replies[0], 12), (9, 0))
            for packet in cross_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*cross_replies[1:5], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            for source, (target, version), merged in zip((reloaded_store, partner), versions, cross_merged):
                current = source.state.villa_furniture
                self.assertEqual((current['land'], current['version'], current['merged']),
                                 (target, version+1, [list(merged)]))
                self.assertEqual(PurchaseStore(source.path, source.actor, source.policies).state.villa_furniture,
                                 current)
            self.assertEqual([s.state.villa_furniture['entities'] for s in (reloaded_store, partner)], original_entities)
            self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                              for s in (reloaded_store, partner)], inventories)
            before = reloaded_store.path.read_bytes(), partner.path.read_bytes()
            self.assertEqual(reloaded.handle_request(VILLA_MOVE, cross_command), [cross_replies[0]])
            self.assertEqual((reloaded_store.path.read_bytes(), partner.path.read_bytes()), before)
            OBSERVED['cross_land_merge'] = dict(native_request_and_replies_decoded=True,
                both_owners_saved=True, both_versions_advanced_once=True, original_entities_unchanged=True,
                materials_and_wallets_unchanged=True, partner_notified_once=True, replay_ack_only=True)

            # 仅在临时档制造旧版共建重号，经真实会话场景入口自动修复。
            villa.loaded(None)
            partner_villa.loaded(None)
            legacy_id = 0x7000000000100000
            legacy_layouts = []
            schemes_before = deepcopy(reloaded_store.state.villa_schemes)
            for source in (reloaded_store, partner):
                draft = deepcopy(source.state)
                layout = draft.villa_furniture
                rows = list(placement.entities(layout).values())
                identities = {rows[0].rid: legacy_id}
                layout['entities'] = [pack_create_entity(replace(entry,
                    rid=identities.get(entry.rid, entry.rid),
                    parent=identities.get(entry.parent, entry.parent))).hex() for entry in rows]
                if 'bag_sources' in layout:
                    layout['bag_sources'] = {str(identities.get(int(rid), int(rid))): value
                                             for rid, value in layout['bag_sources'].items()}
                layout['merged'] = [[identities.get(entry[0], entry[0]), *entry[1:]]
                                    for entry in layout['merged']]
                source._commit(draft)
                legacy_layouts.append(deepcopy(layout))
            self.assertEqual(set(placement.entities(legacy_layouts[0]))
                             & set(placement.entities(legacy_layouts[1])), {legacy_id})
            self.assertEqual(villa.poll(target_travel), [])
            repaired_packets = villa.poll(target_travel)
            self.assertTrue(repaired_packets)
            for packet in repaired_packets:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            repaired_ids = set()
            for source, previous in zip((reloaded_store, partner), legacy_layouts):
                current = source.state.villa_furniture
                rows = list(placement.entities(current).values())
                original = list(placement.entities(previous).values())
                self.assertFalse(repaired_ids & set(placement.entities(current)))
                repaired_ids.update(placement.entities(current))
                self.assertNotEqual(rows[0].rid, legacy_id)
                identities = {legacy_id: rows[0].rid}
                self.assertEqual(rows, [replace(entry, rid=identities.get(entry.rid, entry.rid),
                    parent=identities.get(entry.parent, entry.parent)) for entry in original])
                self.assertEqual(current['merged'], [[identities.get(entry[0], entry[0]), *entry[1:]]
                                                    for entry in previous['merged']])
                self.assertEqual(current['version'], previous['version']+1)
                self.assertEqual(current['receipts'], {})
                self.assertEqual(PurchaseStore(source.path, source.actor, source.policies)
                                 .state.villa_furniture, current)
            self.assertNotIn(legacy_id, repaired_ids)
            self.assertEqual(set(villa.entities), repaired_ids
                             | {placement.floor_rid(new_land), placement.floor_rid(land)})
            self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                              for s in (reloaded_store, partner)], inventories)
            self.assertEqual(reloaded_store.state.villa_schemes, schemes_before)
            repaired_saves = [(s.path.read_bytes(), s.state.next_guid) for s in (reloaded_store, partner)]
            villa.loaded(None)
            self.assertEqual(villa.poll(target_travel), [])
            self.assertEqual(villa.poll(target_travel), repaired_packets)
            self.assertEqual([(s.path.read_bytes(), s.state.next_guid)
                              for s in (reloaded_store, partner)], repaired_saves)
            OBSERVED['legacy_scene_id_repair'] = dict(land_count=2, duplicate_id=str(legacy_id),
                repaired_ids=sorted(str(rid) for rid in repaired_ids),
                versions_before=[entry['version'] for entry in legacy_layouts],
                versions_after=[s.state.villa_furniture['version'] for s in (reloaded_store, partner)],
                native_snapshot_decoded=True, both_layouts_persisted=True, poses_and_merges_preserved=True,
                materials_and_wallets_unchanged=True, saved_scheme_unchanged=True,
                reentry_saves_and_counters_unchanged=True)

            # 原建造信息刷新由真实会话分发；保留字段不充当土地ID或页码。
            refresh_before = [(s.path.read_bytes(), s.state.next_guid) for s in (reloaded_store, partner)]
            refresh_versions = {s.state.villa_furniture['land']: s.state.villa_furniture['version']
                                for s in (reloaded_store, partner)}
            for reserved in (0, 9, -1):
                refreshed = reloaded.handle_request(0x71B5, frame(0x71B5, struct.pack('>i', reserved)))
                self.assertEqual([roles.op(p) for p in refreshed], [0x71B6, 0x71B6])
                self.assertEqual([struct.unpack_from('>Q', p, 12)[0] for p in refreshed], [new_land, land])
                for packet in refreshed:
                    rid, owner, version = struct.unpack_from('>QQi', packet, 12)
                    self.assertEqual(version, refresh_versions[rid])
                    self.assertEqual(owner, actor if rid == new_land else partner.actor)
                    self.assertEqual(native_decode(0x71B6, packet[12:]), (0, len(packet)-12))
            self.assertEqual([(s.path.read_bytes(), s.state.next_guid)
                              for s in (reloaded_store, partner)], refresh_before)
            OBSERVED['building_refresh'] = dict(request='0x71B5', reply='0x71B6',
                reserved_values=[0, 9, -1], measured_lands=2, latest_owner_versions=True,
                original_decoder_full_consumption=True, saves_and_counters_unchanged=True,
                real_career_session_dispatch=True)

            # 当前角色在本人地块，独立缩放已测高邻地的物件，保存到真正所有者。
            self.assertEqual(partner_villa.poll(partner_travel), [])
            self.assertTrue(partner_villa.poll(partner_travel))
            scale_target = next(entry for entry in placement.entities(partner.state.villa_furniture).values()
                if villa_catalog.furniture()[entry.template].get('bScalable') == 'TRUE'
                and int(villa_catalog.furniture()[entry.template]['fScaleMax']) >= 20)
            scale_value = 20 if scale_target.scale != 20 else 10
            scale_version = partner.state.villa_furniture['version']
            scale_inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture),
                deepcopy(s.state.wallets), s.state.next_guid) for s in (reloaded_store, partner)]
            own_before = reloaded_store.path.read_bytes()
            scale_body = struct.pack('>iiQBB', 61, scale_version, scale_target.rid, scale_value, 1)
            self.assertEqual(native_decode(0x71B3, scale_body), (0, len(scale_body)))
            scale_command = frame(0x71B3, scale_body)
            scale_replies = reloaded.handle_request(0x71B3, scale_command)
            self.assertEqual([roles.op(p) for p in scale_replies], [0x71B4, 0x7213, 0x7303, 0x72C0])
            self.assertEqual(struct.unpack_from('>iiiQ', scale_replies[0], 12),
                             (61, scale_version+1, 0, scale_target.rid))
            for packet in scale_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            self.assertEqual(placement.entities(partner.state.villa_furniture)[scale_target.rid],
                             replace(scale_target, scale=scale_value, mirror=1))
            self.assertEqual(PurchaseStore(partner.path, partner.actor, partner.policies).state.villa_furniture,
                             partner.state.villa_furniture)
            self.assertEqual(reloaded_store.path.read_bytes(), own_before)
            self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets, s.state.next_guid)
                              for s in (reloaded_store, partner)], scale_inventory)
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*scale_replies[1:3], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            scale_saves = reloaded_store.path.read_bytes(), partner.path.read_bytes()
            self.assertEqual(reloaded.handle_request(0x71B3, scale_command), [scale_replies[0]])
            self.assertEqual((reloaded_store.path.read_bytes(), partner.path.read_bytes()), scale_saves)
            self.assertEqual(partner_villa.poll(partner_travel), [])
            OBSERVED['independent_scale'] = dict(request='0x71B3', reply='0x71B4',
                target_owner=str(partner.actor), target_land=str(land), target_entity=str(scale_target.rid),
                version_before=scale_version, version_after=scale_version+1, scale=scale_value, negative=1,
                native_request_and_replies_decoded=True, correct_owner_persisted=True,
                requesting_owner_save_unchanged=True, inventories_wallets_and_counters_unchanged=True,
                observer_notified_once=True, replay_ack_only=True, real_career_session_dispatch=True)

            from static.mall.test_housing_villa_status import status_rows
            status_color = bytes((66, 120, 200, 155))
            status_version = partner.state.villa_furniture['version']
            status_target = placement.entities(partner.state.villa_furniture)[scale_target.rid]
            status_before = reloaded_store.path.read_bytes()
            status_inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture),
                deepcopy(s.state.wallets), s.state.next_guid) for s in (reloaded_store, partner)]
            status_body = struct.pack('>iiQQ4siB', 72, status_version, status_target.rid,
                status_target.rid, status_color, 45, 1)
            self.assertEqual(native_decode(0x71B7, status_body), (0, len(status_body)))
            status_command = frame(0x71B7, status_body)
            status_replies = reloaded.handle_request(0x71B7, status_command)
            self.assertEqual([roles.op(p) for p in status_replies], [0x71B8, 0x7214, 0x7303, 0x72C0])
            self.assertEqual(struct.unpack_from('>iiiQ', status_replies[0], 12),
                             (72, status_version+1, 0, status_target.rid))
            self.assertEqual(status_rows(status_replies[1]), ((status_target.rid, status_color, 45, 1),))
            for packet in status_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            self.assertEqual(partner.state.villa_furniture['statuses'], [[status_target.rid, 45, 1]])
            self.assertEqual(placement.entities(partner.state.villa_furniture)[status_target.rid],
                             replace(status_target, color=status_color))
            self.assertEqual(PurchaseStore(partner.path, partner.actor, partner.policies).state.villa_furniture,
                             partner.state.villa_furniture)
            self.assertEqual(reloaded_store.path.read_bytes(), status_before)
            self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets, s.state.next_guid)
                              for s in (reloaded_store, partner)], status_inventory)
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*status_replies[1:3], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            status_saves = [(s.path.read_bytes(), s.state.next_guid) for s in (reloaded_store, partner)]
            self.assertEqual(reloaded.handle_request(0x71B7, status_command), [status_replies[0]])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            villa.loaded(None)
            self.assertEqual(villa.poll(target_travel), [])
            status_snapshot = villa.poll(target_travel)
            for packet in status_snapshot:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            self.assertEqual([row for p in status_snapshot if roles.op(p) == 0x7211 for row in status_rows(p)],
                             [(status_target.rid, status_color, 45, 1)])
            self.assertEqual([(s.path.read_bytes(), s.state.next_guid)
                              for s in (reloaded_store, partner)], status_saves)
            OBSERVED['furniture_status'] = dict(request='0x71B7', reply='0x71B8', sync='0x7214',
                owner=str(partner.actor), entity=str(status_target.rid), version_before=status_version,
                version_after=status_version+1, rgb_and_light=list(status_color), rotation_speed=45,
                rotation_direction=1, native_request_replies_and_snapshot_decoded=True,
                correct_owner_persisted=True, requester_save_unchanged=True,
                inventories_wallets_and_counters_unchanged=True, observer_notified_once=True,
                replay_ack_only=True, scene_reload_restores_status_without_writes=True,
                real_career_session_dispatch=True)

            from static.mall.test_housing_villa_dig_protocol import land_payload
            dig_before = [(s.path.read_bytes(), deepcopy(s.state)) for s in (reloaded_store, partner)]
            dig_queue = list(villa.edits), list(partner_villa.edits)
            dig_body = (struct.pack('>i', 2)+land_payload(land, operation=73,
                version=partner.state.villa_furniture['version'], mode=2, cubes=((3,4,15,0),))
                +land_payload(new_land, operation=74, version=reloaded_store.state.villa_furniture['version'], mode=2, cubes=((3,4,15,0),)))
            self.assertEqual(native_decode(0x71B9, dig_body), (0, len(dig_body)))
            dig_command = frame(0x71B9, dig_body)
            dig_replies = reloaded.handle_request(0x71B9, dig_command)
            self.assertEqual([roles.op(p) for p in dig_replies], [0x71BA])
            self.assertEqual(struct.unpack_from('>ii', dig_replies[0], 12), (-1, 2))
            self.assertEqual(native_decode(0x71BA, dig_replies[0][12:]), (0, len(dig_replies[0])-12))
            self.assertEqual(reloaded.handle_request(0x71B9, dig_command), dig_replies)
            repair_body = struct.pack('>i', 1)+land_payload(0, dirty=1, operation=0,
                version=0, mode=0, cubes=())
            repair_replies = reloaded.handle_request(0x71B9, frame(0x71B9, repair_body))
            self.assertEqual([roles.op(p) for p in repair_replies], [0x71BA])
            self.assertEqual(repair_replies[0][12:], struct.pack('>iiiiQHi', -1, 1, 0, 0, 0, 0, 0))
            self.assertEqual(reloaded.handle_request(0x71B9, frame(0x71B9, dig_body[:-1])), [])
            self.assertEqual([(s.path.read_bytes(), s.state) for s in (reloaded_store, partner)], dig_before)
            self.assertEqual((list(villa.edits), list(partner_villa.edits)), dig_queue)
            OBSERVED['dig_rejection'] = dict(request='0x71B9', reply='0x71BA', error=-1, land_rows=2,
                original_decoder_full_consumption=True, native_rollback_branch_verified_in_unit_test=True,
                zero_repair_fields_not_aliased=True, malformed_request_ignored=True,
                repeat_has_no_side_effects=True, both_complete_states_and_save_bytes_unchanged=True,
                observer_queues_unchanged=True, real_career_session_dispatch=True,
                out_of_range_layer_15_rejected=True)

            from static.mall.test_housing_villa_water import boundary
            water_inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets))
                               for s in (reloaded_store, partner)]
            water_versions = {target: source.state.villa_furniture['version']
                              for target, source in ((land, partner), (new_land, reloaded_store))}
            water_counters = [source.state.next_guid for source in (reloaded_store, partner)]
            water_body = struct.pack('>i', 2)+b''.join(land_payload(target, operation=75,
                version=source.state.villa_furniture['version'], cubes=((3, 4, 0, 1),),
                borders=(boundary(target, height=villa.surfaces[target]),) if target == land else ())
                for target, source in ((land, partner), (new_land, reloaded_store)))
            self.assertEqual(native_decode(0x71B9, water_body), (0, len(water_body)))
            water_command = frame(0x71B9, water_body)
            water_replies = reloaded.handle_request(0x71B9, water_command)
            self.assertEqual([roles.op(p) for p in water_replies], [0x71BA, 0x71BF, 0x7303, 0x71BF, 0x7303])
            from housing_villa_dig_protocol import decode_reply
            error, water_results = decode_reply(water_replies[0][12:])
            self.assertEqual(error, 0)
            self.assertEqual({row.land: row.version for row in water_results},
                             {target: version+1 for target, version in water_versions.items()})
            self.assertEqual({row.land: len(row.mappings) for row in water_results}, {land: 1, new_land: 0})
            for packet in water_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            for source in (reloaded_store, partner):
                self.assertEqual(source.state.villa_furniture['water']['cells'], [[3, 4, 1]])
                self.assertEqual(len(source.state.villa_furniture['water']['borders']), 1)
                fresh = PurchaseStore(source.path, source.actor, source.policies)
                self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
            self.assertEqual([source.state.next_guid for source in (reloaded_store, partner)],
                             [value+1 for value in water_counters])
            self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets)
                              for s in (reloaded_store, partner)], water_inventory)
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*water_replies[1:], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            water_saves = [(s.path.read_bytes(), s.state.next_guid) for s in (reloaded_store, partner)]
            self.assertEqual(reloaded.handle_request(0x71B9, water_command), [water_replies[0]])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            villa.loaded(None)
            self.assertEqual(villa.poll(target_travel), [])
            water_snapshot = villa.poll(target_travel)
            self.assertEqual(len([p for p in water_snapshot if roles.op(p) == 0x71B6 and any(p[48:325])]), 2)
            self.assertEqual([(s.path.read_bytes(), s.state.next_guid) for s in (reloaded_store, partner)], water_saves)
            self.assertEqual(partner.state.villa_furniture['statuses'], [[status_target.rid, 45, 1]])
            OBSERVED['water_transactions'] = dict(request='0x71B9', reply='0x71BA', sync='0x71BF',
                owners=2, cells_per_owner=1, boundaries_per_owner=1, atomic_owner_saves=True,
                original_decoder_full_consumption=True, inventories_and_wallets_unchanged=True,
                one_boundary_identity_allocated_per_owner=True, observer_notified_once=True,
                replay_ack_only=True, reload_restores_both_water_snapshots_without_writes=True,
                prior_furniture_status_preserved=True, real_career_session_dispatch=True,
                server_generated_without_preview=True, mappings_only_for_client_previews=True)

            import housing_villa_grass as grass
            from static.mall.test_housing_villa_grass import land_payload as grass_land, points as grass_points
            grass_sources = ((new_land, reloaded_store, 1), (land, partner, 5))
            grass_before = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets),
                s.state.next_guid, deepcopy(s.state.villa_furniture['water']),
                deepcopy(s.state.villa_furniture.get('statuses', []))) for s in (reloaded_store, partner)]
            grass_versions = {target: source.state.villa_furniture['version']
                for target, source, _ in grass_sources}
            grass_body = struct.pack('>i', 2)+b''.join(grass_land(target,
                grass_versions[target], style=style, slots=((3, 4, 5), (93, 93, 15)))
                for target, source, style in grass_sources)
            self.assertEqual(native_decode(grass.REQUEST, grass_body), (0, len(grass_body)))
            grass_command = frame(grass.REQUEST, grass_body)
            grass_replies = reloaded.handle_request(grass.REQUEST, grass_command)
            self.assertEqual([roles.op(p) for p in grass_replies], [0x71BD, 0x71BE, 0x7303, 0x71BE, 0x7303])
            self.assertEqual(grass.decode_reply(grass_replies[0][12:]),
                (0, tuple((target, grass_versions[target]+1) for target, source, style in grass_sources)))
            for packet in grass_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            for target, source, style in grass_sources:
                self.assertEqual(grass_points(source.state.villa_furniture, style), {(3, 4): 5, (93, 93): 15})
                fresh = PurchaseStore(source.path, source.actor, source.policies)
                self.assertEqual(fresh.state.villa_furniture, source.state.villa_furniture)
            self.assertEqual([(s.state.items, s.state.furniture, s.state.wallets, s.state.next_guid,
                s.state.villa_furniture['water'], s.state.villa_furniture.get('statuses', []))
                for s in (reloaded_store, partner)], grass_before)
            self.assertEqual(partner_villa.poll(partner_travel),
                [*grass_replies[1:], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            grass_saves = [s.path.read_bytes() for s in (reloaded_store, partner)]
            self.assertEqual(reloaded.handle_request(grass.REQUEST, grass_command), [grass_replies[0]])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            villa.loaded(None); self.assertEqual(villa.poll(target_travel), [])
            grass_snapshot = villa.poll(target_travel)
            self.assertEqual({grass.visible(p)[0] for p in grass_snapshot if roles.op(p) == grass.SYNC}, {new_land, land})
            self.assertEqual(villa.grass, {new_land, land})
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store, partner)], grass_saves)
            OBSERVED['grass_transactions'] = dict(request='0x71BC', reply='0x71BD', sync='0x71BE',
                owners=2, independent_styles=[1, 5], density_points_per_owner=2,
                atomic_owner_saves=True, original_decoder_full_consumption=True,
                inventories_wallets_and_guid_counters_unchanged=True,
                water_and_furniture_status_preserved=True, observer_notified_once=True,
                replay_ack_only=True, reload_restores_both_grass_snapshots_without_writes=True,
                real_career_session_dispatch=True)

            import housing_villa_ground as ground
            from static.mall.test_housing_villa_ground import land_payload as ground_land
            ground_sources = ((new_land, reloaded_store, (0,15,0,0,0)), (land, partner, (0,0,0,15,0)))
            ground_before = [(deepcopy(s.state.items), deepcopy(s.state.furniture), deepcopy(s.state.wallets),
                s.state.next_guid, deepcopy(s.state.villa_furniture['water']), deepcopy(s.state.villa_furniture['grass']),
                deepcopy(s.state.villa_furniture.get('statuses', []))) for s in (reloaded_store, partner)]
            ground_versions = {target: source.state.villa_furniture['version'] for target, source, _ in ground_sources}
            ground_body = struct.pack('>i', 2)+b''.join(ground_land(target, ground_versions[target],
                slots=((3,4,values),(187,187,(1,2,3,4,5)))) for target,source,values in ground_sources)
            self.assertEqual(native_decode(ground.REQUEST, ground_body), (0, len(ground_body)))
            ground_command = frame(ground.REQUEST, ground_body)
            ground_replies = reloaded.handle_request(ground.REQUEST, ground_command)
            self.assertEqual([roles.op(p) for p in ground_replies], [0x71C1,0x71C2,0x7303,0x71C2,0x7303])
            self.assertEqual(ground.decode_reply(ground_replies[0][12:]),
                (0, tuple((target,ground_versions[target]+1) for target,source,values in ground_sources)))
            for packet in ground_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0,len(packet)-12))
            for target,source,values in ground_sources:
                self.assertEqual(source.state.villa_furniture['ground'], [[3,4,*values],[187,187,1,2,3,4,5]])
                fresh = PurchaseStore(source.path,source.actor,source.policies)
                self.assertEqual(fresh.state.villa_furniture,source.state.villa_furniture)
            self.assertEqual([(s.state.items,s.state.furniture,s.state.wallets,s.state.next_guid,
                s.state.villa_furniture['water'],s.state.villa_furniture['grass'],s.state.villa_furniture.get('statuses',[]))
                for s in (reloaded_store,partner)],ground_before)
            self.assertEqual(partner_villa.poll(partner_travel),
                [*ground_replies[1:],placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel),[])
            ground_saves = [s.path.read_bytes() for s in (reloaded_store,partner)]
            self.assertEqual(reloaded.handle_request(ground.REQUEST,ground_command),[ground_replies[0]])
            self.assertEqual(partner_villa.poll(partner_travel),[])
            villa.loaded(None);self.assertEqual(villa.poll(target_travel),[])
            ground_snapshot = villa.poll(target_travel)
            self.assertEqual({ground.visible(p)[0] for p in ground_snapshot if roles.op(p)==ground.SYNC},{new_land,land})
            self.assertEqual(villa.ground,{new_land,land})
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store,partner)],ground_saves)
            OBSERVED['ground_transactions'] = dict(request='0x71C0',reply='0x71C1',sync='0x71C2',owners=2,
                independent_materials=[1,3],density_points_per_owner=2,absolute_five_channel_values=True,
                atomic_owner_saves=True,original_decoder_full_consumption=True,
                inventories_wallets_and_guid_counters_unchanged=True,water_grass_and_furniture_status_preserved=True,
                observer_notified_once=True,replay_ack_only=True,
                reload_restores_both_ground_snapshots_without_writes=True,real_career_session_dispatch=True)

            import housing_villa_shared_water as public_water
            public_land, = public_water.eligible(auction.world_state(reloaded_store), actor)
            group_heights[public_land] = 50117.75
            for loaded_villa, loaded_travel in ((villa, target_travel), (partner_villa, partner_travel)):
                loaded_villa.loaded(None)
                self.assertEqual(loaded_villa.poll(loaded_travel), [])
                self.assertTrue(loaded_villa.poll(loaded_travel))
                self.assertEqual(loaded_villa.owners[public_land], 0)
                self.assertIn(public_land, loaded_villa.surfaces)
            public_before = [s.path.read_bytes() for s in (reloaded_store, partner)]
            public_version = auction.world_state(reloaded_store).get('shared_water', {}).get(str(public_land), {}).get('version', 0)
            public_body = struct.pack('>i', 1)+land_payload(public_land, operation=91,
                version=public_version, cubes=((3, 0, 0, 1),), borders=())
            self.assertEqual(native_decode(0x71B9, public_body), (0, len(public_body)))
            public_command = frame(0x71B9, public_body)
            public_replies = reloaded.handle_request(0x71B9, public_command)
            self.assertEqual([roles.op(p) for p in public_replies], [0x71BA, 0x71BF, 0x7303])
            for packet in public_replies:
                self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
            shared_saved = deepcopy(auction.world_state(reloaded_store)['shared_water'][str(public_land)])
            self.assertEqual(shared_saved['water']['cells'], [[3, 0, 1]])
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store, partner)], public_before)
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*public_replies[1:], placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel), [])
            world_bytes = (reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()
            self.assertEqual(reloaded.handle_request(0x71B9, public_command), [public_replies[0]])
            self.assertEqual((reloaded_store.path.parent/auction.WORLD_FILE).read_bytes(), world_bytes)
            villa.loaded(None);self.assertEqual(villa.poll(target_travel), [])
            public_snapshot = villa.poll(target_travel)
            self.assertTrue(any(roles.op(p) == 0x71B6 and struct.unpack_from('>Q',p,12)[0] == public_land
                                for p in public_snapshot))
            OBSERVED['public_water'] = dict(request='0x71B9', reply='0x71BA', sync='0x71BF',
                land=str(public_land), owner=0, private_holders=shared_saved['holders'],
                original_decoder_full_consumption=True, world_ledger_persisted=True,
                both_role_saves_unchanged=True, observer_notified_once=True, replay_ack_only=True,
                reload_restores_world_snapshot=True, real_career_session_dispatch=True)

            paint_observed = []
            for codec, field, payload in ((grass, 'grass', grass_land), (ground, 'ground', ground_land)):
                slots = ((93, 1, 11),) if codec is grass else ((187, 3, (1, 2, 3, 4, 5)),)
                version = shared_saved['version']
                body = struct.pack('>i', 1)+payload(public_land, version, slots=slots)
                command = frame(codec.REQUEST, body)
                replies = reloaded.handle_request(codec.REQUEST, command)
                self.assertEqual([roles.op(p) for p in replies], [codec.REPLY, codec.SYNC, 0x7303])
                self.assertEqual(codec.decode_reply(replies[0][12:]), (0, ((public_land, version+1),)))
                for packet in replies:
                    self.assertEqual(native_decode(roles.op(packet), packet[12:]), (0, len(packet)-12))
                saved = deepcopy(auction.world_state(reloaded_store)['shared_water'][str(public_land)])
                self.assertEqual(saved['water'], shared_saved['water'])
                self.assertEqual(saved['next_guid'], shared_saved['next_guid'])
                if codec is grass:
                    self.assertEqual(len(bytes.fromhex(saved['grass']['1'])), 94)
                    self.assertEqual(bytes.fromhex(saved['grass']['1'])[-1], 0xB0)
                else:
                    self.assertEqual(saved['ground'], [[187, 3, 1, 2, 3, 4, 5]])
                    self.assertEqual(saved['grass'], shared_saved['grass'])
                    self.assertEqual(struct.unpack_from('>i', replies[1], 24)[0], 17672)
                self.assertEqual([s.path.read_bytes() for s in (reloaded_store, partner)], public_before)
                self.assertEqual(partner_villa.poll(partner_travel),
                                 [*replies[1:], placement.warehouse_snapshot(partner.state)])
                self.assertEqual(partner_villa.poll(partner_travel), [])
                before = (reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()
                self.assertEqual(reloaded.handle_request(codec.REQUEST, command), [replies[0]])
                self.assertEqual((reloaded_store.path.parent/auction.WORLD_FILE).read_bytes(), before)
                shared_saved = saved
                paint_observed.append(dict(field=field, version=saved['version'], compact_grid=True,
                    original_decoder_full_consumption=True, public_world_only=True, observer_once=True,
                    replay_ack_only=True, water_and_guid_preserved=True))
            villa.loaded(None);self.assertEqual(villa.poll(target_travel), [])
            paint_reload = villa.poll(target_travel)
            for codec, field in ((grass, 'grass'), (ground, 'ground')):
                self.assertIn(codec.snapshot(public_land, shared_saved[field]), paint_reload)
            self.assertEqual((reloaded_store.path.parent/auction.WORLD_FILE).read_bytes(), before)
            OBSERVED['public_paint'] = dict(operations=paint_observed, owner=0,
                both_role_saves_unchanged=True, reload_restores_both_paints=True,
                real_career_session_dispatch=True)

            import housing_villa_voxel_protocol as voxel_wire
            from static.mall.inspect_villa_nonwater_voxel_20261202 import cube_apply_probe
            voxel_before = [s.path.read_bytes() for s in (reloaded_store, partner)]
            version = shared_saved['version']
            body = struct.pack('>i',1)+land_payload(public_land,operation=93,version=version,
                mode=2,cubes=((46,0,0,0),),borders=())
            voxel_command = frame(0x71B9,body)
            voxel_replies = reloaded.handle_request(0x71B9,voxel_command)
            self.assertEqual([roles.op(p) for p in voxel_replies],[0x71BA,0x71BF,0x7216,0x7303])
            for packet in voxel_replies:
                self.assertEqual(native_decode(roles.op(packet),packet[12:]),(0,len(packet)-12))
            cube_rows, borders = voxel_wire.decode_sync(voxel_replies[2][12:])
            self.assertEqual((cube_rows,borders),(((public_land,46,0,0,2,0),),()))
            self.assertEqual(cube_apply_probe(cube_rows,known_land=public_land)['voxel_bits'],[46])
            shared_saved = deepcopy(auction.world_state(reloaded_store)['shared_water'][str(public_land)])
            self.assertEqual(shared_saved['voxels'],[[46,0,0]])
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store,partner)],voxel_before)
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*voxel_replies[1:],placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel),[])
            before = (reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()
            self.assertEqual(reloaded.handle_request(0x71B9,voxel_command),[voxel_replies[0]])
            self.assertEqual((reloaded_store.path.parent/auction.WORLD_FILE).read_bytes(),before)
            voxel_query = reloaded.handle_request(0x71B5,frame(0x71B5,bytes(4)))
            self.assertIn(voxel_replies[2],voxel_query)
            villa.loaded(None);self.assertEqual(villa.poll(target_travel),[])
            self.assertIn(voxel_replies[2],villa.poll(target_travel))
            OBSERVED['base_voxels'] = dict(owner=0,world_only=True,role_saves_unchanged=True,
                native_7216_decoded_and_applied=True,water_before_voxel_replay=True,
                query_and_reload_replay=True,observer_once=True,replay_ack_only=True,
                real_career_session_dispatch=True,upper_geometry_not_enabled=True)

            private_version = reloaded_store.state.villa_furniture['version']
            body = struct.pack('>i',1)+land_payload(new_land,operation=94,version=private_version,
                mode=2,cubes=((46,46,0,0),),borders=())
            private_seed = reloaded.handle_request(0x71B9,frame(0x71B9,body))
            self.assertEqual(struct.unpack_from('>i',private_seed[0],12)[0],0)
            private_replay, = [p for p in private_seed if roles.op(p)==voxel_wire.SYNC]
            partner_villa.poll(partner_travel)
            current = reloaded_store.state.villa_furniture
            row = next(iter(placement.entities(current).values()))
            body = (struct.pack('>ii',94,1)
                +MOVE_ROW.pack(row.rid,*row.position,*row.rotation,placement.floor_rid(new_land),
                               row.mask,row.scale,row.attach_index,row.mirror,row.color)
                +struct.pack('>iBQi',0,1,new_land,current['version']))
            self.assertEqual(native_decode(VILLA_MOVE,body),(0,len(body)))
            private_move = reloaded.handle_request(VILLA_MOVE,frame(VILLA_MOVE,body))
            self.assertEqual(struct.unpack_from('>ii',private_move[0],12),(94,0))
            self.assertEqual(reloaded_store.state.villa_furniture['voxels'],[[46,46,0]])
            fresh = PurchaseStore(reloaded_store.path,actor,reloaded_store.policies)
            self.assertEqual(fresh.state.villa_furniture['voxels'],[[46,46,0]])
            for packet in private_move:
                self.assertEqual(native_decode(roles.op(packet),packet[12:]),(0,len(packet)-12))
            partner_villa.poll(partner_travel)
            private_query = reloaded.handle_request(0x71B5,frame(0x71B5,bytes(4)))
            self.assertIn(private_replay,private_query)
            version = reloaded_store.state.villa_furniture['version']
            body = struct.pack('>i',1)+land_payload(new_land,operation=95,version=version,
                mode=0,cubes=((46,46,0,0),),borders=())
            private_clear = reloaded.handle_request(0x71B9,frame(0x71B9,body))
            self.assertEqual(struct.unpack_from('>i',private_clear[0],12)[0],0)
            self.assertNotIn('voxels',reloaded_store.state.villa_furniture)
            partner_villa.poll(partner_travel)
            OBSERVED['base_voxels'].update(furniture_move_preserves_private_voxels=True,
                private_reopen_preserves_bits=True,private_requery_replay_after_move=True)

            # 同一XY的两层占用走真实会话，公摊与两名所有者共同提交并完整回收。
            upper_lands = (new_land, land, public_land)
            def upper_layout(target):
                if target == public_land:
                    return auction.world_state(reloaded_store)['shared_water'][str(target)]
                return (reloaded_store if target == new_land else partner).state.villa_furniture
            upper_before = {target: deepcopy(upper_layout(target)) for target in upper_lands}
            upper_inventory = [(deepcopy(s.state.items), deepcopy(s.state.furniture),
                                deepcopy(s.state.wallets), s.state.next_guid) for s in (reloaded_store, partner)]
            upper_points = ((3,0,1,0),(3,0,14,0))
            partner_villa.poll(partner_travel)
            def upper_command(mode, operation):
                body = struct.pack('>i',3)+b''.join(land_payload(target,
                    operation=operation+i, version=upper_layout(target)['version'], mode=mode,
                    cubes=upper_points, borders=()) for i,target in enumerate(upper_lands))
                self.assertEqual(native_decode(0x71B9,body),(0,len(body)))
                return frame(0x71B9,body)
            upper_add = reloaded.handle_request(0x71B9,upper_command(2,96))
            self.assertEqual(struct.unpack_from('>ii',upper_add[0],12),(0,3))
            upper_rows = [row for p in upper_add if roles.op(p)==0x7216
                          for row in voxel_wire.decode_sync(p[12:])[0]]
            for target in upper_lands:
                expected = sorted([*upper_before[target].get('voxels',()),[3,0,1],[3,0,14]],
                                  key=lambda row:(row[2],row[1],row[0]))
                self.assertEqual(upper_layout(target)['voxels'],expected)
                self.assertEqual(upper_layout(target).get('water'),upper_before[target].get('water'))
                applied = cube_apply_probe([r for r in upper_rows if r[0]==target],known_land=target)
                self.assertEqual(applied['voxel_bits'],sorted((z*47+y)*47+x for x,y,z in expected))
            observed = partner_villa.poll(partner_travel)
            self.assertEqual([row for p in observed if roles.op(p)==0x7216
                              for row in voxel_wire.decode_sync(p[12:])[0]],upper_rows)
            self.assertEqual(partner_villa.poll(partner_travel),[])
            for source in (reloaded_store,partner):
                fresh = PurchaseStore(source.path,source.actor,source.policies)
                self.assertEqual(fresh.state.villa_furniture,source.state.villa_furniture)
            upper_clear_command = upper_command(0,100)
            upper_clear = reloaded.handle_request(0x71B9,upper_clear_command)
            self.assertEqual(struct.unpack_from('>ii',upper_clear[0],12),(0,3))
            for target in upper_lands:
                self.assertEqual(upper_layout(target).get('voxels'),upper_before[target].get('voxels'))
                self.assertEqual(upper_layout(target).get('water'),upper_before[target].get('water'))
            self.assertEqual([(s.state.items,s.state.furniture,s.state.wallets,s.state.next_guid)
                              for s in (reloaded_store,partner)],upper_inventory)
            partner_villa.poll(partner_travel)
            upper_bytes = [s.path.read_bytes() for s in (reloaded_store,partner)]
            upper_world = (reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()
            self.assertEqual(reloaded.handle_request(0x71B9,upper_clear_command),[upper_clear[0]])
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store,partner)],upper_bytes)
            self.assertEqual((reloaded_store.path.parent/auction.WORLD_FILE).read_bytes(),upper_world)
            self.assertEqual(partner_villa.poll(partner_travel),[])
            for packet in [*upper_add,*upper_clear]:
                self.assertEqual(native_decode(roles.op(packet),packet[12:]),(0,len(packet)-12))
            OBSERVED['upper_voxels'] = dict(layers=[1,14],lands=3,private_owners=2,public_owner=0,
                same_xy_distinct_z=True,real_career_session_dispatch=True,
                native_request_reply_sync_decoded=True,original_7216_application=True,
                persisted_and_reopened=True,water_and_lower_layers_preserved=True,
                inventory_wallet_and_guid_unchanged=True,observer_once=True,
                clear_recovers_prior_bits=True,replay_ack_only_without_writes=True,
                game_started=False,gpu_verified=False)

            # 临时角色夹具补两份原基础墙材料，再走真实会话的斜墙创建/回收。
            draft = deepcopy(reloaded_store.state)
            original_wall_stock = draft.furniture.get(801)
            draft.furniture[801] = 2
            reloaded_store._commit(draft)
            wall = replace(row,rid=0x7500000000000096,template=808,mask=3,
                           parent=placement.floor_rid(new_land),fengshui=0)
            version = reloaded_store.state.villa_furniture['version']
            body = (struct.pack('>ii',96,1)+pack_create_entity(wall)
                +struct.pack('>BHBH',2,801,0,1)+struct.pack('>iBBBQi',0,0,0,1,new_land,version))
            self.assertEqual(native_decode(0x71AD,body),(0,len(body)))
            wall_command = frame(0x71AD,body)
            wall_replies = reloaded.handle_request(0x71AD,wall_command)
            self.assertEqual(struct.unpack_from('>ii',wall_replies[0],12),(96,0))
            wall_rid = struct.unpack_from('>Q',wall_replies[0],32)[0]
            self.assertEqual(reloaded_store.state.furniture[801],1)
            self.assertEqual(reloaded_store.state.villa_furniture['warehouse_sources'],{str(wall_rid):801})
            fresh = PurchaseStore(reloaded_store.path,actor,reloaded_store.policies)
            self.assertEqual(fresh.state.villa_furniture['warehouse_sources'],{str(wall_rid):801})
            self.assertEqual(placement.entities(fresh.state.villa_furniture)[wall_rid].template,808)
            after_create = reloaded_store.path.read_bytes()
            self.assertEqual(reloaded.handle_request(0x71AD,wall_command),[wall_replies[0]])
            self.assertEqual(reloaded_store.path.read_bytes(),after_create)
            partner_villa.poll(partner_travel)
            version = reloaded_store.state.villa_furniture['version']
            body = struct.pack('>iiQiBQi',97,1,wall_rid,0,1,new_land,version)
            self.assertEqual(native_decode(0x71B1,body),(0,len(body)))
            wall_recycled = reloaded.handle_request(0x71B1,frame(0x71B1,body))
            self.assertEqual(struct.unpack_from('>ii',wall_recycled[0],12),(97,0))
            self.assertEqual(reloaded_store.state.furniture[801],2)
            self.assertNotIn(808,reloaded_store.state.furniture)
            self.assertNotIn('warehouse_sources',reloaded_store.state.villa_furniture)
            for packet in wall_replies+wall_recycled:
                self.assertEqual(native_decode(roles.op(packet),packet[12:]),(0,len(packet)-12))
            partner_villa.poll(partner_travel)
            draft = deepcopy(reloaded_store.state)
            if original_wall_stock is None: del draft.furniture[801]
            else: draft.furniture[801] = original_wall_stock
            reloaded_store._commit(draft)
            OBSERVED['wall_material'] = dict(entity=808,material=801,stock=[2,1,2],
                source_persisted_and_reopened=True,replay_ack_only=True,no_variant_stock=True,
                real_career_session_dispatch=True,native_packets_decoded=True)

            # 原UI仍传两块私地；服务端按原形状隐式捕获其公共地形。
            scheme_body = struct.pack('>iii2Q', 0, 8, 2, new_land, land)+client_info
            scheme_saved = reloaded.handle_request(schemes.SAVE, frame(schemes.SAVE, scheme_body))
            self.assertEqual(struct.unpack_from('>i', scheme_saved[0], 12)[0], 0)
            public_scheme = deepcopy(reloaded_store.state.villa_schemes['slots']['8'])
            self.assertEqual(set(public_scheme['public_terrain']), {str(public_land)})
            frozen = public_scheme['public_terrain'][str(public_land)]
            self.assertEqual(frozen['water']['cells'], shared_saved['water']['cells'])
            self.assertEqual(frozen['voxels'],[[46,0,0]])
            for codec, payload, slots in ((grass, grass_land, ((93,1,11),)), (ground, ground_land, ((187,3,()),))):
                version = auction.world_state(reloaded_store)['shared_water'][str(public_land)]['version']
                extra = dict(style=-1, add=0) if codec is grass else {}
                body = struct.pack('>i',1)+payload(public_land,version,slots=slots,**extra)
                changed = reloaded.handle_request(codec.REQUEST,frame(codec.REQUEST,body))
                self.assertEqual(codec.decode_reply(changed[0][12:])[0],0)
                partner_villa.poll(partner_travel)
            version = auction.world_state(reloaded_store)['shared_water'][str(public_land)]['version']
            body = struct.pack('>i',1)+land_payload(public_land,operation=92,version=version,
                mode=0,cubes=((3,0,0,0),(46,0,0,0)),borders=())
            changed = reloaded.handle_request(0x71B9,frame(0x71B9,body))
            self.assertEqual(struct.unpack_from('>i',changed[0],12)[0],0)
            partner_villa.poll(partner_travel)
            before_restore = deepcopy(auction.world_state(reloaded_store)['shared_water'][str(public_land)])
            body = struct.pack('>iQi2Q',0,9,2,new_land,land)+struct.pack('>I',1)+bytes(1)+struct.pack('>i',0)
            restore_command = frame(scheme_apply.APPLY,body)
            restored = reloaded.handle_request(scheme_apply.APPLY,restore_command)
            self.assertEqual(struct.unpack_from('>iiQ',restored[0],12),(0,0,9))
            shared_saved = deepcopy(auction.world_state(reloaded_store)['shared_water'][str(public_land)])
            self.assertEqual(shared_saved['version'],before_restore['version']+1)
            self.assertEqual(shared_saved['water']['cells'],frozen['water']['cells'])
            self.assertEqual((shared_saved['grass'],shared_saved['ground']),(frozen['grass'],frozen['ground']))
            self.assertNotIn('voxels',before_restore)
            self.assertEqual(shared_saved['voxels'],frozen['voxels'])
            self.assertGreaterEqual(shared_saved['next_guid'],before_restore['next_guid'])
            self.assertEqual(partner_villa.poll(partner_travel),
                             [*restored[1:-1],placement.warehouse_snapshot(partner.state)])
            self.assertEqual(partner_villa.poll(partner_travel),[])
            for packet in restored:
                mid=roles.op(packet)
                if mid in (scheme_apply.APPLY_REPLY,):
                    cpu=CPU(packet[12:]);cpu.reg.update(rdx=mid,r8=STREAM)
                    self.assertEqual(cpu.run(0x3BAC610),(0,len(packet)-12))
                elif mid!=0x72C0:
                    self.assertEqual(native_decode(mid,packet[12:]),(0,len(packet)-12))
            durable = [s.path.read_bytes() for s in (reloaded_store,partner)]+[(reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()]
            self.assertEqual(reloaded.handle_request(scheme_apply.APPLY,restore_command),[restored[0]])
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store,partner)]+[(reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()],durable)
            OBSERVED['scheme_public_terrain'] = dict(private_request_lands=2,implicit_public_areas=1,
                water_grass_ground_frozen=True,all_three_restored_atomically=True,owner=0,
                native_replies_decoded=True,observer_once=True,replay_all_saves_unchanged=True,
                real_career_session_dispatch=True)
            OBSERVED['base_voxels']['scheme_capture_and_atomic_restore'] = True

            # 公摊家具走真实CareerSession请求；伙伴仍用同一HousingFurniture入口和独立场景。
            from housing_furniture import HousingFurniture
            partner_housing.villa = partner_villa
            actor_stock = reloaded_store.state.furniture[3021]
            partner_stock = partner.state.furniture[3021]
            self.assertGreater(actor_stock, 0)
            public_attributes = villa_catalog.lands()[villa_catalog.local_areas()[public_land][2]]
            public_entity = replace(row, rid=0x7500000000000101, template=3021,
                parent=placement.floor_rid(public_land), mask=0, fengshui=0,
                position=(int(public_attributes['iPosX'])+800.,int(public_attributes['iPosY'])+200.,50117.75))
            def public_furniture_frame(mid, payload, who=actor):
                return struct.pack('>IIQQI',28+len(payload),mid,1,who,mid)+payload
            def public_furniture_version():
                return auction.world_state(reloaded_store)['shared_water'][str(public_land)]['version']
            payload = (struct.pack('>ii',101,1)+pack_create_entity(public_entity)
                +struct.pack('>BHBH',2,3021,0,1)+struct.pack('>iBBBQi',0,0,0,1,public_land,public_furniture_version()))
            public_create_command = public_furniture_frame(0x71AD,payload)
            public_created = reloaded.handle_request(0x71AD,public_create_command)
            self.assertEqual(struct.unpack_from('>ii',public_created[0],12),(101,0))
            public_rid = struct.unpack_from('>Q',public_created[0],32)[0]
            self.assertEqual((reloaded_store.state.furniture[3021],partner.state.furniture[3021]),(actor_stock-1,partner_stock))
            public_record = auction.world_state(reloaded_store)['shared_water'][str(public_land)]
            self.assertEqual(public_record['contributors'],{str(public_rid):actor})
            partner_villa.poll(partner_travel);self.assertIn(public_rid,partner_villa.entities)
            self.assertEqual(reloaded.handle_request(0x71AD,public_create_command),[public_created[0]])
            desc = b'public furniture validation\0'
            client = struct.pack('>II',0,len(desc))+desc+struct.pack('>ii',now[0],0)
            payload = struct.pack('>iii2Q',0,7,2,new_land,land)+client
            frozen_public = reloaded.handle_request(schemes.SAVE,frame(schemes.SAVE,payload))
            self.assertEqual(struct.unpack_from('>i',frozen_public[0],12)[0],0)
            self.assertEqual(reloaded_store.state.villa_schemes['slots']['7']['public_terrain'][str(public_land)]['contributors'],
                             {str(public_rid):actor})
            moved_public = replace(placement.entities(public_record)[public_rid],
                position=(public_entity.position[0]+40.,*public_entity.position[1:]))
            from housing_placement_protocol import MOVE_ROW
            payload = (struct.pack('>ii',102,1)+MOVE_ROW.pack(moved_public.rid,*moved_public.position,
                *moved_public.rotation,placement.floor_rid(public_land),moved_public.mask,moved_public.scale,
                moved_public.attach_index,moved_public.mirror,moved_public.color)+struct.pack('>iBQi',0,1,public_land,public_furniture_version()))
            public_moved = HousingFurniture.handle_request(partner_housing,0x71AF,public_furniture_frame(0x71AF,payload,partner_actor))
            self.assertEqual(struct.unpack_from('>ii',public_moved[0],12),(102,0))
            villa.poll(target_travel);self.assertEqual(villa.entities[public_rid].position,moved_public.position)
            def partner_recycle_public(rid, operation):
                payload = struct.pack('>iiQiBQi',operation,1,rid,0,1,public_land,public_furniture_version())
                packets = HousingFurniture.handle_request(partner_housing,0x71B1,public_furniture_frame(0x71B1,payload,partner_actor))
                self.assertEqual(struct.unpack_from('>ii',packets[0],12),(operation,0))
                return packets
            public_recycled = partner_recycle_public(public_rid,103)
            villa.poll(target_travel)
            self.assertEqual((reloaded_store.state.furniture[3021],partner.state.furniture[3021]),(actor_stock,partner_stock))
            payload = struct.pack('>iQi2QI',0,8,2,new_land,land,1)+bytes(1)+struct.pack('>i',0)
            restore_public_command = frame(scheme_apply.APPLY,payload)
            public_restored = reloaded.handle_request(scheme_apply.APPLY,restore_public_command)
            self.assertEqual(struct.unpack_from('>iiQ',public_restored[0],12),(0,0,8))
            public_record = auction.world_state(reloaded_store)['shared_water'][str(public_land)]
            restored_entity, = placement.entities(public_record).values()
            self.assertEqual(restored_entity.position,public_entity.position)
            self.assertEqual(public_record['contributors'],{str(restored_entity.rid):actor})
            self.assertEqual((reloaded_store.state.furniture[3021],partner.state.furniture[3021]),(actor_stock-1,partner_stock))
            partner_villa.poll(partner_travel);self.assertEqual(partner_villa.poll(partner_travel),[])
            durable = [s.path.read_bytes() for s in (reloaded_store,partner)]+[(reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()]
            self.assertEqual(reloaded.handle_request(scheme_apply.APPLY,restore_public_command),[public_restored[0]])
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store,partner)]+[(reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()],durable)
            villa.loaded(None);self.assertEqual(villa.poll(target_travel),[]);public_reload = villa.poll(target_travel)
            self.assertIn(restored_entity.rid,villa.entities)
            self.assertEqual([s.path.read_bytes() for s in (reloaded_store,partner)]+[(reloaded_store.path.parent/auction.WORLD_FILE).read_bytes()],durable)
            public_final_recycle = partner_recycle_public(restored_entity.rid,104)
            villa.poll(target_travel)
            self.assertEqual((reloaded_store.state.furniture[3021],partner.state.furniture[3021]),(actor_stock,partner_stock))
            for packet in public_created+public_moved+public_recycled+public_restored+public_final_recycle+public_reload:
                mid = roles.op(packet)
                if mid in (0x71AE,0x71B0,0x71B2,0x7211,0x7212,0x7213,0x7303,0x72C0):
                    self.assertEqual(native_decode(mid,packet[12:]),(0,len(packet)-12))
            shared_saved = deepcopy(auction.world_state(reloaded_store)['shared_water'][str(public_land)])
            OBSERVED['public_furniture'] = dict(real_career_session_create_and_scheme_apply=True,
                partner_housing_entry_move_and_recycle=True,contributor_materials=[actor_stock,actor_stock-1,actor_stock],
                partner_stock_unchanged=True,source_saved=True,scheme_source_saved=True,
                reload_without_writes=True,ack_replay_without_writes=True,native_packets_fully_decoded=True,
                returned_to_original_contributor=True,game_started=False,gpu_verified=False)

            visible_before = set(villa.entities)
            unchanged = reloaded_store.path.read_bytes(), partner.path.read_bytes()
            world = auction.world_state(reloaded_store)
            world['formal_unions'] = []
            _replace_purchase_bytes(reloaded_store.path.parent / auction.WORLD_FILE, auction.encode_world(world))
            self.assertEqual(reloaded.handle_request(0x71B5, frame(0x71B5, bytes(4))), [])
            cleared = villa.poll(target_travel)
            self.assertEqual([roles.op(p) for p in cleared], [0x71B6,0x71B6,0x71B6,0x71BE,0x71BE,0x71BE,0x71C2,0x71C2,0x71C2,0x7212,0x72F6,0x7304])
            self.assertEqual(decode_rows(cleared[-1][12:]), (0, 4, []))
            self.assertFalse(permission_probe(land, partner_actor, actor, ())['permitted'])
            self.assertTrue(all(not any(p[48:325]) for p in cleared[:3]))
            self.assertTrue(all(not grass.visible(p)[1] for p in cleared[3:6]))
            self.assertTrue(all(not ground.visible(p)[1] for p in cleared[6:9]))
            count, = struct.unpack_from('>i', cleared[9], 12)
            self.assertEqual(set(struct.unpack_from(f'>{count}Q', cleared[9], 16)), visible_before)
            for packet in cleared:
                mid = roles.op(packet)
                self.assertEqual(native_decode(mid, packet[12:]), (0, len(packet)-12))
            self.assertEqual(villa.entities, {})
            self.assertEqual(villa.voxels,{})
            self.assertEqual(villa.poll(target_travel), [])
            own_snapshot = villa.poll(target_travel)
            self.assertTrue(own_snapshot)
            own_access, = [p for p in own_snapshot if roles.op(p) == 0x7304]
            status, consumed, own_rows = decode_rows(own_access[12:])
            self.assertEqual((status, consumed), (0, len(own_access)-12))
            self.assertEqual([(row[0],row[1]) for row in own_rows], [(new_land,actor)])
            self.assertEqual(auction.world_state(reloaded_store)['shared_water'][str(public_land)], shared_saved)
            self.assertNotIn(public_land, villa.surfaces)
            OBSERVED['public_water'].update(revocation_clears_visible_water_and_access=True,
                inactive_world_record_retained=True, role_custodian_not_used=True)
            OBSERVED['base_voxels'].update(revocation_clears_visible_bits=True,
                inactive_world_record_retains_bits=True)
            OBSERVED['public_paint'].update(revocation_clears_both_paints=True,
                inactive_world_record_retains_both_paints=True)
            OBSERVED['edit_access'].update(revocation_clears_cache=True,
                original_native_revoked_partner_gate_rejects=True, reload_grants_only_own_land=True,
                role_saves_unchanged=True, scope='offline CareerSession/VillaScene and bounded native interpreter')
            self.assertEqual([row for p in own_snapshot if roles.op(p) == 0x7211 for row in status_rows(p)], [])
            OBSERVED['furniture_status']['revoked_neighbor_state_not_resent'] = True
            OBSERVED['water_transactions']['revoked_water_cleared_before_home_only_reload'] = True
            OBSERVED['grass_transactions']['revoked_grass_cleared_before_home_only_reload'] = True
            self.assertEqual(villa.grass, {new_land})
            self.assertEqual(villa.ground, {new_land})
            OBSERVED['ground_transactions']['default_ground_restored_before_revoked_entity_cleanup'] = True
            expected_home = {placement.floor_rid(new_land)} | placement.entities(reloaded_store.state.villa_furniture).keys()
            self.assertEqual(set(villa.entities), expected_home)
            own_refresh = reloaded.handle_request(0x71B5, frame(0x71B5, bytes(4)))
            self.assertEqual([roles.op(p) for p in own_refresh], [0x71B6,0x71BE,0x71C2])
            self.assertEqual(struct.unpack_from('>Q', own_refresh[0], 12)[0], new_land)
            self.assertEqual((reloaded_store.path.read_bytes(), partner.path.read_bytes()), unchanged)
            OBSERVED['building_refresh'].update(revoked_snapshot_suppressed=True,
                                                refreshed_home_only_after_reload=True)
            OBSERVED['scene_refresh'] = dict(sent_entity_count=len(visible_before),
                remove_count=count, native_cleanup_decoded=True, reload_only_own_land=True,
                both_saves_unchanged=True, source_and_observer_entities_tracked=True,
                scope='real CareerSession handlers and VillaScene with isolated terrain fixture; no live client')
        finally:
            fixture.tearDown()
        OBSERVED['temporary_directory_removed'] = not fixture.root.exists()


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(VillaTemplateApplicationTests))
    if result.wasSuccessful():
        print('VILLA_TEMPLATE_EVIDENCE=' + json.dumps(OBSERVED, ensure_ascii=False))
    raise SystemExit(not result.wasSuccessful())
