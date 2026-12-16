"""Bind each accepted loopback connection to its owned native sampler."""
from dataclasses import dataclass,field
import re,threading,uuid
from npc_terrain import TerrainBridge,route_bridge_message


@dataclass(frozen=True)
class Endpoint:
    sequence:int
    socket:str
    port:int


@dataclass(eq=False)
class Source:
    pid:int
    sender:object
    sequence:int=0
    pending:dict=field(default_factory=dict)
    active:object=None


class RoutedTerrainBridge(TerrainBridge):
    def __init__(self,routes):
        super().__init__()
        self.routes=routes;self.connection=None;self.port=None;self.source=None;self.endpoint=None

    def bind_connection(self,connection):
        return self.routes.bind_connection(self,connection)

    def close_connection(self,connection):
        return self.routes.close_connection(self,connection)


class TerrainRoutes:
    def __init__(self,server_port):
        if type(server_port)is not int or not 0<server_port<65536:raise ValueError('Native server port required')
        self.port=server_port;self.sources={};self.connections={};self.retired=set();self.closed=False
        self.challenges={}
        self.errors=[]
        # Lifecycle never holds state while entering a bridge. A bridge may call
        # its guarded sender with context_send_lock already held.
        self.lifecycle=threading.RLock();self.state=threading.RLock()

    def new_bridge(self):
        with self.lifecycle:
            if self.closed:raise RuntimeError('Native terrain routes closed')
            return RoutedTerrainBridge(self)

    def register_source(self,token,pid,sender):
        with self.lifecycle,self.state:
            if self.closed:raise RuntimeError('Native terrain routes closed')
            if token in self.sources or token in self.retired:raise ValueError('Native source token already used')
            if type(pid)is not int or pid<=0 or not callable(sender):raise ValueError('Owned native source required')
            self.sources[token]=Source(pid,sender)

    def bind_connection(self,bridge,connection):
        with self.lifecycle:
            if self.closed:raise RuntimeError('Native terrain routes closed')
            if bridge.connection is connection:return True
            if bridge.connection is not None:raise ValueError('Terrain bridge already owns a connection')
            peer=connection.getpeername();local=connection.getsockname()
            if peer[0]!='127.0.0.1' or local!=('127.0.0.1',self.port):
                raise ValueError('Terrain binding requires the accepted native loopback socket')
            with self.state:
                if peer[1]in self.connections:raise ValueError('Native endpoint already bound')
                bridge.connection=connection;bridge.port=peer[1];self.connections[peer[1]]=bridge
            self._match()
            return True

    def _endpoint(self,source,payload):
        if (type(payload.get('pid'))is not int or payload['pid']!=source.pid
            or payload.get('host')!='127.0.0.1'
            or type(payload.get('server_port'))is not int or payload['server_port']!=self.port
            or type(payload.get('port'))is not int or not 0<payload['port']<65536
            or type(payload.get('sequence'))is not int or not 0<payload['sequence']<2**53
            or type(payload.get('socket'))is not str or not re.fullmatch(r'0x[0-9a-fA-F]+',payload['socket'])):
            return None
        return Endpoint(payload['sequence'],payload['socket'],payload['port'])

    def receive(self,token,message):
        # token is supplied by the owned Python script callback, never by a
        # client packet or a field in the native payload.
        with self.lifecycle:
            source=self.sources.get(token)
            if source is None or type(message)is not dict or message.get('type')!='send':return False
            payload=message.get('payload')
            if type(payload)is not dict:return False
            kind=payload.get('kind')
            if kind in('native_connection_confirmed','native_connection_rejected'):
                nonce=payload.get('nonce')
                if type(nonce)is not str:return False
                challenge=self.challenges.get(nonce)
                if challenge is None:return False
                expected,endpoint,bridge=challenge
                if source is not expected or self._endpoint(source,payload)!=endpoint:return False
                del self.challenges[nonce]
                if (source.pending.get(endpoint.sequence)!=endpoint
                    or self.connections.get(endpoint.port)is not bridge or bridge.source is not None):return False
                if kind=='native_connection_rejected':
                    del source.pending[endpoint.sequence]
                    return True
                if source.active is not None:return False
                with self.state:
                    del source.pending[endpoint.sequence]
                    source.active=bridge;bridge.source=source;bridge.endpoint=endpoint
                self.challenges={k:v for k,v in self.challenges.items()if v[2]is not bridge}
                bridge.bind(lambda packet,s=source,b=bridge:self._send(s,b,packet))
                return True
            if kind in('native_connection_endpoint','native_connection_closed'):
                endpoint=self._endpoint(source,payload)
                if endpoint is None:return False
                if kind=='native_connection_endpoint':
                    if endpoint.sequence<=source.sequence:return False
                    source.sequence=endpoint.sequence
                    # A socket handle can be reused only with a new sequence.
                    source.pending={k:v for k,v in source.pending.items()if v.socket!=endpoint.socket}
                    self.challenges={k:v for k,v in self.challenges.items()
                                     if v[0]is not source or v[1].socket!=endpoint.socket}
                    source.pending[endpoint.sequence]=endpoint
                    self._match()
                    return True
                if source.pending.get(endpoint.sequence)==endpoint:
                    del source.pending[endpoint.sequence]
                    self.challenges={k:v for k,v in self.challenges.items()if v[:2]!=(source,endpoint)}
                    return True
                active=source.active
                if active is None or active.endpoint!=endpoint:return False
                self._release(active,notify=True)
                self._match()
                return True
            active=source.active
            if active is None:return False
            if kind=='npc_player_sample':
                status=payload.get('native_status')
                vip=status.get('vip')if type(status)is dict else None
                if type(vip)is dict and vip.get('known')is True:
                    endpoint=vip.get('endpoint')
                    if type(endpoint)is not dict or self._endpoint(source,endpoint)!=active.endpoint:return False
            return route_bridge_message(active,message)

    def _send(self,source,bridge,packet):
        with self.state:
            if source.active is not bridge or bridge.source is not source:
                raise RuntimeError('Native terrain connection no longer owns this sampler')
            source.sender(packet)

    def _match(self):
        for source in self.sources.values():
            if source.active is not None:continue
            for endpoint in tuple(source.pending.values()):
                bridge=self.connections.get(endpoint.port)
                if bridge is None or bridge.source is not None:continue
                if any(v==(source,endpoint,bridge)for v in self.challenges.values()):continue
                nonce=uuid.uuid4().hex;self.challenges[nonce]=(source,endpoint,bridge)
                source.sender({'type':'native_connection_probe','payload':dict(nonce=nonce,
                    sequence=endpoint.sequence,socket=endpoint.socket,pid=source.pid,host='127.0.0.1',
                    port=endpoint.port,server_port=self.port)})

    def _release(self,bridge,*,notify):
        with self.state:
            source=bridge.source
            if source is not None:
                source.active=None;bridge.source=None;bridge.endpoint=None
            if bridge.connection is not None:
                port=bridge.port
                if self.connections.get(port)is bridge:del self.connections[port]
            self.challenges={k:v for k,v in self.challenges.items()if v[2]is not bridge}
        # Invalidating the route precedes bridge teardown: a previously saved
        # sender cannot post a late old-scene command to the next connection.
        bridge.bind(None);bridge.deactivate()
        if notify and source is not None:
            try:
                source.sender({'type':'npc_scene_context','payload':None})
                source.sender({'type':'instance_ui_context','payload':None})
            except Exception as error:
                # A detached Frida transport cannot prevent socket-owner cleanup.
                self.errors.append(dict(pid=source.pid,operation='revoke_native_context',error=repr(error)))

    def close_connection(self,bridge,connection):
        with self.lifecycle:
            if bridge.connection is None:return False
            if bridge.connection is not connection:raise ValueError('Foreign native terrain socket')
            try:self._release(bridge,notify=True)
            finally:
                bridge.connection=None;bridge.port=None
                self._match()
            return True

    def unregister_source(self,token):
        with self.lifecycle:
            source=self.sources.get(token)
            if source is None:return False
            if source.active is not None:self._release(source.active,notify=False)
            self.challenges={k:v for k,v in self.challenges.items()if v[0]is not source}
            with self.state:
                del self.sources[token];self.retired.add(token)
            return True

    def close(self):
        with self.lifecycle:
            for token in tuple(self.sources):self.unregister_source(token)
            for bridge in tuple(self.connections.values()):self._release(bridge,notify=False)
            self.closed=True
