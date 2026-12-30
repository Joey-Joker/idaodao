"""实际临时双socket/Entry/Store事务的Follow模式代次；不访问live进程。"""
from pathlib import Path
from contextlib import ExitStack
from unittest.mock import patch
import copy,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning')]
import test_fashion_youyu_cast as fixture
from fashion_youyu_effects import JOIN,permissions
from native_follow_mode_fact import POLICY,project,selection


def mode_fact(mode='old',cache=0):
    known=mode is not None
    return dict(policy=POLICY,known=known,mode=mode,reason='pure fixture current selector',bytes=106 if known else 0,
        acl='0x20000'if known else None,begin='0x30000'if known else None,
        end='0x30029'if known else None,cap='0x30029'if known else None,rows=1 if known else None,
        raw_cache=cache if known else None,selector=[1,187,17],match_row=0 if mode=='new'else None)


class FollowModeTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):fixture.YouyuCastTests.setUpClass()

    def setUp(self):
        self.f=f=fixture.YouyuCastTests();f.setUp();self.addCleanup(f.doCleanups)
        self.modes={owner.actor:mode_fact()for owner in(f.a,f.b)}
        original=f.context
        def context(owner):
            value=original(owner);scope=value['scope']
            return project(value,dict(scene=scope[2],actor=str(owner.actor),map_id=scope[1],
                native_follow_mode=copy.deepcopy(self.modes[owner.actor])))
        f.context=context
        f.private()

    def change(self,owner,mode='old',cache=0):
        owner.call(lambda:self.modes.__setitem__(owner.actor,mode_fact(mode,cache)))

    def before(self):
        f=self.f
        return dict(disk=f.bytes(),owners={owner.actor:dict(state=owner.e.state,value=copy.deepcopy(owner.e.state),
            serial=owner.e.serial,generation=owner.e.generation,cancellation=owner.e.cancellation_serial,
            pending=owner.e.pending,issued=owner.e.issued,issued_value=copy.deepcopy(owner.e.issued),
            seen=copy.deepcopy(owner.e.seen),cooldowns=dict(owner.speed_owner.cooldowns),
            permissions=owner.call(lambda owner=owner:permissions(owner.e,owner.e.fresh_state(owner.current.scope))))
            for owner in(f.a,f.b)})

    def advance(self,phase):
        f=self.f
        count={'prepare':2,'install':4,'final_vote':6}[phase]
        for owner in(f.a,f.b)*3:
            if count==0:break
            result=f.poll(owner);self.assertEqual(result.status,'pending');self.assertEqual(result.packets,());count-=1

    def assert_abort(self,phase,changed,mode):
        f=self.f;before=self.before();effects,packet=f.cast();self.advance(phase)
        if phase!='prepare':self.assertIsNot(f.b.e.state,before['owners'][f.b.actor]['state'])
        self.change(changed,mode)
        with ExitStack()as stack:
            writers=[stack.enter_context(patch.object(owner.speed_owner,'_commit',wraps=owner.speed_owner._commit))for owner in(f.a,f.b)]
            first=f.poll(changed);other=f.b if changed is f.a else f.a;second=f.poll(other)
        self.assertEqual((first.status,second.status),('aborted','aborted'))
        self.assertTrue(all(writer.call_count==0 for writer in writers));self.assertEqual(f.bytes(),before['disk'])
        self.assertTrue(all(int.from_bytes(p[4:8],'big')==0x17d for result in(first,second)for p in result.packets))
        self.assertIn('changed',first.error)
        for owner in(f.a,f.b):
            old=before['owners'][owner.actor];e=owner.e
            self.assertIs(e.state,old['state']);self.assertEqual(e.state,old['value'])
            self.assertEqual((e.serial,e.generation,e.cancellation_serial),(old['serial'],old['generation'],old['cancellation']))
            self.assertIs(e.pending,old['pending']);self.assertIs(e.issued,old['issued']);self.assertEqual(e.issued,old['issued_value'])
            self.assertEqual(e.seen,old['seen']);self.assertEqual(owner.speed_owner.cooldowns,old['cooldowns'])
            self.assertEqual(owner.call(lambda owner=owner:permissions(owner.e,owner.e.fresh_state(owner.current.scope))),old['permissions'])
        self.assertIs(f.a.call(lambda:f.service.approval(f.a.lease,f.b.actor)),effects.approval)
        self.assertEqual(f.casts.transactions.reserved,{});self.assertEqual(f.casts.frames,{})

    def test_source_old_to_new_after_prepare_aborts_before_install(self):
        self.assert_abort('prepare',self.f.a,'new')

    def test_target_old_to_new_after_install_rolls_back_exact_old_entry(self):
        self.assert_abort('install',self.f.b,'new')

    def test_source_known_to_unknown_after_final_votes_aborts_without_charge(self):
        self.assert_abort('final_vote',self.f.a,None)

    def test_target_known_to_unknown_on_writing_poll_rolls_back_without_charge(self):
        self.assert_abort('final_vote',self.f.b,None)

    def test_nonnull_cache_diagnostics_change_with_same_selection_commits_once(self):
        f=self.f;before=f.bytes();source_before=copy.deepcopy(f.a.speed_owner.store.state)
        effects,packet=f.cast();self.advance('prepare')
        self.change(f.a,cache=255);self.change(f.b,cache=255)
        self.assertEqual(selection(f.context(f.a)),selection(effects.source.context))
        for owner in(f.a,f.b,f.a,f.b):self.assertEqual(f.poll(owner).status,'pending')
        self.change(f.a,cache=17);self.change(f.b,cache=33)
        with patch.object(f.a.speed_owner,'_commit',wraps=f.a.speed_owner._commit)as source_write,\
             patch.object(f.b.speed_owner,'_commit',wraps=f.b.speed_owner._commit)as target_write:
            source=f.poll(f.a);target=f.poll(f.b)
            self.assertEqual((source.status,target.status),('committed','committed'))
            self.assertEqual(source_write.call_count,1);self.assertEqual(target_write.call_count,0)
            self.assertIsNone(f.poll(f.a));self.assertIsNone(f.poll(f.b));self.assertEqual(source_write.call_count,1)
        self.assertEqual(f.bytes()[f.b.actor],before[f.b.actor]);self.assertNotEqual(f.bytes()[f.a.actor],before[f.a.actor])
        after=copy.deepcopy(f.a.speed_owner.store.state);self.assertEqual(len(after.travel['instance']['casts']),1)
        after.travel['instance']['casts']=[];self.assertEqual(after,source_before)
        self.assertEqual(f.a.speed_owner.cooldowns,{JOIN:f.now+3});self.assertEqual(f.b.speed_owner.cooldowns,{})
        self.assertNotIn(effects.approval.invite.token,f.service.approvals)
        f.send_root(f.a,source);f.send_root(f.b,target)


if __name__=='__main__':unittest.main()
