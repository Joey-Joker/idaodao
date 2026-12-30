"""Dungeon rewards against the real atomic PurchaseStore; no user save access."""
from pathlib import Path
import copy
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import dungeon_journal as journal
from native_items import EquipmentItem,NormalItem
from native_purchase_store import ItemPolicy,PurchaseStore

ACTOR=0x10000034fa031
POLICIES={100:ItemPolicy('normal',10,allowed_flags=(0,1)),
          200:ItemPolicy('equipment',1,1000,allowed_flags=(0,1))}
REWARD=[dict(template=100,count=3,bound=True),dict(template=200,count=1,bound=False)]

class DungeonJournalTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'bag.json'

    def store(self,items=()):
        return PurchaseStore(self.path,ACTOR,POLICIES,initial_items=items,
                             wall_clock=lambda:1000.,mono_clock=lambda:100.)

    def kill(self,store,*,instance=42,boss=10105649,items=None,final=False):
        proposed=copy.deepcopy(store.state)
        fresh=journal.death(proposed,instance,10940,boss,copy.deepcopy(REWARD if items is None else items),final=final,started_at=900,now=1000)
        if fresh:store._commit(proposed)
        return fresh

    def count(self,store,template):
        return sum(i.count if type(i) is NormalItem else 1 for i in store.state.items if i.template_id==template)

    def test_full_bag_retains_exact_roll_across_reload_then_claims(self):
        s=self.store([EquipmentItem(200,i+1,i,1000) for i in range(32)])
        self.kill(s);before=copy.deepcopy(s.state);raw=self.path.read_bytes()
        self.assertEqual(journal.claim(s),[])
        self.assertEqual(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        loaded=self.store();self.assertEqual(loaded.state.travel,s.state.travel)
        loaded.commit_inventory(loaded.state.items[:-2],loaded.state.powers,loaded.state.ready_at)
        result=journal.claim(loaded)
        self.assertEqual([r['items'] for r in result],[REWARD])
        self.assertEqual(self.count(loaded,100),3)
        self.assertEqual(len(loaded.state.items),32)
        self.assertFalse(loaded.state.travel['dungeons']['pending'])
        self.assertEqual(len(loaded.state.travel['dungeons']['delivered']),1)
        self.assertEqual(journal.claim(self.store()),[])

    def test_full_bag_partial_stack_attempt_is_rolled_back(self):
        items=[EquipmentItem(200,i+1,i,1000) for i in range(31)]
        items.append(NormalItem(100,1000,8,31,flags=1))
        s=self.store(items);self.kill(s,items=REWARD[:1])
        before=copy.deepcopy(s.state);raw=self.path.read_bytes()
        self.assertEqual(journal.claim(s),[])
        self.assertEqual(self.count(s,100),8)
        self.assertEqual(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        s.commit_inventory([i for i in s.state.items if i.position!=0],s.state.powers,s.state.ready_at)
        self.assertEqual(len(journal.claim(s)),1)
        self.assertEqual(self.count(s,100),11)

    def test_multiple_reward_lines_deliver_all_or_remain_pending(self):
        s=self.store([EquipmentItem(200,i+1,i,1000) for i in range(31)])
        self.kill(s);before=copy.deepcopy(s.state);raw=self.path.read_bytes()
        # First line can create a stack; equipment then fails. Neither commits.
        self.assertEqual(journal.claim(s),[])
        self.assertEqual(s.state,before);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(self.count(s,100),0)

    def test_duplicate_kill_before_and_after_delivery_does_not_repeat(self):
        s=self.store();self.assertTrue(self.kill(s,final=True))
        pending=copy.deepcopy(s.state.travel['dungeons']);raw=self.path.read_bytes()
        self.assertFalse(self.kill(s,items=[dict(template=100,count=9,bound=False)],final=True))
        self.assertEqual(s.state.travel['dungeons'],pending);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(len(journal.claim(s)),1)
        loaded=self.store();self.assertFalse(self.kill(loaded,final=True))
        self.assertEqual(journal.claim(loaded),[])
        d=loaded.state.travel['dungeons']
        self.assertEqual(d['records']['10940'],dict(clears=1,kills={'10105649':1},last_clear=1000))
        self.assertEqual((self.count(loaded,100),self.count(loaded,200)),(3,1))

    def test_new_instance_can_earn_same_boss_again(self):
        s=self.store();self.kill(s);self.kill(s,instance=43)
        self.assertEqual(len(journal.claim(s)),2)
        self.assertEqual(self.count(s,100),6)
        self.assertEqual(s.state.travel['dungeons']['records']['10940']['kills']['10105649'],2)

    def test_actual_heart_sword_boss_supplies_achievement_identity(self):
        from achievement_events import record
        from native_all_dungeon_content import content

        map_id, slot, actual_template = 10190, 1, 20187289
        static = content(map_id)['bosses'][0]
        self.assertEqual(static['boss_id'], slot)
        self.assertNotEqual(static['template_id'], actual_template)
        store = self.store()
        proposed = copy.deepcopy(store.state)
        with patch('achievement_events.record', wraps=record) as events:
            self.assertTrue(journal.death(proposed, 42, map_id, slot, [],
                                          boss_template_id=actual_template, now=1000))
            self.assertFalse(journal.death(proposed, 42, map_id, slot, [],
                                           boss_template_id=actual_template, now=1000))
        self.assertEqual([event.args[1:] for event in events.call_args_list],
                         [(25, (actual_template,)), (87, (actual_template,))])
        store._commit(proposed)
        record_row = self.store().state.travel['dungeons']['records'][str(map_id)]
        self.assertEqual(record_row['kills'], {str(slot): 1})

    def test_delivered_history_evicts_oldest_when_no_instance_can_resume(self):
        s=self.store();proposed=copy.deepcopy(s.state)
        delivered=[journal.reward_key(f'completed-history:{index}') for index in range(512)]
        journal.journal(proposed)['delivered']=delivered.copy()
        key,created=journal.enqueue(proposed,'next-reward',10940,10105649,REWARD[:1],now=1000)
        self.assertTrue(created)
        s._commit(proposed)

        self.assertEqual(len(journal.claim(s)),1)
        self.assertEqual(s.state.travel['dungeons']['delivered'],delivered[1:]+[key])
        self.assertEqual(self.count(s,100),3)
        self.assertEqual(self.store().state.travel['dungeons'],s.state.travel['dungeons'])

    def test_failed_claim_atomic_replace_preserves_live_and_disk_then_retry(self):
        s=self.store();self.kill(s);before=s.state;expected=copy.deepcopy(s.state);raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('test denied')):
            with self.assertRaises(OSError):journal.claim(s)
        self.assertIs(s.state,before);self.assertEqual(s.state,expected);self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(list(self.path.parent.glob('bag.json.*.tmp')),[])
        self.assertEqual(len(journal.claim(self.store())),1)
        self.assertEqual(self.count(self.store(),100),3)

    def test_failed_death_commit_preserves_live_and_disk_then_retry(self):
        s=self.store();s._commit(copy.deepcopy(s.state))
        before=s.state;expected=copy.deepcopy(s.state);raw=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('test denied')):
            with self.assertRaises(OSError):self.kill(s,final=True)
        self.assertIs(s.state,before);self.assertEqual(s.state,expected);self.assertEqual(self.path.read_bytes(),raw)
        self.assertNotIn('dungeons',self.store().state.travel)
        self.assertTrue(self.kill(s,final=True));self.assertEqual(len(journal.claim(s)),1)

    def test_reward_input_is_copied_and_unavailable_policy_stays_pending(self):
        s=self.store();items=[dict(template=999,count=2,bound=False)]
        p=copy.deepcopy(s.state);journal.death(p,42,10940,10105649,items,now=1000)
        items[0]['count']=999;s._commit(p)
        self.assertEqual(journal.claim(s),[])
        pending=list(s.state.travel['dungeons']['pending'].values())
        self.assertEqual(pending[0]['items'][0]['count'],2)

    def test_only_missing_or_already_delivered_key_does_not_claim_other_pending(self):
        proposed=copy.deepcopy(self.store().state)
        first,created=journal.enqueue(proposed,'only-first',10940,10105649,REWARD[:1],now=1000)
        self.assertTrue(created)
        second,created=journal.enqueue(proposed,'only-second',10940,10105650,REWARD[:1],now=1000)
        self.assertTrue(created)
        s=self.store();s._commit(proposed)

        pending_before=copy.deepcopy(s.state.travel['dungeons']['pending'])
        self.assertEqual(journal.claim(s,only=journal.reward_key('only-missing')),[])
        self.assertEqual(s.state.travel['dungeons']['pending'],pending_before)
        self.assertEqual(self.count(s,100),0)

        self.assertEqual(len(journal.claim(s,only=first)),1)
        self.assertIn(second,s.state.travel['dungeons']['pending'])
        self.assertEqual(journal.claim(s,only=first),[])
        self.assertIn(second,s.state.travel['dungeons']['pending'])
        self.assertEqual(self.count(s,100),3)

if __name__=='__main__':unittest.main()
