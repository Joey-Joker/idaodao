"""Native Chess query adapter with audited deterministic numeric mutations.

Query routes are original decoded messages. Mount/unmount/plan routes use the original sender field order; their runtime
UI behavior is still subject to integration acceptance. Upgrade19FD uses the audited bagpos/currentPiecesID sender and current-row cost. The raw
normalizers retain source/reserved fields rather than silently discarding them.
"""
import copy
from skill_protocol import response
from jingwei_protocol import decode_request as decode_native,initial,data,scheme_data,i32,text
from native_jingwei_catalog import quote as transition,ensure_open_boards,tables
REQUESTS=(0x19fb,0x19fd,0x19ff,0x1a01,0x1a03,0x1a09,0x8a17,0x8a19,0x8a1b,0x8a1d,0x8a1f)

# Raw sender evidence in static/ling_jingwei/chess_senders.txt:
#3366912..27: target board,col,row,bag-index,piece-ID,source triple.
#3366A16..49: board and div(linearIndex,5) remainder then quotient.
# Remaining source-transfer fields are rejected until independently audited.
def normalize_numeric(row):
    mid=row['mid'];values=row.get('values',[])
    if mid in (0x19fb,0x8a17):return {'mid':mid,'action':'query'}
    if mid==0x1a03:
        pieces=[]
        for bag_index,piece,count in row['entries']:
            if not 0<=bag_index<450:raise ValueError('经纬背包索引无效')
            pieces.append({'piece':piece,'count':count,'bag_index':bag_index})
        return {'mid':mid,'action':'breakdown','pieces':pieces}
    if mid==0x19fd:
        bag_index,current_id=values
        if not 0<=bag_index<450:raise ValueError('经纬背包索引无效')
        return {'mid':mid,'action':'upgrade_current','current_id':current_id,'bag_index':bag_index}
    if mid==0x19ff:
        board,col,line,bag_index,piece,*source=values
        if source!=[0,0,0]:raise ValueError('经纬棋盘间移动来源尚未核验，请先卸下再镶嵌')
        if not 0<=bag_index<450:raise ValueError('经纬背包索引无效')
        return {'mid':mid,'action':'mount','board':board,'col':col,'row':line,'piece':piece,'bag_index':bag_index}
    if mid in (0x1a01,0x1a03,0x1a09):
        board,col,line=values
        return {'mid':mid,'action':'unmount' if mid==0x1a01 else 'upgrade_on_board','board':board,'col':col,'row':line}
    if mid==0x8a1b:return {'mid':mid,'action':'scheme_create','name':row['name']}
    if mid==0x8a1d:return {'mid':mid,'action':'scheme_rename','index':row['index'],'name':row['name']}
    if mid in (0x8a19,0x8a1f):return {'mid':mid,'action':'scheme_switch' if mid==0x8a19 else 'scheme_delete','index':values[0]}
    raise ValueError('此经纬数字请求尚未核验')

def decode_request(inner,actor):
    mid=int.from_bytes(inner[4:8],'big')
    if mid not in REQUESTS:raise ValueError('此经纬操作尚未通过现场核验')
    row=decode_native(mid,inner,actor)
    if row is None:raise ValueError('此经纬协议尚未恢复')
    return normalize_numeric(row)

def quote(role,progress,request,wall_now):
    if request.get('action')=='query':
        view=ensure_open_boards(role,progress)
        reply=data(view) if request['mid']==0x19fb else scheme_data(view)
        return {'progress':copy.deepcopy(progress),'response':reply,'costs':{},'materials':[],'grants':[],'skills':[]}
    command=request
    if request.get('action')=='upgrade_current':
        current=next((r for r in tables()['ChessPieceCfgTable'] if int(r['iID'])==request['current_id']),None)
        if current is None:raise ValueError('经纬升级来源未知')
        target=next((r for r in tables()['ChessPieceCfgTable'] if r['iGroupID']==current['iGroupID'] and int(r['iChessLevel'])==int(current['iChessLevel'])+1),None)
        if target is None:raise ValueError('此经纬棋子已达最高级')
        command={'mid':request['mid'],'action':'upgrade','target_id':int(target['iID']),'count':1}
    result=transition(role,progress,command,wall_now)
    result['notifications']=[data(result['progress']),scheme_data(result['progress'])]
    return result

def failure(request,error):
    routes={0x19fd:0x19fe,0x19ff:0x1a00,0x1a01:0x1a02,0x1a03:0x1a04,0x1a09:0x1a0a,0x8a19:0x8a1a,0x8a1b:0x8a1c,0x8a1d:0x8a1e,0x8a1f:0x8a20}
    mid=request.get('mid');reply=routes.get(mid)
    if reply is None:return []
    body=i32(-120008)
    if mid==0x8a19:body+=i32(request.get('index',0))
    elif mid in (0x8a1b,0x8a1d):body+=i32(request.get('index',0))+text(request.get('name',''))
    return response(reply,body)
