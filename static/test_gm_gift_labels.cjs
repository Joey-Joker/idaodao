// Pure presentation test; no browser, server, command queue or save access.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'..','gm_ui.js'),'utf8');
const helper=source.match(/function giftLabel\(item\)\{[\s\S]*?\n\}/)[0];
const context={};vm.createContext(context);vm.runInContext(helper,context);
for(const [mode,label] of Object.entries({native_fixed:'固定礼包可开',offline_equal_choice:'离线等概率',native_select:'自选礼包可开',offline_guaranteed_only:'离线固定规则'}))assert.equal(context.giftLabel({gift_mode:mode}),label);
assert.equal(context.giftLabel({gift_mode:'future'}),'礼包可开');
assert.equal(context.giftLabel({gift_mode:'native_weighted_normal'}),'随机礼包可开');
assert.equal(context.giftLabel({gift_mode:'native_key_box'}),'钥匙宝箱可开');
assert.equal(context.giftLabel({gift_mode:'native_cached_random'}),'随机礼包可开');
assert.equal(context.giftLabel({gift_mode:'native_select',gift_label:'自选礼包可开'}),'自选礼包可开');
assert.ok(source.includes('esc(giftLabel(i))'));assert.ok(source.includes('esc(i.gift_note'));
console.log('GM gift label presentation passed: distinct active modes and escaped rule notes; no mutations.');
