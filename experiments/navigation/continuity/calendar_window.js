/* Cedar calendar viewport. Pure UTC-day <-> pixel mapping; no document persistence. */
(function(host){
  'use strict';
  const DAY=864e5;
  function calendarWindow(minDay,span,px,left,width,margin=320){
    if(!Number.isSafeInteger(minDay)||!Number.isSafeInteger(span)||span<0||![px,left,width,margin].every(Number.isFinite)||px<=0||width<0||margin<0)throw new RangeError('Invalid calendar viewport');
    const full=span*px;
    const visibleLeft=Math.min(Math.max(0,left),Math.max(0,full-width));
    // Overscan preserves labels whose start sits just outside the viewport.
    const lo=Math.max(0,visibleLeft-margin),hi=Math.min(full,visibleLeft+width+margin);
    const first=minDay+Math.floor(lo/px),last=minDay+Math.ceil(hi/px);
    return Object.freeze({lo,hi,first,last});
  }
  function intersectsPixels(a,b,window){
    return Number.isFinite(a)&&Number.isFinite(b)&&Math.min(a,b)<=window.hi&&Math.max(a,b)>=window.lo;
  }
  function dayTicks(win,minDay,px){
    const out=[];
    for(let day=win.first;day<=win.last;day++){
      const weekday=new Date(day*DAY).getUTCDay();
      out.push({day,x:(day-minDay)*px,letter:'SMTWTFS'[weekday],weekend:weekday===0||weekday===6});
    }
    return out;
  }
  // Compute label phase from the full domain, not the current viewport. Step in
  // calendar periods, not days; a change in scroll cannot alter existing labels.
  function topTicks(minDay,span,px,topFont){
    const out=[],maxDay=minDay+span,metric=topFont*.62;
    let lastX=-Infinity;
    function put(day,d,label){
      const x=(day-minDay)*px;
      if(x>=lastX+10){out.push({day,x,label});lastX=x+label.length*metric;}
    }
    if(px>=9){
      const weekday=new Date(minDay*DAY).getUTCDay(),start=minDay+(8-weekday)%7;
      for(let day=start;day<=maxDay;day+=7){
        const d=new Date(day*DAY);
        put(day,d,`${d.toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'})}, '${String(d.getUTCFullYear()).slice(2)}`);
      }
    }else{
      const step=px>=1.6?1:3;
      const d=new Date(minDay*DAY);
      d.setUTCDate(1);
      const extra=(step-d.getUTCMonth()%step)%step;
      d.setUTCMonth(d.getUTCMonth()+extra);
      if(d.getTime()/DAY<minDay)d.setUTCMonth(d.getUTCMonth()+step);
      for(let day=d.getTime()/DAY;day<=maxDay;){
        put(day,d,step===1?`${d.toLocaleDateString('en-US',{month:'short',timeZone:'UTC'})} '${String(d.getUTCFullYear()).slice(2)}`:`Q${Math.floor(d.getUTCMonth()/3)+1} '${String(d.getUTCFullYear()).slice(2)}`);
        d.setUTCMonth(d.getUTCMonth()+step);day=d.getTime()/DAY;
      }
    }
    return out;
  }
  function sliceTicks(ticks,win){
    // Sorted tick centers; a conservative label overscan is supplied by win.
    function lower(value){let lo=0,hi=ticks.length;while(lo<hi){const m=(lo+hi)>>1;if(ticks[m].x<value)lo=m+1;else hi=m;}return lo;}
    return ticks.slice(lower(win.lo),lower(win.hi+Number.EPSILON*Math.max(1,Math.abs(win.hi))*2));
  }
  host.CedarCalendarWindow=Object.freeze({calendarWindow,intersectsPixels,dayTicks,topTicks,sliceTicks});
})(globalThis);
