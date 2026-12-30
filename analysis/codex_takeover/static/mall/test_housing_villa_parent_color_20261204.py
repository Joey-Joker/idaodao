"""原接收器四字节子树颜色拷贝与隔离存档保持一致。"""
from copy import deepcopy
from dataclasses import replace
import struct
import unittest
from unittest.mock import patch

import housing_villa_auction as auction
import housing_villa_placement as place
import native_purchase_store as saves
from housing_placement_protocol import CREATE_ROW, MOVE_ROW, VILLA_CREATE, VILLA_MOVE, pack_create_entity
from static.mall import emulate_empty_actor as interpreter
from static.mall import test_housing_villa_placement as placement_fixtures
from static.mall import test_housing_villa_scale as scale_fixtures
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window


def native_descendant_color(parent, child):
    # 只执行原父记录到变换参数、变换参数到子记录的两个拷贝窗口。
    cpu = interpreter.CPU(b'')
    source, frame, target = (interpreter.OUTPUT+offset for offset in (0x1000, 0x2000, 0x3000))
    cpu.write(source+0x68, int.from_bytes(parent, 'little'), 4)
    cpu.write(target+0x67, 0xA5, 1)
    cpu.write(target+0x68, int.from_bytes(child, 'little'), 4)
    cpu.write(target+0x6C, 0x5A, 1)
    cpu.reg.update(rbx=source, rbp=frame)
    run_window(cpu, 0x36D854D, {0x36D8553})
    cpu.reg.update(r15=frame-4, r13=target)
    run_window(cpu, 0x36D8A51, {0x36D8A59})
    if cpu.bytes(target+0x67, 1) != b'\xa5' or cpu.bytes(target+0x6C, 1) != b'\x5a':
        raise AssertionError('原颜色拷贝越过四字节字段')
    return cpu.bytes(target+0x68, 4)


