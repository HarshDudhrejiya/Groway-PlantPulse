const $ = id => document.getElementById(id)
const metrics = {
  temperature: ['Temperature','#57e4b9','M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0M12 9v9'],
  pressure: ['Pressure','#72afff','M4 19a10 10 0 1 1 16 0ZM12 14l5-6M6 11h1M12 6v1'],
  gas_flow: ['Gas flow','#b79aff','M2 8h12a3 3 0 1 0-3-3M2 12h17a3 3 0 1 1-3 3M2 16h7a3 3 0 1 1-3 3'],
  ph: ['pH level','#53d3ee','M12 2Q4 12 4 15a8 8 0 0 0 16 0Q20 12 12 2ZM8 15q0 3 3 3'],
  voltage: ['Voltage','#ffc26b','M14 2 4 14h7l-1 8 10-13h-7Z']
}
const simulator=document.body.dataset.simulator==='on'
let tab='Overview', metric='temperature', hours=simulator?'live':24, page=1, data, revision=0, csv=[], loading=false
const time = (date,full=false) => new Date(date).toLocaleString('en-GB',{
  timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',...(simulator&&(full||hours==='live')?{second:'2-digit'}:{}),...(full?{day:'2-digit',month:'short'}:{})
})
const badge = s => '<span class="badge '+s+'">'+s+'</span>'
const empty = s => '<div class="empty">'+s+'</div>'
for(const [key,[name]] of Object.entries(metrics)) $('metric').add(new Option(name,key))

async function get(path){
  const response=await fetch('/api/v1/'+path,{cache:'no-store',signal:AbortSignal.timeout(8000)})
  if(!response.ok) throw new Error('API returned '+response.status)
  return response.json()
}

function graph(key,mini=false){
  const {points,low,high}=data.metrics[key]
  if(!points.length) return mini?'':empty('No readings in this time window')
  const color=metrics[key][1], w=mini?100:$('plot').clientWidth, h=mini?38:230
  const values=points.map(p=>p[1])
  const min=Math.min(...values,low), max=Math.max(...values,high)
  const left=mini?0:38, bottom=mini?h-2:h-28, right=mini?w:w-20
  const y=v=>bottom-(v-min)/(max-min)*(bottom-12)
  const start=Date.parse(data.start), duration=Date.parse(data.end)-start
  const x=t=>left+(Date.parse(t)-start)/duration*(right-left)
  const line=points.map(([t,v])=>x(t)+','+y(v)).join(' ')
  const id=mini?key:'trend'
  let svg='<svg class="'+(mini?'spark':'trend')+'" viewBox="0 0 '+w+' '+h+'" preserveAspectRatio="none">'
  svg+='<defs><linearGradient id="'+id+'" x2="0" y2="1"><stop stop-color="'+color+'" stop-opacity=".28"/><stop offset="1" stop-color="'+color+'" stop-opacity="0"/></linearGradient></defs>'
  if(!mini){
    for(let i=0;i<=4;i++){
      const v=min+i*(max-min)/4
      svg+='<path d="M'+left+' '+y(v)+'H'+right+'" stroke="#29374a" stroke-dasharray="4 5"/><text x="0" y="'+(y(v)+4)+'" fill="#96abc1" font-size="11">'+Number(v.toFixed(2))+'</text>'
    }
    const steps=w<500?4:8
    for(let i=0;i<=steps;i++){
      const stamp=new Date(start+i*duration/steps).toISOString()
      svg+='<text x="'+x(stamp)+'" y="225" text-anchor="middle" fill="#96abc1" font-size="11">'+time(stamp)+'</text>'
    }
  }
  svg+='<polygon points="'+x(points[0][0])+','+bottom+' '+line+' '+x(points.at(-1)[0])+','+bottom+'" fill="url(#'+id+')"/><polyline points="'+line+'" fill="none" stroke="'+color+'" stroke-width="2" stroke-linejoin="round"/>'
  if(!mini) points.forEach(([t,v,s],i)=>{
    if(s!=='normal'||i===points.length-1)
      svg+='<circle cx="'+x(t)+'" cy="'+y(v)+'" r="4" fill="'+(s==='normal'?color:'#ff927f')+'" stroke="#111b28"/>'
  })
  return svg+'</svg>'
}

