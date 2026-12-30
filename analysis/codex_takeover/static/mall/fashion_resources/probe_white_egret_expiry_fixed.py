from pathlib import Path
import sys,copy,json,hashlib,inspect
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_private_scene as t
import fashion_private_scene as room
from native_entry_skills import EntrySkills
from native_career_speed_owner import KEY,decode
from native_career_tick_owner import can_poll
f=t.PrivateFashionTests('runTest');facts={}
try:
 f.start();f.learn(2020036,56);f.enter();f.cast(20200948);f.drain();e=f.e
 row=e.state['buffs'][str(f.owner)]['401060'];f.now=row['until']+.01;f.sample()
 before=copy.deepcopy(e.state);disk=f.store.path.read_bytes();source=list(f.c.roles.scene_packets)
 missing=[p for p in source if not(len(p)==32 and p[4:8]==b'\0\0\r\xa3'and p[22]==11)]
 events=[]
 with patch.object(f.c.roles,'scene_packets',missing),patch.object(e,'emit',side_effect=lambda *a,**k:events.append((a,k))):
  out=f.c.accepted_combat(f.c.active[0].poll_replies())
 assert e.state==before and f.store.path.read_bytes()==disk
 assert not any(p[4:8]in(b'\0\0\x01b',b'\0\0\x10\xcf',b'\0\0\r\xa3')for p in out)
 assert any(a and a[0]=='fashion_private_expiry_deferred'for a,k in events)
 facts['actual_Roles_baseline_missing']={'full_state_retained':True,'no_expiry_packets':True,'events':events,'disk_unchanged':True}
 f.sample();out=f.c.accepted_combat(f.c.active[0].poll_replies())
 speeds=[decode(p)for p in out if len(p)==32 and p[4:8]==b'\0\0\r\xa3'and p[22]==11]
 assert [(x['walk'],x['back'])for x in speeds]==[(500,300)]
 assert '401060'not in e.state['buffs'].get(str(f.owner),{}) and not e.handles(20200949)
 assert sum(p[4:8]==b'\0\0\x01b'for p in out)==1
 assert f.store.path.read_bytes()==disk and can_poll(e)is False and f.c.dungeon.active()is False
 facts['same_scope_baseline_returned']={'single_DA3':speeds,'native_removal_count':1,'temporary_removed':True,'source_removed':True,'disk_unchanged':True,'career_tick_still_disabled':True}
 out=f.c.accepted_combat(f.c.active[0].poll_replies());assert not any(p[4:8]==b'\0\0\r\xa3'for p in out)
 facts['next_poll']={'no_duplicate_speed':True}
 facts['verdict']='Fixed FRIEND finite cosmetic expiry succeeds atomically; actual unavailable Roles baseline preserves original full state and same-scope retry restores once. No combat tick/target registry widening observed.'
finally:
 f.doCleanups();facts.update(schema='white-egret-cosmetic-expiry-fixed-independent-review-v1',temporary_fixture_only=True,no_live_process_read=True,native_calls=False,production_edits=False,source_functions={'expiry':inspect.getsource(room.expiry),'EntrySkills.poll':inspect.getsource(EntrySkills.poll)},sources={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest()for p in(CORE/'fashion_private_scene.py',CORE/'native_entry_skills.py',CORE/'native_career_speed_owner.py',CORE/'native_career_tick_owner.py',CORE/'static/learning/test_fashion_private_scene.py',Path(__file__))})
 out=HERE/'white_egret_cosmetic_expiry_fixed_review_20261112.json';out.write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:v for k,v in facts.items()if k not in('sources','source_functions')},ensure_ascii=False,indent=2));print('SHA256',hashlib.sha256(out.read_bytes()).hexdigest())