class VillaParentColorTests(unittest.TestCase):
    def test_native_copy_preserves_all_four_parent_bytes_and_interpreter(self):
        original = interpreter.instruction
        for parent, child in ((bytes((3, 1, 2, 3)), bytes((5, 6, 7, 8))),
                              (bytes((255, 0, 128, 64)), bytes((255, 1, 2, 3))),
                              (bytes(4), bytes((0, 1, 2, 3)))):
            with self.subTest(parent=parent.hex(), child=child.hex()):
                self.assertEqual(native_descendant_color(parent, child), parent)
                self.assertIs(interpreter.instruction, original)

    def test_explicit_child_move_uses_the_color_after_its_parent_update(self):
        base = placement_fixtures.VillaPlacementTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        parent = replace(base.item, color=bytes((3, 1, 2, 3)))
        child = replace(parent, rid=parent.rid+1, parent=parent.rid,
                        position=(87100., 317000., 23000.), color=bytes((5, 6, 7, 8)))
        grandchild = replace(parent, rid=parent.rid+2, parent=child.rid,
                             position=(87100., 317100., 23000.), color=bytes((9, 10, 11, 12)))
        created = base.submit(VILLA_CREATE, base.frame(VILLA_CREATE, rows=(parent, child, grandchild)))[0]
        ids = dict(struct.unpack_from('>QQ', created, 24+i*16) for i in range(3))
        moved_parent = replace(parent, rid=ids[parent.rid], position=(87500., 317000., 23000.),
                               color=bytes((4, 2, 3, 4)))
        moved_child = replace(child, rid=ids[child.rid], parent=ids[parent.rid],
                              position=(87600., 317300., 23000.), color=bytes((6, 3, 4, 5)))
        packet = base.frame(VILLA_MOVE, rows=(moved_child, moved_parent), version=1)
        before, inventory = base.store.path.read_bytes(), deepcopy(base.store.state.furniture)
        with patch.object(saves, '_replace_purchase_bytes', side_effect=OSError('isolated parent color failure')):
            base.submit(VILLA_MOVE, packet, auction.SAVE_FAILED)
        self.assertEqual(base.store.path.read_bytes(), before)
        replies = base.submit(VILLA_MOVE, packet)
        self.assertEqual(struct.unpack_from('>Q', replies[1], 16)[0], moved_parent.rid)
        inherited_child = native_descendant_color(parent.color, child.color)
        inherited_grandchild = native_descendant_color(parent.color, grandchild.color)
        expected = native_descendant_color(inherited_child, inherited_grandchild)
        placed = place.entities(base.reopen().state.villa_furniture)
        self.assertEqual(placed[ids[parent.rid]].color, moved_parent.color)
        self.assertEqual(placed[ids[child.rid]].color, moved_child.color)
        self.assertEqual(placed[ids[grandchild.rid]].color, expected)
        self.assertEqual(placed[ids[grandchild.rid]].position, (87600., 317400., 23000.))
        self.assertEqual(base.store.state.furniture, inventory)
        saved = base.store.path.read_bytes()
        self.assertEqual(base.submit(VILLA_MOVE, packet), [replies[0]])
        self.assertEqual(base.store.path.read_bytes(), saved)

    def test_partner_scale_persists_the_same_descendant_colors_as_its_move_notice(self):
        base = scale_fixtures.VillaScaleTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        parent = replace(base.base.entity, color=bytes((3, 1, 2, 3)))
        child = replace(parent, rid=parent.rid+1, parent=parent.rid, scale=5,
                        position=(86500., 297600., 50117.375), color=bytes((5, 6, 7, 8)))
        grandchild = replace(child, rid=parent.rid+2, parent=child.rid, scale=7,
                             position=(86500., 297700., 50117.375), color=bytes((9, 10, 11, 12)))
        draft = deepcopy(base.owner.state)
        draft.villa_furniture['entities'] = [pack_create_entity(row).hex() for row in (parent, child, grandchild)]
        base.owner._commit(draft)
        _, observer, travel = base.base.owner_view()
        inventory = tuple((deepcopy(s.state.furniture), deepcopy(s.state.items),
                           deepcopy(s.state.wallets), s.state.next_guid) for s in (base.store, base.owner))
        packet = base.frame()
        replies, version = base.submit(packet)
        self.assertEqual(version, 8)
        updates = observer.poll(travel)
        self.assertEqual([int.from_bytes(p[4:8], 'big') for p in updates], [0x7213, 0x7303, 0x72C0])
        self.assertEqual(updates[0], replies[1])
        self.assertEqual(struct.unpack_from('>i', updates[0], 12)[0], 3)
        self.assertEqual(MOVE_ROW.unpack_from(updates[0], 16)[-1], parent.color)
        fresh = saves.PurchaseStore(base.owner.path, base.owner.actor, base.owner.policies)
        placed = place.entities(fresh.state.villa_furniture)
        self.assertEqual(placed[parent.rid], replace(parent, scale=20))
        for row in (child, grandchild):
            expected = native_descendant_color(parent.color, row.color)
            self.assertEqual(placed[row.rid], replace(row, color=expected))
        snapshot = place.scene_snapshot(fresh.state.villa_furniture, wire_parent=True)[0]
        count, = struct.unpack_from('>i', snapshot, 12)
        snapshot_colors = {CREATE_ROW.unpack_from(snapshot, 16+i*CREATE_ROW.size)[0]:
                           CREATE_ROW.unpack_from(snapshot, 16+i*CREATE_ROW.size)[-1] for i in range(count)}
        self.assertEqual(snapshot_colors, {rid: row.color for rid, row in placed.items()})
        self.assertEqual(tuple((s.state.furniture, s.state.items, s.state.wallets, s.state.next_guid)
                               for s in (base.store, base.owner)), inventory)
        before = base.snapshot()
        self.assertEqual(base.submit(packet)[0], [replies[0]])
        self.assertEqual(base.snapshot(), before)
        self.assertEqual(observer.poll(travel), [])


if __name__ == '__main__':
    unittest.main()
