"""Keep original image172 beside its sealed internal subject resolution."""
import hashlib
import native_career_image_damage as image


def preflight(owner,e,raw,request):
    if e is None or e.profile.get('_description_semantics_enabled')is not True:return None,request
    from native_zhenwu_self_request import CHONGYING,project as project_self
    if request['spell_id']==CHONGYING:
        from skill_protocol import decode_cast_request
        if project_self(decode_cast_request(raw),raw,owner.mall.actor,e)!=request:
            raise ValueError('冲盈自身投影与原始请求不符')
        return None,request
    from native_career_image_remote import request as remote_request
    remote=remote_request(owner,e,raw,request)
    if remote is not None:return remote,request
    alias=image.try_request_alias(owner,e,raw)
    if alias is None:return None,request
    image.validate_request(alias,raw)
    if alias.original_request!=request:raise ValueError('Original image request decoder changed')
    return alias,alias.resolved_request


def effective(cast):
    alias=cast.get('image_alias')
    if alias is None:
        if 'resolved_request'in cast:raise ValueError('Internal subject request requires original sealed image alias')
        return cast['request']
    from native_career_image_remote import Request,validate_request
    if type(alias)is Request:
        validate_request(alias)
        if cast['request']!=alias.request or cast.get('resolved_request')!=alias.request:raise ValueError('Original remote mirror request changed')
        return alias.request
    # HP may change between genuine phases. This check authenticates the
    # original bytes; phase_context below creates a fresh target/HP quote.
    if(type(alias)is not image.RequestAlias or alias.seal is not image._SEAL
       or alias.signature!=image._hash((hashlib.sha256(alias.raw).hexdigest(),alias.original_request,alias.resolved_request,alias.selection.token))
       or cast['request']!=alias.original_request or cast.get('resolved_request')!=alias.resolved_request):
        raise ValueError('Exact original image C2S binding changed')
    return alias.resolved_request


def target(cast,value):
    if not cast or cast.get('image_alias')is None:return value
    from native_career_image_remote import Request
    if type(cast['image_alias'])is Request:
        effective(cast);actor=cast['image_alias'].selection.offer['actor']
        if value not in(0,actor):raise ValueError('Foreign remote mirror selection')
        return actor
    effective(cast);p=cast['image_alias'].selection
    if value not in(0,p.actor,p.target.actor):raise ValueError('Foreign image request target')
    return p.target.actor


def context(cast,context,*,root,flow):
    if not cast or cast.get('image_alias')is None:return context
    effective(cast)
    from native_career_image_remote import Request,cast_selection,facts
    proof=cast['image_alias']
    if type(proof)is Request:return facts(cast_selection(proof.owner,proof.controller,root,flow),context)
    return image.phase_context(cast['image_alias'],context,root=root,flow=flow)
