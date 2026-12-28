/* Cedar bounded timeline collections. No DOM, network, or application dependencies. */
(function(host){
'use strict';
const text=x=>String(x??'').normalize('NFKC').toLowerCase().trim();
function filter(items,query){
 const words=text(query).split(/\s+/).filter(Boolean);
 return words.length?items.filter(item=>{
  const fields=[item.id,item.label,item.group,item.extra].map(text);
  return words.every(w=>fields.some(f=>f.includes(w)));
 }):items.slice();
}
function page(items,query='',index=0,size=8){
 if(!Number.isSafeInteger(index)||index<0||!Number.isSafeInteger(size)||size<1||size>100)throw Error('Invalid timeline page');
 const matches=filter(items,query),total=matches.length,pages=Math.ceil(total/size),at=Math.min(index,Math.max(0,pages-1)),start=at*size,end=Math.min(start+size,total);
 return {items:matches.slice(start,end),total,all:items.length,index:at,pages,start,end};
}
function limits(width,height,touch=false){
 if(!Number.isFinite(width)||!Number.isFinite(height)||width<1||height<1)throw Error('Invalid viewport');
 return width<600||height<500?{lanes:4,events:5,gaps:4,details:6}:touch||width<1000?{lanes:6,events:8,gaps:6,details:10}:{lanes:10,events:12,gaps:8,details:16};
}
function markers(items,project,span,capacity=32){
 if(!Number.isFinite(span)||span<=0||!Number.isSafeInteger(capacity)||capacity<1||capacity>200)throw Error('Invalid marker domain');
 const buckets=new Map();
 for(const item of items){
  const n=project(item);if(!Number.isFinite(n)||n<0||n>span)throw Error('Invalid marker coordinate');
  const at=Math.min(capacity-1,Math.floor(n/span*capacity));let b=buckets.get(at);
  if(!b){b={at,count:0,first:item,last:item,position:n,allDecision:true};buckets.set(at,b);}
  b.count++;b.last=item;b.allDecision=b.allDecision&&item.kind==='decision';
 }
 return [...buckets.values()].sort((a,b)=>a.at-b.at);
}
host.CedarTimelineWindow=Object.freeze({page,limits,markers});
})(globalThis);
