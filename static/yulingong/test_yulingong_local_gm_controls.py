"""本地离火命令的HTTP边界与在线执行契约。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from gm_core import execute, validate_command
from types import SimpleNamespace as NS


class YulingongLocalGMControlTests(unittest.TestCase):
    def test_exact_four_operations_are_accepted(self):
        for operation in ('start', 'heat', 'cool', 'forge'):
            validate_command(dict(action='yulingong_fire', operation=operation, instance_id=str(2**64-1)), {})

    def test_invalid_operation_types_are_business_errors(self):
        for operation in (None, [], {}, 1, True, '', 'win'):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                validate_command(dict(action='yulingong_fire', operation=operation, instance_id='1'), {})

    def test_instance_id_requires_an_exact_nonzero_uint64_string(self):
        for instance_id in (None, [], 1, '0', '01', '-1', '1.0', str(2**64)):
            with self.subTest(instance_id=instance_id), self.assertRaises(ValueError):
                validate_command(dict(action='yulingong_fire', operation='start', instance_id=instance_id), {})

    def test_offline_execution_refuses_before_accessing_a_save(self):
        mall = NS(catalog=NS(policies={}))
        with self.assertRaisesRegex(ValueError, '在线挑战'):
            execute(mall, dict(action='yulingong_fire', operation='start', instance_id='1'), 'a' * 32)


class YulingongLocalGMSmelterControlTests(unittest.TestCase):
    def test_modes_and_exact_guid_are_accepted(self):
        for mode in (1, 2, 3, 4, 5):
            validate_command(dict(action='yulingong_smelter', operation='smelt',
                item_guid=str(2**64-1), bag_pos=3, forge_type=mode, target_attr=21011), {})
        for operation in ('keep', 'discard'):
            validate_command(dict(action='yulingong_smelter', operation=operation,
                item_guid='9007199254740993', bag_pos=3), {})

    def test_malformed_controls_are_rejected(self):
        command = dict(action='yulingong_smelter', operation='smelt',
                       item_guid='9007199254740993', bag_pos=3, forge_type=4, target_attr=21011)
        for key, value in (('item_guid', 9007199254740993), ('item_guid', str(2**64)),
                           ('bag_pos', -1), ('forge_type', 0), ('forge_type', True),
                           ('target_attr', -1), ('operation', [])):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_command(dict(command, **{key: value}), {})

    def test_offline_refuses_before_accessing_save(self):
        mall = NS(catalog=NS(policies={}))
        with self.assertRaisesRegex(ValueError, '在线羽林宫'):
            execute(mall, dict(action='yulingong_smelter', operation='discard',
                               item_guid='1', bag_pos=0), 'b' * 32)


if __name__ == '__main__':
    unittest.main()