function draw(){
  $('cards').innerHTML=Object.entries(metrics).map(([key,[name,color,path]])=>{
    const {points,unit}=data.metrics[key], p=points.at(-1)
    return '<button class="card '+(metric===key?'chosen':'')+'" style="--accent:'+color+'" data-key="'+key+'"><div class="label"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="'+path+'"/></svg>'+name+'</div><div class="value">'+(p?p[1]:'—')+' <span>'+unit+'</span></div><small>'+(p?p[3]:'No data')+'</small>'+graph(key,true)+'</button>'
  }).join('')
  for(const card of $('cards').children){
    const latest=data.metrics[card.dataset.key].points.at(-1)
    if(!latest||latest[2]==='normal')continue
    const value=card.querySelector('.value')
    value.classList.add(latest[2])
    value.append(latest[2]==='high'?' ↑':' ↓')
  }
  const m=data.metrics[metric]
  $('chartTitle').textContent=metrics[metric][0]+' trend'
  $('legend').innerHTML='<span style="color:'+metrics[metric][1]+'">━ &nbsp; '+m.unit+'</span> Range '+m.low+'–'+m.high+' &nbsp; <span style="color:#ff927f">● &nbsp; Breach</span>'
  $('plot').innerHTML=graph(metric)+'<div hidden id="tip"></div>'
}
$('plot').onpointermove=e=>{
  const box=$('plot').getBoundingClientRect(), offset=e.clientX-box.left
  const stamp=Date.parse(data.start)+(offset-38)/(box.width-58)*(Date.parse(data.end)-Date.parse(data.start))
  const points=data.metrics[metric].points
  if(!points.length)return
  const p=points.reduce((a,b)=>Math.abs(Date.parse(a[0])-stamp)<Math.abs(Date.parse(b[0])-stamp)?a:b)
  $('tip').textContent=time(p[0],true)+' · '+p[1]+' '+data.metrics[metric].unit+' · '+p[3]
  $('tip').hidden=false
  $('tip').style.left=Math.max(0,Math.min(offset,box.width-$('tip').offsetWidth))+'px'
}
$('plot').onpointerleave=()=>{if($('tip'))$('tip').hidden=true}

