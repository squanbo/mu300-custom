const fs = require('node:fs');
const assert = require('node:assert/strict');
const source = fs.readFileSync(__dirname + '/../overlay/www/luci-static/resources/mu300/sa-pacing.js', 'utf8');
class Node {
  constructor(tag, attrs={}, children=[]) { Object.assign(this,{tag,attrs,children:Array.isArray(children)?children:[children],disabled:!!attrs.disabled,checked:!!attrs.checked,textContent:'',events:{},isConnected:true}); }
  addEventListener(name,fn) {this.events[name]=fn;}
  appendChild(node) {this.children.push(node);}
  fire(name) {return this.events[name] && this.events[name]();}
}
const E=(...args)=>new Node(...args);
const ok=(enabled=false,persist=false)=>({ok:true,available:true,enabled,gap_us:enabled?1000:0,config:{enabled,restore_on_boot:persist}});
const flush=async()=>{for(let i=0;i<8;i++)await Promise.resolve();};
function setup(initial=ok()) {
  let state=initial, calls=[],notify=[],pollFn,stopped=false;
  let reads=()=>Promise.resolve(state), writes=(a,b)=>{state=ok(a,b);return Promise.resolve(state);};
  const rpc={declare:spec=>(...args)=>{calls.push([spec.method,...args]);return spec.method==='get'?reads():writes(...args);}};
  const R={poll:fn=>{pollFn=fn;return()=>{stopped=true;};}};
  const mod=new Function('baseclass','rpc','R','E',source)({extend:x=>x},rpc,R,E);
  const container=E('div');const mounted=mod.mount(container,{notify:(...a)=>notify.push(a)});
  const all=[];(function walk(n){if(n instanceof Node){all.push(n);n.children.forEach(walk);}})(container);
  const inputs=all.filter(n=>n.tag==='input'),buttons=all.filter(n=>n.tag==='button'),status=all.find(n=>n.attrs.role==='status');
  return {inputs,buttons,status,calls,notify,mounted,setState:x=>state=x,setReads:fn=>reads=fn,setWrites:fn=>writes=fn,poll:()=>pollFn(),stopped:()=>stopped};
}
(async()=>{
  let t=setup(ok(true,true));await flush();
  assert.equal(t.inputs[0].checked,true);assert.equal(t.inputs[1].checked,true);assert.match(t.status.textContent,/已开启/);
  console.log('PASS runtime and boot state readback');
  t.inputs[0].checked=false;t.inputs[0].fire('change');await t.buttons[0].fire('click');await flush();
  assert.deepEqual(t.calls.find(x=>x[0]==='set'),['set',false,true]);assert.match(t.status.textContent,/已关闭/);
  console.log('PASS global toggle and explicit saved option');
  t=setup();await flush();t.inputs[0].checked=true;t.inputs[0].fire('change');await t.poll();assert.equal(t.inputs[0].checked,true);
  console.log('PASS polling does not clobber unsaved selection');
  t=setup({ok:true,available:false,error:'unsupported',config:{}});await flush();assert.equal(t.inputs[0].disabled,true);assert.equal(t.buttons[0].disabled,true);
  console.log('PASS unavailable driver blocks control');
  t=setup();await flush();t.inputs[0].checked=true;t.inputs[0].fire('change');t.setWrites(()=>Promise.resolve({ok:false,error:'fixture failure'}));
  await t.buttons[0].fire('click');await flush();assert.ok(t.notify.some(n=>n[1]==='error'));assert.match(t.status.textContent,/已关闭/);
  console.log('PASS failed mutation rereads actual state');
  t=setup();await flush();let resolveOld;t.setReads(()=>new Promise(r=>resolveOld=r));const oldPoll=t.poll();
  t.inputs[0].checked=true;t.inputs[0].fire('change');t.setReads(()=>Promise.resolve(ok(true)));const applying=t.buttons[0].fire('click');
  resolveOld(ok(false));await oldPoll;await applying;await flush();assert.match(t.status.textContent,/已开启/);
  console.log('PASS stale read cannot undo new mutation display');
  t=setup();await flush();let complete;t.setWrites(()=>new Promise(r=>complete=r));t.inputs[0].checked=true;t.inputs[0].fire('change');const pending=t.buttons[0].fire('click');
  t.mounted.dispose();complete(ok(true));await pending;await flush();assert.equal(t.stopped(),true);assert.equal(t.notify.length,0);
  console.log('PASS disposal stops polling and suppresses late notifications');
})().catch(error=>{process.stderr.write(error.stack+'\n');process.exitCode=1;});
