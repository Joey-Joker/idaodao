"""Kernel-level loopback-only network isolation via Windows Filtering Platform (WFP).

Uses a dynamic WFP session (FWPM_SESSION_FLAG_DYNAMIC) on the Base Filtering Engine
(BFE) so isolation works even when Windows Firewall profiles (Domain/Private/Public)
are disabled or managed by third-party security software. Never mutates global Windows
Firewall profiles, and the Windows kernel automatically deletes every filter the moment
the session handle closes or the owning process exits/crashes.
"""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import time
import uuid

RPC_C_AUTHN_WINNT = 10
FWPM_SESSION_FLAG_DYNAMIC = 0x00000001

# FWP_DATA_TYPE (fwptypes.h)
FWP_EMPTY = 0
FWP_UINT8 = 1
FWP_UINT16 = 2
FWP_UINT32 = 3
FWP_UINT64 = 4
FWP_BYTE_BLOB_TYPE = 12
FWP_V4_ADDR_MASK = 0x100
FWP_V6_ADDR_MASK = 0x101

# FWP_MATCH_TYPE (fwptypes.h)
FWP_MATCH_EQUAL = 0
FWP_MATCH_NOT_EQUAL = 10

# FWP_ACTION_TYPE (fwptypes.h)
FWP_ACTION_FLAG_TERMINATING = 0x00001000
FWP_ACTION_BLOCK = 0x00000001 | FWP_ACTION_FLAG_TERMINATING

# Standard WFP layer & condition GUIDs (verified live against fwpuclnt.dll)
FWPM_LAYER_ALE_AUTH_CONNECT_V4 = 'c38d57d1-05a7-4c33-904f-7fbceee60e82'
FWPM_LAYER_ALE_AUTH_CONNECT_V6 = '4a72393b-319f-44bc-84c3-ba54dcb3b6b4'
FWPM_LAYER_ALE_AUTH_RECV_ACCEPT_V4 = 'e1cd9fe7-f4b5-4273-96c0-592e487b8650'
FWPM_LAYER_ALE_AUTH_RECV_ACCEPT_V6 = 'a3b42c97-9f04-4672-b87e-cee9c483257f'

FWPM_CONDITION_ALE_APP_ID = 'd78e1e87-8644-4ea5-9437-d809ecefc971'
FWPM_CONDITION_IP_REMOTE_ADDRESS = 'b235ae9a-1d64-49b8-a44c-5ff3d9095045'

# Error codes commonly returned by fwpuclnt.dll
ERROR_SUCCESS = 0
FWP_E_CALLOUT_NOT_FOUND = 0x80320001
FWP_E_TIMEOUT = 0x80320012
ERROR_ACCESS_DENIED = 5
EPT_S_NOT_REGISTERED = 1753


class GUID(c.Structure):
    _fields_ = [
        ('Data1', w.ULONG),
        ('Data2', w.USHORT),
        ('Data3', w.USHORT),
        ('Data4', c.c_ubyte * 8),
    ]

    @classmethod
    def from_uuid(cls, value: uuid.UUID | str) -> 'GUID':
        u = value if isinstance(value, uuid.UUID) else uuid.UUID(value)
        return cls.from_buffer_copy(u.bytes_le)


class FWPM_DISPLAY_DATA0(c.Structure):
    _fields_ = [
        ('name', w.LPWSTR),
        ('description', w.LPWSTR),
    ]


class FWP_BYTE_BLOB(c.Structure):
    _fields_ = [
        ('size', c.c_uint32),
        ('data', c.POINTER(c.c_uint8)),
    ]


class FWPM_SESSION0(c.Structure):
    _fields_ = [
        ('sessionKey', GUID),
        ('displayData', FWPM_DISPLAY_DATA0),
        ('flags', c.c_uint32),
        ('txnWaitTimeoutInMSec', c.c_uint32),
        ('processId', w.DWORD),
        ('sid', c.c_void_p),
        ('username', w.LPWSTR),
        ('kernelMode', w.BOOL),
    ]


class FWPM_SUBLAYER0(c.Structure):
    _fields_ = [
        ('subLayerKey', GUID),
        ('displayData', FWPM_DISPLAY_DATA0),
        ('flags', c.c_uint16),
        ('providerKey', c.POINTER(GUID)),
        ('providerData', FWP_BYTE_BLOB),
        ('weight', c.c_uint16),
    ]


