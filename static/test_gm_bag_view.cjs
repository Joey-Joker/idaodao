// Evaluate only pure real render helpers, with no browser or command access.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'..','gm_ui.js'),'utf8');
const context={};vm.createContext(context);
vm.runInContext(source.match(/const esc=.*;/)[0]+source.match(/function bagView\(role\)\{[\s\S]*?\n\}/)[0]+source.match(/function bagSlot\(item,position,label=''\)\{[\s\S]*?\n\}/)[0],context);
for(const slots of [32,50,352]){
 const item=(container,position,name)=>({container,position,name,template_id:1,guid:'2',count:1,flags:0});
 const view=context.bagView({bag_slots:slots,special_bag_slots:300,installed_bag_slots:8,
  items:[item(2,slots-1,'ordinary'),item(2,slots,'special'),item(3,0,'not-ordinary')],installed_bags:[item(3,0,'bag'),item(2,1,'not-installed')]});
 assert.equal(view.slots,slots);assert.equal(view.ordinary.length,1);assert.equal(view.special.length,1);assert.equal(view.installed.length,1);
 const grid=Array.from({length:view.slots},(_,p)=>context.bagSlot(view.ordinary.find(i=>i.position===p),p)).join('');
 assert.equal((grid.match(/class="slot /g)||[]).length,slots);assert.ok(!grid.includes('special'));
}
assert.equal(context.bagView({items:[]}).known,false);
assert.equal(context.bagView({bag_slots:465,items:[]}).known,false);
assert.ok(context.bagSlot({name:'<unsafe>',guid:'x',template_id:1,count:1},0).includes('&lt;unsafe&gt;'));
console.log('GM explicit capacity/container rendering passed: 32/50/352, separated special/installed, unknown capacity stays unknown.');
