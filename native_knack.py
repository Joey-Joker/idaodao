"""Atomic cultivation adapter for original KNACK configuration UI."""
import copy,os,time
from types import SimpleNamespace
import knack_protocol as p
from knack_state import normalize,runtime_pages,active_deco_ids,change

def initial(actor,progress,*,career,level):
    state=runtime_pages(progress,career,level)
    return p.info(state['active'],state['pages'],active_deco_ids(progress,career,level))

def quote(role,progress,command,now):
    action=command['action']
    if action=='info':
        change(role,progress,command)
        return dict(progress=copy.deepcopy(progress),response=initial(role['actor_id'],progress,career=role['career'],level=role['level']))
    before=normalize(progress,role['career'])
    state=change(role,progress,command)
    if action=='switch':reply=p.switch_page(command['page'])
    elif action=='rename':reply=p.rename_page(command['page'],command['name'])
    elif action=='delete':reply=p.delete_page(command['page'])
    elif action=='select':reply=p.select(command['slot'],command['knack_id'])
    elif action=='create':reply=p.create_page()
    # This build has the1972 codec but no registered handler; full1966 is
    # the actual batch-result consumer. Avoid an unhandled standalone ACK.
    elif action=='batch_create':reply=[]
    else:raise ValueError('Unknown Knack command')
    # The executor synchronizes committed state before ACK. A repeated logical
    # batch must also repair the client cache while preserving existing choices.
    same=state==before
    switched=action=='select' and before.get('pages') and state['active']!=before['active']
    if switched:
        from native_system_chat import build_system_chat
        page_name=state['pages'][state['active']]['name']
        notifications=[
            p.switch_page(state['active']),
            initial(role['actor_id'],state,career=role['career'],level=role['level']),
            build_system_chat(f'【门派经脉】系统推荐页不可直接修改，已自动切换至自定义页「{page_name}」并生效。',server_time=int(now)),
        ]
    else:
        notifications=[initial(role['actor_id'],state,career=role['career'],level=role['level'])] if same else []
    return dict(progress=state,response=reply,notifications=notifications)

def failure(command,error):
    if command['action']=='info':return []
    reply=p.failure(command,-120008)
    if os.environ.get('TD_FAST_MOVEMENT')=='1' and error:
        from native_system_chat import build_system_chat
        return [reply,build_system_chat(f'【门派经脉】{error}',server_time=int(time.time()))]
    return reply

def adapter(role):
    return SimpleNamespace(REQUESTS=p.REQUESTS,
        initial=lambda actor,progress:initial(actor,progress,career=role['career'],level=role['level']),
        decode_request=lambda raw,actor:p.decode_request(int.from_bytes(raw[4:8],'big'),raw,actor),
        quote=quote,failure=failure)
