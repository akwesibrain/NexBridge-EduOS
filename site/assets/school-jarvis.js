(() => {
  'use strict';
  const icon=document.querySelector('#school-jarvis-launcher'), shell=document.querySelector('#admin-main');
  if(!icon||!shell||!window.SchoolJarvisCore||document.querySelector('#school-jarvis-panel'))return;
  const {SchoolDialogue,report,safeQuestion}=window.SchoolJarvisCore;
  let dialogue=new SchoolDialogue();
  // Keep the launcher independent of topbar clipping and nested sticky containers.
  document.body.append(icon);
  const panel=document.createElement('section');
  panel.id='school-jarvis-panel';panel.hidden=true;panel.setAttribute('aria-labelledby','sj-title');panel.setAttribute('role','dialog');panel.setAttribute('aria-modal','true');
  panel.innerHTML='<header class="sj-header"><div class="sj-brand"><span class="sj-orb" aria-hidden="true"></span><div><h2 id="sj-title">JARVIS <span>AI</span></h2><p>NEXBRIDGE / SCHOOL INTELLIGENCE</p></div></div><div class="sj-state" role="status">Checking server connection when opened</div><div class="sj-clock"><strong id="sj-clock">--:--</strong><small>ACCRA / GMT</small></div><button type="button" class="sj-close" aria-label="Close Jarvis"><span aria-hidden="true">&#8592;</span> Back to EduOS</button></header><main class="sj-cockpit"><aside class="sj-left"><div class="sj-section-label"><span>01</span> SCHOOL COMMANDS</div><h3>Quick reports</h3><p>Access your school intelligence without leaving EduOS.</p><div class="sj-prompts" aria-label="Suggested questions"></div><div class="sj-security"><i></i><div><strong>School workspace</strong><small>Authenticated session<br>Read-only demo reports</small></div></div></aside><section class="sj-center" aria-label="Jarvis voice interface"><div class="sj-kicker">NEXBRIDGE TECHNOLOGY <span>/</span> EDUOS</div><div class="sj-reactor" aria-hidden="true"><div class="sj-grid"></div><div class="sj-ring ring-outer"></div><div class="sj-ring ring-ticks"></div><div class="sj-ring ring-inner"></div><div class="sj-gyro gyro-a"></div><div class="sj-gyro gyro-b"></div><div class="sj-gyro gyro-c"></div><div class="sj-core"><i></i></div><div class="sj-platform"></div></div><div class="sj-assistant-name">J.A.R.V.I.S.</div><div class="sj-live" id="sj-live">STANDING BY</div><p class="sj-greeting">How may I assist you, Principal?</p><div class="sj-wave" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><form class="sj-form"><input maxlength="240" aria-label="Ask Jarvis" placeholder="Ask about your school..." autocomplete="off" required><button type="button" class="sj-mic" title="Speak using on-device recognition" aria-label="Speak to Jarvis">&#127908;</button><button type="submit">Ask</button></form></section><section class="sj-response" aria-label="Jarvis answers"><div class="sj-section-label"><span>02</span> INTELLIGENCE FEED</div><div class="sj-response-head"><h3>Conversation</h3><button type="button" class="sj-clear">Clear</button></div><div class="sj-thread" role="log" aria-live="polite" aria-relevant="additions"></div></section></main><footer class="sj-footer"><span><i></i> EDUOS SCHOOL ADMINISTRATION &middot; DEMO</span><div><button type="button" class="sj-speech" aria-pressed="false">Voice off</button><button type="button" class="sj-fullscreen">Full screen</button></div><span>ESC TO RETURN</span></footer>';
  document.body.append(panel);
  const $=s=>panel.querySelector(s), thread=$('.sj-thread'), input=$('input'), form=$('form'), state=$('.sj-state'), mic=$('.sj-mic'), speech=$('.sj-speech');
  let busy=false, epoch=0, ready=false, recording=null, voice=false, controller=null;
  let fullscreenOwned=false, clockTimer=null, priorInert=[];
  function updateClock(){const d=new Date();$('#sj-clock').textContent=d.toLocaleTimeString('en-GB',{timeZone:'Africa/Accra',hour:'2-digit',minute:'2-digit',second:'2-digit'});}
  function phase(name,label){panel.dataset.phase=name;$('#sj-live').textContent=label;}
  function message(text,user=false,detail=null,source=''){
    const node=document.createElement('div');node.className='sj-message'+(user?' user':'');
    const p=document.createElement('p');p.textContent=text;node.append(p);
    if(detail){const next=document.createElement('p');next.textContent=detail.next;node.append(next);const details=document.createElement('details'),summary=document.createElement('summary'),list=document.createElement('ul');summary.textContent='View report details';detail.lines.forEach(line=>{const li=document.createElement('li');li.textContent=line;list.append(li);});details.append(summary,list);node.append(details);}
    if(source){const small=document.createElement('small');small.textContent=source;node.append(small);}
    thread.append(node);thread.scrollTop=thread.scrollHeight;
  }
  function greet(){message('Hello, Principal. I am Jarvis. Ask me about attendance, outstanding fees, the last seven days or pending office tasks.');}
  greet();
  async function request(path,options={}){
    const result=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',...options});
    if(result.status===401||result.status===403)throw Error('Your school session has expired. Sign in again to use Jarvis.');
    if(!result.ok)throw Error('The school server is unavailable. Please try again.');
    return result.json();
  }
  async function status(){
    try{const result=await request('/api/admin/jarvis-ai');ready=result.configured===true;state.dataset.ready=String(ready);state.textContent=ready?'Connected · Managed school AI':'Connected · Local school reports';}
    catch(error){ready=false;state.dataset.ready='false';state.textContent=error.message;}
  }
  function stopVoice(){phase('idle','STANDING BY');if(recording){const current=recording;recording=null;current.cancel();}mic.textContent='🎙';mic.disabled=busy;mic.setAttribute('aria-label','Speak to Jarvis');if('speechSynthesis' in window)window.speechSynthesis.cancel();}
  function enterFullscreen(){if(panel.hidden||!panel.requestFullscreen||document.fullscreenElement)return;panel.requestFullscreen().then(()=>{fullscreenOwned=true;$('.sj-fullscreen').textContent='Window mode';}).catch(()=>{});}
  function toggle(open){
    if(open===!panel.hidden)return;
    panel.hidden=!open;icon.setAttribute('aria-expanded',String(open));icon.title=open?'Close Jarvis AI':'Open Jarvis AI';document.body.classList.toggle('sj-open',open);
    if(open){priorInert=[...document.body.children].filter(e=>e!==panel&&e.tagName!=='SCRIPT'&&e.tagName!=='STYLE').map(e=>[e,e.inert]);priorInert.forEach(([e])=>e.inert=true);updateClock();clockTimer=setInterval(updateClock,1000);status();phase('idle','STANDING BY');input.focus();enterFullscreen();}
    else{stopVoice();clearInterval(clockTimer);clockTimer=null;priorInert.forEach(([e,value])=>e.inert=value);priorInert=[];if(document.fullscreenElement===panel){fullscreenOwned=false;document.exitFullscreen().catch(()=>{});}icon.focus();}
  }
  $('.sj-fullscreen').addEventListener('click',()=>{if(document.fullscreenElement===panel){fullscreenOwned=false;document.exitFullscreen().catch(()=>{});}else enterFullscreen();});
  document.addEventListener('fullscreenchange',()=>{const own=document.fullscreenElement===panel;$('.sj-fullscreen').textContent=own?'Window mode':'Full screen';if(!own&&fullscreenOwned){fullscreenOwned=false;if(!panel.hidden)toggle(false);}});
  icon.addEventListener('click',()=>toggle(panel.hidden));$('.sj-close').addEventListener('click',()=>toggle(false));
  document.addEventListener('keydown',e=>{if(panel.hidden)return;if(e.key==='Escape'&&!document.querySelector('dialog[open]')){e.preventDefault();toggle(false);}else if(e.key==='Tab'){const nodes=[...panel.querySelectorAll('button:not(:disabled),input:not(:disabled),summary')].filter(el=>el.getClientRects().length);const first=nodes[0],last=nodes[nodes.length-1];if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}}});
  function setBusy(value){busy=value;phase(value?'thinking':'idle',value?'PROCESSING REQUEST':'STANDING BY');form.querySelector('[type=submit]').disabled=value;panel.querySelectorAll('.sj-prompts button').forEach(b=>b.disabled=value);mic.disabled=value;}
  function speak(text){if(!voice||panel.hidden||!('speechSynthesis' in window))return;const v=speechSynthesis.getVoices().find(v=>v.localService&&v.lang.startsWith('en'));if(!v){state.textContent='No installed local English voice';return;}speechSynthesis.cancel();const utterance=new SpeechSynthesisUtterance(text);utterance.voice=v;utterance.lang=v.lang;utterance.rate=.96;utterance.onstart=()=>phase('speaking','RESPONDING');utterance.onend=utterance.onerror=()=>phase('idle','STANDING BY');speechSynthesis.speak(utterance);}
  async function ask(value){
    const text=value.trim();if(busy||!text)return;
    input.value='';message(text,true);setBusy(true);
    const turn=++epoch;const activeDialogue=dialogue;controller=new AbortController();const signal=controller.signal;
    const ai={connected:ready,classify:async question=>{const keywords=safeQuestion(question);if(!keywords)return 'unsupported';const response=await request('/api/admin/jarvis-intent',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({keywords}),signal});return response.intent;}};
    const thinking=document.createElement('div');thinking.className='sj-message';thinking.textContent='Checking school records…';thread.append(thinking);thread.scrollTop=thread.scrollHeight;
    try{
      const answer=await activeDialogue.ask(text,ai,async task=>report(await request('/api/admin/jarvis-report',{signal}),task));
      if(turn!==epoch)return;
      thinking.remove();
      if(answer.kind==='report'){message(answer.report.summary,false,answer.report,answer.usingAI?'Gemini routing · EduOS records':'EduOS records · '+answer.source);speak(answer.report.speech);}
      else{message(answer.lines.join('\n'));speak(answer.speech);}
    }catch(error){if(turn===epoch){thinking.remove();message(error.message||'Jarvis could not complete the request.');}}
    finally{if(turn===epoch){setBusy(false);controller=null;}}
  }
  form.addEventListener('submit',e=>{e.preventDefault();ask(input.value);});
  for(const [label,q] of [['Attendance','Show today’s attendance'],['Fees','Show outstanding fees'],['Weekly briefing','Give me the weekly briefing'],['Office queue','Show pending office tasks']]){
    const b=document.createElement('button');b.type='button';b.textContent=label;b.setAttribute('aria-label',label);b.addEventListener('click',()=>ask(q));$('.sj-prompts').append(b);
  }
  $('.sj-clear').addEventListener('click',()=>{epoch++;controller?.abort();controller=null;dialogue=new SchoolDialogue();stopVoice();thread.replaceChildren();greet();setBusy(false);});
  speech.addEventListener('click',()=>{voice=!voice;speech.textContent=voice?'Voice on':'Voice off';speech.setAttribute('aria-pressed',String(voice));if(!voice&&'speechSynthesis' in window)speechSynthesis.cancel();});
  // Audio is captured only after an explicit click; it stays on the local EduOS
  // server and never reaches Gemini or a browser speech recognition service.
  mic.title='Start or stop local voice input';
  function wav(samples,rate){
    const count=Math.min(192000,Math.floor(samples.length*16000/rate));
    const bytes=new ArrayBuffer(44+count*2),v=new DataView(bytes);
    const str=(offset,value)=>[...value].forEach((ch,i)=>v.setUint8(offset+i,ch.charCodeAt(0)));
    str(0,'RIFF');v.setUint32(4,36+count*2,true);str(8,'WAVE');str(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,count*2,true);
    for(let i=0;i<count;i++){const value=Math.max(-1,Math.min(1,samples[Math.floor(i*rate/16000)]||0));v.setInt16(44+i*2,value<0?value*32768:value*32767,true);}
    return bytes;
  }
  mic.addEventListener('click',async()=>{
    if(recording){recording.finish();return;}
    if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder||!window.AudioContext){message('Microphone capture is unavailable in this browser. You can type your question.');return;}
    const session={cancelled:false,stream:null,rec:null,timer:null,abort:null,ctx:null,finish(){if(this.rec?.state==='recording')this.rec.stop();},cancel(){this.cancelled=true;clearTimeout(this.timer);this.abort?.abort();if(this.rec?.state==='recording')this.rec.stop();this.stream?.getTracks().forEach(t=>t.stop());this.ctx?.close().catch(()=>{});}};
    recording=session;mic.disabled=true;phase('thinking','CONNECTING MICROPHONE');state.textContent='Checking local voice service…';
    try{
      const availability=await request('/api/admin/jarvis-voice');
      if(session.cancelled||panel.hidden)return;
      if(!availability.configured)throw Error('Local speech service is not installed. Type your question instead.');
      session.stream=await navigator.mediaDevices.getUserMedia({audio:true});
      if(session.cancelled||panel.hidden){session.cancel();return;}
      const chunks=[];session.rec=new MediaRecorder(session.stream);
      session.rec.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
      session.rec.onerror=()=>{session.cancel();if(recording===session){recording=null;mic.disabled=false;mic.textContent='🎙';message('Recording stopped. Try again or type your question.');status();}};
      session.rec.onstop=async()=>{
        clearTimeout(session.timer);session.stream?.getTracks().forEach(t=>t.stop());
        if(session.cancelled||recording!==session||panel.hidden)return;
        mic.disabled=true;phase('thinking','TRANSCRIBING');state.textContent='Transcribing locally…';phase('thinking','TRANSCRIBING');
        try{
          session.ctx=new AudioContext();const decoded=await session.ctx.decodeAudioData(await new Blob(chunks,{type:session.rec.mimeType}).arrayBuffer());
          if(session.cancelled||panel.hidden)return;
          const audio=wav(decoded.getChannelData(0),decoded.sampleRate);await session.ctx.close();session.ctx=null;
          session.abort=new AbortController();
          const result=await request('/api/admin/jarvis-voice',{method:'POST',headers:{'Content-Type':'audio/wav'},body:audio,signal:session.abort.signal});
          if(session.cancelled||panel.hidden)return;
          if(result.text){voice=true;speech.textContent='Voice on';speech.setAttribute('aria-pressed','true');await ask(result.text);}
          else message('I could not hear a clear question. Try again or type.');
        }catch(error){if(!session.cancelled)message(error.message||'Voice recognition could not finish.');}
        finally{if(recording===session){recording=null;phase('idle','STANDING BY');mic.textContent='🎙';mic.setAttribute('aria-label','Speak to Jarvis');mic.disabled=busy;status();}session.ctx?.close().catch(()=>{});}
      };
      session.rec.start();phase('listening','LISTENING');session.timer=setTimeout(()=>session.finish(),12000);
      mic.disabled=false;mic.textContent='■';mic.setAttribute('aria-label','Stop recording');state.textContent='Listening · tap to finish';phase('listening','LISTENING');
    }catch(error){session.cancel();if(recording===session){recording=null;mic.disabled=false;mic.textContent='🎙';message(error.message||'Microphone unavailable.');status();}}
  });
  window.addEventListener('pagehide',()=>{epoch++;controller?.abort();dialogue.reset();stopVoice();});
})();
