"""Original SYSTEM_NOTICE1343: system chat (28) and screen announcement (13).

No stage/kill/reward state is changed. Caller supplies truthful local feedback
after its committed transaction. Does not use ineffective scene69B notice.
"""
import struct
from native_items import response

SYSTEM_NOTICE=0x1343
SYSTEM_CHAT_NOTICE_TYPE=28
SCREEN_NOTICE_TYPE=13
SYSTEM_CHAT_CHANNEL=26
SOURCES={
    'name_table':0x3D20588,'registration':0x1D55163,
    'global_decoder_route':0x3CE91DC,'wrapper_decoder':0x3B05E80,
    'union_decoder':0x3B053A0,'notice_decoder':0x3B02310,
    'entry_decoder':0x3B01F80,'rtf_decoder':0x393DA70,
    'consumer':0x2754370,'type28_branch':0x2754732,
    'type28_system_channel':0x2754782,'dispatch':0x2CA9500,
    'system_channel_enum':0x18D95A9,
    'type13_branch':0x27545F9,'screen_area':0x2CAFDD0,'set_announce_text':0x20784AF,
}


def _plain_rtf(text):
    if not isinstance(text,str) or not text or '\0' in text:
        raise ValueError('nonempty plain text without embedded NUL required')
    try:raw=text.encode('utf8')
    except UnicodeEncodeError as error:raise ValueError('valid Unicode text required') from error
    # OriginalRTF char[3500], length includes one terminal NUL.
    if len(raw)>3499:raise ValueError('original rich-text3500-byte bound')
    raw+=b'\0'
    # Original393DA70: cstring,iColori32,itemCountu8,attachmentCountu8.
    # No link, attachment, item or interactive command is inserted.
    return struct.pack('>I',len(raw))+raw+struct.pack('>IBB',0,0,0)


def build_system_chats(messages, *, server_time):
    """Up to5 native system-channel notices; message text is literal UTF8.

    Consumer type28 explicitly constructs original display flags1/channel26,
    preserving original chat panel/filter rendering. Actual visibility still
    depends on the user's enabled system-chat tab/filter and runtime setup.
    server_time is signed native iServer_time; iExt_param0 is not a stageID.
    """
    return _build_notices(messages,SYSTEM_CHAT_NOTICE_TYPE,server_time)


def build_screen_notice(text, *, server_time):
    # Type 13 uses display flag 2, routed to CShowScreenAnnounceArea.
    return _build_notices([text],SCREEN_NOTICE_TYPE,server_time)


def _build_notices(messages,notice_type,server_time):
    if isinstance(messages,(str,bytes)):raise ValueError('message sequence required')
    messages=list(messages)
    if not 1<=len(messages)<=5:raise ValueError('original notice count1..5')
    if type(server_time) is not int or not -2**31<=server_time<2**31:
        raise ValueError('signed server timestamp')
    body=struct.pack('>i',len(messages))
    for text in messages:
        body+=struct.pack('>iIQ',notice_type,0,0)
        body+=_plain_rtf(text)
        body+=struct.pack('>ii',server_time,0)
    return response(SYSTEM_NOTICE,body)


def build_system_chat(text, *, server_time):
    return build_system_chats([text],server_time=server_time)
