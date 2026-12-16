"""Exact source-owned packet retirement across ACK/profile/runtime queues.

Only sealed installed sister spawn/leave/BC_MOVE outboxes enter this ledger.
An ACK or lifecycle retirement consumes stale queued copies without sending.
Profile leave handoff owns one real sendall when the old removal was unsent.
Other NPCs,ordinary packets and another socket are never claimed.
"""
from dataclasses import dataclass,replace
from collections import OrderedDict
import copy

_SEAL=object();MAX_RECORDS=8192
@dataclass(frozen=True)
class Record:
 seal:object;runtime:object;service:object;connection:object;scope:tuple;token:str;packet:bytes;actor:int
 source:str;sent:bool=False;retired:bool=False

def _ledger(c,connection,*,create=False):
 rows=getattr(c,'_sister_transport_ledgers',None)
 if rows is None:
  if not create:return None
  rows={};c._sister_transport_ledgers=rows
 key=id(connection);row=rows.get(key)
 if row is not None and row[0]is not connection:raise ValueError('Original sister socket ledger identity changed')
 if row is None and create:row=(connection,OrderedDict());rows[key]=row
 return row[1]if row else None

def _put(records,record):
 records[record.packet]=record;records.move_to_end(record.packet)
 while len(records)>MAX_RECORDS:records.popitem(last=False)

def register_committed(service,proposal):
 """Called only by SisterOwner.install_after_store after its receipt exists."""
 from native_career_sister_owner import Proposal,_SEAL as OWNER_SEAL,_signature,NAMESPACE
 from native_career_sister_runtime import SisterRuntime
 runtime=getattr(service.owner.c,'sister_runtime',None)
 if runtime is None:return
 if(type(runtime)is not SisterRuntime or runtime.service is not service or runtime.connection is not service._connection
  or type(proposal)is not Proposal or proposal.seal is not OWNER_SEAL or proposal.service is not service
  or proposal.signature!=_signature(proposal)or proposal.token not in service.installed):raise ValueError('Actual installed original sister transport source required')
 c=runtime.c;records=_ledger(c,runtime.connection,create=True);row=proposal.state[NAMESPACE]
 before=(proposal.before_state or{}).get(NAMESPACE,{})
 known={r['actor']for r in(row.get('entity'),before.get('entity'),(row.get('pending')or{}).get('entity'),(before.get('pending')or{}).get('entity'))if r}
 known.update(r.actor for r in records.values()if r.service is service)
 active=[]
 for pending,source in((row.get('pending'),'lifecycle'),(row.get('follow_outbox'),'follow')):
  if not pending:continue
  token=pending['token'];active.append(token)
  for hx in pending['packets']:
   packet=bytes.fromhex(hx);opcode=int.from_bytes(packet[4:8],'big')
   if source=='lifecycle'and pending['kind']=='spawn':
    if opcode!=0x58d:raise ValueError('Original sister spawn outbox opcode changed')
    actor=pending['entity']['actor']
   else:
    actor=int.from_bytes(packet[12:20],'big')
    expected=0xf if source=='follow'and pending['kind']=='blink'else 7 if source=='follow'else 0x597
    if opcode!=expected:raise ValueError('Exact original sister move/position/leave opcode required')
   if actor not in known or actor>>48!=2:raise ValueError('Original owned sister actor required for queued packet')
   old=records.get(packet)
   if old and old.service is service and old.token==token:continue
   _put(records,Record(_SEAL,runtime,service,runtime.connection,service.scope,token,packet,actor,source))
 for packet,record in list(records.items()):
  if record.service is service and record.token not in active:records[packet]=replace(record,retired=True)

def sent(service,packet):
 c=service.owner.c;records=_ledger(c,service._connection)
 if records is None:return
 r=records.get(packet)
 if r is None:return
 if r.seal is not _SEAL or r.service is not service or r.connection is not service._connection:raise ValueError('Actual sister send registration required')
 records[packet]=replace(r,sent=True)

def retire(runtime):
 records=_ledger(runtime.c,runtime.connection)
 if records is None:return
 for packet,r in list(records.items()):
  if r.runtime is runtime:records[packet]=replace(r,retired=True)

def register_profile_release(change,packets):
 """Sealed existing-scene profile owner hands real old597 to one sender."""
 from native_career_sister_profile import Change,_SEAL as PROFILE_SEAL,_signature
 if type(change)is not Change or change.seal is not PROFILE_SEAL or change.signature!=_signature(change):raise ValueError('Sealed sister lifecycle release source required')
 s=change.service;r=change.runtime;records=_ledger(r.c,r.connection,create=True)
 row=change.before_namespace or{};pending=row.get('pending')or{}
 actors={v['actor']for v in(row.get('entity'),pending.get('entity'))if v}
 actors.update(rec.actor for rec in records.values()if rec.service is s)
 for packet in packets:
  if int.from_bytes(packet[4:8],'big')!=0x597:continue
  actor=int.from_bytes(packet[12:20],'big')
  if actor not in actors:raise ValueError('Profile release cannot claim another NPC leave')
  old=records.get(packet)
  _put(records,Record(_SEAL,r,s,r.connection,s.scope,'profile:'+change.new_profile,packet,actor,'profile-release',
   sent=bool(old and old.sent)))

def send_owned(c,connection,packet):
 """Coordinator hook BEFORE current/retired Runtime dispatch."""
 records=_ledger(c,connection)
 if records is None:return False
 r=records.get(packet)
 if r is None:return False
 if r.seal is not _SEAL or r.connection is not connection or r.packet!=packet:raise ValueError('Exact source-owned sister packet history required')
 if getattr(c,'connection',connection)is not connection:raise ValueError('Original queued sister response socket changed')
 if r.sent or r.retired:return True
 if r.source!='profile-release':return False
 from native_local_server import wire
 connection.sendall(wire(packet));records[packet]=replace(r,sent=True)
 return True
