"""Original KNACK INFO initialization; separate from SYNC_DECO(0x1b8).

Use an empty reply only for an authoritative absence of saved knack pages.
It must never replace an existing page selection or decorator-ID snapshot.
"""
import struct
from skill_protocol import request_body,response

KNACK_INFO_REQ=0x1965
KNACK_INFO_RSP=0x1966
KNACK_INFO_ENCODER=0x3909860
KNACK_INFO_DECODER=0x3909990
KNACK_INFO_HANDLER=0x366e040
KNACK_INFO_NATIVE_SIZE=0x272


def decode_knack_info_request(packet):
    """Native366e010 sends exactly one32-bit value, zero in the login query."""
    body=request_body(KNACK_INFO_REQ,packet)
    if len(body)!=4:raise ValueError('KNACK INFO request body length')
    return struct.unpack('>I',body)[0]


def build_empty_knack_info():
    """3909860: firstU8, pageCountU8, no pages, selectedDecoCountBEi32.

    No error code or actorRID trailer exists here. The4-byte native selector
    preceding the626-byte structure is outside this payload, as in all other
    response() packets. Empty pages allow the original client default-page UI.
    """
    return response(KNACK_INFO_RSP,struct.pack('>BBi',0,0,0))


def empty_knack_native_image():
    """Decoder result with a zero-initialized destination, without selector.

    The native codec only writes used fields; inactive page/ID slots need not
    be zero if a caller provides a reused destination. Counts make them unused.
    """
    return bytes(KNACK_INFO_NATIVE_SIZE)
