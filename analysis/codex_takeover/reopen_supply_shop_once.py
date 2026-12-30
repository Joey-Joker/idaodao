"""One UI-only reopen from an actual stock14 packet after current native proof.

Current old backend has already sent its one mistaken second-open response.
Reopen without another client open request; do not revoke/rearm that transition.
No attach, native calls, purchase, quota, wallet or save modification.
"""
import argparse,json,os,time,struct
from teleport_to_shangrong import HERE,ACTOR,events,snapshot

def reopen(session,*,stock_sync=False):
 state,_,_,_,hook=snapshot(session,near_vendor=True)
 proof=[e['payload']for e in events(hook)if e.get('type')=='send'and e.get('payload',{}).get('kind')=='identity_supply_ui_result'][-1]
 now=int(time.time()*1000)
 if(proof.get('ok')is not True or proof.get('scene')!=state['scene']or proof.get('actor')!=str(ACTOR)or
    proof.get('npc')!='683156460339609'or proof.get('shop_id')!=3023 or not proof['issued_at_ms']-250<=now<proof['expires_at_ms']):
  raise ValueError('fresh native supply UI proof is required')
 packets=[]
 log_events=events(HERE/'offline_sessions'/f'{session}.server.jsonl')
 for e in log_events:
  if e.get('kind')not in('response','scheduled_response')or e.get('mid')!=0x37dd:continue
  packet=bytes.fromhex(e['hex'])
  if len(packet)!=635 or packet[12]!=1 or int.from_bytes(packet[13:21],'big')!=683156460339609 or int.from_bytes(packet[21:25],'big')!=3023:continue
  ids={int.from_bytes(packet[47+i*42:51+i*42],'big')for i in range(14)}
  if {2225,3623,3654,4022}<=ids:packets.append((e['time'],packet))
 if not packets:raise ValueError('actual server stock14 packet is unavailable')
 if snapshot(session,near_vendor=True)[0]['scene']!=state['scene']:raise ValueError('live scene changed')
 captured_at,packet=packets[-1]
 if int((captured_at+28800)//86400)!=int((time.time()+28800)//86400)or any(
    e.get('kind')in('identity_escort_supply_purchased','identity_supply_purchased')and e.get('time',0)>captured_at for e in log_events):
  raise ValueError('actual stock packet predates a purchase/day rollover; never replay stale quotas')
 if stock_sync:
  from npc_protocol import response
  packet=response(0x37dd,b'\x09'+struct.pack('>ii',0,1)+packet[13:])
 control=HERE/'offline_sessions'/f'{session}.server.control.jsonl'
 with control.open('ab')as stream:
  stream.write(json.dumps(dict(action='send_native',inner_hex=packet.hex()),separators=(',',':')).encode()+b'\n')
  stream.flush();os.fsync(stream.fileno())
 return dict(session=session,shop=3023,action=9 if stock_sync else 1,actual_stocks=14,native_proof=True,submitted=True,save_write=False)

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--stock-sync',action='store_true');args=parser.parse_args()
 print(json.dumps(reopen(args.session,stock_sync=args.stock_sync),ensure_ascii=False))