function table(result){
  let headers,rows
  if(tab==='Alerts'){
    headers=['Timestamp','Sensor','Metric','Value','Limit','Delivery','Attempts','Error']
    rows=result.items.map(a=>{
      const r=a.reading
      return [r.timestamp,r.sensor_id,metrics[r.metric][0],r.value+' '+r.unit,a.direction+' · '+a.threshold,a.delivery_status,a.attempts,a.last_error||'—']
    })
  }else if(tab==='Reports'){
    if(result.today)result.items.unshift({...result.today,report_date:result.today.report_date+' (live)'})
    headers=['Date (IST)','Metric','Unit','Count','Min','Average','Max','Alerts']
    rows=result.items.flatMap(r=>Object.keys(r.summary).length?Object.entries(r.summary).map(([key,s])=>
      [r.report_date,metrics[key][0],s.unit,s.count,s.min,s.avg,s.max,s.alerts]):[[r.report_date,'No data','—',0,'—','—','—',0]])
  }else{
    headers=['Timestamp','Sensor ID','Equipment','Metric','Value','Status']
    rows=result.items.map(r=>[r.timestamp,r.sensor_id,r.equipment_id,metrics[r.metric][0],r.value+' '+r.unit,r.status])
  }
  csv=[headers,...rows]
  $('records').innerHTML=rows.length?'<table><thead><tr>'+headers.map(h=>'<th>'+(h==='Timestamp'?'Time (IST)':h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map((v,i)=>'<td>'+(headers[i]==='Timestamp'?time(v,true):['Status','Delivery'].includes(headers[i])?badge(v):v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>':empty('No matching records')
  $('download').disabled=!rows.length
  $('count').textContent=result.total+' records · Page '+page+' of '+Math.max(1,result.pages)
  $('prev').disabled=page===1
  $('next').disabled=page>=result.pages
}

async function refresh(){
  loading=true
  const version=++revision, overview=tab==='Overview', readings=overview||tab==='Readings'
  const custom=tab==='Imports'
  $('imports').hidden=tab!=='Imports'
  $('exports').hidden=tab!=='Reports'
  $('listing').hidden=$('download').hidden=custom
  $('overview').hidden=!overview
  $('filters').hidden=!readings
  $('title').textContent=overview?'Plant overview':tab==='Imports'?'CSV import':tab
  $('listTitle').textContent=overview?'Latest readings':tab==='Alerts'?'Webhook delivery':tab==='Reports'?'Daily summaries':'Sensor history'
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab))
  const params=new URLSearchParams({page,per_page:overview?8:20})
  if(readings)for(const id of ['metric','status','search'])if($(id).value)params.set(id==='search'?'q':id,$(id).value)
  const path=readings?'readings':tab==='Alerts'?'alerts':'reports/daily'
  try{
    const [summary,result,alerts]=await Promise.all([get('summary?hours='+hours),custom?null:get(path+'?'+params),get('alerts?per_page=20')])
    if(version!==revision)return
    data=summary
    checkSensors()
    updateInbox(alerts)
    if(overview){
      draw()
      $('feed').innerHTML=alerts.items.slice(0,4).map(a=>{
        const r=a.reading
        return '<div class="alert"><span class="arrow '+a.direction+'">'+(a.direction==='high'?'↗':'↘')+'</span><div><strong>'+metrics[r.metric][0]+' '+a.direction+' · '+r.value+' '+r.unit+'</strong><small>'+r.sensor_id+' &nbsp; / &nbsp; Limit '+a.threshold+' '+r.unit+'</small></div><small>'+time(r.timestamp)+'</small></div>'
      }).join('')||empty('No threshold breaches')
    }
    if(!custom)table(result)
    const latest=Math.max(0,...Object.values(data.metrics).map(m=>Date.parse(m.points.at(-1)?.[0])||0))
    const stale=Date.parse(data.end)-latest >= (simulator ? 6000 : 60000)
    $('live').textContent=stale?'Waiting for data':streaming?'Live · SSE':'API online'
    $('clock').textContent=time(data.end)+' IST'
    $('foot').textContent=data.database+'  ·  '+data.pending+' pending alerts  ·  Webhook '+(data.webhook?'configured':'disabled')+'  ·  Simulated limits  ·  '+(streaming?'Server-sent events':'Periodic refresh')
    $('error').hidden=true
  }catch(e){
    if(version!==revision)return
    $('live').textContent='Update failed'
    $('error').hidden=false
    $('error').textContent='Unable to refresh. Displayed values may be stale. '+e.message
    $('download').disabled=true
  }finally{
    if(version===revision)loading=false
  }
}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;page=1;refresh()})
$('cards').onclick=e=>{const b=e.target.closest('button');if(b){metric=b.dataset.key;draw()}}
$('ranges').onclick=e=>{
  if(e.target.tagName!=='BUTTON')return
  hours=e.target.textContent==='Live'?'live':parseInt(e.target.textContent)
  for(const b of $('ranges').children)b.classList.toggle('selected',b===e.target)
  refresh()
}
let timer
$('filters').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{page=1;refresh()},250)}
$('prev').onclick=()=>{page--;refresh()}
$('next').onclick=()=>{page++;refresh()}
$('refresh').onclick=refresh
$('download').title='Download current table page'
$('download').onclick=()=>{
  const content=csv.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n')
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob(['\ufeff'+content],{type:'text/csv'}))
  a.download='plantpulse-'+tab+'-'+page+'.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
window.onresize=()=>{if(data&&tab==='Overview')draw()}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()})
