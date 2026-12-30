"""Pure bounded receive-pump snapshot. No process/OS APIs or target execution.

Use rd(absolute_address,nbytes)->bytes; base is module load base.
Confirmed original VAs:1D5FC30/38E2270 tick;38E2060 incoming queue;
3D347B0 recv worker;3D353B0 RawSocketDriver read;38E7DA0/38E7F40 raw pump.
Requires the reviewed startup1MiB inline repair. Only structural fields,
counts, pointers, code guards and first8B packet framing/opcode are read.
No character/chat/item payload is read or returned. Snapshot may race the
native worker; independently capture ownership and before/after identity.
"""
import math
import struct
if __package__:
    from .socket_receive_state import SocketStateError
else:
    from socket_receive_state import SocketStateError

IMAGE_BASE = 0x400000
LIMIT = 8
MAX_READS = 400
PATCH_GUARDS = {
    0x38E7CFA: '898104002000',
    0x38E7D00: 'c78108002000ffffffff',
    0x38E7D76: '48898320002000',
    0x38E7E3F: '899304002000',
    0x38E7EC2: '488bbb30002000',
    0x3D351DE: 'ba48002000',
}


def read_socket_queue_state(rd, base, *, expected_raw=None):
    """Read main/second original queue state; never pump or alter a queue.

    expected_raw optionally binds the recorded startup RawSocket constructor
    marker to main's current RawSocket. Identity/repair guard failures raise;
    optional structure failures are reported without following their payload.
    """
    if type(base) is not int or not 0x10000 <= base <= 0x7FFFFFFFFFFF:
        raise SocketStateError('invalid module base')
    reads = 0

    def at(va):
        return base + va - IMAGE_BASE

    def read(p, n):
        nonlocal reads
        reads += 1
        if reads > MAX_READS or not 1 <= n <= 32:
            raise SocketStateError('read budget or size')
        if type(p) is not int or not 0x10000 <= p <= 0x7FFFFFFFFFFF - n:
            raise SocketStateError('invalid read range')
        b = rd(p, n)
        if not isinstance(b, (bytes, bytearray)) or len(b) != n:
            raise SocketStateError('short read at ' + hex(p))
        return bytes(b)

    def pointer(p):
        if not 0x10000 <= p <= 0x7FFFFFFFFFFF or p & 7:
            raise SocketStateError('invalid structure pointer')
        return p

    def q(p):
        return struct.unpack('<Q', read(p, 8))[0]

    def u(p):
        return struct.unpack('<I', read(p, 4))[0]

    def i(p):
        return struct.unpack('<i', read(p, 4))[0]

    def f(p):
        value = struct.unpack('<f', read(p, 4))[0]
        return value if math.isfinite(value) else None

    def flag(p):
        return read(p, 1)[0]

    def guard(p, va):
        if q(p) != at(va):
            raise SocketStateError('vtable mismatch at ' + hex(p))

    def optional(fn, *args):
        try:
            return fn(*args)
        except Exception as exc:
            return {'complete': False, 'error': type(exc).__name__ + ': ' + str(exc)}

    def packet(p, length):
        out = {'address': hex(p), 'length': length}
        if not 8 <= length <= 0x400000:
            out['framing_read'] = False
            return out
        pointer(p)
        frame_length, opcode = struct.unpack('>II', read(p, 8))
        out.update(framing_read=True, frame_length=frame_length, opcode=hex(opcode))
        return out

    def queue(p):
        pointer(p)
        begin, end, capacity = struct.unpack('<QQQ', read(p, 24))
        out = {'address': hex(p), 'begin': hex(begin), 'end': hex(end),
               'capacity_end': hex(capacity)}
        if begin == end == capacity == 0:
            return dict(out, complete=True, count=0, entries=[])
        pointer(begin)
        if not begin <= end <= capacity or (end - begin) % 32 or capacity - begin > 0x4000000:
            raise SocketStateError('queue range or alignment')
        count = (end - begin) // 32
        entries = []
        for index in range(min(count, LIMIT)):
            p = begin + index * 32
            length = i(p + 4)
            entries.append(optional(packet, q(p + 8), length))
        return dict(out, complete=True, count=count, sampled=min(count, LIMIT), entries=entries)

    def worker(t, s):
        pointer(t)
        owner = q(t + 0x20)
        if owner != s:
            raise SocketStateError('recv worker owner mismatch')
        return {'complete': True, 'address': hex(t), 'owner': hex(owner),
                'running_state': i(t + 8), 'thread_handle': hex(q(t + 0x10)),
                'thread_id': u(t + 0x18)}

    def raw(r, driver):
        pointer(r)
        accumulated, expected = u(r + 0x200004), i(r + 0x200008)
        out = {'complete': True, 'address': hex(r), 'socket_fd': i(r),
               'accumulated_frame_bytes': accumulated, 'expected_frame_bytes': expected,
               'partial_range_valid': accumulated <= 0x100000 and -1 <= expected <= 0x100000,
               'capacity': 0x100000}
        begin, end, capacity = struct.unpack('<QQQ', read(r + 0x200030, 24))
        if begin == end == capacity == 0:
            out['callback_vector'] = {'complete': True, 'count': 0, 'contains_driver': False}
        else:
            pointer(begin)
            if not begin <= end <= capacity or (end - begin) % 8 or capacity - begin > 0x10000:
                raise SocketStateError('raw callback vector range')
            count = (end - begin) // 8
            pointers = [q(begin + 8 * index) for index in range(min(count, LIMIT))]
            out['callback_vector'] = {'complete': count <= LIMIT, 'count': count,
                                      'pointers': list(map(hex, pointers)),
                                      'contains_driver': driver + 0x40 in pointers if count <= LIMIT else None}
        out['decoder'] = hex(q(r + 0x200020))
        out['encoder'] = hex(q(r + 0x200028))
        return out

    def driver(d, expected):
        pointer(d)
        guard(d, 0x5828080)
        guard(d + 0x40, 0x5828100)
        r = q(d + 0x48)
        if expected is not None and r != expected:
            raise SocketStateError('main raw constructor marker mismatch')
        map_ptr, map_size, head, pending = struct.unpack('<QQQQ', read(d + 0x58, 32))
        out = {'complete': True, 'address': hex(d), 'guards': True,
               'raw': optional(raw, r, d) if r else {'address': '0x0', 'present': False},
               'deque_map': hex(map_ptr), 'deque_map_size': map_size,
               'deque_head': head, 'deque_pending': pending, 'entries': []}
        if pending:
            pointer(map_ptr)
            if not 1 <= map_size <= 0x100000 or map_size & (map_size - 1) or pending > map_size:
                raise SocketStateError('raw driver deque size')
            for offset in range(min(pending, LIMIT)):
                item = pointer(q(map_ptr + 8 * ((head + offset) & (map_size - 1))))
                out['entries'].append(optional(packet, q(item + 0x10), i(item + 8)))
        return out

    def socket(s, expected):
        guard(s, 0x57AEE30)
        guard(s + 8, 0x57AEE20)
        out = {'address': hex(s), 'guards': True,
               'connection_state': i(s + 0x40), 'pending_connection_event': i(s + 0xA0),
               'skip_pump_flag': flag(s + 0x90), 'delay_mode_flag': flag(s + 0xE5),
               'tick_timer': f(s + 0xE0), 'received_bytes_u32': u(s + 0x80),
               'received_packets_u32': u(s + 0x84), 'last_dispatch_opcode': hex(u(s + 0xE8)),
               'backpressure_wait_flag': flag(s + 0xC8)}
        out['queues'] = {hex(offset): optional(queue, q(s + offset)) for offset in (0x10, 0x18, 0x20, 0x28)}
        delayed = q(s + 0x30)
        out['delayed_list'] = {'address': hex(delayed), 'count': u(delayed + 0x10)} if delayed else {'address': '0x0'}
        t = q(s + 0x48)
        out['worker'] = optional(worker, t, s) if t else {'present': False}
        d = q(s + 0x38)
        out['driver'] = optional(driver, d, expected) if d else {'present': False}
        return out

    for va, code in PATCH_GUARDS.items():
        if read(at(va), len(bytes.fromhex(code))).hex() != code:
            raise SocketStateError('startup raw repair guard mismatch at ' + hex(va))
    n = pointer(q(at(0x67EFA28)))
    guard(n, 0x54EC188)
    guard(n + 8, 0x54EC1E0)
    result = {'read_only': True, 'net_system': hex(n), 'guards': True,
              'raw_layout': 'reviewed startup1MiB', 'net_tick_elapsed': f(n + 0x330),
              'main': socket(n + 0x50, expected_raw), 'second': socket(n + 0x168, None)}
    result['read_count'] = reads
    return result
