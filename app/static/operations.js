// EventSource delivers invalidations. Always read authoritative data after reconnect.
let streaming=false, eventStream, pendingUpdate, lastSignal=0
function scheduleUpdate(){
  if(pendingUpdate)return
  pendingUpdate=setTimeout(()=>{
    pendingUpdate=null
    if(loading)scheduleUpdate()
    else refresh()
  },180)
}
function connect(){
  if(!window.EventSource)return
  eventStream=new EventSource('/api/v1/events')
  eventStream.onmessage=()=>{
    streaming=true
    lastSignal=Date.now()
    scheduleUpdate()
  }
  eventStream.onerror=()=>{
    streaming=false
    eventStream.close()
    scheduleUpdate()
    setTimeout(connect,6000)
  }
}
setInterval(()=>{
  if(streaming&&Date.now()-lastSignal>12000){
    eventStream.close()
    streaming=false
    connect()
  }
  if(!streaming&&!loading)refresh()
},3000)

function stat(label,value,detail='',tone=''){
  return '<div><small>'+label+'</small><strong class="'+tone+'">'+value+'</strong><small>'+detail+'</small></div>'
}
// Loop the waveform in the audio engine so background timer throttling
// does not interrupt a ringing alarm.
let sound=false, audioContext, siren, latestAlert=null, lastRead=0, toastTimer
const faults=new Map()
const alarmButtons=document.querySelectorAll('[data-toggle-alarm]')
function alarmState(message){
  $('voiceState').textContent=$('alarmState').textContent=message
}
async function unlockAudio(){
  try{
    if(!audioContext)audioContext=new AudioContext()
    await audioContext.resume()
    return audioContext.state==='running'
  }catch{
    alarmState('Audio unavailable. Check browser sound permissions.')
    return false
  }
}
function sirenBuffer(){
  const rate=audioContext.sampleRate
  const buffer=audioContext.createBuffer(1,rate*2,rate)
  const wave=buffer.getChannelData(0)
  for(const [start,hz] of [[0,880],[.36,660],[.72,880]]){
    for(let i=0;i<rate*.26;i++){
      const t=i/rate
      const envelope=Math.min(1,t/.015,(.26-t)/.025)
      wave[Math.floor(start*rate)+i]=.14*envelope*Math.sin(2*Math.PI*hz*t)
    }
  }
  return buffer
}
function silence(){
  if(siren){siren.stop();siren.disconnect();siren=null}
  window.speechSynthesis?.cancel()
  $('ringing').hidden=true
  document.querySelectorAll('[data-silence]').forEach(b=>b.hidden=true)
  alarmState(sound?'Sensor alarms armed':'Sensor alarms off')
}
function ring(label,message){
  if($('alarmMessage').textContent!==label)$('alarmMessage').textContent=label
  $('ringing').hidden=false
  document.querySelectorAll('[data-silence]').forEach(b=>b.hidden=false)
  alarmState('Sensor alarm active')
  if(!siren){
    siren=audioContext.createBufferSource()
    siren.buffer=sirenBuffer()
    siren.loop=true
    siren.connect(audioContext.destination)
    siren.start()
  }
  if(message&&'speechSynthesis' in window){
    const speech=new SpeechSynthesisUtterance(message)
    speech.lang='en-IN'
    speech.onerror=e=>{
      if(siren&&!['interrupted','canceled'].includes(e.error))
        alarmState('Alarm active. Speech unavailable.')
    }
    speechSynthesis.cancel()
    speechSynthesis.speak(speech)
  }
}
// Use the latest measurement, so historical alerts never determine recovery.
function checkSensors(){
  if(!sound||!data)return
  const announcements=[]
  let fresh=0
  for(const [key,{points,low,high,unit}] of Object.entries(data.metrics)){
    const point=points.at(-1)
    const previous=faults.get(key)
    if(!point||Date.parse(data.end)-Date.parse(point[0])>60000){
      if(previous)previous.stale=true
      continue
    }
    fresh++
    const [,value,,sensor]=point
    const direction=value<low?'low':value>high?'high':null
    if(!direction){
      faults.delete(key)
      continue
    }
    const name=metrics[key][0]
    const changed=!previous||previous.sensor!==sensor||previous.direction!==direction
    if(changed)announcements.push(name+' '+direction+'. Value '+value+' on sensor '+sensor)
    faults.set(key,{
      sensor,direction,muted:!changed&&previous.muted,
      label:name+' '+direction+' · '+sensor+' · '+value+' '+unit
    })
  }
  const active=[...faults.values()].filter(f=>!f.muted)
  const describe=f=>f.label+(f.stale?' (signal stale)':'')
  if(active.length){
    ring(active.map(describe).join('  |  '),announcements.join('. '))
  }else{
    if(siren)silence()
    alarmState(faults.size?[...faults.values()].map(describe).join('  |  ')+' · Silenced':
      'Alarms on · '+fresh+'/'+Object.keys(data.metrics).length+' sensors reporting')
  }
}
function setAlarm(enabled){
  sound=enabled
  faults.clear()
  silence()
  alarmButtons.forEach(b=>{
    b.setAttribute('aria-pressed',String(sound))
    b.textContent=sound?'Disable alarm':'Enable alarm'
  })
  checkSensors()
}
alarmButtons.forEach(button=>button.onclick=async()=>{
  if(!sound&&!await unlockAudio())return
  setAlarm(!sound)
  sessionStorage.setItem('sensorsMuted',String(!sound))
})
alarmState('Sensor alarms off')
if(sessionStorage.getItem('sensorsMuted')!=='true' && window.AudioContext){
  try{
    audioContext=new AudioContext()
    if(audioContext.state==='running')setAlarm(true)
    else{
      audioContext.close()
      audioContext=null
      alarmState('Click Enable alarm for all five sensors')
    }
  }catch{alarmState('Click Enable alarm to allow sound')}
}
document.querySelectorAll('[data-silence]').forEach(b=>b.onclick=()=>{
  faults.forEach(f=>f.muted=true)
  silence()
  checkSensors()
})
$('bell').onclick=()=>{$('toast').hidden=true;$('notifications').showModal()}
$('toast').onclick=$('bell').onclick
$('closeBell').onclick=()=>$('notifications').close()
$('markRead').onclick=()=>{
  lastRead=latestAlert||0
  $('unread').hidden=true
  $('inbox').querySelectorAll('.fresh').forEach(el=>el.classList.remove('fresh'))
}
$('allAlerts').onclick=()=>{$('notifications').close();document.querySelector('nav [data-tab="Alerts"]').click()}
function updateInbox(result){
  const first=result.items[0], id=first?.id||0
  if(latestAlert===null)lastRead=id
  if(latestAlert!==null&&id>latestAlert){
    const r=first.reading
    const message=metrics[r.metric][0]+' '+first.direction+' · '+r.sensor_id+' · '+r.value+' '+r.unit
    $('toast').textContent=message
    $('toast').hidden=false
    clearTimeout(toastTimer)
    toastTimer=setTimeout(()=>$('toast').hidden=true,8000)
  }
  latestAlert=id
  const n=result.items.filter(a=>a.id>lastRead).length
  $('unread').hidden=!n
  $('unread').textContent=n===20&&result.total>20?'20+':n
  $('inbox').innerHTML=result.items.map(a=>{
    const r=a.reading
    return '<div class="alert '+(a.id>lastRead?'fresh':'')+'">'+badge(a.direction)+'<div><strong>'+metrics[r.metric][0]+' · '+r.value+' '+r.unit+'</strong><small>'+r.sensor_id+' · Limit '+a.threshold+'</small></div><small>'+time(a.created_at,true)+'</small></div>'
  }).join('')||empty('No threshold breaches')
}

