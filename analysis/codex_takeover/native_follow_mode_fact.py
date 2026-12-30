"""Retain the owned sample's read-only next FollowLink dispatcher selection."""
import copy,re

POLICY='original-follow-link-dispatcher-read-only'
FIELDS={'policy','known','mode','reason','bytes','acl','begin','end','cap','rows','raw_cache','selector','match_row'}


def selection(context):
    fact=context.get('original_native_follow_mode')
    return None if fact is None else(fact['policy'],fact['known'],fact['mode'])


def project(context,sample):
    fact=sample.get('native_follow_mode')
    if fact is None:return context
    scope=context['scope']
    if(sample.get('scene'),sample.get('actor'),sample.get('map_id'))!=(scope[2],str(scope[0]),scope[1]):
        raise ValueError('Native follow dispatcher sample identity mismatch')
    if(type(fact)is not dict or set(fact)!=FIELDS or fact['policy']!=POLICY
       or type(fact['known'])is not bool or type(fact['reason'])is not str or not 0<len(fact['reason'])<=160
       or type(fact['bytes'])is not int or not 0<=fact['bytes']<=100000
       or fact['selector']!=[1,187,17] or any(type(x)is not int for x in fact['selector'])):
        raise ValueError('Native follow dispatcher provenance invalid')
    for key in('acl','begin','end','cap'):
        value=fact[key]
        if value is not None and(type(value)is not str or re.fullmatch('0x[0-9a-f]+',value)is None
                                 or not 0<=int(value,16)<(0x800000000000 if fact['known']else 2**64)):
            raise ValueError('Native follow dispatcher pointer invalid')
    for key,limit in(('rows',4096),('raw_cache',255),('match_row',4095)):
        value=fact[key]
        if value is not None and(type(value)is not int or not 0<=value<=limit):
            raise ValueError('Native follow dispatcher diagnostic range invalid')
    if not fact['known']:
        if fact['mode']is not None or fact['match_row']is not None:
            raise ValueError('Unknown native follow dispatcher cannot select a mode')
    else:
        if fact['acl']is None or fact['rows']is None or fact['raw_cache']is None:
            raise ValueError('Native follow dispatcher snapshot incomplete')
        if int(fact['acl'],16)==0:
            if fact['rows']!=0 or any(fact[k]is not None for k in('begin','end','cap','match_row')):
                raise ValueError('Null ACL must use only the stable native cache')
            expected='new'if fact['raw_cache']else'old'
        else:
            if int(fact['acl'],16)<0x10000 or int(fact['acl'],16)%8:
                raise ValueError('Native ACL pointer invalid')
            if any(fact[k]is None for k in('begin','end','cap')):
                raise ValueError('Native ACL vector snapshot incomplete')
            begin,end,cap=(int(fact[k],16)for k in('begin','end','cap'))
            if (not begin<=end<=cap or end-begin!=41*fact['rows'] or(cap-begin)%41
                or(begin==0 and(end!=0 or cap!=0))or(begin!=0 and begin<0x10000)):
                raise ValueError('Native ACL vector shape changed')
            match=fact['match_row']
            if match is not None and match>=fact['rows']:raise ValueError('Native ACL match outside vector')
            expected='new'if match is not None else'old'
        if fact['mode']!=expected:raise ValueError('Native follow dispatcher mode contradicts snapshot')
    return dict(context,original_native_follow_mode=copy.deepcopy(fact))
