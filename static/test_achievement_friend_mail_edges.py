"""临时角色的个人邮件操作同步同一角色的在线存档对象。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

import family_drunk_mail_protocol as wire
from native_items import NormalItem
from native_purchase_store import PurchaseStore, _replace_purchase_bytes
from personal_mail import KEY
from static.mall.emulate_empty_actor import OUTPUT
from static.social import test_personal_mail_transfer as mail_fixture


class FriendMailOnlineEdges(unittest.TestCase):
    def setUp(self):
        self.case = mail_fixture.PersonalMailTransfer()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.pet['status_mask'] = 1
        self.sender, self.recipient = self.case.sender, self.case.recipient
        draft = deepcopy(self.sender.state)
        draft.social['personal_friends'][f'{self.recipient.actor:016x}'] = 0
        self.attachment = NormalItem(2002063, 987654, 7, 5)
        draft.items.append(self.attachment)
        self.sender._commit(draft)
        self.online = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        reply = self.case.reply(self.case.mail[0].handle_request(wire.WRITE_REQ, self.case.write([5])), wire.WRITE_RSP)
        self.assertEqual(reply.read(OUTPUT + 12, 4), 0)
        self.mail_id = reply.read(OUTPUT + 4, 8)
        self.key = f'{self.mail_id:016x}'
        self.entry = struct.pack('>iQQ', 2, 0, self.mail_id)
        self.assertEqual(self.online.state, self.recipient.state)
        self.assertEqual(self.sender.state.achievements['counters']['832'], 1)

    def interrupt_recipient(self, path, data):
        if path == self.recipient.path:
            raise OSError('mail file failed after durable journal')
        return _replace_purchase_bytes(path, data)

    def test_read_commits_unread_state_to_other_online_store(self):
        before = self.recipient.path.read_bytes()
        states = [deepcopy(store.state) for store in (self.recipient, self.online)]
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('mail read disk failed')):
            self.case.send(1, wire.READ_REQ, self.entry)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual([store.state for store in (self.recipient, self.online)], states)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=self.interrupt_recipient):
            self.case.send(1, wire.READ_REQ, self.entry)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertGreater(self.recipient.state.social[KEY]['inbox'][self.key]['read_at'], 0)
        self.assertEqual(self.online.state.social[KEY]['inbox'][self.key]['read_at'],
                         self.recipient.state.social[KEY]['inbox'][self.key]['read_at'])
        self.assertEqual(self.online.persisted_sha256, self.recipient.persisted_sha256)
        self.online.assert_current_save()
        self.assertEqual(self.sender.state.achievements['counters']['832'], 1)

    def test_claim_syncs_attachment_owner_and_retry_to_other_online_store(self):
        claim = self.entry + struct.pack('>i', wire.CLAIM_ITEMS)
        before = self.recipient.path.read_bytes()
        states = [deepcopy(store.state) for store in (self.recipient, self.online)]
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('mail claim disk failed')):
            rejected = self.case.reply(self.case.send(1, wire.CLAIM_REQ, claim), wire.CLAIM_RSP)
        self.assertEqual(rejected.read(OUTPUT + 12, 4), 0xffffffff)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual([store.state for store in (self.recipient, self.online)], states)
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=self.interrupt_recipient):
            accepted = self.case.reply(self.case.send(1, wire.CLAIM_REQ, claim), wire.CLAIM_RSP)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual(accepted.read(OUTPUT + 12, 4), 0)
        self.assertEqual(self.online.state.social[KEY]['inbox'][self.key]['attachments'], [])
        self.assertEqual(self.online.state.items, self.recipient.state.items)
        self.assertIn(self.attachment.guid, {item.guid for item in self.online.state.items})
        self.online.assert_current_save()
        saved = self.recipient.path.read_bytes()
        self.case.send(1, wire.CLAIM_REQ, claim)
        self.assertEqual(self.recipient.path.read_bytes(), saved)
        self.online.assert_current_save()
        self.assertEqual(self.sender.state.achievements['counters']['832'], 1)

    def test_delete_syncs_other_online_store_and_retains_committed_mail_event(self):
        self.case.send(1, wire.CLAIM_REQ, self.entry + struct.pack('>i', wire.CLAIM_ITEMS))
        self.online = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        body = struct.pack('>iQiQ', 0, 0, 1, self.mail_id)
        before = self.recipient.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('mail delete disk failed')):
            rejected = self.case.reply(self.case.send(1, wire.DELETE_REQ, body), wire.DELETE_RSP)
        self.assertEqual(rejected.read(OUTPUT + 4, 4), 0xffffffff)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertIn(self.key, self.online.state.social[KEY]['inbox'])
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=self.interrupt_recipient):
            accepted = self.case.reply(self.case.send(1, wire.DELETE_REQ, body), wire.DELETE_RSP)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        self.assertEqual(accepted.read(OUTPUT + 4, 4), 0)
        self.assertNotIn(self.key, self.online.state.social[KEY]['inbox'])
        self.online.assert_current_save()
        saved = self.recipient.path.read_bytes()
        self.case.send(1, wire.DELETE_REQ, body)
        self.assertEqual(self.recipient.path.read_bytes(), saved)
        self.assertEqual(self.sender.state.achievements['counters']['832'], 1)


if __name__ == '__main__':
    unittest.main()
