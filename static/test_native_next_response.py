"""委托仅继续剩余handler，fallback仍按原cursor与装饰顺序执行。"""
from pathlib import Path
import struct,sys,unittest
HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
from native_local_server import ReplaySession

CANDIDATE=HERE/'player_speed_candidate.dat'
MID=0x710011
REQUEST=struct.pack('>II',8,MID)


def packet(value):return struct.pack('>III',12,MID,value)


class NextResponseTests(unittest.TestCase):
    def test_remaining_handler_precedes_fallback_without_reentering_delegator(self):
        trace=[]
        class Delegator:
            def bind_next_response(self,callback):self.next_response=callback
            def handle_request(self,mid,inner):
                trace.append('delegator');return self.next_response(inner)
        class Remaining:
            def handle_request(self,mid,inner):trace.append('remaining');return [packet(1)]
        session=ReplaySession(CANDIDATE,[Delegator(),Remaining()])
        session.groups[MID&0xffff]=[[(MID,0,packet(2))]]
        self.assertEqual(session.respond(REQUEST),[packet(1)])
        self.assertEqual(trace,['delegator','remaining'])
        self.assertEqual(session.cursors[MID&0xffff],0)

    def test_multiple_delegates_reach_each_fallback_batch_exactly_once(self):
        trace=[]
        class Delegator:
            def __init__(self,name):self.name=name
            def bind_next_response(self,callback):self.next_response=callback
            def handle_request(self,mid,inner):
                trace.append(self.name);return self.next_response(inner)
            def decorate_replies(self,mid,packets):trace.append('decorate '+self.name);return packets
        session=ReplaySession(CANDIDATE,[Delegator('first'),Delegator('second')])
        session.groups[MID&0xffff]=[[(MID,0,packet(1))],[(MID,0,packet(2))]]
        self.assertEqual(session.respond(REQUEST),[packet(1)])
        self.assertEqual(session.cursors[MID&0xffff],1)
        self.assertEqual(trace,['first','second','decorate first','decorate second'])
        trace.clear()
        self.assertEqual(session.respond(REQUEST),[packet(2)])
        self.assertEqual(session.cursors[MID&0xffff],2)
        self.assertEqual(trace,['first','second','decorate first','decorate second'])
        self.assertEqual(session.respond(REQUEST),[])
        self.assertEqual(session.cursors[MID&0xffff],2)

    def test_empty_remaining_handler_response_does_not_consume_fallback(self):
        class Delegator:
            def bind_next_response(self,callback):self.next_response=callback
            def handle_request(self,mid,inner):return self.next_response(inner)
        class Remaining:
            def handle_request(self,mid,inner):return []
        session=ReplaySession(CANDIDATE,[Delegator(),Remaining()])
        session.groups[MID&0xffff]=[[(MID,0,packet(1))]]
        self.assertEqual(session.respond(REQUEST),[])
        self.assertEqual(session.cursors[MID&0xffff],0)


if __name__=='__main__':unittest.main()
