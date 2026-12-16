"""真实已提交和光在缺视图时的安装资格；注入只改变拒绝条件。"""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request,CHONGYING


class CommittedViewContract(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerCombatSessionTests();self.x.setUp();self.addCleanup(self.x.doCleanups)
        self.checked=[]

    def test_committed_hit_rejects_changed_authority_then_installs_original(self):
        x=self.x
        def arm():
            x.a.effect.powers[10]=(3,x.a.effect.powers[10][1]);x.a.c.fashion_youyu.publish_current()
        x.a.call(arm);x.duel()
        x.a.dispatch(arm_request(641,x.b.e.actor,x.a.e.actor));x.flush(2)
        self.assertTrue(x.a.call(lambda:x.a.c.world_mobs.casts[(CHONGYING,641)]['charged']))
        before_source=x.a.state();before_target=x.b.state();x.cast(642);x.a.pump()
        self.assertEqual(len(x.service.transfers.jobs),1)
        tx=x.b.c.player_combat.tx;prepare=tx.prepare_target;install_count=[]

        def prepare_with_checks(request):
            draft=prepare(request)
            def install():
                manager=x.service.transfers;relations=x.service.relations
                job=manager.jobs[request.token];grant=relations.grants[request.payload['relation']]
                self.assertTrue(job.target_committed);self.assertEqual(job.status,'target_committed')
                self.assertIs(x.b.store.state,draft.store)
                self.assertNotEqual(x.b.store.path.read_bytes(),before_target['file'])
                state_before=copy.deepcopy(x.b.e.state);powers_before=copy.deepcopy(x.b.effect.powers)
                store_before=copy.deepcopy(draft.store);file_before=x.b.store.path.read_bytes()
                missing=x.peers.views.pop(grant.source.token)
                def validate(value=grant):
                    return relations.validate(value,grant.target,check_snapshots=False)
                def restored():
                    self.assertIs(validate(),grant)
                    self.assertEqual(x.b.e.state,state_before);self.assertEqual(x.b.effect.powers,powers_before)
                    self.assertIs(x.b.store.state,draft.store);self.assertEqual(draft.store,store_before)
                    self.assertEqual(x.b.store.path.read_bytes(),file_before)
                try:
                    restored()
                    for status,committed in(('pending',False),('target_committing',False),
                                             ('target_committed',False),('target_committing',True)):
                        label=f'job:{status}:{committed}'
                        with self.subTest(boundary=label):
                            with patch.object(job,'status',status),patch.object(job,'target_committed',committed):
                                with self.assertRaisesRegex(ValueError,'不具备已提交事务继续安装资格'):
                                    validate()
                            restored();self.checked.append(label)
                    facts=job.request.payload['source']['facts']
                    with self.subTest(boundary='request_payload'):
                        with patch.dict(facts,ordinal=2):
                            with self.assertRaisesRegex(ValueError,'事务请求凭据已改变'):validate()
                        restored();self.checked.append('request_payload')
                    for side,binding in(('source',job.request.source),('target',job.request.target)):
                        token=binding.lease_token
                        for changed in('retired','same_values_new_binding'):
                            label=side+':'+changed
                            with self.subTest(boundary=label):
                                current=manager.bindings.pop(token)
                                try:
                                    if changed=='same_values_new_binding':manager.bindings[token]=replace(binding)
                                    with self.assertRaisesRegex(ValueError,'事务绑定已退休'):validate()
                                finally:manager.bindings[token]=current
                                restored();self.checked.append(label)
                        peer=x.registry.peers[token]
                        for attribute,value in(('nonce',peer.nonce+':changed'),('scene',peer.scene+':changed')):
                            label=side+':'+attribute
                            with self.subTest(boundary=label):
                                with patch.object(peer,attribute,value):
                                    with self.assertRaisesRegex(ValueError,'事务连接或场景已更换'):validate()
                                restored();self.checked.append(label)
                    with self.subTest(boundary='relation_replaced'):
                        with self.assertRaisesRegex(ValueError,'关系凭据无效'):validate(replace(grant))
                        restored();self.checked.append('relation_replaced')
                    with self.subTest(boundary='duel_removed'):
                        duel=relations.duels.pop(grant.duel)
                        try:
                            with self.assertRaisesRegex(ValueError,'原切磋授权已撤销'):validate()
                        finally:relations.duels[grant.duel]=duel
                        restored();self.checked.append('duel_removed')
                    for side,token in(('source',grant.source.token),('target',grant.target.token)):
                        label=side+':member_replaced'
                        with self.subTest(boundary=label):
                            with patch.dict(relations.members,{token:'retired-duel'}):
                                with self.assertRaisesRegex(ValueError,'原切磋授权已撤销'):validate()
                            restored();self.checked.append(label)
                    # 保留缺失 view，直接让原安装穿过修复分支；未重签 Request 或替换 draft。
                    draft.install();install_count.append(request.token)
                finally:x.peers.views[grant.source.token]=missing
            return replace(draft,install=install)

        with patch.object(tx,'prepare_target',side_effect=prepare_with_checks):x.b.pump()
        x.a.pump();x.flush(2)
        job=next(iter(x.service.transfers.jobs.values()))
        self.assertEqual(len(self.checked),17,self.checked)
        self.assertEqual(install_count,[job.request.token])
        self.assertEqual(job.status,'settled');self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertTrue(job.ack.value['hit']);self.assertEqual(job.ack.value['plan']['new_hp'],x.b.state()['hp'])
        self.assertLess(x.b.state()['hp'][0],before_target['hp'][0])
        self.assertEqual(x.a.state()['powers'][9][0],before_source['powers'][9][0]+10)
        self.assertEqual(x.a.state()['powers'][3][0],before_source['powers'][3][0]+5)
        self.assertEqual(x.a.state()['powers'][10][0],0)


if __name__=='__main__':unittest.main()
