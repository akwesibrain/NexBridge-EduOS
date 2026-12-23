'use strict';
const C=ControlRoom,$=id=>document.getElementById(id),key='nexbridge.eduos.control-room.sample.v1';
const views=[['overview','Overview','M3 3h8v8H3zM13 3h8v8h-8zM3 13h8v8H3zM13 13h8v8h-8z'],['institutions','Institutions','M3 21h18M5 21V8l7-5 7 5v13M9 21v-5h6v5M8 10h2m4 0h2'],['onboarding','Onboarding','M5 3h14v18H5zM9 7h6m-6 4h6m-6 4 2 2 4-4'],['subscriptions','Subscriptions','M3 6h18v13H3zM3 10h18m-14 5h4'],['support','Support desk','M4 12a8 8 0 1 1 16 0v5h-4v-6h4M4 11h4v6H4zM16 17v2h-4'],['health','System health','M3 12h4l3-7 4 14 3-7h4'],['audit','Audit logs','M5 3h14v18H5zM9 7h6m-6 5h6m-6 5h6'],['settings','Settings','M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2m10-10 2-2']];
let state=C.initial(),storageIssue=false;
try{let raw=localStorage.getItem(key);if(raw)state=C.validate(JSON.parse(raw))}catch{storageIssue=true}
const fmt=v=>new Intl.NumberFormat('en-GH').format(v);
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function icon(path){let s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 24 24');s.setAttribute('aria-hidden','true');let p=document.createElementNS(s.namespaceURI,'path');p.setAttribute('d',path);s.append(p);return s}
function button(text,fn,cls='secondary'){let b=el('button',text,cls);b.type='button';b.onclick=fn;return b}
function link(text,route,cls='action-link'){let a=el('a',text,cls);a.href='#'+route;return a}
function badge(v){return el('span',v,'status '+(v==='Active'?'active-state':v.toLowerCase()))}
function current(){let h=location.hash.slice(1);return views.some(v=>v[0]===h)?h:'overview'}
function goto(v){if(current()===v){render();return}location.hash=v}
function toast(text){let t=$('toast');t.textContent=text;t.classList.add('show');clearTimeout(toast.timer);toast.timer=setTimeout(()=>t.classList.remove('show'),4000)}
function update(fn,msg){try{let n=C.clone(state);fn(n);C.validate(n);localStorage.setItem(key,JSON.stringify(n));state=n;storageIssue=false;render();toast(msg);return true}catch(e){toast(e.message||'Unable to save local changes.');return false}}
function heading(title,description,actions=[]){let h=el('div',undefined,'heading'),intro=el('div');intro.append(el('h1',title),el('p',description));let a=el('div',undefined,'actions');a.append(...actions);h.append(intro,a);return h}
function card(title,description,body,actions=[]){let box=el('section',undefined,'card'),head=el('div',undefined,'card-head'),a=el('div');a.append(el('h2',title));if(description)a.append(el('p',description));let acts=el('div',undefined,'actions');acts.append(...actions);head.append(a,acts);box.append(head,body);return box}
function body(...children){let d=el('div',undefined,'card-body');d.append(...children);return d}
function table(headers,rows){let wrap=el('div',undefined,'table-wrap'),t=el('table'),thead=t.createTHead(),r=thead.insertRow();for(let label of headers){let th=el('th',label);th.scope='col';r.append(th)}let tb=t.createTBody();for(let cells of rows){let tr=tb.insertRow();for(let value of cells){let td=tr.insertCell();if(value instanceof Node)td.append(value);else td.textContent=String(value??'—')}}if(!rows.length){let td=tb.insertRow().insertCell();td.colSpan=headers.length;td.className='empty';td.textContent='No records match this view.'}wrap.append(t);return wrap}
function pair(a,b){let n=el('div');n.append(el('b',a),el('small',b));return n}
function metric(label,value,sub,symbol){let d=el('article',undefined,'metric'),l=el('div',undefined,'label');l.append(el('span',label),el('span',symbol));d.append(l,el('b',value),el('small',sub));return d}
function attention(label,desc,num,route){let b=button('',()=>goto(route)),a=el('div');a.append(el('strong',label),el('small',desc));b.append(a,el('b',fmt(num),'n'));return b}
function bars(data){let d=el('div',undefined,'bars'),max=Math.max(1,...data.map(t=>t[1]));for(let [label,n] of data){let row=el('div',undefined,'bar-row'),track=el('div',undefined,'track'),i=el('i');i.style.width=(n/max*100)+'%';track.append(i);row.append(el('span',label),track,el('b',fmt(n)));d.append(row)}return d}
function overview(v){
 const m=C.metrics(state),pending=m.pending+m.billing+m.tickets;
 const date=new Intl.DateTimeFormat('en-GH',{weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'Africa/Accra'}).format(new Date());
 v.append(heading('Platform overview','NexBridge EduOS Super Admin Control Center',[button('+ Add institution',addInstitution,'primary')]));
 const hero=el('section',undefined,'hero executive-hero'),copy=el('div',undefined,'executive-copy');
 copy.append(el('p',date,'eyebrow'),el('h2','Your education network at a glance.'),el('p','Review institution onboarding, subscriptions and support from one workspace.'));
 const summary=el('div',undefined,'executive-summary');
 summary.append(el('span','LOCAL DEMO','executive-tag'),el('strong',fmt(pending)),el('small',pending===1?'task needs attention':'tasks need attention'),button('Review alerts',()=>$('notifications').click(),'secondary'));
 hero.append(copy,summary);v.append(hero);
 const ms=el('div',undefined,'metrics overview-metrics');
 const data=[
 ['Total institutions',m.total,'Registered sample tenants','institutions',''],
 ['Active institutions',m.active,'Currently active','institutions','Active'],
 ['Trial institutions',m.trial,'Evaluating EduOS','institutions','Trial'],
 ['Learners represented',m.learners,'Active and trial institutions','institutions',''],
 ['Pending onboarding',m.pending,'Awaiting setup','onboarding',''],
 ['Suspended institutions',m.suspended,'Access status in demo','institutions','Suspended'],
 ['Renewal attention',m.billing,'Unpaid due within 7 days / overdue','subscriptions','Needs attention'],
 ['Open support cases',m.tickets,'Awaiting local resolution','support','Open']
 ];
 for(const [title,value,sub,route,filter] of data){
   let tile=el('button',undefined,'metric metric-action');tile.type='button';
   let label=el('div',undefined,'label'),sym=el('span',undefined,'metric-icon');sym.append(icon(views.find(x=>x[0]===route)[2]));
   label.append(el('span',title),sym);tile.append(label,el('b',fmt(value)),el('small',sub));tile.onclick=()=>navigateTo(route,filter);ms.append(tile)
 }
 v.append(ms);
 const quick=el('div',undefined,'quick-actions');
 for(const [title,route,fn] of [['Add institution','institutions',addInstitution],['Review onboarding','onboarding',()=>goto('onboarding')],['Manage billing','subscriptions',()=>goto('subscriptions')],['Create ticket','support',newTicket],['View audit','audit',()=>goto('audit')]]){
  let b=button('',fn,'quick-action');b.append(icon(views.find(x=>x[0]===route)[2]),el('span',title));quick.append(b)
 }
 let quickCard=card('Quick actions','',body(quick));quickCard.classList.add('section-card');v.append(quickCard);
 const attentionList=el('div',undefined,'attention');
 attentionList.append(attention('Onboarding pending','New institution setup',m.pending,'onboarding'),attention('Renewal attention','Overdue or near-due unpaid',m.billing,'subscriptions'),attention('Open support cases','Review submitted requests',m.tickets,'support'));
 let g=el('div',undefined,'grid'),summaryBody=body(bars(C.PLANS.map(p=>[p,state.institutions.filter(i=>i.plan===p).length])));
 summaryBody.append(el('p','All plans reflect sample records, not billed revenue.','chart-caption'));
 g.append(card('Subscription distribution','Institutions by plan',summaryBody),card('Operational queue','Prioritise platform tasks',body(attentionList)));v.append(g);
 let recent=state.institutions.slice(0,5).map(i=>[pair(i.name,i.id),i.type,i.region,badge(i.status),i.plan,button('View',()=>institutionDialog(i.id))]);
 let section=card('Institutions at a glance','Fictional sample records, not connected to school data',table(['Institution','Type','Region','Status','Plan',''],recent),[link('View all','institutions')]);section.classList.add('section-card');v.append(section);
 let log=state.audit.slice(0,5).map(a=>[pair(a.action,a.target),new Date(a.time).toLocaleString('en-GH'),a.detail]);
 v.append(card('Recent workspace activity','Latest local changes',table(['Action','Time','Details'],log),[link('View audit','audit')]));
}
let requestedFilter=null;
function navigateTo(route,filter){requestedFilter={route,filter};goto(route)}
function consumeFilter(route){if(requestedFilter?.route!==route)return '';const f=requestedFilter.filter;requestedFilter=null;return f}
function searchField(placeholder){let l=el('div',undefined,'search'),i=el('input');i.type='search';i.placeholder=placeholder;i.setAttribute('aria-label',placeholder);l.append(i);return [l,i]}
function pick(options){let s=el('select');for(let opt of options)s.append(new Option(opt,opt));return s}
function directory(v,pendingOnly=false){
 const title=pendingOnly?'Institution onboarding':'Institutions';
 const currentFilter=consumeFilter(pendingOnly?'onboarding':'institutions');
 let rows=[];
 v.append(heading(title,pendingOnly?'Review sample registration requests and prepare institution setup.':'Manage the platform institution directory and local tenant status.',[button('Export CSV',()=>download('eduos-demo-institutions.csv',C.csv([['Institution','ID','Type','Region','Learners','Plan','Status'],...rows.map(i=>[i.name,i.id,i.type,i.region,i.learners,i.plan,i.status])]))),button('+ Add institution',addInstitution,'primary')]));
 const holder=el('div'),tools=el('div',undefined,'table-tools advanced-tools'),[s,q]=searchField('Search institutions or ID'),status=pick(pendingOnly?['Pending']:['All statuses',...C.STATUSES]),region=pick(['All regions',...C.REGIONS]),plan=pick(['All plans',...C.PLANS]);
 if(C.STATUSES.includes(currentFilter)&&!pendingOnly)status.value=currentFilter;
 status.setAttribute('aria-label','Institution status');region.setAttribute('aria-label','Region');plan.setAttribute('aria-label','Subscription plan');
 const count=el('p','','filter-count');count.setAttribute('role','status');
 tools.append(s,status,region,plan,button('Clear filters',()=>{q.value='';status.value=pendingOnly?'Pending':'All statuses';region.value='All regions';plan.value='All plans';show()}));holder.append(tools,count);
 const results=el('div');holder.append(results);
 function show(){rows=C.filterInstitutions(state,{query:q.value,status:status.value,region:region.value,plan:plan.value,pendingOnly});count.textContent=fmt(rows.length)+' matching institutions';results.replaceChildren(table(['Institution','Type','Region','Learners','Plan','Status','Action'],rows.map(i=>[pair(i.name,i.id),i.type,i.region,fmt(i.learners),i.plan,badge(i.status),button(pendingOnly?'Review':'View',()=>institutionDialog(i.id))])))}
 q.oninput=status.onchange=region.onchange=plan.onchange=show;show();v.append(card(title,pendingOnly?'Pending setup checklist':'Institution directory · demo only',holder))
}
function subscriptions(v){
 let rows=[];
 v.append(heading('Subscriptions','Track sample renewals and record billing status. No charges or live payments are made.',[button('Download CSV',()=>download('eduos-demo-subscriptions.csv',C.csv([['Institution','Plan','Billing','Renewal'],...rows.map(i=>[i.name,i.plan,i.billing,i.renewal])])))]));
 const m=C.metrics(state),ms=el('div',undefined,'metrics');ms.append(metric('Recorded paid',fmt(state.institutions.filter(i=>i.billing==='Paid').length),'Local records, no provider verification','✓'),metric('Trials',fmt(m.trial),'Trial institutions','T'),metric('Renewal attention',fmt(m.billing),'Overdue / unpaid near due','!'),metric('Plan types',fmt(C.PLANS.length),'Starter · Professional · Enterprise','P'));v.append(ms);
 const holder=el('div'),tools=el('div',undefined,'table-tools advanced-tools'),[s,q]=searchField('Search subscriptions'),billing=pick(['All billing','Needs attention','Paid','Unpaid','Overdue']),plan=pick(['All plans',...C.PLANS]);
 billing.setAttribute('aria-label','Billing status');plan.setAttribute('aria-label','Subscription plan');
 if(consumeFilter('subscriptions')==='Needs attention')billing.value='Needs attention';
 const count=el('p','','filter-count');count.setAttribute('role','status');
 tools.append(s,billing,plan,button('Clear filters',()=>{q.value='';billing.value='All billing';plan.value='All plans';show()}));holder.append(tools,count);
 const results=el('div');holder.append(results);
 function show(){rows=C.filterInstitutions(state,{query:q.value,billing:billing.value,plan:plan.value});count.textContent=fmt(rows.length)+' matching subscriptions';results.replaceChildren(table(['Institution','Plan','Billing','Renewal','Action'],rows.map(i=>[pair(i.name,i.id),i.plan,badge(i.billing),i.renewal||'Not set',button('Manage',()=>billingDialog(i.id))])))}
 q.oninput=billing.onchange=plan.onchange=show;show();v.append(card('Subscription register','Local billing records; not verified payment status',holder))
}
function support(v){
 v.append(heading('Support desk','Track sample requests with priority and resolution status.',[button('+ New ticket',newTicket,'primary')]));
 const holder=el('div'),tools=el('div',undefined,'table-tools advanced-tools'),[s,q]=searchField('Search ticket or institution'),status=pick(['All statuses','Open','Resolved']),priority=pick(['All priorities','Urgent','High','Normal']);
 if(consumeFilter('support')==='Open')status.value='Open';
 status.setAttribute('aria-label','Ticket status');priority.setAttribute('aria-label','Ticket priority');
 const count=el('p','','filter-count');count.setAttribute('role','status');
 tools.append(s,status,priority,button('Clear filters',()=>{q.value='';status.value='All statuses';priority.value='All priorities';show()}));holder.append(tools,count);
 const result=el('div');holder.append(result);
 function show(){let search=q.value.trim().toLowerCase(),rank={Urgent:0,High:1,Normal:2};let rows=state.tickets.filter(t=>(status.value==='All statuses'||t.status===status.value)&&(priority.value==='All priorities'||t.priority===priority.value)&&[t.subject,t.id,C.institution(state,t.institution).name].join(' ').toLowerCase().includes(search)).sort((a,b)=>(a.status==='Resolved')-(b.status==='Resolved')||rank[a.priority]-rank[b.priority]||b.date.localeCompare(a.date));count.textContent=fmt(rows.length)+' matching tickets';result.replaceChildren(table(['Ticket','Institution','Priority','Status','Opened','Action'],rows.map(t=>[pair(t.subject,t.id),C.institution(state,t.institution).name,t.priority,badge(t.status),t.date,button('View',()=>ticketDialog(t.id))])))}
 q.oninput=status.onchange=priority.onchange=show;show();v.append(card('Support requests','Demo inbox; no external messages are sent',holder))
}
function health(v){v.append(heading('System health','View integration readiness without implying live service status.'));v.append(el('p','No production telemetry is connected. The Control Room cannot verify actual uptime, school databases or external services.','notice'));let g=el('div',undefined,'service-grid');for(let [name,desc] of [['Tenant authentication','Server-side access and role checks'],['School database','Production tenant isolation and storage'],['Payments','Subscription payments and reconciliation'],['SMS & email','Communication provider delivery'],['Jarvis AI','Administrator assistant availability'],['Backups','Production backups and restore verification']]){let x=el('article',undefined,'card service');x.append(el('h3',name),badge('Not connected'),el('p',desc),el('p','Awaiting backend configuration and service telemetry.'));g.append(x)}v.append(g)}
function audit(v){
 let rows=[];
 v.append(heading('Audit logs','Local demonstration history. Production tamper-resistant logs require server integration.',[button('Export audit CSV',()=>download('eduos-demo-audit.csv',C.csv([['Timestamp','Action','Target','Details'],...rows.map(a=>[a.time,a.action,a.target,a.detail])])))]));
 const holder=el('div'),tools=el('div',undefined,'table-tools advanced-tools'),[s,q]=searchField('Search audit action, target or detail'),type=pick(['All actions',...new Set(state.audit.map(a=>a.action))]);type.setAttribute('aria-label','Audit action');
 const count=el('p','','filter-count');count.setAttribute('role','status');const result=el('div');
 tools.append(s,type,button('Clear filters',()=>{q.value='';type.value='All actions';show()}));holder.append(tools,count,result);
 function show(){const search=q.value.trim().toLowerCase();rows=state.audit.filter(a=>(type.value==='All actions'||a.action===type.value)&&[a.action,a.target,a.detail].join(' ').toLowerCase().includes(search));count.textContent=fmt(rows.length)+' matching events';result.replaceChildren(table(['Time','Action','Target','Details'],rows.map(a=>[new Date(a.time).toLocaleString('en-GH'),a.action,a.target,a.detail])))}
 q.oninput=type.onchange=show;show();v.append(card('Recent actions','Recorded for the current browser only',holder))
}
function settings(v){v.append(heading('Platform settings','Control Room preferences and integration boundaries.'));let grid=el('div',undefined,'settings-grid'),form=el('form',undefined,'card setting'),name=field('text',state.settings.platform),support=field('email',state.settings.support),region=field('text',state.settings.region);form.append(el('h3','Platform identity'),label('Display name',name),label('Demo support email',support),label('Operating region',region),submit('Save preferences'));form.onsubmit=e=>{e.preventDefault();update(s=>C.settings(s,{platform:name.value,support:support.value,region:region.value}),'Local preferences saved.')};let roles=el('section',undefined,'card setting');roles.append(el('h3','Platform access'),el('p','Role design only. This frontend does not grant or enforce production access.'),table(['Role','Scope'],[['Super admin','Platform operations'],['Support operator','Support cases'],['Billing operator','Subscription records'],['School admin','Separate school workspace']]));grid.append(form,roles);v.append(grid,el('p','Sample data is stored in this browser only. Authentication, provisioning, payment providers and service telemetry must be implemented and verified on the backend before deployment.','notice'))}
function render(){let k=current(),v=$('view');v.replaceChildren();$('crumb').textContent=views.find(x=>x[0]===k)[1];document.querySelectorAll('#navigation a').forEach(a=>{let active=a.hash==='#'+k;a.classList.toggle('active',active);if(active)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});let m=C.metrics(state);$('notif-count').textContent=String(m.pending+m.billing+m.tickets);if(storageIssue)v.append(el('p','Stored demo state could not be restored. Changes require browser storage.','notice'));({overview, institutions:v=>directory(v),onboarding:v=>directory(v,true),subscriptions,support,health,audit,settings}[k])(v)}
function dialog(title){$('dialog-title').textContent=title;let d=$('dialog-body');d.replaceChildren();if(!$('dialog').open)$('dialog').showModal();return d}
function close(){$('dialog').close()}
function field(type,value=''){let f=el('input');f.type=type;f.value=value;return f}
function label(text,field){let l=el('label',text);l.append(field);return l}
function submit(text){let b=el('button',text,'primary');b.type='submit';return b}
function form(d,fields,caption,fn){let f=el('form');f.append(...fields);let a=el('div',undefined,'actions');a.append(button('Cancel',close),submit(caption));f.append(a);f.onsubmit=e=>{e.preventDefault();fn()};d.append(f)}
function detail(items){let g=el('div',undefined,'detail-list');for(let [k,v] of items){let x=el('div');x.append(el('small',k),el('b',String(v??'Not set')));g.append(x)}return g}
function addInstitution(){let d=dialog('Add sample institution'),name=field('text'),type=pick(C.TYPES),region=pick(C.REGIONS),plan=pick(C.PLANS),learners=field('number','0'),contact=field('email');name.required=learners.required=true;learners.min=0;learners.step=1;contact.placeholder='admin@example.invalid';form(d,[el('p','Create a fictional tenant draft. This does not provision a real school or send invitations.'),label('Institution name',name),label('Institution type',type),label('Region',region),label('Subscription plan',plan),label('Sample learner count',learners),label('Contact email (optional)',contact)],'Create draft',()=>{if(update(s=>C.add(s,{name:name.value,type:type.value,region:region.value,plan:plan.value,learners:learners.value,contact:contact.value}),'Institution draft added.')){close();goto('onboarding')}})}
function institutionDialog(id){let i=C.institution(state,id),d=dialog(i.name);d.append(el('p','Fictional platform tenant • '+i.id),detail([['Status',i.status],['Institution type',i.type],['Region',i.region],['Learners',fmt(i.learners)],['Plan',i.plan],['Contact',i.contact||'Not set']]));let status=pick(C.STATUSES);status.value=i.status;let reason=el('textarea');reason.required=true;form(d,[el('p','Change the local tenant status. This does not modify access to any real School Administration portal.'),label('New demo status',status),label('Reason for status change',reason)],'Save local status',()=>{if(update(s=>C.changeStatus(s,id,status.value,reason.value),'Local status updated.'))close()})}
function billingDialog(id){let i=C.institution(state,id),d=dialog('Subscription · '+i.name),plan=pick(C.PLANS),status=pick(['Paid','Unpaid','Overdue']),renewal=field('date',i.renewal);plan.value=i.plan;status.value=i.billing;form(d,[el('p','Record a fictional billing state. No payment request or charge will occur.'),label('Plan',plan),label('Billing status',status),label('Renewal date',renewal)],'Save local record',()=>{if(update(s=>C.billing(s,id,{plan:plan.value,billing:status.value,renewal:renewal.value}),'Subscription updated locally.'))close()})}
function newTicket(){let d=dialog('Create support ticket'),instit=el('select');for(let i of state.institutions)instit.append(new Option(i.name,i.id));let subject=field('text'),priority=pick(['Normal','High','Urgent']),note=el('textarea');subject.required=note.required=true;form(d,[el('p','Create a local demo ticket. Nothing is sent to the school.'),label('Institution',instit),label('Subject',subject),label('Priority',priority),label('Request details',note)],'Create demo ticket',()=>{if(update(s=>C.createTicket(s,{institution:instit.value,subject:subject.value,priority:priority.value,note:note.value}),'Support ticket created.'))close()})}
function ticketDialog(id){let t=state.tickets.find(t=>t.id===id),d=dialog(t.subject);d.append(detail([['Institution',C.institution(state,t.institution).name],['Priority',t.priority],['Status',t.status],['Date',t.date]]),el('p',t.note));let status=pick(['Open','Resolved']),reason=el('textarea');status.value=t.status;reason.required=true;form(d,[label('New status',status),label('Resolution / reopening note',reason)],'Update ticket',()=>{if(update(s=>C.ticketStatus(s,id,status.value,reason.value),'Support ticket updated.'))close()})}
function download(name,text){let url=URL.createObjectURL(new Blob([text],{type:'text/csv;charset=utf-8'})),a=el('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function searchWorkspace(){
 const d=dialog('Search Control Room'),[wrap,input]=searchField('Search institutions, tickets or pages');
 const results=el('div',undefined,'global-results');d.append(wrap,results);
 function show(){
  const q=input.value.trim().toLowerCase();results.replaceChildren();
  const matches=[
   ...views.filter(x=>!q||x[1].toLowerCase().includes(q)).map(([route,title])=>[title,'Page',()=>{close();goto(route)}]),
   ...(q?C.filterInstitutions(state,{query:q}).map(i=>[i.name,i.region+' · '+i.status,()=>institutionDialog(i.id)]):[]),
   ...(q?state.tickets.filter(t=>[t.subject,t.id,C.institution(state,t.institution).name].join(' ').toLowerCase().includes(q)).map(t=>[t.subject,'Support · '+t.status,()=>ticketDialog(t.id)]):[])
  ].slice(0,20);
  if(!matches.length){results.append(el('p','No matching workspace records.','empty'));return}
  for(const [title,subtitle,fn] of matches){let b=button('',fn,'search-result');b.append(pair(title,subtitle),el('span','›'));results.append(b)}
 }
 input.oninput=show;show();input.focus();
}
$('global-search').onclick=searchWorkspace;
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();searchWorkspace()}});
window.addEventListener('storage',e=>{if(e.key!==key)return;try{state=e.newValue?C.validate(JSON.parse(e.newValue)):C.initial();storageIssue=false;if($('dialog').open){close();toast('Workspace updated in another tab. Reopen the record before changing it.')}render()}catch{storageIssue=true;render()}});
$('close').onclick=close;$('notifications').onclick=()=>{let d=dialog('Operational alerts'),m=C.metrics(state),a=el('div',undefined,'attention');for(let [title,desc,n,route] of [['Onboarding pending','Sample institution drafts',m.pending,'onboarding'],['Subscription attention','Overdue / near-due unpaid',m.billing,'subscriptions'],['Open support cases','Sample tickets',m.tickets,'support']]){let b=attention(title,desc,n,route);b.onclick=()=>{close();goto(route)};a.append(b)}d.append(a)};
for(let [k,title,path] of views){let a=link('',k,'');a.append(icon(path),el('span',title));a.onclick=()=>{$('mobile-nav').setAttribute('aria-expanded','false');document.querySelector('.sidebar').classList.remove('open')};$('navigation').append(a)}
$('mobile-nav').onclick=()=>{let open=document.querySelector('.sidebar').classList.toggle('open');$('mobile-nav').setAttribute('aria-expanded',String(open))};window.addEventListener('hashchange',()=>{render();window.scrollTo(0,0)});render();
