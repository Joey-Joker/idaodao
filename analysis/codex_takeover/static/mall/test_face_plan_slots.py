"""Face-model slot sync (0x1ce8) and slot save (0x11db/0x11dc) through the session."""
import struct
import unittest
from unittest.mock import patch

from build_create_role_probe import Reader, cs
import native_face_plan as plan
from native_role_face import PILL, REJECTED, RESET, RESULT
from native_role_store import save_roles
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.test_native_mall import request as mall_order
import static.test_career_session_integration as session_integration
from static.test_career_session_integration import op

SYNC = plan.SYNC


def request(mid, tick, actor, body):
    return struct.pack('>IIQQI', 28 + len(body), mid, tick, actor, mid) + body


def parse_sync(body):
    reader = Reader(body)
    count = reader.number('i')
    slots = [reader.number('i') for _ in range(count)]
    plans = []
    for _ in range(reader.number('i')):
        fields = reader.number('i'), reader.number('i'), reader.number('i')
        name = reader.string()
        model, _ = reader.model()
        plans.append((*fields, name, model))
    reader.end()
    return slots, plans


def parse_result(body):
    reader = Reader(body)
    error = reader.number('i')
    model, _ = reader.model()
    slot = reader.number('i')
    reader.end()
    return error, model, slot


def parse_result_pair(body):
    return struct.unpack('>ii', body)


def parse_rename_result(body):
    reader = Reader(body)
    return reader.number('i'), reader.number('i'), reader.string()


def client_decode(start, body):
    cpu = CPU(body)
    cpu.reg.update(rcx=OUTPUT, rdx=STREAM, r8d=3)
    return cpu, cpu.run(start)


