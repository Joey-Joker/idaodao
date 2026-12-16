"""蓝图文件导入、原查询/详情包和应用均使用临时角色存档。"""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import struct
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import housing_villa_blueprints as blueprints
import housing_villa_scheme_apply as apply
import housing_villa_schemes as schemes
import native_purchase_store as saves
from housing_template_books import snapshot
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.mall.test_housing_villa_scheme_apply import VillaSchemeApplyTests


class VillaBlueprintImportTests(unittest.TestCase):
    def setUp(self):
        self.fixture = VillaSchemeApplyTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.store, self.housing = self.fixture.store, self.fixture.housing
        self.actor, self.land = self.store.actor, self.fixture.land
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.library = Path(self.temporary.name) / '别业蓝图'
        self.library_patch = patch.object(blueprints, 'LIBRARY', self.library)
        self.library_patch.start()
        self.addCleanup(self.library_patch.stop)
        self.fixture.save()
        record = deepcopy(self.store.state.villa_schemes['slots']['0'])
        self.value = blueprints.package(self.actor, record)
        blueprints.install(self.value, library=self.library)

    def native(self, mid, packet):
        cpu = CPU(packet[12:])
        cpu.reg.update(rdx=mid, r8=STREAM)
        self.assertEqual(cpu.run(0x3bac610), (0, len(packet)-12))
        return cpu

    def query_code(self, code=None):
        code = self.value['code'] if code is None else code
        if type(code) is str:
            code = code.encode()
        code += b'\0'
        payload = struct.pack('>I', len(code))+code
        return self.fixture.base.packet(blueprints.QUERY, payload)

    def apply_command(self, *, code=None, pid=None):
        share = self.value['code'].encode() if code is None else code
        if type(share) is str:
            share = share.encode()
        share += b'\0'
        payload = (struct.pack('>iQiQ', blueprints.PTYPE, self.value['pid'] if pid is None else pid,
                               1, self.land) + struct.pack('>I', len(share))+share+struct.pack('>i', 0))
        return self.fixture.base.packet(apply.APPLY, payload)

    def test_import_query_native_list_details_apply_and_relogin(self):
        before_inventory = deepcopy((self.store.state.items, self.store.state.furniture))
        replies = blueprints.handle(self.housing, blueprints.QUERY, self.query_code())
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in replies],
                         [blueprints.QUERY_REPLY, 0x728A, schemes.DETAIL_REPLY])
        self.assertEqual(struct.unpack_from('>iQQ', replies[0], 12),
                         (0, self.value['pid'], self.actor))
        self.native(blueprints.QUERY_REPLY, replies[0])
        self.native(0x728A, replies[1])
        detail = self.native(schemes.DETAIL_REPLY, replies[2])
        self.assertEqual(struct.unpack_from('>iiQ', replies[2], 12), (0, blueprints.PTYPE, self.value['pid']))
        self.assertEqual(detail.read(OUTPUT+0x1e05c, 4), 1)
        self.assertEqual(self.store.state.items, before_inventory[0])
        self.assertEqual(self.store.state.furniture, before_inventory[1])
        self.assertEqual(self.store.state.villa_schemes['blueprints'][str(self.value['pid'])],
                         dict(code=self.value['code'], author=self.actor))

        reopened = self.fixture.fixture.reopen()
        self.housing.store = self.store = reopened
        listing = self.fixture.base.packet(0x728D, struct.pack('>iiQ', blueprints.PTYPE, 1, self.value['pid']))
        details = blueprints.handle(self.housing, 0x728D, listing)
        self.assertEqual(len(details), 1)
        self.native(schemes.DETAIL_REPLY, details[0])
        self.assertEqual(struct.unpack_from('>iiQ', details[0], 12), (0, blueprints.PTYPE, self.value['pid']))

        packets = apply.handle(self.housing, self.apply_command())
        self.assertEqual(struct.unpack_from('>iiQ', packets[0], 12), (0, blueprints.PTYPE, self.value['pid']))
        self.native(apply.APPLY_REPLY, packets[0])
        self.assertEqual(self.store.state.furniture, before_inventory[1])
        saved = self.store.state.villa_furniture
        self.assertEqual(self.store.state.villa_schemes['blueprints'][str(self.value['pid'])],
                         dict(code=self.value['code'], author=self.actor))
        self.assertEqual(saves.PurchaseStore(self.store.path, self.actor, self.store.policies).state.villa_furniture, saved)

    def test_game_share_code_is_bound_to_local_file_and_reusable(self):
        share_code = 'GAME-ABCDEF123456'
        before = self.store.path.read_bytes()
        missing = blueprints.handle(self.housing, blueprints.QUERY, self.query_code(share_code))
        self.assertNotEqual(struct.unpack_from('>i', missing[0], 12)[0], 0)
        self.assertIn('请先导入蓝图文件并绑定分享码', missing[1].decode('utf8', errors='replace'))
        self.assertEqual(self.store.path.read_bytes(), before)

        blueprints.install(self.value, library=self.library, share_code=share_code)
        self.assertEqual(blueprints.resolve_code(share_code, library=self.library), self.value)
        replies = blueprints.handle(self.housing, blueprints.QUERY, self.query_code(share_code))
        self.assertEqual([int.from_bytes(packet[4:8], 'big') for packet in replies],
                         [blueprints.QUERY_REPLY, 0x728A, schemes.DETAIL_REPLY])
        self.assertEqual(struct.unpack_from('>iQQ', replies[0], 12),
                         (0, self.value['pid'], self.actor))
        self.native(blueprints.QUERY_REPLY, replies[0])

        saved = self.store.path.read_bytes()
        repeated = blueprints.handle(self.housing, blueprints.QUERY, self.query_code(share_code))
        self.assertEqual(struct.unpack_from('>iQQ', repeated[0], 12),
                         (0, self.value['pid'], self.actor))
        self.assertEqual(self.store.path.read_bytes(), saved)

        self.housing.store = self.store = self.fixture.fixture.reopen()
        applied = apply.handle(self.housing, self.apply_command(code=share_code))
        self.assertEqual(struct.unpack_from('>iiQ', applied[0], 12),
                         (0, blueprints.PTYPE, self.value['pid']))
        self.native(apply.APPLY_REPLY, applied[0])

    def test_exported_file_import_cli_binds_game_code_for_native_query(self):
        exported = Path(self.temporary.name) / 'exported-blueprint.json'
        with patch.object(sys, 'argv', ['housing_villa_blueprints.py', 'export',
                                        str(self.store.path), '1', str(exported)]):
            with redirect_stdout(io.StringIO()):
                blueprints.main()
        value = blueprints.read_file(exported)
        self.assertEqual(value, self.value)

        share_code = 'GAME-FILE-IMPORT-2026'
        with patch.object(sys, 'argv', ['housing_villa_blueprints.py', 'import', str(exported),
                                        '--share-code', share_code]):
            with redirect_stdout(io.StringIO()):
                blueprints.main()
        self.assertEqual(blueprints.resolve_code(share_code, library=self.library), value)
        replies = blueprints.handle(self.housing, blueprints.QUERY, self.query_code(share_code))
        self.assertEqual(struct.unpack_from('>iQQ', replies[0], 12),
                         (0, value['pid'], self.actor))

    def test_wrong_code_material_shortage_and_write_failure_preserve_save(self):
        unknown = ('BY'+'0'*48).encode()+b'\0'
        wrong = self.fixture.base.packet(blueprints.QUERY, struct.pack('>I', len(unknown))+unknown)
        rejected = blueprints.handle(self.housing, blueprints.QUERY, wrong)
        self.assertNotEqual(struct.unpack_from('>i', rejected[0], 12)[0], 0)

        wrong_apply = self.apply_command(code='BY'+'0'*48)
        before = self.store.path.read_bytes()
        failed = apply.handle(self.housing, wrong_apply)
        self.assertNotEqual(struct.unpack_from('>i', failed[0], 12)[0], 0)
        self.assertEqual(self.store.path.read_bytes(), before)

        draft = deepcopy(self.store.state)
        draft.villa_furniture['entities'] = []
        draft.furniture[3021] = 0
        self.store._commit(draft)
        before = self.store.path.read_bytes()
        failed = apply.handle(self.housing, self.apply_command())
        self.assertNotEqual(struct.unpack_from('>i', failed[0], 12)[0], 0)
        self.assertEqual(self.store.path.read_bytes(), before)

        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                blueprints.install(blueprints.package(self.actor, self.store.state.villa_schemes['slots']['0']),
                                   library=Path(self.temporary.name)/'failed')

    def test_package_integrity_and_original_blueprint_list_capacity(self):
        with self.assertRaises(ValueError):
            blueprints.validate_entry(dict(self.value, code='BY'+'0'*48))
        state = deepcopy(self.store.state)
        photo, _, timestamp = schemes.client_info(bytes.fromhex(self.value['record']['client']))
        entries = {}
        for index in range(blueprints.MAX_BLUEPRINTS):
            name = f'方案{index:03}'.encode()+b'\0'
            client = (struct.pack('>I', len(photo))+photo+struct.pack('>I', len(name))+name
                      +struct.pack('>ii', timestamp, 0))
            record = deepcopy(self.value['record'])
            record['client'] = client.hex()
            value = blueprints.package(self.actor, record)
            entries[str(value['pid'])] = dict(code=value['code'], author=value['author'])
        self.assertEqual(len(entries), blueprints.MAX_BLUEPRINTS)
        blueprints.validate_entries(entries)
        state.villa_schemes['blueprints'] = entries
        native_list = snapshot(state)
        self.native(0x728A, native_list)
        self.assertEqual(struct.unpack_from('>i', native_list, 12+4+8+4)[0], blueprints.MAX_BLUEPRINTS)
        name = '方案100'.encode()+b'\0'
        client = (struct.pack('>I', len(photo))+photo+struct.pack('>I', len(name))+name
                  +struct.pack('>ii', timestamp, 0))
        record = deepcopy(self.value['record'])
        record['client'] = client.hex()
        value = blueprints.package(self.actor, record)
        entries[str(value['pid'])] = dict(code=value['code'], author=value['author'])
        self.assertEqual(blueprints.MAX_BLUEPRINTS, 100)
        with self.assertRaises(ValueError):
            blueprints.validate_entries(entries)
        state.villa_schemes['blueprints'] = entries
        cpu = CPU(snapshot(state)[12:])
        cpu.reg.update(rdx=0x728A, r8=STREAM)
        self.assertEqual(cpu.run(0x3bac610), (0xfffffff9, 20))


if __name__ == '__main__':
    unittest.main()
