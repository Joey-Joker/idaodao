"""Original write-mail frames verified with the local client decoder."""
import struct
import unittest

import family_drunk_mail_protocol as wire
from native_items import NormalItem, item_wire
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


ACTOR = 0x10000034fa033
RECIPIENT = ACTOR + 1


def strings(*values):
    return b''.join(struct.pack('>I', len(raw)+1) + raw + b'\0' for raw in
                    (value.encode('utf-8') for value in values))


def write_body(kind, positions=(), *, charge=(0, 0), money=(), entry=2, entry_param=0,
               sender=(ACTOR, '发信人'), receiver=(RECIPIENT, '收信人')):
    prefix = struct.pack('>iQQiB7iQ', entry, entry_param, 0, kind, 0, *([0]*7), sender[0])
    names = strings(sender[1]) + struct.pack('>IBQ', 0, 0, receiver[0])
    texts = strings(receiver[1], '随身邮件', '附件转移测试')
    currency = bytes([len(money)]) + b''.join(struct.pack('>iQ', *row) for row in money)
    currency += struct.pack('>iQ', *charge)
    slots = struct.pack('>B14i', len(positions), *positions, *([0]*(14-len(positions))))
    return prefix + names + texts + currency + slots + bytes(14*8) + item_wire(None)*14 + bytes(4) + strings('')


def request(body, actor=ACTOR):
    return struct.pack('>IIQQI', 28+len(body), wire.WRITE_REQ, 42, actor, wire.WRITE_REQ) + body


class PersonalMailProtocolTests(unittest.TestCase):
    def original(self, opcode, body):
        raw = struct.pack('>I', opcode) + body
        cpu = CPU(raw)
        cpu.reg.update(rdx=STREAM)
        self.assertEqual(cpu.run(0x3be7a00), (0, len(raw)))
        return cpu

    def test_empty_regular_full_and_cod_forms_match_native_decoder(self):
        fixtures = (
            (1, [], (), (0, 0), 2, 0),
            (2, [17], (), (0, 0), 2, 0),
            (2, list(range(14)), ((0, 15), (1, 50), (2, 100), (3, 65)), (0, 0), 2, 0),
            (3, [17], (), (0, 625), 2, 0),
            (1, [], (), (0, 0), 1, 0x100000000005b),
        )
        for kind, positions, money, charge, entry, entry_param in fixtures:
            with self.subTest(kind=kind, count=len(positions), entry=entry):
                body = write_body(kind, positions, money=money, charge=charge,
                                  entry=entry, entry_param=entry_param)
                unpacked = wire.decode_write_request(request(body), ACTOR)
                self.assertEqual((unpacked['entry'], unpacked['entry_param']), (entry, entry_param))
                self.assertEqual((unpacked['mail_type'], unpacked['sender_id'], unpacked['receiver_id']),
                                 (kind, ACTOR, RECIPIENT))
                self.assertEqual((unpacked['sender'], unpacked['receiver'], unpacked['title'], unpacked['text']),
                                 ('发信人', '收信人', '随身邮件', '附件转移测试'))
                self.assertEqual((unpacked['money'], unpacked['charge']), (money, charge))
                self.assertEqual(unpacked['attachments'], tuple((pos, 0) for pos in positions))
                cpu = self.original(wire.WRITE_REQ, body)
                info = OUTPUT + 16
                self.assertEqual(cpu.read(OUTPUT+4, 4), entry)
                self.assertEqual(cpu.read(OUTPUT+8, 8), entry_param)
                self.assertEqual(cpu.read(info+8, 4), kind)
                self.assertEqual(cpu.read(info+0x56, 8), RECIPIENT)
                self.assertEqual(cpu.read(info+0x4be, 1), len(money))
                self.assertEqual(cpu.read(info+0x4f3, 8), charge[1])
                self.assertEqual(cpu.read(info+0x4fb, 1), len(positions))
                self.assertEqual([cpu.read(info+0x4fc+4*i, 4) for i in range(len(positions))], positions)

    def test_untrusted_owner_truncation_text_and_item_union_rejected(self):
        body = write_body(2, [33])
        for packet in (request(body, RECIPIENT), request(body[:-1]), request(body+b'\0'),
                       request(body[:61] + b'\0\0\0!' + body[65:])):
            with self.assertRaises(ValueError):
                wire.decode_write_request(packet, ACTOR)
        invalid_union = bytearray(body)
        first_item = len(body) - 9 - 14*len(item_wire(None))
        invalid_union[first_item] = 1
        with self.assertRaisesRegex(ValueError, '非空附件'):
            wire.decode_write_request(request(invalid_union), ACTOR)

    def test_write_reply_matches_native_success_and_error(self):
        for mail_id, error in ((0x7b0000000012, 0), (0, -1)):
            packet = wire.write_result(mail_id, error)
            self.assertEqual(struct.unpack('>III', packet[:12]), (24, wire.WRITE_RSP, wire.WRITE_RSP))
            cpu = self.original(wire.WRITE_RSP, packet[12:])
            self.assertEqual(cpu.read(OUTPUT+4, 8), mail_id)
            self.assertEqual(cpu.read(OUTPUT+12, 4), error & 0xffffffff)

    def test_house_deed_attachment_preserves_original_feng_shui_and_times(self):
        deed = NormalItem(574102, 0x700000010001, 1, 0, subtype=2,
                          house_deed=dict(house_tid=1008, fs_level=2, created_at=1795120000, forbid_seconds=86400))
        view = wire.read_mail(ACTOR, '少侠', dict(id=0x7b0000000012, sender='工部女史', title='房契', text='验收附件',
              sent=1795120000, read_at=0, expires=1795206400, claimed=False, exact_attachments=(deed,)))
        decoded = self.original(wire.READ_RSP, view[12:])
        self.assertEqual(decoded.read(OUTPUT+0x503,1), 1)
        self.assertEqual(decoded.read(OUTPUT+0x5ae,4), deed.template_id)
        for offset, size, name in ((0x5fe,4,'house_tid'), (0x602,1,'fs_level'),
                                   (0x60b,4,'created_at'), (0x60f,4,'forbid_seconds')):
            self.assertEqual(decoded.read(OUTPUT+offset,size), deed.house_deed[name])

    def test_delete_batch_and_result_match_native(self):
        for count in (0, 1, wire.MAX_MAIL):
            ids = tuple(0x7b0000000001+i for i in range(count))
            body = struct.pack(f'>iQi{count}Q', 0, 0, count, *ids)
            cpu = self.original(wire.DELETE_REQ, body)
            self.assertEqual(cpu.read(OUTPUT+16, 4), count)
            self.assertEqual(tuple(cpu.read(OUTPUT+20+8*i, 8) for i in range(count)), ids)
            packet = struct.pack('>IIQQI', 28+len(body), wire.DELETE_REQ, 1, ACTOR, wire.DELETE_REQ) + body
            self.assertEqual(wire.decode_delete_request(packet, ACTOR), ids)
            with self.assertRaises(ValueError):
                wire.decode_delete_request(packet, RECIPIENT)
        for error in (0, -1):
            reply = wire.delete_result(error)
            self.assertEqual(self.original(wire.DELETE_RSP, reply[12:]).read(OUTPUT+4, 4), error & 0xffffffff)
