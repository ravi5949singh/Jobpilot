const $=id=>document.getElementById(id),click=(id,fn)=>$(id).onclick=fn,txt=(id,x)=>$(id).textContent=x
const icons={plane:"M2 10 22 2 14 22 10 14Z M10 14 22 2",file:"M5 2H14L19 7V22H5Z M14 2V7H19 M9 12H15 M9 16H15",clock:"M12 2A10 10 0 1 0 12.01 2 M12 6V12L16 14",gear:"M3 7H9M13 7H21M3 17H13M17 17H21M9 4H13V10H9ZM13 14H17V20H13Z",upload:"M12 16V3M6 9L12 3 18 9 M4 15V21H20V15",mail:"M2 5H22V19H2Z M2 5L12 13 22 5"}
const icon=k=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="'+icons[k]+'"/></svg>'
document.querySelectorAll('[data-i]').forEach(i=>i.innerHTML=icon(i.dataset.i))
let s,historyView=false,limit=5,key=''
const esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
async function api(a,d={}){
 const res=await fetch('/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)})
 const out=await res.json()
 if(!res.ok)throw Error(out.error)
 return out
}
async function refresh(){
 try{s=await api('state');render()}catch(e){txt('notice','Connection lost. Reopen Start.cmd if needed.')}
}
function render(){
 const rows=s.rows.filter(r=>['Sent','Bounced'].includes(r.status)===historyView),ready=s.rows.filter(r=>r.status==='Ready').length
 txt('title',historyView?'Sent history':'Outreach')
 $('home').className=historyView?'':'current';$('history').className=historyView?'current':''
 document.querySelector('.hero').hidden=historyView
 txt('status',s.running?'Agent active':'Agent idle');$('status').className=s.running?'on':''
 txt('file',s.file||'Upload your PDF');txt('account',s.account||'Connect account');txt('today',s.today+' of '+s.limit+' emails')
 let [h,p,b,f]=s.running?['Sending your applications',ready+' left in the queue. Keep JobPilot running.','Pause agent',async()=>{await api('pause');refresh()}]:
 !s.file?['Start with your resume','JobPilot uses your skills and projects to write a personal email for each recruiter.','Upload resume',resume]:
 !ready?['Who would you like to reach?','Find hiring contacts matching your skills or add your own.','Find contacts',discover]:
 !s.account?['Your drafts are ready','Connect your Gmail account to send applications with your resume attached.','Connect Gmail',gmail]:
 ['Ready for takeoff',ready+' personalized emails are ready. Review your queue before sending.','Start agent',run]
 txt('headline',h);txt('intro',p);$('start').innerHTML='<i>'+icon(!s.file?'upload':'plane')+'</i>'+b;click('start',f)
 const scheduled=s.rows.filter(r=>r.follow==='Scheduled')
 $('schedule').hidden=!scheduled.length
 if(scheduled.length){
 const waiting=scheduled.filter(r=>!s.read||r.sender!==s.account).length
 $('schedule').innerHTML='<span>'+scheduled.length+' follow-up(s) '+(s.paused?'paused':'scheduled')+(waiting?' · '+waiting+' need the original Gmail with read access':'')+'</span><button id="hold">'+(s.paused?'Resume':'Pause')+' follow-ups</button>'
 click('hold',async()=>{await api('hold',{paused:!s.paused});refresh()})
 }
 const bounced=s.rows.filter(r=>r.status==='Bounced').length
 const warning=s.account&&!s.read?'Reconnect Gmail with read access for bounce checks.':s.bounceError?'Bounce check failed. Check Gmail directly. JobPilot will retry the check.':''
 const held=s.rows.filter(r=>['Review','Blocked'].includes(r.status)).length
 txt('notice',[s.notice,held?held+' held for Reddit screening. Open Review for details.':'',bounced?bounced+' bounced. See Sent history for failed addresses.':'',warning].filter(Boolean).join(' '));txt('queue',(historyView?'Send attempts':'Outreach queue')+'  ·  '+rows.length)
 $('actions').hidden=historyView||s.running
 $('list').innerHTML=rows.length?'<div class="row"><div>CONTACT</div><div>ROLE & COMPANY</div><div>STATUS</div><div>EMAIL</div></div>'+rows.map(r=>'<div class="row"><div><span>'+esc(r.name||'Hiring team')+'</span><small>'+esc(r.email)+'</small></div><div>'+esc(r.role)+'<small>'+esc(r.company)+'</small></div><div class="pill">'+esc(r.status==='Bounced'?'Bounced':historyView?(r.follow||'Sent') :r.status)+'</div><button id="r'+r.id+'">'+(historyView?'View':'Review')+'</button></div>').join(''):'<div class="empty"><i>'+icon('mail')+'</i><h2>'+(historyView?'No sent emails yet':'Your queue is empty')+'</h2>'+(historyView?'Completed applications will appear here.':'Search public hiring posts, add a contact or import a CSV.')+'</div>'
 rows.forEach(r=>click('r'+r.id,()=>review(r)))
}
const dlg=document.querySelector('dialog')
click('close',()=>dlg.close())
function modal(title,html,label,fn){
 txt('modal',title);txt('err','');$('fields').innerHTML=html
 $('submit').hidden=!label;txt('submit',label);$('submit').disabled=false
 $('form').onsubmit=async e=>{
 e.preventDefault();if(!fn)return
 $('submit').disabled=true
 try{await fn(Object.fromEntries(new FormData(e.target)));dlg.close();await refresh()}catch(e){txt('err',e.message)}finally{$('submit').disabled=false}
 }
 dlg.showModal()
}
const input=(k,l,v='',extra='required')=>'<label>'+l+'<input name="'+k+'" id="f'+k+'" value="'+esc(v)+'" '+extra+'></label>'
const area=(k,l,v='',n=4)=>'<label>'+l+'<textarea name="'+k+'" id="f'+k+'" rows="'+n+'">'+esc(v)+'</textarea></label>'
function resume(){
 let p=s.profile||{},pdf,file
 modal('Your resume','<p>Choose a PDF up to 5 MB. Check the extracted details below. Saving rebuilds all ready drafts, including your edits.</p><input type="file" id="pdf" accept=".pdf"><details id="details" hidden><summary>Extracted text</summary><pre id="raw"></pre></details>'+input('name','Full name',p.name)+input('skills','Skills, separated by commas',p.skills,'')+area('facts','Project highlights · one complete sentence per line',p.facts)+'<small>JobPilot matches these details to each job description.</small>','Save resume',d=>api('resume',{...d,pdf,file}))
 $('pdf').onchange=async()=>{
 const x=$('pdf').files[0];if(!x)return
 $('submit').disabled=true;txt('err','Reading PDF…')
 try{
 if(x.size>5242880)throw Error('Choose a PDF under 5 MB.')
 const data=await new Promise((ok,no)=>{let r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]);r.onerror=no;r.readAsDataURL(x)})
 const a=await api('extract',{pdf:data});pdf=data;file=x.name
 for(let k of ['name','skills','facts'])$('f'+k).value=a[k]
 $('details').hidden=false;txt('raw',a.text);txt('err',a.text?'':'No selectable text. Enter details manually.')
 $('submit').disabled=false
 }catch(e){txt('err',e.message)}
 }
}
function gmail(reconnect=false){
 if(s.account&&reconnect!==true){modal('Gmail connected','<p>'+esc(s.account)+'</p><button type="button" id="again">Reconnect / change permissions</button><p>Disconnecting removes local credentials. You can revoke access in your <a href="https://myaccount.google.com/connections" target="_blank" rel="noopener">Google Account</a>.</p>','Disconnect Gmail',()=>api('disconnect'));click('again',()=>gmail(true));return}
 modal('Connect Gmail','<p>Allow sending mail. For bounce checks and automated follow-ups, also enable Gmail read-only access. This grants broad read permission. JobPilot checks only message IDs, dates, labels and headers, without downloading inbox bodies.</p><ol><li>Choose a project and <a target="_blank" rel="noopener" href="https://console.cloud.google.com/apis/library/gmail.googleapis.com">enable Gmail API</a>.</li><li>Configure <a target="_blank" rel="noopener" href="https://console.cloud.google.com/auth/audience">Google Auth Platform</a> and add yourself as a test user for an external testing app.</li><li>Create a <a target="_blank" rel="noopener" href="https://console.cloud.google.com/auth/clients">Desktop app client</a> and download its JSON.</li></ol><label><input type="checkbox" id="read" checked> Check for bounces and replies before follow-ups</label><label>Desktop client JSON '+(s.configured?'(saved)':'')+'<input type="file" id="client" accept=".json" '+(s.configured?'':'required')+'></label>','Continue to Google',async()=>{
 const x=$('client').files[0];location.assign((await api('connect',{read:$('read').checked,client:x?JSON.parse(await x.text()):null})).url)
 })
}
function add(){
 if(!s.file)return resume()
 modal('Add contact',input('email','Recruiter email','','type="email" required')+input('name','First name (optional)','','')+input('company','Company')+input('role','Job title')+area('description','Job description (optional)'),'Generate draft',d=>api('add',{...d,key}))
}
function csv(){
 if(!s.file)return resume()
 modal('Import contacts','<p>Use email, name, company, role and description columns. Name and description are optional. Duplicate emails are skipped.</p><a href="/contacts.csv" download>Download CSV template</a><input type="file" id="contacts" accept=".csv" required>','Generate drafts',async()=>api('add',{key,csv:await $('contacts').files[0].text()}))
}
function review(r){
 const edit=r.status==='Ready'&&!s.running,check=r.status==='Check Gmail'&&!s.running
 modal('Email preview',(r.status==='Bounced'?'<p><strong>Delivery failed.</strong> Check the failure notice in Gmail. Use another verified contact.</p>':r.status==='Sent'?'<p>Sent '+esc(r.date)+'. Inbox delivery is unconfirmed.</p>':'')+'<p>To '+esc(r.email)+'</p>'+input('subject','Subject',r.subject)+area('body','Email',r.body,11)+(edit?'<small>Attachment · '+esc(s.file)+'</small><button id="ai" type="button">Rewrite with AI</button><button type="button" id="remove">Remove from queue</button>':check?'<p>Check your Gmail Sent folder before resolving.</p><button type="button" id="sent">Already sent</button><button type="button" id="retry">Confirmed unsent · return to queue</button>':''),edit?'Save draft':'',edit?d=>api('edit',{...d,id:r.id}):null)
 if(r.url)$('fields').insertAdjacentHTML('afterbegin',source(r))
 if(r.screening){
 const info=r.screening
 const links=info.links.map((u,i)=>'<a target="_blank" rel="noreferrer" href="'+esc(u)+'">Post '+(i+1)+'</a>').join(' · ')
 const search='https://www.reddit.com/search/?q='+encodeURIComponent('"'+r.company+'" internship')
 $('fields').insertAdjacentHTML('afterbegin','<section><strong>Reddit · '+esc(info.status)+'</strong><p>'+esc(info.reason)+'</p><small>'+esc(info.checked)+'</small> <a target="_blank" rel="noreferrer" href="'+esc(search)+'">Search Reddit</a> '+links+'</section>')
 }
 if(!s.running&&['Review','Blocked'].includes(r.status)){
 $('fields').insertAdjacentHTML('beforeend','<button type="button" id="screen">Recheck feedback</button><button type="button" id="discard">Remove draft</button>')
 click('screen',()=>change('screen'))
 click('discard',()=>change('remove'))
 }
 if(r.follow){
 $('fields').insertAdjacentHTML('beforeend','<h3>'+esc(r.follow)+'</h3><p>Original sent '+esc(r.date)+' · '+esc(r.sender)+'</p><p>'+ (r.followDate?'Attempted '+esc(r.followDate):'Due '+new Date(r.due*1000).toLocaleString())+'</p><pre>'+esc(r.followBody)+'</pre>')
 if(['Scheduled','Check failed'].includes(r.follow)){
 $('fields').insertAdjacentHTML('beforeend','<button id="cancel" type="button">Cancel follow-up</button>')
 click('cancel',()=>change('cancel'))
 if(r.follow==='Check failed'){
 $('fields').insertAdjacentHTML('beforeend','<button id="recheck" type="button">Retry check and send if clear</button>')
 click('recheck',()=>change('recheck'))
 }
 }
 }
 if(!edit){$('fbody').readOnly=$('fsubject').readOnly=true}
 async function change(a,sent){await api(a,{id:r.id,sent});dlg.close();refresh()}
 if(edit){
 click('remove',()=>change('remove'))
 click('ai',async()=>{
 if(!key)return txt('err','Add an OpenAI API key in Settings first.')
 $('ai').disabled=true;txt('err','Rewriting…')
 try{const out=await api('rewrite',{key,id:r.id});$('fbody').value=out.body;txt('err','Review all facts before saving.')}catch(e){txt('err',e.message)}finally{$('ai').disabled=false}
 })
 }
 if(check){click('sent',()=>change('resolve',true));click('retry',()=>change('resolve',false))}
}
const cap=()=>input('limit','Daily send limit (1–50)',limit,'type="number" min="1" max="50" required')
function settings(){
 const redditButton='<button type="button" id="reddit">Reddit screening</button>'
 modal('Agent settings',cap()+'<p>The local writer works automatically. Adding a key automatically generates new drafts with AI (up to 10 per import). Drafts and rewrites send your profile highlights, contact name, company, role and job description to OpenAI. API fees may apply.</p>'+input('key','OpenAI API key (optional, this tab only)',key,'type="password" autocomplete="off"')+'<small>The limit is saved when you start sending. Closing the server stops the agent.</small>','Apply',d=>{key=d.key.trim();limit=Number(d.limit)})
 $('fields').insertAdjacentHTML('afterbegin',redditButton)
 click('reddit',async()=>{
  try{
   const r=await api('redditStatus')
   dlg.close()
   const profile='<p>u/'+esc(r.user)+' · '+(r.connected?'Connected':'Not connected')+'</p>'
   if(r.connected){
    modal('Reddit screening',profile+'<p>JobPilot checks public posts before sending. Disconnecting removes local access. You can also revoke access in Reddit.</p><a href="https://www.reddit.com/prefs/apps" target="_blank" rel="noreferrer">Reddit apps</a>','Disconnect locally',()=>api('redditDisconnect'))
    return
   }
   modal('Connect Reddit',profile+'<p>Wait for Reddit approval. Use your approved installed app with this exact redirect URI.</p><pre>'+esc(r.redirect)+'</pre><p>Sign in on Reddit with the account above. JobPilot requests identity and read access for company searches. The refresh token is encrypted on this PC.</p><a href="https://www.reddit.com/prefs/apps" target="_blank" rel="noreferrer">Reddit apps</a>'+input('client','Public Client ID','','required autocomplete="off"')+'<small>Never paste a password, secret or access token.</small>','Continue to Reddit',async d=>{location.assign((await api('redditConnect',d)).url)})
  }catch(e){txt('err',e.message)}
 })
}
function run(){
 const follow='<p>Reddit screening runs before sending. Unchecked or flagged contacts will be held.</p>'+(s.read&&!s.paused?'<label><input id="enable" type="checkbox"> Send one follow-up if there is no reply</label>'+input('days','Days to wait (3–14)',5,'type="number" min="3" max="14" required')+'<small>Keep the server running. New activity cancels the follow-up. Cancel individually in Sent history.</small>':'<p>Follow-ups off. Resume follow-ups or reconnect Gmail with read permission to enable them.</p>')
 modal('Start sending?','<p>From '+esc(s.account)+' with '+esc(s.file)+' attached. JobPilot sends one email every 15 seconds until the queue is empty or the daily limit is reached.</p>'+cap()+follow+'<p>Already sent or awaiting confirmation today · '+s.today+'</p><details open><summary>Ready recipients</summary><pre>'+s.rows.filter(r=>r.status==='Ready').map(r=>esc(r.email)).join('\n')+'</pre></details>','Start sending now',async d=>{await api('run',{...d,days:$('enable')?.checked?d.days:0,account:s.account,ids:s.rows.filter(r=>r.status==='Ready').map(r=>r.id)});limit=Number(d.limit)})
}
for(let [id,fn] of Object.entries({resume,gmail,add,csv,discover,settings,daily:settings}))click(id,()=>s.running?txt('notice','Pause the agent first.'):fn())
click('home',()=>{historyView=false;render()});click('history',()=>{historyView=true;render()})
refresh().then(()=>{if(s)limit=s.limit});setInterval(()=>{if(!dlg.open)refresh()},2500)