class FWP_V4_ADDR_AND_MASK(c.Structure):
    _fields_ = [
        ('addr', c.c_uint32),
        ('mask', c.c_uint32),
    ]


class FWP_V6_ADDR_AND_MASK(c.Structure):
    _fields_ = [
        ('addr', c.c_uint8 * 16),
        ('prefixLength', c.c_uint8),
    ]


class _FWP_VALUE_UNION(c.Union):
    _fields_ = [
        ('uint8', c.c_uint8),
        ('uint16', c.c_uint16),
        ('uint32', c.c_uint32),
        ('uint64', c.POINTER(c.c_uint64)),
        ('byteBlob', c.POINTER(FWP_BYTE_BLOB)),
        ('v4AddrMask', c.POINTER(FWP_V4_ADDR_AND_MASK)),
        ('v6AddrMask', c.POINTER(FWP_V6_ADDR_AND_MASK)),
        ('ptr', c.c_void_p),
    ]


class FWP_VALUE0(c.Structure):
    _fields_ = [
        ('type', c.c_uint32),
        ('u', _FWP_VALUE_UNION),
    ]


class FWPM_FILTER_CONDITION0(c.Structure):
    _fields_ = [
        ('fieldKey', GUID),
        ('matchType', c.c_uint32),
        ('conditionValue', FWP_VALUE0),
    ]


class FWPM_ACTION0(c.Structure):
    _fields_ = [
        ('type', c.c_uint32),
        ('calloutKey', GUID),
    ]


class _FWPM_CONTEXT_UNION(c.Union):
    _fields_ = [
        ('rawContext', c.c_uint64),
        ('providerContextKey', GUID),
    ]


class FWPM_FILTER0(c.Structure):
    _fields_ = [
        ('filterKey', GUID),
        ('displayData', FWPM_DISPLAY_DATA0),
        ('flags', c.c_uint32),
        ('providerKey', c.POINTER(GUID)),
        ('providerData', FWP_BYTE_BLOB),
        ('layerKey', GUID),
        ('subLayerKey', GUID),
        ('weight', FWP_VALUE0),
        ('numFilterConditions', c.c_uint32),
        ('filterCondition', c.POINTER(FWPM_FILTER_CONDITION0)),
        ('action', FWPM_ACTION0),
        ('ctx', _FWPM_CONTEXT_UNION),
        ('reserved', c.POINTER(GUID)),
        ('filterId', c.c_uint64),
        ('effectiveWeight', FWP_VALUE0),
    ]


class WfpError(RuntimeError):
    def __init__(self, op: str, code: int, detail: str = ''):
        self.op = op
        self.code = int(code) & 0xFFFFFFFF
        suffix = f' ({detail})' if detail else ''
        super().__init__(f'WFP {op} failed with 0x{self.code:08x}{suffix}')


def _load_fwpuclnt():
    dll = c.WinDLL('fwpuclnt.dll')

    dll.FwpmEngineOpen0.argtypes = [
        w.LPCWSTR, c.c_uint32, c.c_void_p, c.POINTER(FWPM_SESSION0), c.POINTER(w.HANDLE)
    ]
    dll.FwpmEngineOpen0.restype = w.DWORD

    dll.FwpmEngineClose0.argtypes = [w.HANDLE]
    dll.FwpmEngineClose0.restype = w.DWORD

    dll.FwpmTransactionBegin0.argtypes = [w.HANDLE, c.c_uint32]
    dll.FwpmTransactionBegin0.restype = w.DWORD

    dll.FwpmTransactionCommit0.argtypes = [w.HANDLE]
    dll.FwpmTransactionCommit0.restype = w.DWORD

    dll.FwpmTransactionAbort0.argtypes = [w.HANDLE]
    dll.FwpmTransactionAbort0.restype = w.DWORD

    dll.FwpmSubLayerAdd0.argtypes = [w.HANDLE, c.POINTER(FWPM_SUBLAYER0), c.c_void_p]
    dll.FwpmSubLayerAdd0.restype = w.DWORD

    dll.FwpmFilterAdd0.argtypes = [
        w.HANDLE, c.POINTER(FWPM_FILTER0), c.c_void_p, c.POINTER(c.c_uint64)
    ]
    dll.FwpmFilterAdd0.restype = w.DWORD

    dll.FwpmGetAppIdFromFileName0.argtypes = [w.LPCWSTR, c.POINTER(c.POINTER(FWP_BYTE_BLOB))]
    dll.FwpmGetAppIdFromFileName0.restype = w.DWORD

    dll.FwpmFreeMemory0.argtypes = [c.POINTER(c.c_void_p)]
    dll.FwpmFreeMemory0.restype = None

    return dll


