"""Atomic cultivation adapter for original KNACK configuration UI."""
import copy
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
    same=state==normalize(progress,role['career'])
    notifications=[initial(role['actor_id'],state,career=role['career'],level=role['level'])] if same else []
    return dict(progress=state,response=reply,notifications=notifications)

def failure(command,error):
    if command['action']=='info':return []
    return p.failure(command,-120008)

def adapter(role):
    return SimpleNamespace(REQUESTS=p.REQUESTS,
        initial=lambda actor,progress:initial(actor,progress,career=role['career'],level=role['level']),
        decode_request=lambda raw,actor:p.decode_request(int.from_bytes(raw[4:8],'big'),raw,actor),
        quote=quote,failure=failure)
