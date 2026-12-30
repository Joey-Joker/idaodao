"""Temporary local characters exercise the normal mailbox request entry."""
from copy import deepcopy
from dataclasses import replace
import json
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import family_drunk_mail_protocol as wire
from identity_hunting_pet_catalog import row
from native_family_drunk_mail import FamilyDrunkMail
from native_identity_pets import adoption_record
from native_items import NormalItem, build_update
from native_purchase_store import MAX_MONEY, PurchaseStore
from personal_mail import KEY
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.social.test_personal_mail_protocol import write_body
from static.social import test_social_state as fixtures


class PersonalMailTransfer(unittest.TestCase):
    def setUp(self):
        case = fixtures.SocialStateTests()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.case = case
        self.sender, self.recipient = case.stores
        self.mail = []
        self.seq = 0
        now = int(self.sender.wall_clock())
        pet = adoption_record(row(30101171), 3, 'portable-mail-local', now)
        self.assertIn({'skill_id': 10021, 'max_level': 1}, pet['common_skills'])
        self.pet = pet
        for service, store, role in zip(case.services, case.stores, case.roles, strict=True):
            draft = deepcopy(store.state)
            store._commit(draft)
            mall = service.mall
            mall._restore = lambda: None
            mall.snapshot_packets = lambda state=None, st=store: [build_update((state or st.state).items)]
            mall.money = lambda: b''
            pets = SimpleNamespace(_scope=lambda: ('local-scene', 10001), state={'owned': {str(pet['rid']): pet}})
            caller = SimpleNamespace(social=service, identity=SimpleNamespace(pets=pets))
            self.mail.append(FamilyDrunkMail(caller, mall, role, service.emit))

    def request(self, role, opcode, body):
        self.seq += 1
        actor = self.case.roles[role]['actor_id']
        return struct.pack('>IIQQI', 28+len(body), opcode, self.seq, actor, opcode) + body

    def send(self, i, opcode, body):
        return self.mail[i].handle_request(opcode, self.request(i, opcode, body))

    def write(self, slots=(), **kwargs):
        sender, recipient = [(role['actor_id'], role['name']) for role in self.case.roles]
        kind = 3 if kwargs.get('charge', (0, 0))[1] else 2 if slots else 1
        return self.request(0, wire.WRITE_REQ,
                            write_body(kind, slots, sender=sender, receiver=recipient, **kwargs))

    def reply(self, packets, opcode):
        raw = next(p[4:8]+p[12:] for p in packets if int.from_bytes(p[4:8], 'big') == opcode)
        cpu = CPU(raw)
        cpu.reg.update(rdx=STREAM)
        self.assertEqual(cpu.run(0x3be7a00), (0, len(raw)))
        return cpu

    def test_fee_exact_attachment_retry_full_bag_and_cold_reload(self):
        self.pet['status_mask'] = 1
        proposed = deepcopy(self.sender.state)
        attachment = NormalItem(2002063, 678901, 7, 5)
        proposed.items.append(attachment)
        self.sender._commit(proposed)
        stamp0 = self.sender.path.read_bytes()
        stamp1 = self.recipient.path.read_bytes()
        raw = self.write([5])
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('test failed journal')):
            rejected = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, raw), wire.WRITE_RSP)
        self.assertEqual(rejected.read(OUTPUT+12, 4), 0xffffffff)
        self.assertEqual(self.sender.path.read_bytes(), stamp0)
        self.assertEqual(self.recipient.path.read_bytes(), stamp1)

        sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, raw), wire.WRITE_RSP)
        message = sent.read(OUTPUT+4, 8)
        self.assertEqual(sent.read(OUTPUT+12, 4), 0)
        self.assertEqual(self.sender.state.wallets['silver'], 199800)
        self.assertNotIn(attachment, self.sender.state.items)
        self.assertIn(attachment.guid, self.recipient.inventory_guids(self.recipient.state))
        stamp0 = self.sender.path.read_bytes()
        stamp1 = self.recipient.path.read_bytes()
        old = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, raw), wire.WRITE_RSP)
        self.assertEqual(old.read(OUTPUT+4, 8), message)
        self.assertEqual(self.sender.path.read_bytes(), stamp0)
        self.assertEqual(self.recipient.path.read_bytes(), stamp1)
        listed = self.reply(self.send(1, wire.LIST_REQ, bytes(20)), wire.LIST_RSP)
        self.assertEqual(listed.read(OUTPUT+12, 4), 1)
        self.assertEqual(listed.read(OUTPUT+16, 8), message)
        entry = struct.pack('>iQQ', 2, 0, message)
        self.reply(self.send(1, wire.READ_REQ, entry), wire.READ_RSP)
        claim = entry + struct.pack('>ii', 1, 0)
        ready = self.recipient.path.read_bytes()
        self.pet['status_mask'] = 0
        without_skill = self.reply(self.send(1, wire.CLAIM_REQ, claim), wire.CLAIM_RSP)
        self.assertEqual(without_skill.read(OUTPUT+12, 4), 0xffffffff)
        self.assertEqual(self.recipient.path.read_bytes(), ready)
        self.pet['status_mask'] = 1

        proposed = deepcopy(self.recipient.state)
        proposed.items = [NormalItem(2002063, 10000+i, 99, i, flags=1) for i in range(proposed.bag_slots)]
        self.recipient._commit(proposed)
        full = self.recipient.path.read_bytes()
        bad = self.reply(self.send(1, wire.CLAIM_REQ, claim), wire.CLAIM_RSP)
        self.assertEqual(bad.read(OUTPUT+12, 4), 0xffffffff)
        self.assertEqual(self.recipient.path.read_bytes(), full)
        proposed.items.pop(0)
        self.recipient._commit(proposed)
        good = self.reply(self.send(1, wire.CLAIM_REQ, claim), wire.CLAIM_RSP)
        self.assertEqual(good.read(OUTPUT+12, 4), 0)
        self.assertIn(replace(attachment, position=0), self.recipient.state.items)
        saved = self.recipient.path.read_bytes()
        self.send(1, wire.CLAIM_REQ, claim)
        self.assertEqual(self.recipient.path.read_bytes(), saved)
        reopened = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        self.assertIn(replace(attachment, position=0), reopened.state.items)
        self.assertEqual(reopened.state.social[KEY]['inbox'][f'{message:016x}']['attachments'], [])

    def test_friend_mail_achievement_commits_with_postage_once_and_recovers(self):
        self.pet['status_mask'] = 1
        raw = self.write()
        sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ,raw),wire.WRITE_RSP)
        self.assertEqual(sent.read(OUTPUT+12,4),0)
        self.assertNotIn('832',self.sender.state.achievements.get('counters',{}))
        draft = deepcopy(self.sender.state)
        draft.social['personal_friends'][f'{self.recipient.actor:016x}'] = 1
        self.sender._commit(draft)
        raw = self.write()
        saved = [store.path.read_bytes() for store in (self.sender,self.recipient)]
        with patch('native_inventory_store.atomic_replace',side_effect=OSError('friend mail save failed')):
            rejected = self.reply(self.mail[0].handle_request(wire.WRITE_REQ,raw),wire.WRITE_RSP)
        self.assertEqual(rejected.read(OUTPUT+12,4),0xffffffff)
        self.assertEqual([store.path.read_bytes() for store in (self.sender,self.recipient)],saved)
        sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ,raw),wire.WRITE_RSP)
        self.assertEqual(sent.read(OUTPUT+12,4),0)
        self.assertEqual(self.sender.state.achievements['counters']['832'],1)
        self.assertNotIn('832',self.recipient.state.achievements.get('counters',{}))
        saved = [store.path.read_bytes() for store in (self.sender,self.recipient)]
        self.mail[0].handle_request(wire.WRITE_REQ,raw)
        self.assertEqual([store.path.read_bytes() for store in (self.sender,self.recipient)],saved)
        cold = PurchaseStore(self.sender.path,self.sender.actor,self.sender.policies)
        self.assertEqual(cold.state.achievements['counters']['832'],1)

    def test_scope_bound_item_and_unsupported_modes_keep_both_saves(self):
        previous = self.sender.path.read_bytes(), self.recipient.path.read_bytes()
        no_skill = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, self.write()), wire.WRITE_RSP)
        self.assertEqual(no_skill.read(OUTPUT+12, 4), 0xffffffff)
        self.pet['status_mask'] = 1
        for raw in (self.write([0]), self.write([9]), self.write([9, 9]), self.write(money=((1, 100),))):
            failure = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, raw), wire.WRITE_RSP)
            self.assertEqual(failure.read(OUTPUT+12, 4), 0xffffffff)
            self.assertEqual((self.sender.path.read_bytes(), self.recipient.path.read_bytes()), previous)
        answer = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, self.write()), wire.WRITE_RSP)
        self.assertEqual(answer.read(OUTPUT+12, 4), 0)
        self.assertEqual(self.sender.state.wallets['silver'], 199900)
        self.assertEqual(len(self.recipient.state.social[KEY]['inbox']), 1)

    def test_durable_journal_recovers_after_sender_file_writes_and_receiver_file_fails(self):
        from native_inventory_store import atomic_replace

        self.pet['status_mask'] = 1
        proposed = deepcopy(self.sender.state)
        attachment = NormalItem(2002063, 678903, 3, 7)
        proposed.items.append(attachment)
        proposed.social['personal_friends'][f'{self.recipient.actor:016x}'] = 1
        self.sender._commit(proposed)
        before_recipient = self.recipient.path.read_bytes()
        spent = self.sender.state.achievements.get('counters', {}).get('256', 0)

        def interrupted(source, target):
            if target == self.recipient.path:
                raise OSError('test receiver write interruption')
            return atomic_replace(source, target)

        raw = self.write([7])
        with patch('native_inventory_store.atomic_replace', side_effect=interrupted):
            sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, raw), wire.WRITE_RSP)
        mail_id = sent.read(OUTPUT+4, 8)
        self.assertGreater(mail_id, 0)
        self.assertEqual(sent.read(OUTPUT+12, 4), 0)
        self.assertNotIn(attachment, self.sender.state.items)
        self.assertEqual(self.sender.state.wallets['silver'], 199800)
        self.assertEqual(self.sender.state.achievements['counters']['832'], 1)
        self.assertEqual(self.sender.state.achievements['counters']['256'], spent + 200)
        self.assertEqual(self.recipient.path.read_bytes(), before_recipient)
        replay = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, raw), wire.WRITE_RSP)
        self.assertEqual((replay.read(OUTPUT+4, 8), replay.read(OUTPUT+12, 4)), (mail_id, 0))
        self.assertEqual(self.sender.state.wallets['silver'], 199800)
        self.assertEqual(self.sender.state.achievements['counters']['832'], 1)
        self.assertEqual(self.sender.state.achievements['counters']['256'], spent + 200)
        recovered = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        inbox = recovered.state.social[KEY]['inbox']
        self.assertEqual(list(inbox), [f'{mail_id:016x}'])
        self.assertEqual(recovered._items(inbox[f'{mail_id:016x}']['attachments']), [attachment])
        sender = PurchaseStore(self.sender.path, self.sender.actor, self.sender.policies)
        self.assertEqual(sender.state.achievements['counters']['832'], 1)
        self.assertEqual(sender.state.achievements['counters']['256'], spent + 200)

    def test_one_attachment_uses_stable_index_and_take_all_preserves_other_rows(self):
        self.pet['status_mask'] = 1
        a = NormalItem(2002063, 678904, 99, 5)
        b = NormalItem(2002063, 678905, 99, 6)
        proposal = deepcopy(self.sender.state)
        proposal.items.extend((a, b))
        self.sender._commit(proposal)
        sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, self.write([5, 6])), wire.WRITE_RSP)
        mail_id = sent.read(OUTPUT+4, 8)
        self.assertEqual(self.sender.state.wallets['silver'], 199700)
        entry = struct.pack('>iQQ', 2, 0, mail_id)
        claim_first = entry + struct.pack('>ii', 1, 0)
        self.reply(self.send(1, wire.CLAIM_REQ, claim_first), wire.CLAIM_RSP)
        self.assertIn(replace(a, position=1), self.recipient.state.items)
        self.assertNotIn(b.guid, {item.guid for item in self.recipient.state.items})
        body = self.reply(self.send(1, wire.READ_REQ, entry), wire.READ_RSP)
        self.assertEqual(body.read(OUTPUT+8+0x534, 8), 0)
        self.assertEqual(body.read(OUTPUT+8+0x53c, 8), b.guid)
        before = self.recipient.path.read_bytes()
        self.send(1, wire.CLAIM_REQ, claim_first)
        self.assertEqual(self.recipient.path.read_bytes(), before)
        remaining = self.recipient.state.social[KEY]['inbox'][f'{mail_id:016x}']['attachments']
        self.assertEqual(remaining, [None, remaining[1]])
        self.assertEqual(remaining[1]['guid'], b.guid)
        self.reply(self.send(1, wire.CLAIM_REQ, entry+struct.pack('>i', 2)), wire.CLAIM_RSP)
        self.assertIn(replace(b, position=2), self.recipient.state.items)
        self.assertEqual(self.recipient.state.social[KEY]['inbox'][f'{mail_id:016x}']['attachments'], [])

    def test_cod_settles_both_roles_once_and_keeps_escrow_on_rejection(self):
        self.pet['status_mask'] = 1
        a = NormalItem(2002063, 678906, 99, 5)
        b = NormalItem(2002063, 678907, 99, 6)
        sender = deepcopy(self.sender.state)
        sender.items.extend((a, b))
        self.sender._commit(sender)
        before = self.sender.path.read_bytes(), self.recipient.path.read_bytes()
        for invalid in (self.write(charge=(0, 625)), self.write([5], charge=(1, 625)),
                        self.write([5], charge=(0, MAX_MONEY+1))):
            reply = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, invalid), wire.WRITE_RSP)
            self.assertEqual(reply.read(OUTPUT+12, 4), 0xffffffff)
            self.assertEqual((self.sender.path.read_bytes(), self.recipient.path.read_bytes()), before)
        sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, self.write([5, 6], charge=(0, 625))),
                          wire.WRITE_RSP)
        mail_id = sent.read(OUTPUT+4, 8)
        self.assertEqual(sent.read(OUTPUT+12, 4), 0)
        self.assertEqual(self.sender.state.wallets['silver'], 199700)
        self.assertNotIn(a, self.sender.state.items)
        self.assertNotIn(b, self.sender.state.items)
        entry = struct.pack('>iQQ', 2, 0, mail_id)
        read = self.reply(self.send(1, wire.READ_REQ, entry), wire.READ_RSP)
        self.assertEqual(read.read(OUTPUT+8+8, 4), 3)
        self.assertEqual(read.read(OUTPUT+8+0x4ef, 4), 0)
        self.assertEqual(read.read(OUTPUT+8+0x4f3, 8), 625)
        claim = entry + struct.pack('>i', wire.CLAIM_ITEMS)

        def reject(body):
            before = self.sender.path.read_bytes(), self.recipient.path.read_bytes()
            failed = self.reply(self.send(1, wire.CLAIM_REQ, body), wire.CLAIM_RSP)
            self.assertEqual(failed.read(OUTPUT+12, 4), 0xffffffff)
            self.assertEqual((self.sender.path.read_bytes(), self.recipient.path.read_bytes()), before)

        reject(entry+struct.pack('>ii', wire.CLAIM_ITEM, 0))
        reject(entry+struct.pack('>i', wire.CLAIM_MONEY))
        recipient = deepcopy(self.recipient.state)
        recipient.wallets['silver'] = 624
        self.recipient._commit(recipient)
        reject(claim)
        recipient.wallets['silver'] = 625
        recipient.items = [NormalItem(2002063, 10000+i, 99, i, flags=1) for i in range(recipient.bag_slots-1)]
        self.recipient._commit(recipient)
        reject(claim)
        recipient.items.pop()
        self.recipient._commit(recipient)
        sender = deepcopy(self.sender.state)
        sender.wallets['silver'] = MAX_MONEY
        self.sender._commit(sender)
        reject(claim)
        sender = deepcopy(self.sender.state)
        sender.wallets['silver'] = 199700
        self.sender._commit(sender)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('test failed journal')):
            reject(claim)
        good = self.reply(self.send(1, wire.CLAIM_REQ, claim), wire.CLAIM_RSP)
        self.assertEqual(good.read(OUTPUT+12, 4), 0)
        self.assertEqual(self.sender.state.wallets['silver'], 200325)
        self.assertEqual(self.recipient.state.wallets['silver'], 0)
        read = self.reply(self.send(1, wire.READ_REQ, entry), wire.READ_RSP)
        self.assertEqual(read.read(OUTPUT+8+0x4f3, 8), 0)
        before = self.sender.path.read_bytes(), self.recipient.path.read_bytes()
        self.send(1, wire.CLAIM_REQ, claim)
        self.assertEqual((self.sender.path.read_bytes(), self.recipient.path.read_bytes()), before)
        reopened = [PurchaseStore(store.path, store.actor, store.policies) for store in (self.sender, self.recipient)]
        self.assertEqual([store.state.wallets['silver'] for store in reopened], [200325, 0])
        self.assertEqual({item.guid for item in reopened[1].state.items if not item.flags}, {a.guid, b.guid})

    def test_store190_mail_reopens_without_payment(self):
        self.pet['status_mask'] = 1
        sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, self.write()), wire.WRITE_RSP)
        mail_id = sent.read(OUTPUT+4, 8)
        self.assertGreater(mail_id, 0)
        doc = json.loads(self.recipient.path.read_bytes())
        doc['version'] = 190
        entry = f'{mail_id:016x}'
        del doc['social'][KEY]['inbox'][entry]['charge']
        self.recipient.path.write_text(json.dumps(doc), encoding='utf-8')
        reopened = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        self.assertEqual(reopened.state.social[KEY]['inbox'][entry]['charge'], 0)

    def test_delete_batch_protects_unclaimed_attachments_and_releases_inbox_space(self):
        self.pet['status_mask'] = 1
        sender = deepcopy(self.sender.state)
        sender.items.append(NormalItem(2002063, 678908, 99, 5))
        self.sender._commit(sender)
        ids = []
        for request in (self.write(), self.write([5], charge=(0, 625))):
            sent = self.reply(self.mail[0].handle_request(wire.WRITE_REQ, request), wire.WRITE_RSP)
            self.assertEqual(sent.read(OUTPUT+12, 4), 0)
            ids.append(sent.read(OUTPUT+4, 8))
        body = struct.pack('>iQiQQ', 0, 0, len(ids), *ids)
        before = self.sender.path.read_bytes(), self.recipient.path.read_bytes()
        rejected = self.reply(self.send(1, wire.DELETE_REQ, body), wire.DELETE_RSP)
        self.assertEqual(rejected.read(OUTPUT+4, 4), 0xffffffff)
        self.assertEqual((self.sender.path.read_bytes(), self.recipient.path.read_bytes()), before)
        rejected = self.reply(self.send(1, wire.DELETE_REQ, struct.pack('>iQiQ', 0, 0, 1, 1 << 48)), wire.DELETE_RSP)
        self.assertEqual(rejected.read(OUTPUT+4, 4), 0xffffffff)
        self.assertEqual(self.recipient.path.read_bytes(), before[1])
        claim = struct.pack('>iQQi', 2, 0, ids[1], wire.CLAIM_ITEMS)
        self.assertEqual(self.reply(self.send(1, wire.CLAIM_REQ, claim), wire.CLAIM_RSP).read(OUTPUT+12, 4), 0)
        after_claim = self.sender.path.read_bytes(), self.recipient.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('test failed delete write')):
            rejected = self.reply(self.send(1, wire.DELETE_REQ, body), wire.DELETE_RSP)
        self.assertEqual(rejected.read(OUTPUT+4, 4), 0xffffffff)
        self.assertEqual((self.sender.path.read_bytes(), self.recipient.path.read_bytes()), after_claim)
        success = self.reply(self.send(1, wire.DELETE_REQ, body), wire.DELETE_RSP)
        self.assertEqual(success.read(OUTPUT+4, 4), 0)
        after_delete = self.recipient.path.read_bytes()
        self.assertEqual(self.send(1, wire.DELETE_REQ, body), [wire.delete_result()])
        self.assertEqual(self.sender.path.read_bytes(), after_claim[0])
        self.assertEqual(self.recipient.path.read_bytes(), after_delete)
        reopened = PurchaseStore(self.recipient.path, self.recipient.actor, self.recipient.policies)
        self.assertEqual(reopened.state.social[KEY]['inbox'], {})
        self.assertIn(678908, {item.guid for item in reopened.state.items})
