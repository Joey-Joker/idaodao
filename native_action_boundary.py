"""Original socket owner receipts; payloads cannot supply request time."""
from collections import deque
from dataclasses import dataclass
import time
from weakref import WeakValueDictionary


_SEAL=object()


@dataclass(frozen=True)
class RequestBoundary:
    _seal:object
    source:object
    received_ns:int
    receive_sequence:int
    inner:bytes

    def __deepcopy__(self,memo):return self

    def validate_request(self,coordinator,mid,inner):
        self.source.validate(self)
        if(coordinator._request_source is not self.source or self.inner!=inner
           or int.from_bytes(self.inner[4:8],'big')!=mid):
            raise ValueError('Request boundary belongs to another owner or frame')
        return self

    def validate(self,mechanic):
        self.source.validate(self)
        if mechanic.r.c._request_source is not self.source:
            raise ValueError('Request boundary belongs to another connection')
        return self


@dataclass(frozen=True)
class PollBoundary:
    _seal:object
    source:object
    received_ns:int
    receive_sequence:int

    def __deepcopy__(self,memo):return self

    def validate(self,mechanic):
        self.source.validate(self)
        if mechanic.r.c._request_source is not self.source:
            raise ValueError('Poll boundary belongs to another connection')
        return self


class RequestSource:
    def __init__(self):
        self._sequence=0;self._issued=WeakValueDictionary();self.closed=False
        self._cast_reply=None

    def paid_replies(self,respond,*args):
        """收包和补齐位置后都先交出施放确认，按原请求继续已付款的首段。"""
        tail=deque()
        while True:
            self._cast_reply=tail
            try:packets=respond(*args)
            finally:self._cast_reply=None
            yield from packets
            if not tail:return
            boundary,respond=tail.popleft()
            self.validate(boundary)
            args=()

    def after_payment(self,boundary,callback):
        if (self._cast_reply is None or type(boundary) is not RequestBoundary
                or int.from_bytes(boundary.inner[4:8],'big')!=0x172):return False
        self._cast_reply.append((self.validate(boundary),callback))
        return True

    def awaiting_reply(self,boundary):
        return bool(self._cast_reply and any(b is boundary for b,_ in self._cast_reply))

    def frame(self,inner):
        if self.closed:raise ValueError('Request boundary source is closed')
        if type(inner)is not bytes or len(inner)<8 or int.from_bytes(inner[:4],'big')!=len(inner):
            raise ValueError('Request boundary requires one complete native frame')
        self._sequence+=1
        result=RequestBoundary(_SEAL,self,time.monotonic_ns(),self._sequence,inner)
        self._issued[result.receive_sequence]=result
        return result

    def poll(self):
        if self.closed:raise ValueError('Request boundary source is closed')
        self._sequence+=1
        result=PollBoundary(_SEAL,self,time.monotonic_ns(),self._sequence)
        self._issued[result.receive_sequence]=result
        return result

    def validate(self,boundary):
        if(self.closed or type(boundary)not in(RequestBoundary,PollBoundary)or boundary._seal is not _SEAL
           or boundary.source is not self or self._issued.get(boundary.receive_sequence)is not boundary):
            raise ValueError('Request boundary was not issued by the active socket owner')
        return boundary

    def close(self):
        self.closed=True;self._issued.clear()