def _check(op: str, code: int, detail: str = '') -> None:
    if code != ERROR_SUCCESS:
        raise WfpError(op, code, detail)


def probe_wfp_available() -> tuple[bool, str]:
    """Read-only probe checking whether BFE / WFP engine can be opened."""
    try:
        dll = _load_fwpuclnt()
        engine = w.HANDLE()
        rc = dll.FwpmEngineOpen0(None, RPC_C_AUTHN_WINNT, None, None, c.byref(engine))
        if rc != ERROR_SUCCESS:
            return False, f'0x{rc:08x}'
        dll.FwpmEngineClose0(engine)
        return True, 'ok'
    except Exception as exc:
        return False, str(exc)


class WfpIsolationSession:
    """Blocks all non-loopback IPv4/IPv6 inbound/outbound traffic for given EXEs.

    Uses a dynamic WFP session so all rules vanish automatically on close or crash.
    """

    def __init__(
        self,
        programs: list[str],
        session_name: str = 'Tianya-Offline-WFP-Isolation',
        description: str = 'Loopback-only isolation for Tianya offline session',
    ):
        self.programs = sorted({str(Path(p).resolve()) for p in programs})
        self.session_name = session_name
        self.description = description
        self._dll = None
        self._engine: w.HANDLE | None = None
        self.sublayer_uuid: str | None = None
        self.filter_ids: list[int] = []
        self.active = False

    def activate(self) -> dict:
        if self.active:
            return self.summary()
        if not self.programs:
            raise ValueError('At least one program path is required for WFP isolation.')

        t0 = time.perf_counter()
        dll = _load_fwpuclnt()
        self._dll = dll

        session_uuid = uuid.uuid4()
        sublayer_uuid = uuid.uuid4()
        self.sublayer_uuid = str(sublayer_uuid)

        session = FWPM_SESSION0()
        session.sessionKey = GUID.from_uuid(session_uuid)
        session.displayData = FWPM_DISPLAY_DATA0(self.session_name, self.description)
        session.flags = FWPM_SESSION_FLAG_DYNAMIC
        session.txnWaitTimeoutInMSec = 15000

        engine = w.HANDLE()
        _check('FwpmEngineOpen0', dll.FwpmEngineOpen0(
            None, RPC_C_AUTHN_WINNT, None, c.byref(session), c.byref(engine)
        ), 'Ensure BFE service is running and process is elevated')
        self._engine = engine

        in_txn = False
        app_id_ptrs: list[c.POINTER(FWP_BYTE_BLOB)] = []
        try:
            _check('FwpmTransactionBegin0', dll.FwpmTransactionBegin0(engine, 0))
            in_txn = True

            sublayer = FWPM_SUBLAYER0()
            sublayer.subLayerKey = GUID.from_uuid(sublayer_uuid)
            sublayer.displayData = FWPM_DISPLAY_DATA0(
                f'{self.session_name}-SubLayer',
                self.description,
            )
            sublayer.weight = 0xFFFF
            _check('FwpmSubLayerAdd0', dll.FwpmSubLayerAdd0(engine, c.byref(sublayer), None))

            # Loopback masks: 127.0.0.0/8 (IPv4) and ::1/128 (IPv6)
            v4_loopback = FWP_V4_ADDR_AND_MASK(0x7F000000, 0xFF000000)
            v6_bytes = (c.c_uint8 * 16)(*([0] * 15 + [1]))
            v6_loopback = FWP_V6_ADDR_AND_MASK(v6_bytes, 128)

            cond_app_guid = GUID.from_uuid(FWPM_CONDITION_ALE_APP_ID)
            cond_remote_guid = GUID.from_uuid(FWPM_CONDITION_IP_REMOTE_ADDRESS)
            sublayer_guid = GUID.from_uuid(sublayer_uuid)

            layers = [
                ('v4_out', GUID.from_uuid(FWPM_LAYER_ALE_AUTH_CONNECT_V4), False),
                ('v4_in', GUID.from_uuid(FWPM_LAYER_ALE_AUTH_RECV_ACCEPT_V4), False),
                ('v6_out', GUID.from_uuid(FWPM_LAYER_ALE_AUTH_CONNECT_V6), True),
                ('v6_in', GUID.from_uuid(FWPM_LAYER_ALE_AUTH_RECV_ACCEPT_V6), True),
            ]

            filter_ids: list[int] = []
            for prog in self.programs:
                app_blob = c.POINTER(FWP_BYTE_BLOB)()
                _check(
                    'FwpmGetAppIdFromFileName0',
                    dll.FwpmGetAppIdFromFileName0(prog, c.byref(app_blob)),
                    prog,
                )
                app_id_ptrs.append(app_blob)

                prog_name = os.path.basename(prog)
                for tag, layer_guid, is_v6 in layers:
                    conds = (FWPM_FILTER_CONDITION0 * 2)()
                    conds[0].fieldKey = cond_app_guid
                    conds[0].matchType = FWP_MATCH_EQUAL
                    conds[0].conditionValue.type = FWP_BYTE_BLOB_TYPE
                    conds[0].conditionValue.u.byteBlob = app_blob

                    conds[1].fieldKey = cond_remote_guid
                    conds[1].matchType = FWP_MATCH_NOT_EQUAL
                    if is_v6:
                        conds[1].conditionValue.type = FWP_V6_ADDR_MASK
                        conds[1].conditionValue.u.v6AddrMask = c.pointer(v6_loopback)
                    else:
                        conds[1].conditionValue.type = FWP_V4_ADDR_MASK
                        conds[1].conditionValue.u.v4AddrMask = c.pointer(v4_loopback)

                    flt = FWPM_FILTER0()
                    flt.filterKey = GUID.from_uuid(uuid.uuid4())
                    flt.displayData = FWPM_DISPLAY_DATA0(
                        f'{self.session_name}:{prog_name}:{tag}',
                        f'Block non-loopback {tag} for {prog_name}',
                    )
                    flt.layerKey = layer_guid
                    flt.subLayerKey = sublayer_guid
                    flt.weight.type = FWP_UINT8
                    flt.weight.u.uint8 = 15
                    flt.numFilterConditions = 2
                    flt.filterCondition = conds
                    flt.action.type = FWP_ACTION_BLOCK

                    fid = c.c_uint64(0)
                    _check(
                        'FwpmFilterAdd0',
                        dll.FwpmFilterAdd0(engine, c.byref(flt), None, c.byref(fid)),
                        f'{prog_name}:{tag}',
                    )
                    filter_ids.append(int(fid.value))

            _check('FwpmTransactionCommit0', dll.FwpmTransactionCommit0(engine))
            in_txn = False
            self.filter_ids = filter_ids
            self.active = True
            self._elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            return self.summary()
        except BaseException:
            if in_txn:
                try:
                    dll.FwpmTransactionAbort0(engine)
                except Exception:
                    pass
            self.close()
            raise
        finally:
            for ptr in app_id_ptrs:
                if ptr:
                    void_p = c.cast(ptr, c.c_void_p)
                    dll.FwpmFreeMemory0(c.byref(void_p))

    def summary(self) -> dict:
        return {
            'mode': 'wfp_dynamic',
            'active': self.active,
            'sublayer_key': self.sublayer_uuid,
            'program_count': len(self.programs),
            'filter_count': len(self.filter_ids),
            'elapsed_ms': getattr(self, '_elapsed_ms', 0.0),
        }

    def close(self) -> None:
        engine = self._engine
        dll = self._dll
        self._engine = None
        self.active = False
        if engine and dll:
            try:
                dll.FwpmEngineClose0(engine)
            except Exception:
                pass

    def __enter__(self) -> 'WfpIsolationSession':
        self.activate()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def __del__(self) -> None:
        self.close()
