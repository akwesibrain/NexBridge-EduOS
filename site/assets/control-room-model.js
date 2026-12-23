'use strict';
(function(root){
const TYPES=['Basic school','Senior high school','Technical / vocational','College / university','Training institution','Early childhood centre','Other'];
const REGIONS=['Greater Accra','Ashanti','Bono','Bono East','Ahafo','Central','Eastern','Northern','North East','Savannah','Upper East','Upper West','Volta','Oti','Western','Western North'];
const PLANS=['Starter','Professional','Enterprise'];
const STATUSES=['Active','Trial','Pending','Suspended'];
const clone=x=>JSON.parse(JSON.stringify(x));
const today=()=>new Date().toISOString().slice(0,10);
function shift(n){let d=new Date();d.setDate(d.getDate()+n);return d.toISOString().slice(0,10)}
const uid=()=>globalThis.crypto?.randomUUID?.()||Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
const initial=()=>({version:1,settings:{platform:'NexBridge EduOS',support:'support@example.invalid',region:'Ghana',currency:'GHS'},institutions:[
{id:'EDU-001',name:'Sample Cedar Academy',type:'Basic school',region:'Greater Accra',plan:'Professional',status:'Active',learners:320,contact:'admin@cedar.example.invalid',renewal:shift(18),billing:'Paid'},
{id:'EDU-002',name:'Sample Riverside School',type:'Basic school',region:'Ashanti',plan:'Starter',status:'Active',learners:185,contact:'admin@riverside.example.invalid',renewal:shift(8),billing:'Paid'},
{id:'EDU-003',name:'Sample Blue Hill College',type:'Senior high school',region:'Central',plan:'Professional',status:'Trial',learners:410,contact:'admin@bluehill.example.invalid',renewal:shift(3),billing:'Unpaid'},
{id:'EDU-004',name:'Sample Horizon Technical Institute',type:'Technical / vocational',region:'Eastern',plan:'Enterprise',status:'Pending',learners:240,contact:'admin@horizon.example.invalid',renewal:'',billing:'Unpaid'},
{id:'EDU-005',name:'Sample Greenfield Learning Centre',type:'Training institution',region:'Greater Accra',plan:'Starter',status:'Suspended',learners:75,contact:'admin@greenfield.example.invalid',renewal:shift(-12),billing:'Overdue'},
{id:'EDU-006',name:'Sample Sunrise Montessori',type:'Early childhood centre',region:'Volta',plan:'Starter',status:'Active',learners:96,contact:'admin@sunrise.example.invalid',renewal:shift(30),billing:'Paid'}],
tickets:[{id:'SUP-001',institution:'EDU-002',subject:'Fee report question',priority:'Normal',status:'Open',note:'Fictional support request',date:today()},{id:'SUP-002',institution:'EDU-003',subject:'Onboarding checklist',priority:'High',status:'Open',note:'Fictional setup request',date:today()},{id:'SUP-003',institution:'EDU-001',subject:'School profile changed',priority:'Normal',status:'Resolved',note:'Fictional resolved request',date:shift(-3)}],audit:[{id:'AUD-001',time:new Date().toISOString(),action:'Demo initialized',target:'Control Room',detail:'Fictional demonstration records only'}]});
function text(v,max=150){v=String(v??'').trim();if(!v||v.length>max)throw Error('Enter a valid value, up to '+max+' characters.');return v}
function amount(v){if(String(v??'').trim()==='')throw Error('Enter learner count.');const n=Number(v);if(!Number.isSafeInteger(n)||n<0)throw Error('Learner count must be a non-negative whole number.');return n}
function choose(v,choices){if(!choices.includes(v))throw Error('Choose a valid option.');return v}
function date(v){if(!v)return '';if(!/^\d{4}-\d{2}-\d{2}$/.test(v)||!Number.isFinite(Date.parse(v))||new Date(v+'T00:00:00Z').toISOString().slice(0,10)!==v)throw Error('Enter a valid renewal date.');return v}
function email(v){v=String(v??'').trim();if(v&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v))throw Error('Enter a valid email address.');return v}
function log(s,action,target,detail){s.audit.unshift({id:uid(),time:new Date().toISOString(),action,target,detail})}
function institution(s,id){let x=s.institutions.find(i=>i.id===id);if(!x)throw Error('Institution not found.');return x}
function add(s,data){let name=text(data.name);if(s.institutions.some(i=>i.name.toLowerCase()===name.toLowerCase()))throw Error('An institution with this name already exists.');const x={id:'EDU-'+uid().slice(0,8).toUpperCase(),name,type:choose(data.type,TYPES),region:choose(data.region,REGIONS),plan:choose(data.plan,PLANS),status:'Pending',learners:amount(data.learners),contact:email(data.contact),renewal:'',billing:'Unpaid'};s.institutions.push(x);log(s,'Institution added',x.name,'Pending local onboarding');return x}
function changeStatus(s,id,status,reason){const x=institution(s,id);choose(status,STATUSES);if(status===x.status)throw Error('Choose a different status.');if(x.status==='Pending'&&!['Trial','Active','Suspended'].includes(status))throw Error('Invalid onboarding transition.');reason=text(reason,300);let previous=x.status;x.status=status;log(s,'Institution status',x.name,previous+' → '+status+'; '+reason)}
function billing(s,id,data){const x=institution(s,id);let old=x.plan+' / '+x.billing;x.plan=choose(data.plan,PLANS);x.billing=choose(data.billing,['Paid','Unpaid','Overdue']);x.renewal=date(data.renewal);log(s,'Subscription updated',x.name,old+' → '+x.plan+' / '+x.billing+'; renewal '+(x.renewal||'not set'))}
function createTicket(s,data){let x=institution(s,data.institution),t={id:'SUP-'+uid().slice(0,8).toUpperCase(),institution:x.id,subject:text(data.subject),priority:choose(data.priority,['Normal','High','Urgent']),status:'Open',note:text(data.note,600),date:today()};s.tickets.unshift(t);log(s,'Support ticket created',x.name,t.subject);return t}
function ticketStatus(s,id,status,reason){let t=s.tickets.find(t=>t.id===id);if(!t)throw Error('Ticket not found.');choose(status,['Open','Resolved']);if(t.status===status)throw Error('Choose a different status.');reason=text(reason,400);t.status=status;log(s,'Support ticket '+status.toLowerCase(),t.id,reason)}
function settings(s,data){s.settings={platform:text(data.platform),support:email(data.support),region:text(data.region),currency:'GHS'};log(s,'Demo settings updated','Control Room','Local display preferences changed')}
function needsRenewal(i){return i.billing==='Overdue'||Boolean(i.renewal&&i.renewal<=shift(7)&&i.billing!=='Paid')}
function filterInstitutions(s,filter={}){
 const q=String(filter.query??'').trim().toLowerCase();
 return s.institutions.filter(i=>
 (!filter.pendingOnly||i.status==='Pending')&&
 (!filter.status||filter.status==='All statuses'||i.status===filter.status)&&
 (!filter.region||filter.region==='All regions'||i.region===filter.region)&&
 (!filter.plan||filter.plan==='All plans'||i.plan===filter.plan)&&
 (!filter.billing||filter.billing==='All billing'||(filter.billing==='Needs attention'?needsRenewal(i):i.billing===filter.billing))&&
 (!q||[i.name,i.id,i.region,i.type,i.plan].join(' ').toLowerCase().includes(q)));
}
function metrics(s){const i=s.institutions;return {total:i.length,active:i.filter(x=>x.status==='Active').length,learners:i.filter(x=>x.status==='Active'||x.status==='Trial').reduce((sum,x)=>sum+x.learners,0),pending:i.filter(x=>x.status==='Pending').length,trial:i.filter(x=>x.status==='Trial').length,suspended:i.filter(x=>x.status==='Suspended').length,billing:i.filter(needsRenewal).length,tickets:s.tickets.filter(x=>x.status==='Open').length}}
function validate(s){if(s?.version!==1||!s.settings||!Array.isArray(s.institutions)||!Array.isArray(s.tickets)||!Array.isArray(s.audit))throw Error('Invalid local demo state.');let ids=new Set();for(let i of s.institutions){if(!i.id||ids.has(i.id))throw Error('Duplicate institution.');ids.add(i.id);text(i.name);choose(i.type,TYPES);choose(i.region,REGIONS);choose(i.plan,PLANS);choose(i.status,STATUSES);amount(i.learners);email(i.contact);date(i.renewal);choose(i.billing,['Paid','Unpaid','Overdue'])}for(let t of s.tickets){if(!ids.has(t.institution))throw Error('Invalid support institution.');choose(t.priority,['Normal','High','Urgent']);choose(t.status,['Open','Resolved']);text(t.subject);text(t.note,600)}return s}
function csv(rows){return rows.map(r=>r.map(v=>{let str=String(v??'');if(typeof v==='string'&&/^[\s]*[=+@-]/.test(str))str="'"+str;return '"'+str.replaceAll('"','""')+'"'}).join(',')).join('\r\n')+'\r\n'}
const api={TYPES,REGIONS,PLANS,STATUSES,initial,clone,today,shift,uid,text,amount,choose,date,email,log,institution,add,changeStatus,billing,createTicket,ticketStatus,settings,metrics,needsRenewal,filterInstitutions,validate,csv};if(typeof module==='object'&&module.exports)module.exports=api;else root.ControlRoom=api;
})(globalThis);
