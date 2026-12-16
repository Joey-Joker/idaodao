"""Strict durable ShenBing progress and response receipts; no growth/cost rules.

Runtime progress uses integer resource keys. Only the JSON boundary converts
them to canonical decimal strings. Combat bonuses are derived by the caller.
"""
import copy,re,struct
from shenbing_protocol import MAX_SHENBING,MAX_ZHILIAO
from native_items import response

MAX_HISTORY=4096
I32_MAX=2**31-1
ACTION_RESPONSE={
    'activate_shenbing':0x76c2,'activate_zhiliao':0x76c4,
    'levelup_shenbing':0x76c6,'levelup_zhiliao':0x76c8,
    'toggle_qls':0x76cb,'enable_zhuhun':0x76cd,
}


def _integer(value,minimum,maximum,label):
    if type(value) is not int or not minimum<=value<=maximum:
        raise ValueError('Invalid ShenBing '+label)
    return value


def _fields(value,fields,label):
    if type(value) is not dict or set(value)!=set(fields):
        raise ValueError('Invalid ShenBing '+label+' fields')


def default_progress():
    return {'rows':{},'qls_enabled':0,'last_toggle':0}


def validate_progress(progress):
    _fields(progress,('rows','qls_enabled','last_toggle'),'progress')
    rows=progress['rows']
    if type(rows) is not dict or len(rows)>MAX_SHENBING:
        raise ValueError('Invalid ShenBing count')
    _integer(progress['qls_enabled'],0,1,'QLS enabled')
    _integer(progress['last_toggle'],0,I32_MAX,'last toggle')
    for sid,row in rows.items():
        _integer(sid,1,I32_MAX,'ID')
        _fields(row,('level','zhiliao','zhuhun'),'row')
        _integer(row['level'],0,I32_MAX,'level')
        _integer(row['zhuhun'],0,1,'Zhuhun enabled')
        children=row['zhiliao']
        if type(children) is not dict or len(children)>MAX_ZHILIAO:
            raise ValueError('Invalid ShenBing Zhiliao count')
        for zid,child in children.items():
            _integer(zid,1,I32_MAX,'Zhiliao ID')
            _fields(child,('level','timestamp'),'Zhiliao row')
            _integer(child['level'],1,I32_MAX,'Zhiliao level')
            _integer(child['timestamp'],0,I32_MAX,'Zhiliao timestamp')
    return progress


def _decode_ids(rows,label):
    if type(rows) is not dict:raise ValueError('Invalid ShenBing '+label+' map')
    result={}
    for key,row in rows.items():
        if type(key) is not str or not re.fullmatch('[1-9][0-9]{0,9}',key):
            raise ValueError('Invalid ShenBing canonical '+label+' key')
        result[_integer(int(key),1,I32_MAX,label+' ID')]=row
    return result


def decode_progress(document):
    _fields(document,('rows','qls_enabled','last_toggle'),'progress')
    progress=copy.deepcopy(document)
    progress['rows']=_decode_ids(progress['rows'],'row')
    for row in progress['rows'].values():
        _fields(row,('level','zhiliao','zhuhun'),'row')
        row['zhiliao']=_decode_ids(row['zhiliao'],'Zhiliao')
    return validate_progress(progress)


def encode_progress(progress):
    validate_progress(progress)
    return dict(rows={str(sid):dict(level=row['level'],zhuhun=row['zhuhun'],
                    zhiliao={str(zid):dict(child) for zid,child in sorted(row['zhiliao'].items())})
                      for sid,row in sorted(progress['rows'].items())},
                qls_enabled=progress['qls_enabled'],last_toggle=progress['last_toggle'])


def validate_command(command):
    _fields(command,('action','value'),'command')
    action=command['action']
    if type(action) is not str or action not in ACTION_RESPONSE:
        raise ValueError('Invalid ShenBing action')
    _integer(command['value'],0 if action=='toggle_qls' else 1,
             1 if action=='toggle_qls' else I32_MAX,'request value')
    return command


def validate_result(command,result):
    validate_command(command);_fields(result,('mid','body'),'result')
    action=command['action'];body=result['body']
    if type(result['mid']) is not int or result['mid']!=ACTION_RESPONSE[action]:
        raise ValueError('Invalid ShenBing result opcode')
    lengths={'activate_shenbing':8,'activate_zhiliao':8,'levelup_shenbing':12,
             'levelup_zhiliao':16,'toggle_qls':12,'enable_zhuhun':5}
    if type(body) is not str or len(body)!=lengths[action]*2 or not re.fullmatch('[0-9a-f]+',body):
        raise ValueError('Invalid ShenBing response body')
    raw=bytes.fromhex(body)
    if action.startswith('activate_'):
        resource,=struct.unpack_from('>i',raw,4)
        if resource!=command['value']:raise ValueError('Foreign ShenBing response ID')
    elif action.startswith('levelup_'):
        level,resource=struct.unpack_from('>ii',raw,4)
        _integer(level,0,I32_MAX,'result level')
        if resource!=command['value']:raise ValueError('Foreign ShenBing response ID')
        if action=='levelup_zhiliao':_integer(struct.unpack_from('>i',raw,12)[0],0,I32_MAX,'result timestamp')
    elif action=='toggle_qls':
        enabled,timestamp=struct.unpack_from('>ii',raw,4)
        _integer(enabled,0,1,'result QLS');_integer(timestamp,0,I32_MAX,'result timestamp')
    else:_integer(raw[4],0,1,'result Zhuhun')
    return result


def validate_history(history):
    if type(history) is not dict or len(history)>MAX_HISTORY:
        raise ValueError('Invalid ShenBing history count')
    for key,entry in history.items():
        if type(key) is not str or not 1<=len(key)<=128 or not re.fullmatch('[A-Za-z0-9_.:-]+',key):
            raise ValueError('Invalid ShenBing request token')
        _fields(entry,('command','result'),'history entry')
        validate_result(entry['command'],entry['result'])
    return history


def result_from_packet(command,packet):
    """Canonical receipt result from one already encoded native response."""
    if not isinstance(packet,(bytes,bytearray)) or len(packet)<12:
        raise ValueError('Invalid ShenBing response envelope')
    length,mid,selector=struct.unpack_from('>III',packet)
    if length!=len(packet) or selector!=mid:raise ValueError('Invalid ShenBing response envelope')
    return validate_result(command,dict(mid=mid,body=bytes(packet[12:]).hex()))


def history_packet(entry):
    """Rebuild a saved response; caller separately sends current absolute state."""
    _fields(entry,('command','result'),'history entry')
    result=validate_result(entry['command'],entry['result'])
    return response(result['mid'],bytes.fromhex(result['body']))