let selectedFile, uploadVersion=0
async function upload(file,commit=false){
  if(!file)return
  const version=++uploadVersion
  $('commit').disabled=true
  $('source').disabled=commit
  $('receipt').hidden=true
  if(!commit)$('csvChart').hidden=true
  $('filename').textContent=file.name
  $('uploadState').textContent=commit?'Saving valid readings…':'Validating…'
  try{
    if(!/\.csv$/i.test(file.name)||file.size>1048576)throw new Error('Select a CSV file no larger than 1 MiB.')
    const body=new FormData()
    body.append('file',file)
    const response=await fetch('/api/v1/imports/csv?mode='+(commit?'commit':'validate'),{method:'POST',body})
    const r=await response.json()
    if(version!==uploadVersion)return
    if(!response.ok)throw new Error(r.error||'Invalid CSV')
    selectedFile=file
    showCsvChart(r.series,commit)
    $('receipt').hidden=false
    $('totals').innerHTML=stat('Valid rows',r.valid,'','normal')+stat('Rejected',r.rejected,'',r.rejected?'high':'')+
      stat('Inserted',r.inserted??'—')+stat('Duplicates',r.duplicates??'—')
    $('issues').replaceChildren()
    for(const issue of r.errors){
      const line=document.createElement('p')
      line.textContent='Line '+issue.line+' · '+(issue.field?.join('.')||'Row')+' · '+issue.error
      $('issues').append(line)
    }
    $('uploadState').textContent=commit?'Import complete. Check Readings for saved events.':'Preview only. Duplicates are checked on import.'
    $('commit').disabled=commit||!r.valid
    if(commit)scheduleUpdate()
  }catch(e){
    if(version===uploadVersion)$('uploadState').textContent=e.message
  }finally{
    if(version===uploadVersion)$('source').disabled=false
  }
}
$('source').onchange=e=>{
  const file=e.target.files[0]
  e.target.value=''
  upload(file)
}
$('commit').onclick=()=>upload(selectedFile,true)
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('drag')}
$('drop').ondragleave=()=>$('drop').classList.remove('drag')
$('drop').ondrop=e=>{
  e.preventDefault()
  $('drop').classList.remove('drag')
  if(!$('source').disabled)upload(e.dataTransfer.files[0])
}
$('day').value=$('day').max=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Kolkata'}).format(new Date())
document.querySelectorAll('[data-export]').forEach(button=>button.onclick=async()=>{
  const kind=button.dataset.export, day=$('day').value
  $('exportState').hidden=false
  $('exportState').textContent='Preparing report…'
  button.disabled=true
  try{
    if(!day)throw new Error('Select a date.')
    const response=await fetch('/api/v1/reports/export/'+kind+'?date='+day)
    if(!response.ok)throw new Error((await response.json()).error)
    const link=document.createElement('a')
    link.href=URL.createObjectURL(await response.blob())
    link.download='PlantPulse-'+day+'.'+kind
    link.click()
    setTimeout(()=>URL.revokeObjectURL(link.href),2000)
    $('exportState').textContent=link.download+' ready'
  }catch(e){$('exportState').textContent=e.message}
  finally{button.disabled=false}
})
refresh()
connect()
