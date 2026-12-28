/* Cedar viewport geometry. Rendering selection only; no document mutation. */
(function(host){
'use strict';
const rect=(x0,y0,x1,y1)=>({x0,y0,x1,y1});
const valid=v=>v&&[v.x0,v.y0,v.x1,v.y1].every(Number.isFinite)&&v.x0<=v.x1&&v.y0<=v.y1;
const expand=(v,p)=>rect(v.x0-p,v.y0-p,v.x1+p,v.y1+p);
const hit=(a,b)=>a.x0<=b.x1&&a.x1>=b.x0&&a.y0<=b.y1&&a.y1>=b.y0;
const point=(x,y)=>[x,y];
function bounds(points){return rect(Math.min(...points.map(p=>p[0])),Math.min(...points.map(p=>p[1])),Math.max(...points.map(p=>p[0])),Math.max(...points.map(p=>p[1])))}
function rotate(p,cx,cy,angle){const c=Math.cos(angle),s=Math.sin(angle),x=p[0]-cx,y=p[1]-cy;return point(cx+x*c-y*s,cy+x*s+y*c)}
function shapeBox(t){
 const {x,y,w,h}=t,angle=(t.angle||0)*Math.PI/180;
 const cx=x+w/2,cy=y+h/2;
 const fs=Math.max(11,Number(t.fontSize)||13),sw=Math.max(1,Number(t.strokeWidth)||1);
 const lines=String(t.text||'').split('\n').concat(String(t.subtext||'').split('\n'));
 // Include unclipped text and fixed geometry/handles, even outside the nominal shape.
 const tw=Math.max(0,...lines.map(z=>z.length))*fs*1.35;
 const th=lines.length*(fs+5)+80;
 const x0=Math.min(x,cx-tw,x-16),x1=Math.max(x+w,cx+tw,x+16+tw);
 const y0=Math.min(y,cy-th,y-32),y1=Math.max(y+h,cy+th,y+th);
 return expand(bounds([point(x0,y0),point(x0,y1),point(x1,y0),point(x1,y1)].map(p=>rotate(p,cx,cy,angle))),sw+12)
}
function port(t,p){
 const cx=t.x+t.w/2,cy=t.y+t.h/2;let x=cx,y=cy;
 if(p==='left')x=t.x;else if(p==='right')x=t.x+t.w;else if(p==='top')y=t.y;else if(p==='bottom')y=t.y+t.h;
 return rotate(point(x,y),cx,cy,(t.angle||0)*Math.PI/180)
}
function geometry(conn,shapeMap){
 const a=shapeMap.get(conn.fromId),b=shapeMap.get(conn.toId);if(!a||!b)return null;
 const u=port(a,conn.fromPort),v=port(b,conn.toPort),mx=(u[0]+v[0])/2,my=(u[1]+v[1])/2;
 let pts=[u,v],mid=point(mx,my),curve=false;
 if(conn.route==='curved'){pts=[u,point(mx,u[1]),point(mx,v[1]),v];curve=true}
 else if(conn.route!=='straight'){
  const hor=p=>p==='left'||p==='right';
  const h1=hor(conn.fromPort),h2=hor(conn.toPort);
  pts=h1&&h2?[u,point(mx,u[1]),point(mx,v[1]),v]:!h1&&!h2?[u,point(u[0],my),point(v[0],my),v]:h1?[u,point(v[0],u[1]),v]:[u,point(u[0],v[1]),v];
  const i=Math.floor(pts.length/2);mid=point((pts[i-1][0]+pts[i][0])/2,(pts[i-1][1]+pts[i][1])/2);
 }
 const pad=Math.max(16,(Number(conn.strokeWidth)||1)*12),p=conn.label?Math.max(24,String(conn.label).length*4.2+8):0;
 return {pts,curve,pad,box:bounds(pts),label:p?rect(mid[0]-p,mid[1]-11,mid[0]+p,mid[1]+11):null}
}
// Liang-Barsky exact line-segment/rectangle intersection (inclusive).
function segment(a,b,v){
 let lo=0,hi=1,dx=b[0]-a[0],dy=b[1]-a[1];
 for(const [p,q] of [[-dx,a[0]-v.x0],[dx,v.x1-a[0]],[-dy,a[1]-v.y0],[dy,v.y1-a[1]]]){
   if(p===0){if(q<0)return false;continue}
   const r=q/p;if(p<0)lo=Math.max(lo,r);else hi=Math.min(hi,r);if(lo>hi)return false
 }
 return true
}
function connectorHit(g,v){
 if(!g||!valid(g.box))return true;
 if(g.label&&hit(g.label,v))return true;
 const padded=expand(v,g.pad);if(!hit(g.box,padded))return false;
 if(g.curve)return true; // Bezier convex hull bound: false positives allowed, no false negatives.
 for(let i=1;i<g.pts.length;i++)if(segment(g.pts[i-1],g.pts[i],padded))return true;
 return false
}
// Static packed AABB tree. Source ordinals preserve exact painter/z-order.
// Invalid geometry is kept in an always-consider list (fail open for display).
const join=(a,b)=>a?rect(Math.min(a.x0,b.x0),Math.min(a.y0,b.y0),Math.max(a.x1,b.x1),Math.max(a.y1,b.y1)):b;
function pack(items){
 if(!items.length)return null;
 let box=null;for(const e of items)box=join(box,e.box);
 if(items.length<=16)return {box,items};
 const axis=box.x1-box.x0>=box.y1-box.y0?'x':'y';
 const low=axis+'0',high=axis+'1';
 // Median split guarantees logarithmic depth even for coincident centers.
 // Halving before addition avoids overflow at large finite coordinates.
 items.sort((a,b)=>(a.box[low]/2+a.box[high]/2)-(b.box[low]/2+b.box[high]/2)||a.i-b.i);
 const mid=items.length>>>1;
 return {box,left:pack(items.slice(0,mid)),right:pack(items.slice(mid))};
}
function tree(list,boxFor){
 const items=[],always=[],ids=new Map();
 for(let i=0;i<list.length;i++){
  const t=list[i],b=boxFor(t);
  if(!ids.has(t.id))ids.set(t.id,[]);
  ids.get(t.id).push(i);
  if(valid(b))items.push({i,box:b});else always.push(i);
 }
 return {root:pack(items),always,ids}
}
function query(node,v,out,stats){
 if(!node)return;
 if(stats)stats.nodes++;
 if(!hit(node.box,v))return;
 if(node.items){
  if(stats)stats.leafEntries+=node.items.length;
  for(const entry of node.items)if(hit(entry.box,v))out.add(entry.i);
 }else{query(node.left,v,out,stats);query(node.right,v,out,stats)}
}
function candidateSet(t,v,stats){
 const out=new Set(t.always);
 query(t.root,v,out,stats);
 return out
}
function add(ids,id,out){
 const indexes=ids.get(id);if(indexes)for(const i of indexes)out.add(i)
}
function ordered(out,list,accept){
 return Array.from(out).sort((a,b)=>a-b).map(i=>list[i]).filter(accept)
}
function connectorBox(g){
 if(!g||!valid(g.box))return null;
 const b=expand(g.box,g.pad);
 if(!valid(b))return null;
 // A label can intersect when the route does not.
 return valid(g.label)?join(b,g.label):b
}
function index(shapes,connectors){
 const shapeMap=new Map(shapes.map(t=>[t.id,t]));
 const shapeBounds=new Map(shapes.map(t=>[t.id,shapeBox(t)]));
 const connectorBounds=new Map(connectors.map(t=>[t.id,geometry(t,shapeMap)]));
 const byShape=new Map();
 for(let i=0;i<connectors.length;i++){
  const c=connectors[i];
  for(const id of new Set([c.fromId,c.toId])){
   if(!byShape.has(id))byShape.set(id,[]);
   byShape.get(id).push(i)
  }
 }
 return {
  // A new document revision MUST publish new array snapshots. Consumers that
  // deliberately edit an array in place must explicitly call index again.
  shapeSource:shapes,connectorSource:connectors,
  shapeMap,shapeBounds,connectorBounds,byShape,
  shapeTree:tree(shapes,t=>shapeBounds.get(t.id)),
  connectorTree:tree(connectors,t=>connectorBox(connectorBounds.get(t.id)))
 }
}
function select(shapes,connectors,ix,v,keepShapes=[],keepConnectors=[],stats){
 if(!valid(v))return {shapes,connectors};
 // Never reuse an index on a different immutable snapshot: edits, page
 // switches, additions/removals, reorder, undo/redo all invalidate it.
 if(!ix||ix.shapeSource!==shapes||ix.connectorSource!==connectors)ix=index(shapes,connectors);
 if(stats){stats.nodes=0;stats.leafEntries=0}
 const ks=new Set(keepShapes),kc=new Set(keepConnectors);
 const shapeCandidates=candidateSet(ix.shapeTree,v,stats);
 const connectorCandidates=candidateSet(ix.connectorTree,v,stats);
 for(const id of ks){
  add(ix.shapeTree.ids,id,shapeCandidates);
  add(ix.byShape,id,connectorCandidates)
 }
 for(const id of kc)add(ix.connectorTree.ids,id,connectorCandidates);
 if(stats){stats.shapeCandidates=shapeCandidates.size;stats.connectorCandidates=connectorCandidates.size}
 return {
  shapes:ordered(shapeCandidates,shapes,t=>{
   const b=ix.shapeBounds.get(t.id);
   return ks.has(t.id)||!valid(b)||hit(b,v)
  }),
  connectors:ordered(connectorCandidates,connectors,t=>kc.has(t.id)||ks.has(t.fromId)||ks.has(t.toId)||connectorHit(ix.connectorBounds.get(t.id),v))
 }
}
function viewport(stage,svg,zoom,pad=96){
 if(!stage||!svg||!(zoom>0))return null;
 const a=stage.getBoundingClientRect(),b=svg.getBoundingClientRect();
 const left=a.left+stage.clientLeft,top=a.top+stage.clientTop;
 if(!stage.clientWidth||!stage.clientHeight)return null;
 return rect((left-b.left-pad)/zoom,(top-b.top-pad)/zoom,(left+stage.clientWidth-b.left+pad)/zoom,(top+stage.clientHeight-b.top+pad)/zoom)
}
host.CedarFigureViewport=Object.freeze({rect,index,select,viewport,segment,connectorHit});
})(globalThis);
