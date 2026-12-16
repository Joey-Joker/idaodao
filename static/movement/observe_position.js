'use strict';
// Observe existing native position getter calls; no NativeFunction calls or writes.
const posGame = Process.getModuleByName('WuXia_Client_dx12.exe');
const posVA = va => posGame.base.add(va-0x400000);
let posLast = 0, posFirst = null;
Interceptor.attach(posVA(0x1a8e7d0), {
  onEnter(args) {
    this.capturePosition = false;
    if (Date.now()-posLast < 1000) return;
    try {
      this.player = posVA(0x6ee5058).readPointer().add(0x130).readPointer();
      this.capturePosition = args[0].equals(this.player.add(0x20));
    } catch(e) {}
  },
  onLeave(result) {
    if (!this.capturePosition || result.isNull()) return;
    try {
      posLast = Date.now();
      const xyz = [0,4,8].map(o=>result.add(o).readFloat());
      if (posFirst === null) posFirst = xyz;
      let component = this.player.add(0x580).readPointer();
      if (component.isNull()) component = this.player.add(0x578).readPointer();
      const table = component.isNull()?null:component.readPointer();
      send({kind:'native_player_position',player:this.player.toString(),positionPointer:result.toString(),
        xyz,delta:xyz.map((v,i)=>v-posFirst[i]),component:component.toString(),
        componentVtable:table===null?null:table.toString(),
        componentPositionGetter:table===null?null:table.add(0x1e8).readPointer().toString(),
        componentXYGetter:table===null?null:table.add(0x230).readPointer().toString(),
        rawU32:[0,4,8].map(o=>result.add(o).readU32()),
        note:'Native float XYZ; no scale conversion assumed'});
    } catch(e) { send({kind:'native_position_read_error',error:String(e)}); }
  }
});