function source(r){
 return '<a target="_blank" rel="noopener noreferrer" href="'+esc(r.url)+'">'+esc(r.source||'Original listing')+' ↗</a>'
}
let lastQuery='',junior=true
function discover(){
 if(!s.file)return resume()
 modal('Find hiring contacts','<p>Match your skills against recent Hacker News “Who is hiring?” and Arbeitnow posts. Matching happens on your PC. Public listings may be outdated or have location restrictions.</p><div class="tags">'+esc(s.profile.skills)+'</div>'+input('query','Optional filters · match any comma-separated phrase',lastQuery,'placeholder="India, remote, Bengaluru"')+'<label><input type="checkbox" id="junior" '+(junior?'checked':'')+'> Hide obvious senior roles</label><button type="button" id="search">Search postings</button><div id="matches"></div>','',null)
 click('search',async()=>{
 lastQuery=$('fquery').value;junior=$('junior').checked
 const target=$('matches'),btn=$('search')
 target.textContent='Checking listings…';btn.disabled=true
 try{
 const data=await api('discover',{query:lastQuery,junior})
 if(!target.isConnected)return
 const results=data.results
 target.innerHTML='<p>'+data.scanned+' postings checked · '+results.length+' possible contacts. '+esc(data.errors.join('. '))+'</p><small>Confirm the address, application instructions, role and location in each source. Contacts may be hiring managers or founders.</small>'+results.map((r,i)=>'<article><strong>'+esc(r.company)+'</strong><p>'+esc(r.role||'Check role in listing')+'</p><div class="tags">'+esc(r.matches.join(' · '))+'</div><p>'+esc(r.email)+'</p><small>'+esc(r.context)+'</small>'+source(r)+' · '+esc(r.posted)+'<button type="button" id="choose'+i+'">Review contact</button></article>').join('')
 results.forEach((r,i)=>click('choose'+i,()=>candidate(r)))
 }catch(e){target.textContent=e.message}finally{btn.disabled=false}
 })
 $('fquery').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();$('search').click()}}
 $('search').click()
}
function candidate(r){
 modal('Review hiring contact',source(r)+'<p>'+esc(r.context)+'</p>'+input('email','Published email',r.email,'type="email" required')+input('name','First name (optional)','','')+input('company','Company',r.company)+input('role','Job title',r.role)+area('description','Listing excerpt',r.description)+'<button type="button" id="back">Back to results</button>','Generate draft',d=>api('add',{...d,url:r.url,key}))
 click('back',discover)
}
