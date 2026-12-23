(() => {
'use strict';

const tasks = new Set(['attendance', 'fees', 'weekly', 'queue']);
const amount = v => 'GH\u20B5' + (v / 100).toLocaleString('en-GH', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const rate = (n, d) => d ? (100 * n / d).toFixed(1) + '%' : 'No registers recorded';
const count = (rows, key) => rows.reduce((n, x) => n + x[key], 0);
function validate(data) {
  const nat = n => Number.isSafeInteger(n) && n >= 0;
  const has = (obj, keys) => !!obj && keys.every(key => nat(obj[key]));
  const day = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value);
  if (data?.schema_version !== 1 || data.mode !== 'local-demo' ||
      !day(data.day) || !data.school || typeof data.school.display_name !== 'string' ||
      !Array.isArray(data.classes) || !data.classes.every(x => typeof x.name === 'string' &&
        has(x,['enrolled','marked','present','late','absent']) && x.marked <= x.enrolled &&
        x.present+x.late+x.absent === x.marked) ||
      !has(data.fees,['billed','paid','outstanding','accounts','collected_today']) ||
      !has(data.weekly,['marked_days','marked','attended','collected']) || !day(data.weekly.start) ||
      data.weekly.attended > data.weekly.marked || !has(data.office_queue,['admissions','results','checkouts'])) {
    throw new Error('EduOS returned an incompatible demo report. Update the local EduOS server.');
  }
  return data;
}
function report(data, task) {
  validate(data);
  if (!tasks.has(task)) throw new Error('Unsupported report');
  const {classes,fees,weekly,office_queue:q,day} = data;
  const enrolled=count(classes,'enrolled'), marked=count(classes,'marked'), present=count(classes,'present'), late=count(classes,'late');
  const incomplete=classes.filter(x=>x.marked<x.enrolled);
  let lines, title;
  if (task==='attendance') {
    title='Attendance | '+day;
    lines=[marked+' of '+enrolled+' learners marked; '+present+' present, '+late+' late, '+count(classes,'absent')+' absent.',
      'Attendance among marked learners: '+rate(present+late,marked),
      classes.length === 0 ? 'No enrolled classes.' : incomplete.length ? 'Incomplete registers: '+incomplete.map(x=>x.name+' ('+x.marked+'/'+x.enrolled+')').join('; ') : 'All enrolled class registers are complete.',
      'Unmarked learners are not counted as absent.'];
  } else if (task==='fees') {
    title='Fees and collections | '+day;
    lines=[amount(fees.outstanding)+' outstanding across '+fees.accounts+' learner accounts.',
      amount(fees.paid)+' received against '+amount(fees.billed)+' in current demo fees.',
      amount(fees.collected_today)+' received on the selected day.',
      'Confirmed recorded payments only; pending checkouts are excluded.'];
  } else if (task==='weekly') {
    title='Seven-day briefing | '+weekly.start+' to '+day;
    lines=['Learner attendance among marked entries: '+rate(weekly.attended,weekly.marked)+' ('+weekly.marked_days+' days with registers).',
      amount(weekly.collected)+' in recorded fee receipts for the period.',
      'Current office queue: '+q.admissions+' admissions, '+q.results+' unpublished results and '+q.checkouts+' pending checkouts.'];
  } else {
    title='Office action queue | '+day;
    lines=[q.admissions+' admission enquiries or reviews.',q.results+' learner-term results awaiting publication.',q.checkouts+' pending payment checkouts.',
      'Review these inside EduOS. Jarvis cannot change school records in this release.'];
  }
  const cabs=count(classes,'absent');
  const plural=(n,one,many=one+'s')=>n===1?one:many;
  let summary,next;
  if(task==='attendance'){
    summary=enrolled===0?'Principal, there are no enrolled classes in this demo yet.':marked===0?'Principal, none of the '+enrolled+' enrolled learners have been marked today. That does not mean they are absent; the registers still need to be submitted.':'Principal, '+marked+' of '+enrolled+' learners have been marked today. '+(present+late)+' attended, including '+late+' late, and '+cabs+' were recorded absent. Attendance among the marked learners is '+rate(present+late,marked)+'.';
    next=incomplete.length?'I would start by checking '+incomplete.length+' incomplete '+plural(incomplete.length,'class','classes')+': '+incomplete.map(c=>c.name).join(', ')+'.':'All available registers are complete. I can check the fees or office queue next.';
  }else if(task==='fees'){
    summary='Principal, there is '+amount(fees.outstanding)+' outstanding across '+fees.accounts+' learner '+plural(fees.accounts,'account')+'. '+amount(fees.collected_today)+' has been received today.';
    next=fees.outstanding?'I suggest reviewing the outstanding balances in the finance area before sending any reminders.':'There are no outstanding balances in the current demo records.';
  }else if(task==='weekly'){
    summary='Here is the seven-day picture, Principal. '+(weekly.marked?'Attendance among marked entries is '+rate(weekly.attended,weekly.marked)+' across '+weekly.marked_days+' recorded '+plural(weekly.marked_days,'day')+'.':'There are no marked registers for this period.')+' Fees recorded over the period total '+amount(weekly.collected)+'.';
    next='The office currently has '+q.admissions+' pending '+plural(q.admissions,'admission')+', '+q.results+' unpublished '+plural(q.results,'result')+', and '+q.checkouts+' pending '+plural(q.checkouts,'checkout')+'.';
  }else{
    summary='Principal, the office queue has '+q.admissions+' pending admission '+plural(q.admissions,'item')+', '+q.results+' unpublished '+plural(q.results,'result')+' and '+q.checkouts+' pending payment '+plural(q.checkouts,'checkout')+'.';
    next=(q.admissions+q.results+q.checkouts)?'I would review these items in EduOS, starting with any that are time-sensitive.':'There is nothing pending in the current demo office queue.';
  }
  const explanation={
    attendance:'The registers cover '+marked+' of '+enrolled+' enrolled learners. Only marked entries count toward attendance rates, so the unmarked learners must not be treated as absent.',
    fees:'The outstanding figure is the current recorded balance, not an estimate of future collections. Pending checkouts do not count as confirmed receipts.',
    weekly:'The seven-day view includes only '+weekly.marked_days+' days with recorded registers, so it measures marked entries rather than every enrolled learner on every day.',
    queue:'The queue counts items needing an administrative review. No item is changed or submitted by the assistant.'
  }[task];
  return {school:data.school.display_name, day, title, summary, speech:summary+' '+next, next, explanation, lines:[...lines,'Source: authenticated local EduOS demonstration (not live school data).']};
}


const mutate=/\b(change|move|reschedule|delete|edit|release|mark|send|update|schedule|set|add|cancel|remove|approve|adjust|pay|record|submit|publish)\b/i;
function localIntent(question){
  if(mutate.test(question))return 'unsupported';
  if(/\b(weekly|briefing|summary|week)\b/i.test(question))return 'weekly';
  if(/\b(attendance|registers?|absent|classes|late)\b/i.test(question))return 'attendance';
  if(/\b(fees?|outstanding|collect(?:ed|ion)?|owes?|payment)\b/i.test(question))return 'fees';
  if(/\b(admissions?|results?|queue|checkouts?|attention)\b/i.test(question))return 'queue';
  if(/^(hello|hi|hey|good morning|good afternoon)[!.\s]*$/i.test(question))return 'greeting';
  return 'unsupported';
}



const SUPPORTED=new Set(['attendance','fees','weekly','queue']);
const personal=/\b(individual|named|student id|address|phone|email|password|private record|personal record|student name)\b/i;
const REPEAT=/^(?:please )?(?:repeat(?: that)?|say (?:that|it) again|tell me more|more details|explain (?:that|it)|what does (?:that|it) mean|what should (?:i|we) do(?: next)?|what now|what about (?:that|it))$/i;
function normalize(s){return s.trim().replace(/[.!?]+$/,'').replace(/^(?:hey |hi )?jarvis[,: ]+/i,'').trim();}
class SchoolDialogue {
  #last='';
  reset(){this.#last='';}
  remember(task){if(SUPPORTED.has(task))this.#last=task;}
  async ask(question,ai,loadReport){
    if(typeof question!=='string'||!question.trim()||question.length>240)throw Error('Enter a question up to 240 characters.');
    const q=normalize(question);
    const message=(title,text)=>({kind:'conversation',title,lines:[text],speech:text});
    if(!q||/^(hello|hi|hey|good (morning|afternoon|evening)|how are you(?: doing)?|let'?s work|are you there|wake up)$/i.test(q))return message('Good to see you, Principal.','I am here and ready. What would you like to check about the school?');
    if(/^(?:thanks|thank you|thank you so much|well done|great|nice|okay|ok|alright)(?:,? jarvis)?$/i.test(q))return message('Anytime, Principal.','You are welcome. Just ask whenever you need another school update.');
    if(/^(?:what is your name|who are you|what can you do|how can you help(?: me)?|what do you know)$/i.test(q))return message('Your school assistant','I am Jarvis, your EduOS companion. I can check attendance, fee balances, weekly performance and the office queue. I will give you the figures from EduOS, and tell you what needs attention.');
    if(/^(?:stop|stop listening|go to sleep|sleep|goodbye|bye|that is all|that's all|we are done)$/i.test(q))return {...message('Standing by','Of course, Principal. I will be here when you need me.'),endConversation:true};
    if(mutate.test(q)||personal.test(q))return message('Read-only assistant','I cannot make that change or access an individual student record. I can review school-wide information and help you decide what to do in EduOS.');
    let task, local, source='local question matching', followup=false;
    if(REPEAT.test(q)||/^(?:and )?(?:how many|how much|which ones|what should i do next)$/i.test(q)){
      if(!this.#last)return message('What would you like to check?','I can look at attendance, outstanding fees, the weekly briefing or pending office tasks. Which one should I start with?');
      task=this.#last;source='conversation context';followup=true;
    }else{
      local=localIntent(q);
      if(ai?.connected){
        try{task=await ai.classify(q);source='Gemini intent routing';}
        catch(error){if(SUPPORTED.has(local)){task=local;source='local fallback (Gemini unavailable)';}else throw error;}
      }else task=local;
      if(task==='greeting')return message('I am ready, Principal.','How may I help you with the school today?');
      if(!SUPPORTED.has(task)&&SUPPORTED.has(local))task=local;
    }
    if(!SUPPORTED.has(task))return message('How can I help?','I can help with school-wide attendance, fees, the last seven days and pending office work. Could you tell me which area you mean?');
    let report=await loadReport(task);this.#last=task;
    if(followup && /\b(what should|what now|next)\b/i.test(q)){
      report={...report,summary:report.next,next:report.explanation,speech:'Certainly, Principal. '+report.next+' '+report.explanation};
    }else if(followup && /\b(explain|more|details|mean|which ones)\b/i.test(q)){
      report={...report,summary:report.explanation,next:report.next,speech:'Of course, Principal. '+report.explanation+' '+report.next};
    }
    return {kind:'report',report,source,usingAI:source==='Gemini intent routing'};
  }
}


const SAFE=new Set(('hello hi hey good morning afternoon evening please jarvis show tell give get me the our school daily today attendance attend registers register incomplete missing submitted present absent absence late lateness punctuality class classes pupils learners students how many count summary weekly week briefing days seven fees fee outstanding unpaid overdue collected collections receipts receipt revenue balances balance payment payments owing owes debt finance admissions admission applications application pending results result queue tasks action office checkouts checkout attention report reports performance what which are is have has need needs not status total overview compare trend this last').split(' '));
function safeQuestion(value){return (value.toLowerCase().match(/[a-z]+/g)||[]).filter(word=>SAFE.has(word)).slice(0,32).join(' ');}

if (typeof module !== "undefined") module.exports={SchoolDialogue,report,safeQuestion};
else window.SchoolJarvisCore={SchoolDialogue,report,safeQuestion};

})();
