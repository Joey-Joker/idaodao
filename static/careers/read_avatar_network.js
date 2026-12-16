// Pure bounded reads of an observed GeActor pointer. No hooks/native calls/writes.
// Pass a GeActor address captured by existing188DC20/2577AA0 observations,
// NOT a ManPlayer pointer. See183EAA0 and model_body_apply_review.txt.
function readNativeAvatarNetwork(address) {
  const p=ptr(address);
  if(p.isNull())throw Error('null GeActor');
  function text(q){
    const tag=q.add(15).readS8();
    const n=tag<0?q.add(8).readU32():15-tag;
    if(n<0||n>192)throw Error('native string length outside bound');
    const data=tag<0?q.readPointer():q;
    if(n&&data.isNull())throw Error('null native string data');
    return n?data.readUtf8String(n):'';
  }
  return {kind:'avatar_network_snapshot',actor:String(p),
    vtable:String(p.readPointer()),
    networkDescriptorString0:text(p.add(0xcc0)),
    networkDescriptorString1:text(p.add(0xcd0)),
    bodyBuild:p.add(0xce8).readS32(),
    descriptorWord3c:p.add(0xce0).readU16(),
    descriptorByte3e:p.add(0xe16).readU8()};
}
rpc.exports.readAvatarNetwork=readNativeAvatarNetwork;
