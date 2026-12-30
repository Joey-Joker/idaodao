"""Bounded pure reader for this client's original receive dispatch state.

No process APIs, writes, target calls, or hooks. ``rd(address, size)`` must return
exactly ``size`` bytes. ``base`` is the module load base, not the preferred VA.
Sources: NetSystem ctor1D4DC80/global store1C9AE0C; socket ctor38E1340;
receive38E3AB0/38E3E20; registration38E4140; tree find7CA450/comparator7F5260.
All source VAs below use preferred ImageBase400000. Output contains pointers,
message IDs, and the explicitly requested16 code bytes; never heap payloads.
"""
import struct

PREFERRED_BASE = 0x400000
OPCODES = (0x3FD, 0x1343, 0xD49, 0x15F)
MAX_NODES = 64
MAX_READS = 1400


class SocketStateError(ValueError):
    pass


def read_socket_state(rd, base):
    """Return a JSON-serializable snapshot; fail closed on identity guards.

    Individual optional structures report errors with ``complete=False``;
    membership is then unknown (None), never an implied unblocked result.
    A caller doing RPM must independently check ownership and before/after
    scene identity. This helper does not establish a coherent live snapshot.
    """
    if type(base) is not int or base < 0x10000 or base > 0x7FFFFFFFFFFF:
        raise SocketStateError('invalid module base')
    count = 0

    def address(va):
        return base + va - PREFERRED_BASE

    def pointer(p, label='pointer'):
        if type(p) is not int or p < 0x10000 or p > 0x7FFFFFFFFFFF or p & 7:
            raise SocketStateError('invalid ' + label)
        return p

    def read(p, n):
        nonlocal count
        count += 1
        if count > MAX_READS:
            raise SocketStateError('read budget exceeded')
        if not 1 <= n <= 32 or not 0x10000 <= p <= 0x7FFFFFFFFFFF - n:
            raise SocketStateError('invalid read range')
        data = rd(p, n)
        if not isinstance(data, (bytes, bytearray)) or len(data) != n:
            raise SocketStateError('short read at ' + hex(p))
        return bytes(data)

    def q(p):
        return struct.unpack('<Q', read(p, 8))[0]

    def u(p):
        return struct.unpack('<I', read(p, 4))[0]

    def guard(p, expected, label):
        actual = q(p)
        if actual != address(expected):
            raise SocketStateError(label + ' vtable mismatch at ' + hex(p))

    def error(exc):
        return type(exc).__name__ + ': ' + str(exc)

    def blocked(s):
        t = s + 0xF0
        out = {'header': hex(t), 'complete': False, 'nodes': [],
               'contains': {hex(mid): None for mid in OPCODES}}
        try:
            root = q(t + 0x10)
            out['root'] = hex(root)
            seen, keys = set(), set()
            # Original comparator is signed int less-than. Native node+8 is
            # LEFT, node+0 RIGHT (the reverse of a common layout assumption).
            pending = [(root, None, None)] if root else []
            while pending:
                if len(seen) >= MAX_NODES:
                    raise SocketStateError('tree node limit')
                p, low, high = pending.pop()
                pointer(p, 'tree node')
                if p == t or p in seen:
                    raise SocketStateError('tree cycle or header as child')
                seen.add(p)
                right, left, parent = struct.unpack('<QQQ', read(p, 24))
                key = struct.unpack('<i', read(p + 0x20, 4))[0]
                out['nodes'].append({'node': hex(p), 'key': key})
                if (low is not None and key <= low) or (high is not None and key >= high):
                    raise SocketStateError('tree key ordering')
                keys.add(key)
                if right:
                    pending.append((right, key, high))
                if left:
                    pending.append((left, low, key))
            out['complete'] = True
            out['contains'] = {hex(mid): mid in keys for mid in OPCODES}
        except Exception as exc:
            out['error'] = error(exc)
        return out

    def callback(s, mid, buckets, size, sentinel):
        out = {'opcode': hex(mid), 'complete': False, 'found': None, 'visited': 0}
        try:
            p = q(buckets + 8 * (mid % size))
            seen = set()
            while p and p != sentinel:
                if len(seen) >= MAX_NODES:
                    raise SocketStateError('callback chain node limit')
                pointer(p, 'callback node')
                if p in seen:
                    raise SocketStateError('callback chain cycle')
                seen.add(p)
                out['visited'] = len(seen)
                key = u(p)
                target, next_node = struct.unpack('<QQ', read(p + 8, 16))
                if key == mid:
                    # Function addresses need not be8-byte aligned.
                    if not 0x10000 <= target <= 0x7FFFFFFFFFFF - 16:
                        raise SocketStateError('invalid registered callback')
                    out.update(complete=True, found=True, node=hex(p),
                               callback=hex(target), code16=read(target, 16).hex())
                    return out
                p = next_node
            out.update(complete=True, found=False)
        except Exception as exc:
            out['error'] = error(exc)
        return out

    def socket(s, label):
        pointer(s, label)
        guard(s, 0x57AEE30, label)
        guard(s + 8, 0x57AEE20, label + ' secondary')
        out = {'address': hex(s), 'guards': True}
        try:
            f = q(s + 0xB8)
            item = {'address': hex(f), 'present': bool(f)}
            if f:
                pointer(f, 'filter')
                vt = pointer(q(f), 'filter vtable')
                target = q(vt + 0x18)
                item.update(vtable=hex(vt), callback=hex(target),
                            code16=read(target, 16).hex())
            out['filter'] = item
        except Exception as exc:
            out['filter'] = {'error': error(exc)}
        out['blocked'] = blocked(s)
        try:
            buckets, size = q(s + 0x60), u(s + 0x68)
            pointer(buckets, 'callback buckets')
            if not 1 <= size <= 0x100000:
                raise SocketStateError('callback bucket count out of bounds')
            sentinel = q(buckets + 8 * size)
            out['callback_table'] = {'buckets': hex(buckets), 'bucket_count': size,
                                     'sentinel': hex(sentinel)}
            out['callbacks'] = {hex(mid): callback(s, mid, buckets, size, sentinel)
                                for mid in OPCODES}
        except Exception as exc:
            out['callback_table'] = {'error': error(exc)}
        return out

    n = pointer(q(address(0x67EFA28)), 'NetSystem')
    guard(n, 0x54EC188, 'NetSystem')
    guard(n + 8, 0x54EC1E0, 'NetSystem secondary')
    result = {'read_only': True, 'module_base': hex(base), 'net_system': hex(n),
              'guards': True, 'limit_per_structure': MAX_NODES,
              'main': socket(n + 0x50, 'main'),
              'second': socket(n + 0x168, 'second')}
    result['read_count'] = count
    return result