class FacePlanSlotsTest(unittest.TestCase):
    def open_scene(self):
        case = session_integration.CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], level=130)
        actor = role['actor_id']
        save_roles(case.root / 'offline_roles.json', [role])
        session = case.fresh()
        case.login(session)
        packets = case.select(session, role)
        return case, session, role, actor, packets

    def buy_pill(self, session, actor, tick, *, first=True):
        orders = mall_order([(313, 1, 0 if first else 8000, 1)], tick=tick, actor=actor)
        replies = session.handle_request(0x3a6b, orders)
        self.assertEqual(next(p for p in replies if op(p) == 0x3a6c)[12:16], bytes(4))
        store = session.active[2].store
        self.assertGreaterEqual(sum(i.count for i in store.state.items if i.template_id == PILL), 1)
        return store

    @staticmethod
    def changed_model(role, value=0.25):
        model = bytearray(bytes.fromhex(role['model']))
        struct.pack_into('>f', model, 36, value)
        return bytes(model)

    def face(self, session, actor, tick, model, *, slot=-1, name=b'', fixed_name=False):
        tail = (model + struct.pack('>ii', PILL, 0) + struct.pack('>i', slot))
        if fixed_name:
            raw = bytes(name) + b'\0'
            tail += raw + bytes(32 - len(raw))
        else:
            tail += cs(name)
        return session.handle_request(RESET, request(RESET, tick, actor, tail))

    def plan_request(self, session, actor, tick, mid, body):
        return session.handle_request(mid, request(mid, tick, actor, body))

    def test_scene_sync_opens_default_slots_and_client_decodes(self):
        case, session, role, actor, packets = self.open_scene()
        sync = [p for p in packets if op(p) == SYNC]
        self.assertEqual(len(sync), 1)
        body = sync[0][12:]
        self.assertEqual(parse_sync(body), ([1, 2, 3], []))
        cpu, outcome = client_decode(0x38f4770, body)
        self.assertEqual(outcome, (0, len(body)))
        self.assertFalse(plan.plan_path(case.root / 'offline_roles.json', actor).exists())

    def test_slot_save_persists_plan_and_syncs(self):
        case, session, role, actor, _ = self.open_scene()
        store = self.buy_pill(session, actor, 901)
        model = self.changed_model(role)
        replies = self.face(session, actor, 902, model, slot=1, name='我的脸型'.encode('utf-8'))
        result = next(p for p in replies if op(p) == RESULT)
        self.assertEqual(parse_result(result[12:]), (0, model, 1))
        cpu, outcome = client_decode(0x3ae10c0, result[12:])
        self.assertEqual(outcome, (0, len(result) - 12))
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == PILL), 0)
        sync = next(p for p in replies if op(p) == SYNC)
        slots, plans = parse_sync(sync[12:])
        self.assertEqual(slots, [1, 2, 3])
        self.assertEqual(len(plans), 1)
        self.assertEqual((plans[0][0], plans[0][1], plans[0][2]), (1, 0, 0))
        self.assertEqual(plans[0][3], '我的脸型'.encode('utf-8'))
        self.assertEqual(plans[0][4], model)
        cpu, outcome = client_decode(0x38f4770, sync[12:])
        self.assertEqual(outcome, (0, len(sync) - 12))
        state = plan.load(case.root / 'offline_roles.json', actor)
        self.assertEqual(state['unlocked'], [1, 2, 3])
        self.assertEqual(len(state['plans']), 1)
        self.assertEqual(state['plans'][0]['model'], model.hex())
        self.assertEqual(state['plans'][0]['name'], '我的脸型'.encode('utf-8').hex())

        # A locked/unknown slot is rejected before charging or changing state.
        self.buy_pill(session, actor, 903, first=False)
        before_roles = (case.root / 'offline_roles.json').read_bytes()
        before_plans = plan.plan_path(case.root / 'offline_roles.json', actor).read_bytes()
        rejected = self.face(session, actor, 904, self.changed_model(role, 0.5), slot=7, name=b'b')
        self.assertEqual(parse_result(next(p for p in rejected if op(p) == RESULT)[12:])[0], REJECTED)
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == PILL), 1)
        self.assertEqual((case.root / 'offline_roles.json').read_bytes(), before_roles)
        self.assertEqual(plan.plan_path(case.root / 'offline_roles.json', actor).read_bytes(), before_plans)

        # Direct appearance save (-1) still works and never touches stored plans.
        direct = self.face(session, actor, 905, self.changed_model(role, 0.75), slot=-1, name=b'')
        self.assertEqual(parse_result(next(p for p in direct if op(p) == RESULT)[12:])[0], 0)
        self.assertFalse([p for p in direct if op(p) == SYNC])
        self.assertEqual(sum(i.count for i in store.state.items if i.template_id == PILL), 0)
        self.assertEqual(plan.plan_path(case.root / 'offline_roles.json', actor).read_bytes(), before_plans)

    def test_slot_save_accepts_fixed_32_byte_client_name(self):
        case, session, role, actor, _ = self.open_scene()
        self.buy_pill(session, actor, 901)
        model = self.changed_model(role)
        replies = self.face(session, actor, 902, model, slot=2, name=b'client-name', fixed_name=True)
        self.assertEqual(parse_result(next(p for p in replies if op(p) == RESULT)[12:]),
                         (0, model, 2))
        state = plan.load(case.root / 'offline_roles.json', actor)
        self.assertEqual(state['plans'][0]['name'], b'client-name'.hex())

    def test_plan_requests_unlock_rename_delete_and_switch(self):
        case, session, role, actor, _ = self.open_scene()
        # Unlocking a free slot is idempotent; other FaceSlot ids are not sold locally.
        replies = self.plan_request(session, actor, 901, plan.SLOT_UNLOCK, struct.pack('>i', 1))
        self.assertEqual(parse_result_pair(next(p for p in replies if op(p) == plan.SLOT_UNLOCK_RESULT)[12:]),
                         (0, 1))
        self.assertEqual(parse_sync(next(p for p in replies if op(p) == SYNC)[12:])[0], [1, 2, 3])
        blocked = self.plan_request(session, actor, 902, plan.SLOT_UNLOCK, struct.pack('>i', 7))
        self.assertEqual(parse_result_pair(
            next(p for p in blocked if op(p) == plan.SLOT_UNLOCK_RESULT)[12:])[0], REJECTED)

        self.buy_pill(session, actor, 903)
        model = self.changed_model(role)
        self.face(session, actor, 904, model, slot=1, name=b'old')
        rename_body = struct.pack('>i', 1) + b'new-name\0' + bytes(32 - 9)
        renamed = self.plan_request(session, actor, 905, plan.PLAN_RENAME, rename_body)
        reply = next(p for p in renamed if op(p) == plan.PLAN_RENAME_RESULT)
        self.assertEqual(parse_rename_result(reply[12:]), (0, 1, b'new-name'))
        cpu, outcome = client_decode(0x3b59350, reply[12:])
        self.assertEqual(outcome, (0, len(reply) - 12))
        self.assertEqual(plan.load(case.root / 'offline_roles.json', actor)['plans'][0]['name'],
                         b'new-name'.hex())
        self.assertEqual(parse_sync(next(p for p in renamed if op(p) == SYNC)[12:])[1][0][3], b'new-name')
        missing = self.plan_request(session, actor, 906, plan.PLAN_RENAME,
                                    struct.pack('>i', 2) + b'x\0' + bytes(30))
        failed = next(p for p in missing if op(p) == plan.PLAN_RENAME_RESULT)[12:]
        self.assertEqual(parse_rename_result(failed), (REJECTED, 2, b'x'))
        cpu, outcome = client_decode(0x3b59350, failed)
        self.assertEqual(outcome, (0, len(failed)))

        switched = self.plan_request(session, actor, 907, plan.PLAN_SWITCH, struct.pack('>i', 1))
        self.assertEqual(parse_result_pair(next(p for p in switched if op(p) == plan.PLAN_SWITCH_RESULT)[12:]),
                         (REJECTED, 1))

        deleted = self.plan_request(session, actor, 908, plan.PLAN_DELETE, struct.pack('>i', 1))
        self.assertEqual(parse_result_pair(next(p for p in deleted if op(p) == plan.PLAN_DELETE_RESULT)[12:]),
                         (0, 1))
        self.assertEqual(parse_sync(next(p for p in deleted if op(p) == SYNC)[12:])[1], [])
        self.assertEqual(plan.load(case.root / 'offline_roles.json', actor)['plans'], [])
        missing_delete = self.plan_request(session, actor, 909, plan.PLAN_DELETE, struct.pack('>i', 1))
        self.assertEqual(parse_result_pair(
            next(p for p in missing_delete if op(p) == plan.PLAN_DELETE_RESULT)[12:])[0], REJECTED)

    def test_plan_rollback_on_role_commit_failure(self):
        import native_inventory_store
        case, session, role, actor, _ = self.open_scene()
        self.buy_pill(session, actor, 901)
        roles_file = case.root / 'offline_roles.json'
        plan_file = plan.plan_path(roles_file, actor)
        before = (roles_file.read_bytes(), session.active[2].store.path.read_bytes())
        self.assertFalse(plan_file.exists())
        replace = native_inventory_store.atomic_replace

        def fail_before_journal(src, dst):
            if str(dst).endswith('.pending.json'):
                raise OSError('failed before journaling')
            return replace(src, dst)

        with patch('native_inventory_store.atomic_replace', side_effect=fail_before_journal):
            replies = self.face(session, actor, 902, self.changed_model(role), slot=1, name=b'x')
        self.assertEqual(parse_result(next(p for p in replies if op(p) == RESULT)[12:])[0], REJECTED)
        self.assertFalse(plan_file.exists())
        self.assertEqual((roles_file.read_bytes(), session.active[2].store.path.read_bytes()), before)

    def test_saved_plan_syncs_on_cold_scene_enter(self):
        case, session, role, actor, _ = self.open_scene()
        self.buy_pill(session, actor, 901)
        model = self.changed_model(role)
        self.face(session, actor, 902, model, slot=3, name=b'cold')
        cold = case.fresh()
        case.login(cold)
        packets = case.select(cold, role)
        body = next(p for p in packets if op(p) == SYNC)[12:]
        self.assertEqual(parse_sync(body), ([1, 2, 3], [(3, 0, 0, b'cold', model)]))
        cpu, outcome = client_decode(0x38f4770, body)
        self.assertEqual(outcome, (0, len(body)))


if __name__ == '__main__':
    unittest.main()
