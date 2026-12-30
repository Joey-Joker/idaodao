"""Original role rename through checkout, native requests, crash recovery and relogin."""

import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from build_create_role_probe import cs
from build_scene_probe import decode_scene
import native_inventory_store
from native_role_protocol import RENAME_CONFIRM, RENAME_CONFIRM_RESULT, RENAME_PRELOCK, RENAME_PRELOCK_RESULT, used_name_wire
from native_role_store import load_roles, save_roles
from static.test_career_session_integration import CareerSessionTests, op
from static.test_native_mall import request as mall_order


class RoleRenameTokenTest(unittest.TestCase):
    def test_original_checkout_name_prelock_commit_recovery_and_history(self):
        case = CareerSessionTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        role = dict(case.session.roles.roles[0], level=130)
        other = dict(role, actor_id=role['actor_id']+1, name='另一角色')
        roles_path = case.root/'offline_roles.json'
        save_roles(roles_path,[role,other])
        self.assertEqual(json.loads(roles_path.read_bytes())['version'],1)
        original, actor = role['name'], role['actor_id']
        uid = case.uid
        tail = bytes(8)

        def send(session, owner, mid, tick, body):
            return session.handle_request(mid,struct.pack('>IIQQI',28+len(body),mid,tick,owner,mid)+body)

        def prelock(session, owner, name, tick, result=0):
            body = struct.pack('>IQ',uid,owner)+cs(name.encode('utf-8'))
            self.assertEqual(CPU(body).run(0x39656e0),(0,len(body)))
            packets = send(session,owner,RENAME_PRELOCK,tick,body+tail)
            reply = next(p for p in packets if op(p)==RENAME_PRELOCK_RESULT)[12:-8]
            self.assertEqual(CPU(reply).run(0x393c750),(0,len(reply)))
            self.assertEqual(reply,struct.pack('>Q',owner)+cs(name.encode('utf-8'))+struct.pack('>i',result))

        def confirm(tick, result=0, commit=1, item=2490082):
            body = struct.pack('>ii',item,commit)
            self.assertEqual(CPU(body).run(0x38f3320),(0,len(body)))
            packets = send(active,actor,RENAME_CONFIRM,tick,body+tail)
            if result is not None:
                reply = next(p for p in packets if op(p)==RENAME_CONFIRM_RESULT)[12:-8]
                self.assertEqual(CPU(reply).run(0x39681a0),(0,len(reply)))
                self.assertEqual(struct.unpack_from('>ii',reply),(result,commit))
            return packets

        def buy(session, owner, sku, qty, currency, tick):
            packet=mall_order([(sku,qty,9800*qty,currency)],tick=tick,actor=owner)
            reply=next(p for p in session.handle_request(0x3a6b,packet) if op(p)==0x3a6c)
            self.assertEqual(reply[12:16],bytes(4))

        def enter(record):
            session=case.fresh();case.login(session);case.select(session,record)
            return session,session.active[2].store

        active,store=enter(role)
        peer,peer_store=enter(other)
        from static.mall.emulate_empty_actor import CPU

        now=int(store.wall_clock()); mono=1000
        store.wall_clock=peer_store.wall_clock=lambda:now
        store.mono_clock=peer_store.mono_clock=lambda:mono
        before=store.path.read_bytes()
        prelock(active,actor,'霜水东流',801,-120008)
        self.assertEqual(store.path.read_bytes(),before)
        buy(active,actor,1326,1,0,802)
        buy(active,actor,1327,2,1,803)
        buy(peer,other['actor_id'],1327,1,1,804)

        def stock():
            return sum(item.count for item in store.state.items if item.template_id==2490082)

        before=store.path.read_bytes(); before_role=roles_path.read_bytes()
        self.assertEqual(stock(),3)
        prelock(active,actor,other['name'],805,-120008)
        prelock(active,actor,'霜水东流',806)
        prelock(peer,other['actor_id'],'霜水东流',807,-120008)
        confirm(808,commit=0)
        confirm(809,-120008)
        self.assertEqual((store.path.read_bytes(),roles_path.read_bytes()),(before,before_role))
        prelock(peer,other['actor_id'],'霜水东流',810)
        mono+=61
        prelock(active,actor,'霜水东流',811)
        wrong=struct.pack('>IQ',uid,other['actor_id'])+cs('无法代改'.encode())+tail
        self.assertEqual(send(active,actor,RENAME_PRELOCK,812,wrong),[])
        confirm(813,-120008,item=2002063)

        actual=native_inventory_store.atomic_replace
        def fail_before_commit(src,dst):
            if Path(dst).name.endswith('.pending.json'):raise OSError('journal write failed')
            return actual(src,dst)
        with patch('native_inventory_store.atomic_replace',side_effect=fail_before_commit):
            confirm(814,-120008)
        self.assertEqual((store.path.read_bytes(),roles_path.read_bytes()),(before,before_role))

        def cut_after_role_write(src,dst):
            if Path(dst)==store.path:raise OSError('inventory write interrupted')
            return actual(src,dst)
        with patch('native_inventory_store.atomic_replace',side_effect=cut_after_role_write):
            self.assertNotIn(RENAME_CONFIRM_RESULT,[op(p) for p in confirm(814,None)])
        self.assertTrue(any(case.root.glob('*.pending.json')))
        recovery=active.poll_replies()
        confirmation=next(p for p in recovery if op(p)==RENAME_CONFIRM_RESULT)
        self.assertEqual(confirmation[12:20],struct.pack('>ii',0,1))
        self.assertTrue('霜水东流'.encode() in confirmation)
        self.assertFalse(any(case.root.glob('*.pending.json')))
        self.assertEqual(stock(),2)
        self.assertEqual(active.role['name'],'霜水东流')
        saved=store.path.read_bytes()
        confirm(814)
        self.assertEqual(store.path.read_bytes(),saved)
        self.assertEqual(json.loads(roles_path.read_bytes())['version'],2)

        now+=604799
        prelock(active,actor,'江上清风',815,-120008)
        now+=1
        prelock(active,actor,'江上清风',816)
        confirm(817)
        self.assertEqual(stock(),1)
        previous='霜水东流'
        self.assertEqual(load_roles(roles_path)[0]['name_history']['previous'],[previous])

        cold=case.fresh()
        snapshot=case.login(cold)
        identity=next(r for r in snapshot['roles'] if r['actor_id']==actor)
        self.assertEqual((identity['name'],identity['used_name']),('江上清风'.encode(),(now,(previous.encode(),),original.encode())))
        scene=decode_scene(next(p for p in case.select(cold,role) if op(p)==0x3fd))
        cold.active[2].store.wall_clock=store.wall_clock  # Keep the simulated seven-day advance across relogin.
        self.assertEqual((scene['name'],scene['initial_name'],scene['previous_names']),('江上清风',original,[previous]))
        self.assertEqual(scene['last_name_change'],now)
        query=struct.pack('>iiQi',3,1,actor,1)
        detail=next(p for p in send(cold,actor,0xbe6,818,query) if op(p)==0xbe7)
        self.assertIn(used_name_wire(identity['used_name']),detail)
        basic=CPU(detail[28:])
        status,size=basic.run(0x3aca450)
        self.assertEqual(status,0)
        self.assertGreater(size,794)

        stale=dict(role,level=131)
        save_roles(roles_path,[stale,other])
        self.assertEqual((load_roles(roles_path)[0]['name'],load_roles(roles_path)[0]['level']),('江上清风',131))


if __name__=='__main__':
    unittest.main()
