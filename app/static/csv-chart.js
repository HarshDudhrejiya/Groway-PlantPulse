const showCsvChart = (() => {
  const sensor=$('csvSensor'), day=$('csvDate'), canvas=$('csvPlot')
  const red='#ff887a', muted='#a5b9ce'
  const format=n=>Number(n.toPrecision(6)).toString()
  let series=[], points=[], group

  function selectSensor(keepDate=false){
    group=series[sensor.selectedIndex]
    const previous=day.value
    const dates=new Set(group.points.map(([stamp])=>stamp.slice(0,10)))
    day.replaceChildren(new Option('All dates',''))
    for(const date of dates)day.add(new Option(date,date))
    if(keepDate&&dates.has(previous))day.value=previous
    filter()
  }

  function filter(){
    const {low,high,unit}=group
    points=group.points.filter(([stamp])=>stamp.startsWith(day.value))
      .map(([stamp,value])=>({stamp,value,t:Date.parse(stamp),breach:value<low||value>high}))
    const values=points.map(p=>p.value)
    const avg=values.reduce((a,b)=>a+b,0)/values.length
    const count=points.filter(p=>p.breach).length
    $('csvStats').innerHTML=stat('Minimum',format(Math.min(...values)),unit)+
      stat('Average',format(avg),unit)+stat('Maximum',format(Math.max(...values)),unit)+
      stat('Outside limits',count,'of '+points.length+' readings',count?'high':'normal')
    $('csvPoint').textContent='Hover or tap to inspect a reading.'
    drawChart()
  }

  function drawChart(){
    const w=canvas.clientWidth,h=canvas.clientHeight
    if(!w||!points.length)return
    const {low,high,metric,unit,sensor:id}=group
    const [name,color]=metrics[metric]
    canvas.width=w*2
    canvas.height=h*2
    const ctx=canvas.getContext('2d')
    ctx.scale(2,2)
    ctx.fillStyle='#111b28'
    ctx.fillRect(0,0,w,h)
    const title=name+' · '+id+' · '+unit
    canvas.setAttribute('aria-label',title+' trend, '+points.length+' readings in IST')
    ctx.fillStyle='#eef4fc'
    ctx.font='600 15px Segoe UI, sans-serif'
    ctx.fillText(title,4,18,w-8)
    ctx.font='12px Segoe UI, sans-serif'
    ctx.fillStyle=red
    ctx.fillText('● Outside '+low+'–'+high+' '+unit,4,40)
    ctx.fillStyle=muted
    ctx.textAlign='right'
    ctx.fillText('Time (IST)',w-4,40)
    const values=points.map(p=>p.value)
    const min=Math.min(low,...values),max=Math.max(high,...values)
    const left=65,right=w-14,top=62,bottom=h-46
    const y=v=>bottom-(v-min)/(max-min)*(bottom-top)
    const start=points[0].t, duration=points.at(-1).t-start
    for(let i=0;i<=4;i++){
      const v=min+(max-min)*i/4
      ctx.fillStyle=muted
      ctx.fillText(format(v),left-9,y(v)+4,left-10)
      ctx.fillStyle='#253449'
      ctx.fillRect(left,y(v),right-left,1)
    }
    ctx.fillStyle=color+'16'
    ctx.fillRect(left,y(high),right-left,y(low)-y(high))
    ctx.strokeStyle=color
    ctx.lineWidth=2
    ctx.beginPath()
    for(const p of points){
      p.x=left+(duration?(p.t-start)/duration:0.5)*(right-left)
      p.y=y(p.value)
      ctx.lineTo(p.x,p.y)
    }
    ctx.stroke()
    for(const breach of [false,true]){
      ctx.fillStyle=breach?red:color
      for(const p of points){
        if(p.breach!==breach)continue
        ctx.beginPath()
        ctx.arc(p.x,p.y,breach?4:points.length>100?1.5:3,0,Math.PI*2)
        ctx.fill()
      }
    }
    ctx.fillStyle=muted
    const ticks=duration?Math.min(points.length,Math.max(2,Math.floor(w/135))):1
    for(let i=0;i<ticks;i++){
      const ratio=ticks===1?0.5:i/(ticks-1)
      const stamp=new Date(start+duration*ratio+330*60000).toISOString()
      ctx.textAlign=ratio===0?'left':ratio===1?'right':'center'
      const x=left+ratio*(right-left)
      ctx.fillText(stamp.slice(11,19),x,bottom+20)
      ctx.fillText(stamp.slice(0,10),x,bottom+36)
    }
  }

  canvas.onpointermove=canvas.onpointerdown=e=>{
    const distance=p=>Math.hypot(p.x-e.offsetX,p.y-e.offsetY)
    const p=points.reduce((a,b)=>distance(a)<distance(b)?a:b)
    $('csvPoint').textContent=p.stamp.slice(0,19).replace('T',' ')+' IST · '+p.value+' '+
      group.unit+(p.breach?' · Outside limits':' · In range')
  }
  $('csvPng').onclick=()=>{
    const link=document.createElement('a')
    link.download='PlantPulse-'+group.sensor+'-'+(day.value||'all-dates')+'.png'
    link.href=canvas.toDataURL('image/png')
    link.click()
  }
  new ResizeObserver(drawChart).observe(canvas)
  sensor.onchange=()=>selectSensor(true)
  day.onchange=filter
  return (rows,keepSelection)=>{
    const index=sensor.selectedIndex
    series=rows
    $('csvChart').hidden=!series.length
    sensor.replaceChildren()
    if(!series.length)return
    for(const s of series)sensor.add(new Option(metrics[s.metric][0]+' · '+s.sensor+' · '+s.equipment))
    if(keepSelection&&index>=0&&index<series.length)sensor.selectedIndex=index
    selectSensor(keepSelection)
  }
})()
