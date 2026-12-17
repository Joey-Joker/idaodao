"""Replay the original face editor through a temporary character and bag."""

from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from build_create_role_probe import Reader, cs
import native_inventory_store
from native_role_face import PILL, REJECTED, RESET, RESULT
from native_role_store import load_roles, save_roles
from static.test_career_session_integration import op
from static.test_native_mall import request as mall_order


class RoleFaceResetTest(unittest.TestCase):
    def test_mall_skin_material_unlocks_model_directly_and_in_face_editor(self):
        from native_appearance_unlock import QUERY, REJECTED as LOCK_REJECTED, RESULT as LOCK_RESULT, SYNC, UNLOCK
        from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
        from static.test_career_session_integration import CareerSessionTests

        for bundled in (False, True):
            with self.subTest(bundled=bundled):
                case = CareerSessionTests()
                case.setUp()
                self.addCleanup(case.tearDown)
                role = dict(case.session.roles.roles[0], level=130)
                actor = role['actor_id']
                path = case.root/'offline_roles.json'
                save_roles(path, [role])
                session = case.fresh()
                case.login(session)
                case.select(session, role)
                store = session.active[2].store
                model = bytearray.fromhex(role['model'])
                self.assertNotEqual(struct.unpack_from('>i', model, 44)[0], 409)
                struct.pack_into('>i', model, 44, 409)
                model = bytes(model)

                def request(mid, tick, body):
                    return struct.pack('>IIQQI', len(body)+28, mid, tick, actor, mid)+body

                def send(mid, tick, body):
                    return session.handle_request(mid, request(mid, tick, body))

                def find(replies, mid):
                    return next(p for p in replies if op(p)==mid)

                def original(replies, mid):
                    body = find(replies, mid)[12:]
                    cpu = CPU(body)
                    cpu.reg.update(rcx=OUTPUT, rdx=mid, r8=STREAM, r9=3)
                    self.assertEqual(cpu.run(0x3c32070), (0, len(body)))
                    return cpu

                def face(tick, rows=()):
                    tail = struct.pack(f'>ii{len(rows)}ii', PILL, len(rows), *rows, -1)+cs(b'')
                    return send(RESET, tick, model+tail)

                def inventory(tid):
                    return sum(i.count for i in store.state.items if i.template_id==tid)

                before = store.path.read_bytes()
                lock_reply = original(send(UNLOCK, 900, struct.pack('>i', 1)), LOCK_RESULT)
                self.assertEqual(lock_reply.read(OUTPUT,4), LOCK_REJECTED & 0xffffffff)
                self.assertEqual(store.path.read_bytes(), before)
                self.assertEqual(original(send(QUERY, 901, bytes(4)), SYNC).read(OUTPUT,4), 0)

                starting_score = store.state.wallets['score']
                orders = mall_order([(9725, 1, 990000, 2), (312, 1, 8000, 0)], tick=902, actor=actor)
                self.assertEqual(find(session.handle_request(0x3a6b, orders), 0x3a6c)[12:16], bytes(4))
                self.assertEqual(store.state.wallets['score'], starting_score-990000)
                self.assertEqual((inventory(2491032), inventory(PILL)), (1, 1))

                before = store.path.read_bytes()
                self.assertEqual(struct.unpack_from('>i', find(face(903), RESULT), 12), (REJECTED,))
                self.assertEqual(store.path.read_bytes(), before)
                second = original(send(UNLOCK, 904, struct.pack('>i', 2)), LOCK_RESULT)
                self.assertEqual(second.read(OUTPUT,4), LOCK_REJECTED & 0xffffffff)
                self.assertEqual(store.path.read_bytes(), before)

                if not bundled:
                    body = struct.pack('>i', 1)
                    with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('disk full')):
                        failed = original(send(UNLOCK, 905, body), LOCK_RESULT)
                        self.assertEqual(failed.read(OUTPUT,4), LOCK_REJECTED & 0xffffffff)
                    self.assertEqual(store.path.read_bytes(), before)
                    self.assertEqual(original(send(UNLOCK, 906, body), LOCK_RESULT).read(OUTPUT,4), 0)
                    saved = store.path.read_bytes()
                    self.assertEqual(original(send(UNLOCK, 907, body), LOCK_RESULT).read(OUTPUT,4), 0)
                    self.assertEqual(store.path.read_bytes(), saved)

                replies = face(908, (1,) if bundled else ())
                model_reply = find(replies, RESULT)[12:]
                self.assertEqual(CPU(model_reply).run(0x3ae10c0), (0, len(model_reply)))
                self.assertEqual(struct.unpack_from('>i', model_reply)[0], 0)
                self.assertEqual(struct.unpack_from('>i', model_reply, 48)[0], 409)
                sync = original(replies, SYNC)
                self.assertEqual((sync.read(OUTPUT,4),sync.read(OUTPUT+4,4)), (1,409))
                self.assertEqual((inventory(2491032), inventory(PILL)), (0,0))
                durable = store.path.read_bytes()
                self.assertEqual(struct.unpack_from('>i', find(face(908,(1,) if bundled else ()), RESULT),12)[0], 0)
                self.assertEqual(store.path.read_bytes(), durable)

                updated, = load_roles(path)
                self.assertEqual(bytes.fromhex(updated['model']), model)
                session = case.fresh()
                case.login(session)
                case.select(session, updated)
                sync = original(send(QUERY, 909, struct.pack('>i', 101)), SYNC)
                self.assertEqual((sync.read(OUTPUT,4),sync.read(OUTPUT+4,4)), (1,409))
                self.assertEqual(session.active[2].store.state.appearance_unlocks, [1])

    def test_checkout_face_commit_and_recovery(self):
        from static.test_career_session_integration import CareerSessionTests

        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        original = dict(case.session.roles.roles[0], level=130)
        actor = original['actor_id']
        roles_file = case.root / 'offline_roles.json'
        save_roles(roles_file, [original])
        session = case.fresh()
        case.login(session)
        case.select(session, original)
        mall = session.active[2]
        store = mall.store
        initial = bytes.fromhex(original['model'])
        changed = bytearray(initial)
        struct.pack_into('>f', changed, 36, 0.25)
        changed = bytes(changed)
        self.assertNotEqual(changed, initial)

        from static.mall.emulate_empty_actor import CPU, OUTPUT

        def send(tick, *, model=changed, item=PILL, unlocks=(), slot=-1, owner=actor, error=0):
            body = (model + struct.pack('>ii', item, len(unlocks))
                    + b''.join(struct.pack('>i', value) for value in unlocks)
                    + struct.pack('>i', slot) + cs(b''))
            cpu = CPU(body)
            self.assertEqual(cpu.run(0x3ae0b50), (0, len(body)))
            self.assertEqual(cpu.read(OUTPUT + 0x5b8, 4), item)
            packet = struct.pack('>IIQQI', len(body) + 28, RESET, tick, owner, RESET) + body
            replies = session.handle_request(RESET, packet)
            response = next((p for p in replies if op(p) == RESULT), None)
            if error is None:
                self.assertIsNone(response)
            else:
                self.assertIsNotNone(response)
                self.assertEqual(CPU(response[12:]).run(0x3ae10c0), (0, len(response) - 12))
                self.assertEqual(response[12:], struct.pack('>i', error) + (initial if error else model)
                                 + struct.pack('>i', slot))
            return replies

        def count(tid):
            return sum(i.count for i in store.state.items if i.template_id == tid)

        def pay(sku, tick, cost, currency):
            order = mall_order([(sku, 1, cost, currency)], tick=tick, actor=actor)
            payment = next(p for p in session.handle_request(0x3a6b, order) if op(p) == 0x3a6c)
            self.assertEqual(payment[12:16], bytes(4))

        send(900, error=REJECTED)
        balance = store.state.wallets.copy()
        reward_count = count(9554047)
        pay(313, 901, 0, 1)
        self.assertEqual(store.state.wallets, balance)
        self.assertEqual((count(PILL), count(9554047)), (1, reward_count + 1))
        pay(312, 902, 8000, 0)
        pay(313, 903, 8000, 1)
        self.assertEqual(count(PILL), 3)
        self.assertEqual(store.state.wallets['points'], balance['points'] - 8000)
        self.assertEqual(store.state.wallets['bound_points'], balance['bound_points'] - 8000)
        before = (roles_file.read_bytes(), store.path.read_bytes())
        self.assertEqual(send(904, owner=actor + 1, error=None), [])
        send(905, item=150400, error=REJECTED)
        send(906, unlocks=(1,), error=REJECTED)
        send(907, slot=7, error=REJECTED)
        send(908, model=bytes([initial[0] ^ 1]) + changed[1:], error=REJECTED)
        self.assertEqual((roles_file.read_bytes(), store.path.read_bytes()), before)

        replace = native_inventory_store.atomic_replace

        def fail_commit(src, dst):
            if Path(dst).name.endswith('.pending.json'):
                raise OSError('failed before journaling')
            return replace(src, dst)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_commit):
            send(909, error=REJECTED)
        self.assertEqual((roles_file.read_bytes(), store.path.read_bytes()), before)

        def fail_delivery(src, dst):
            if Path(dst) == store.path:
                raise OSError('failed after writing role file')
            return replace(src, dst)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_delivery):
            send(909, error=None)
        self.assertTrue(any(case.root.glob('*.pending.json')))
        recovery = next(p for p in session.poll_replies() if op(p) == RESULT)
        self.assertEqual(recovery[12:], bytes(4) + changed + struct.pack('>i', -1))
        self.assertFalse(any(case.root.glob('*.pending.json')))
        self.assertEqual((count(PILL), count(9554047)), (2, reward_count + 1))
        self.assertEqual(bytes.fromhex(session.role['model']), changed)
        after = (roles_file.read_bytes(), store.path.read_bytes())
        send(909)
        self.assertEqual((roles_file.read_bytes(), store.path.read_bytes()), after)

        second = bytearray(changed)
        struct.pack_into('>f', second, 36, 0.5)
        second = bytes(second)
        send(910, model=second)
        snapshot = (roles_file.read_bytes(), store.path.read_bytes())
        self.assertEqual(send(909, error=None), [])
        self.assertEqual((roles_file.read_bytes(), store.path.read_bytes()), snapshot)
        save_roles(roles_file, [dict(original, level=131)])
        self.assertEqual(load_roles(roles_file)[0]['model'], second.hex())
        cold = case.fresh()
        login = case.login(cold)
        self.assertEqual(login['roles'][0]['model'], second)
        scene = next(p for p in case.select(cold, original) if op(p) == 0x3fd)
        reader = Reader(scene)
        reader.take(32)
        reader.string()
        self.assertEqual(reader.model()[0], second)
        self.assertEqual(sum(i.count for i in cold.active[2].store.state.items if i.template_id == PILL), 1)
