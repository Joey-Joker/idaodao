import copy
import struct
import unittest

from static.mall.villa_window_input_check_20261203 import validate


class WindowInputValidation(unittest.TestCase):
    def setUp(self):
        def mouse(sequence, action, phase):
            return dict(kind='villa_physical_input', sequence=sequence, phase=phase,
                        thread=7, at_ms=10, result_al=1,
                        event_raw=(bytes(4)+struct.pack('<iii', 1, action, 1)+bytes(16)).hex())
        self.rows = [mouse(1, 0, 'enter'), mouse(1, 0, 'leave'), mouse(2, 1, 'enter')]
        self.rows += [dict(kind='villa_physical_chain', thread=7, at_ms=11,
                          event='automatic_command', phase=phase, result_al=1)
                      for phase in ('enter', 'leave')]
        self.rows.append(mouse(2, 1, 'leave'))
        self.rows += [dict(kind='villa_physical_chain', thread=7, at_ms=12,
            event='fusion_dispatch', phase='leave', actions=[dict(kind=0, basic=dict(
                rid='3', template=801, parent='9', position=[1., 2., 3.],
                quaternion=[0., 0., 0., 1.]))]),
            dict(kind='villa_physical_chain', thread=7, at_ms=12,
                 event='command_execute', phase='leave', result_al=1)]
        self.requests = [dict(error=0, decoded=dict(entities=[dict(rid=3, template=801, parent=9,
            position=[1., 2., 3.], rotation=[0., 0., 0., 1.])]))]

    def check(self):
        return validate([dict(type='send', payload=row) for row in self.rows], self.requests)

    def test_complete_window_chain(self):
        self.assertEqual(self.check()['successful_requests'], 1)

    def test_notification_cannot_replace_left_button(self):
        for row in self.rows:
            if row['kind'] == 'villa_physical_input':
                raw = bytearray.fromhex(row['event_raw'])
                struct.pack_into('<i', raw, 4, 4)
                row['event_raw'] = raw.hex()
        with self.assertRaises(ValueError):
            self.check()

    def test_release_requires_press(self):
        self.rows = self.rows[2:]
        with self.assertRaises(ValueError):
            self.check()

    def test_automatic_command_must_run_inside_release(self):
        self.rows[3]['thread'] = 8
        with self.assertRaises(ValueError):
            self.check()

    def test_fusion_request_identity_must_match(self):
        self.requests[0]['decoded']['entities'][0]['position'][0] += 1
        with self.assertRaises(ValueError):
            self.check()

    def test_failed_or_extra_request_cannot_pass_positive_case(self):
        self.requests.append(copy.deepcopy(self.requests[0]))
        self.requests[-1]['error'] = -7812559
        with self.assertRaises(ValueError):
            self.check()

    def test_execute_required(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.check()

    def test_fusion_cannot_precede_mouse(self):
        self.rows[-2]['at_ms'] = 9
        with self.assertRaises(ValueError):
            self.check()


if __name__ == '__main__':
    unittest.main()
