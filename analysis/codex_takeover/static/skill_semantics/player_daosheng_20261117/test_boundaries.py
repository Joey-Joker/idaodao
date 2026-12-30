"""真实双 Coordinator/socket/临时 Store 的道生阈值、MISS、破军与失败重试。"""
import copy,struct,unittest
from unittest.mock import patch
from static.skill_semantics.player_daosheng_20261117 import test_main as fixture
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_daosheng import RECEIPT
from native_player_combat_skills import HEGUANG
import native_player_combat_control as control


def select_knack(x,knack_id,group,*,owner=None):
    """经原创建/切页/选择请求提交，再由养成owner完整重算属性与装饰器。"""
    from knack_state import catalog,normalize
    from knack_protocol import _name
    owner=x.a if owner is None else owner
    career=owner.role['career']
    page=owner.call(lambda:len(normalize(owner.store.state.cultivation['knack'],career)['pages']))
    slot=next(row['iKnackPointPos']for row in catalog().slots(career)
              if knack_id in row['iSelectKnackIDGroupArray'])
    for mid,body,response_mid in((0x196f,b'\0'+_name('道生验证'),0x1970),
            (0x1967,bytes([page]),0x1968),(0x196d,struct.pack('>Bi',slot,knack_id),0x196e)):
        packets=owner.request(mid,body)
        reply=next(packet for packet in packets if int.from_bytes(packet[4:8],'big')==response_mid)
        error=struct.unpack_from('>i',reply,13 if response_mid==0x1968 else 12)[0]
        x.assertEqual(error,0)
    x.assertEqual(owner.call(lambda:owner.c.profile['_knack_deco_groups']),[group])
    x.assertEqual(owner.call(lambda:owner.store.state.cultivation['knack']['pages'][page]['knack_ids'][slot]),knack_id)
    x.flush(2)


class DaoshengBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerDaoshengTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def controlled(self):
        x=self.x
        return x.b.call(lambda:control.controlled(x.b.e,state=x.b.e.state,scope=x.b.e.scope,now=x.now))

    def submitted(self,flow):
        x=self.x;raw=x.cast(flow)
        for _ in range(10):
            x.ground();x.a.pump()
            if x.a.call(lambda:x.a.c.player_combat.tx.active is not None):return raw
        self.fail(('道生未签发受方事务',x.a.events[-8:]))

    def select_pojun(self):
        select_knack(self.x,44504,18105300)

    def source_dingli(self,current):
        x=self.x
        def change():
            x.a.effect.powers[3]=(current,x.a.effect.powers[3][1])
            x.a.c.fashion_youyu.publish_current()
        x.a.call(change)

    def test_one_hp_above_twenty_percent_does_not_enable_drinking(self):
        x=self.x;x.target_hp(20001);x.duel();before=x.a.state()
        x.cast(921);job=x.settle();plan=job.ack.value['plan']
        self.assertEqual(plan['expected_hp'],(20001,100000))
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertFalse(plan[RECEIPT]['qualified']);self.assertFalse(plan[RECEIPT]['triggered'])
        self.assertLess(plan['hits'][0]['crit_chance'],1.)
        self.assertEqual(x.a.state()['powers'][9][0],before['powers'][9][0]+10)

    def test_real_low_accuracy_miss_has_no_drinking_reward_yin_or_suppression(self):
        x=self.x
        def low_accuracy():
            profile=copy.deepcopy(x.a.c.profile);profile['fight'][37]=0
            return x.a.c.sync_shenbing_profile(profile)
        for packet in x.a.call(low_accuracy):x.a.send(packet)
        x.target_hp(20000);x.b.call(lambda:x.b.effect.powers.update({3:(0,110)}))
        x.flush(2);x.duel();x.a.call(lambda:x.a.c.world_mobs.rng.seed(23))
        source=x.a.state();target=x.b.state();x.cast(922);job=x.settle();plan=job.ack.value['plan']
        self.assertTrue(plan[RECEIPT]['qualified'])
        self.assertFalse(plan['hits'][0]['hit']);self.assertFalse(plan[RECEIPT]['triggered'])
        self.assertEqual(plan['damage'],0);self.assertEqual(plan['dingli_damage'],0)
        self.assertEqual(x.b.state()['hp'],target['hp'])
        self.assertEqual(x.a.state()['powers'][9],source['powers'][9])
        self.assertFalse(self.controlled())
        self.assertNotIn('1004',x.b.state()['entry'].get('buffs',{}).get(str(x.b.e.actor),{}))

    def test_receiver_store_failure_grants_nothing_then_one_retry_installs_once(self):
        from native_career_self_conditions import KEY
        x=self.x;x.target_hp(20000);x.b.call(lambda:x.b.effect.powers.update({3:(1,110)}))
        x.duel();self.submitted(923);source=x.a.state();target=x.b.state()
        job=next(iter(x.service.transfers.jobs.values()))
        with patch.object(x.b.store,'_commit',side_effect=OSError('道生受方临时写盘失败')):
            x.b.pump()
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        self.assertEqual(x.b.state()['file'],target['file']);self.assertEqual(x.b.state()['hp'],target['hp'])
        self.assertNotIn(KEY,x.b.state()['entry']['status'])
        self.assertEqual(x.a.state()['powers'][9],source['powers'][9]);self.assertFalse(self.controlled())
        with patch.object(x.b.store,'_commit',wraps=x.b.store._commit)as writer:
            x.advance(.26);settled=x.settle()
            self.assertEqual(writer.call_count,1)
        self.assertIs(settled,job);self.assertTrue(job.target_committed);self.assertTrue(self.controlled())
        self.assertEqual(x.b.state()['entry']['status'][KEY]['source_event'],job.request.token)
        self.assertEqual(x.a.state()['powers'][9][0],source['powers'][9][0]+10)
        saved_source=x.a.state();saved_target=x.b.state();x.flush(3)
        self.assertEqual(x.a.state()['powers'],saved_source['powers'])
        self.assertEqual(x.b.state()['file'],saved_target['file'])

    def test_pojun_clears_actual_break_and_twenty_second_block_begins_after_ack_once(self):
        from native_career_self_conditions import KEY
        x=self.x;self.select_pojun();x.target_hp(20000);x.duel();self.source_dingli(1)
        x.b.dispatch(request(HEGUANG,920,x.a.e.actor,actor=x.b.e.actor,direction=0.))
        x.advance(.65);x.flush(4)
        broken=x.a.state()['entry']['status'][KEY]
        self.assertFalse(broken['cleared'])
        self.assertEqual((broken['source_actor'],broken['source_flow']),(x.b.e.actor,920))
        raw=self.submitted(924);x.b.pump()
        job=next(j for j in x.service.transfers.jobs.values()if j.request.payload['source']['facts']['flow']==924)
        self.assertTrue(job.target_committed);self.assertEqual(job.status,'acknowledged')
        self.assertTrue(job.ack.value['plan'][RECEIPT]['triggered'])
        self.assertEqual(x.a.state()['powers'][3][0],0)
        self.assertEqual(x.a.state()['entry']['status'][KEY],broken)
        self.assertNotIn('daosheng_pojun_block',x.a.state()['entry']['career_semantics']['0']['statuses'])
        x.now+=.3
        for owner in(x.a,x.b):owner.call(owner.sample)
        installed_at=x.now;x.a.pump();x.flush(2)
        self.assertEqual(job.status,'settled');self.assertEqual(x.a.state()['powers'][3][0],0)
        cleared=x.a.state()['entry']['status'][KEY]
        self.assertTrue(cleared['cleared'])
        self.assertEqual(cleared['cap'],broken['cap'])
        self.assertEqual(cleared['cleared_by']['flow'],924)
        status=copy.deepcopy(x.a.state()['entry']['career_semantics']['0']['statuses']['daosheng_pojun_block'])
        self.assertEqual(status['until'],installed_at+20)
        x.a.dispatch(raw);x.flush(2)
        self.assertEqual(x.a.state()['powers'][3][0],0)
        self.assertEqual(x.a.state()['entry']['status'][KEY],cleared)
        self.assertEqual(x.a.state()['entry']['career_semantics']['0']['statuses']['daosheng_pojun_block'],status)
        # 等受方压制结束，再以真实另一角色的和光来袭验证必格挡消费者。
        x.advance(10.01)
        x.b.dispatch(request(HEGUANG,925,x.a.e.actor,actor=x.b.e.actor,direction=0.));x.flush(4)
        x.advance(.65)
        incoming=next(j for j in x.service.transfers.jobs.values()if j.request.payload['source']['facts']['flow']==925)
        self.assertEqual(incoming.request.source.actor,x.b.e.actor)
        self.assertEqual(incoming.status,'settled');self.assertTrue(incoming.ack.accepted)
        hit=incoming.ack.value['plan']['hits'][0]
        self.assertTrue(hit['hit']);self.assertEqual(hit['block_chance'],1.);self.assertTrue(hit['blocked'])
        x.advance(status['until']-x.now+.01)
        x.b.dispatch(request(HEGUANG,926,x.a.e.actor,actor=x.b.e.actor,direction=0.));x.flush(4)
        x.advance(.65)
        expired=next(j for j in x.service.transfers.jobs.values()if j.request.payload['source']['facts']['flow']==926)
        self.assertEqual(expired.request.payload['source']['facts']['flow'],926)
        self.assertEqual(expired.status,'settled');self.assertTrue(expired.ack.accepted)
        self.assertLess(expired.ack.value['plan']['hits'][0]['block_chance'],1.)

    def test_pojun_drinking_does_not_add_dingli_when_source_is_not_broken(self):
        x=self.x;self.select_pojun();x.target_hp(20000);x.duel();self.source_dingli(7)
        x.cast(927);job=x.settle()
        self.assertTrue(job.ack.value['plan'][RECEIPT]['triggered'])
        self.assertEqual(x.a.state()['powers'][3][0],7)
        self.assertIn('daosheng_pojun_block',x.a.state()['entry']['career_semantics']['0']['statuses'])


if __name__=='__main__':unittest.main()
