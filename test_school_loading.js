const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
function harness() {
  const timers=new Map(), handlers={}, attributes={}, windowHandlers={};
  let serial=0, skeleton;
  const content={dataset:{},prepend(node){skeleton=node},before(){},setAttribute(k,v){attributes[k]=v},removeAttribute(k){delete attributes[k]}};
  const location={href:'http://127.0.0.1:4173/workspace',origin:'http://127.0.0.1:4173',pathname:'/workspace',search:'',hash:''};
  const context={URL,location,document:{querySelector:()=>content,createElement:()=>({hidden:false,setAttribute(){}}),addEventListener:(n,f)=>handlers[n]=f},window:{addEventListener:(n,f)=>windowHandlers[n]=f},setTimeout:(fn,ms)=>{timers.set(++serial,{fn,ms});return serial},clearTimeout:n=>timers.delete(n)};
  vm.runInNewContext(fs.readFileSync('site/assets/school-loading.js','utf8'),context);
  return {loading:context.window.eduosLoading,content,skeleton,attributes,location,handlers,windowHandlers,timers,advance(ms){for(const [id,t] of [...timers])if(t.ms<=ms&&timers.has(id)){timers.delete(id);t.fn();}}};
}
test('initial dashboard loads immediately and clears when data resolves',()=>{
  const h=harness(),t=h.loading.begin('dashboard');
  assert.equal(h.skeleton.hidden,false);
  assert.match(h.skeleton.innerHTML,/sk-metrics/);
  assert.equal(h.attributes['aria-busy'],'true');
  h.loading.finish(t);assert.equal(h.skeleton.hidden,true);assert.equal(h.content.dataset.skeletonBusy,undefined);
});
test('fast requests never flash or introduce minimum waiting time',()=>{
  const h=harness(),t=h.loading.begin('table',120);
  assert.equal(h.skeleton.hidden,true);h.loading.finish(t);h.advance(120);
  assert.equal(h.skeleton.hidden,true);assert.equal(h.attributes['aria-busy'],undefined);
});
test('slow requests render a table and older responses cannot dismiss current skeleton',()=>{
  const h=harness(),a=h.loading.begin('table',120),b=h.loading.begin('table',120);
  h.advance(120);assert.match(h.skeleton.innerHTML,/sk-row/);h.loading.finish(a);
  assert.equal(h.skeleton.hidden,false);h.loading.finish(b);assert.equal(h.skeleton.hidden,true);
});
test('feature navigation, modifier keys and hash navigation are distinguished',()=>{
  const h=harness();
  const event={button:0,defaultPrevented:false,target:{closest:()=>({href:'http://127.0.0.1:4173/school-admin/settings'})}};
  h.handlers.click({...event,ctrlKey:true});h.advance(100);assert.equal(h.skeleton.hidden,true);
  h.handlers.click(event);h.advance(100);assert.match(h.skeleton.innerHTML,/sk-settings/);
  assert.equal(h.loading.begin('dashboard'),null);h.windowHandlers.pageshow({persisted:true});assert.equal(h.skeleton.hidden,true);
  h.handlers.click({...event,target:{closest:()=>({href:'http://127.0.0.1:4173/workspace#learners'})}});h.advance(100);assert.equal(h.skeleton.hidden,true);
  h.location.href+="#learners";h.location.hash="#learners";h.handlers.click({...event,target:{closest:()=>({href:h.location.href})}});h.advance(100);assert.equal(h.skeleton.hidden,true);
});
test('pending initial dashboard updates skeleton on hash view change',()=>{
  const h=harness(),t=h.loading.begin('dashboard');h.location.href+='\x23fees';h.location.hash='\x23fees';h.windowHandlers.hashchange();
  assert.match(h.skeleton.innerHTML,/sk-row/);assert.doesNotMatch(h.skeleton.innerHTML,/sk-metrics/);
  h.loading.finish(t);
});
test('navigation cancelled or stalled restores content eventually',()=>{
  const h=harness();h.loading.begin('operations',100,true);h.advance(100);assert.equal(h.skeleton.hidden,false);h.advance(20000);assert.equal(h.skeleton.hidden,true);
});
