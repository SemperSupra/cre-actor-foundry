const assert=require('node:assert/strict');
require('./calendar_window.js');
const {calendarWindow,intersectsPixels,dayTicks,topTicks,sliceTicks}=CedarCalendarWindow;
const DAY=864e5;
let viewportCases=0,labels=0,bounds=0;
function reference(minDay,span,px,topFont){
 let top=[],last=-Infinity,metric=topFont*.62;
 for(let day=minDay;day<=minDay+span;day++){
  const d=new Date(day*DAY),x=(day-minDay)*px;let label=null;
  if(px>=9&&d.getUTCDay()===1)label=`${d.toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'})}, '${String(d.getUTCFullYear()).slice(2)}`;
  else if(px<9&&px>=1.6&&d.getUTCDate()===1)label=`${d.toLocaleDateString('en-US',{month:'short',timeZone:'UTC'})} '${String(d.getUTCFullYear()).slice(2)}`;
  else if(px<1.6&&d.getUTCDate()===1&&d.getUTCMonth()%3===0)label=`Q${Math.floor(d.getUTCMonth()/3)+1} '${String(d.getUTCFullYear()).slice(2)}`;
  if(label&&x>=last+10){top.push({day,x,label});last=x+label.length*metric;}
 }
 return top;
}
for(const min of [-2,10956,18320,20450])
 for(const span of [0,45,366,1700,18000])
  for(const px of [.5,1.59,1.6,3,8.99,9,15,40])
   for(const font of [10,14]){
    const all=topTicks(min,span,px,font),oracle=reference(min,span,px,font);assert.deepEqual(all,oracle);labels++;
    for(const width of [0,390,844,1920])
     for(const left of [-5,0,500,span*px*.5,span*px+100]){
      const w=calendarWindow(min,span,px,left,width);
      const full=span*px,actual=Math.min(Math.max(0,left),Math.max(0,full-width));
      assert(w.lo>=0&&w.hi<=full&&w.first>=min&&w.last<=min+span);
      assert(w.last-w.first<=Math.ceil((width+640)/px)+2);
      const ticks=dayTicks(w,min,px);
      assert.equal(ticks.length,w.last-w.first+1);
      const firstVisible=Math.max(min,min+Math.floor(actual/px)),lastVisible=Math.min(min+span,min+Math.ceil((actual+width)/px));
      assert(firstVisible>=w.first&&lastVisible<=w.last);
      assert.deepEqual(sliceTicks(all,w),all.filter(t=>t.x>=w.lo&&t.x<=w.hi));
      viewportCases++;
     }
   }
for (const [lo,hi] of [[0,0],[0,20],[10,40],[100,500]])
 for(let a=-40;a<=540;a+=7)for(let b=-40;b<=540;b+=11){
  assert.equal(intersectsPixels(a,b,{lo,hi}),!(Math.max(a,b)<lo||Math.min(a,b)>hi));bounds++;
 }
assert.throws(()=>calendarWindow(0,3,0,0,2));assert.throws(()=>calendarWindow(0,-1,1,0,2));
console.log(JSON.stringify({result:'PASS',viewportCases,labelPhaseCases:labels,boundsCases:bounds}));
