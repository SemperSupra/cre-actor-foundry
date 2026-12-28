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
function index(shapes,connectors){
 const shapeMap=new Map(shapes.map(t=>[t.id,t]));
 const shapeBounds=new Map(shapes.map(t=>[t.id,shapeBox(t)]));
 const connectorBounds=new Map(connectors.map(t=>[t.id,geometry(t,shapeMap)]));
 return {shapeMap,shapeBounds,connectorBounds}
}
function select(shapes,connectors,ix,v,keepShapes=[],keepConnectors=[]){
 if(!valid(v))return {shapes,connectors};
 const ks=new Set(keepShapes),kc=new Set(keepConnectors);
 return {shapes:shapes.filter(t=>{const b=ix.shapeBounds.get(t.id);return ks.has(t.id)||!valid(b)||hit(b,v)}),
 connectors:connectors.filter(t=>kc.has(t.id)||ks.has(t.fromId)||ks.has(t.toId)||connectorHit(ix.connectorBounds.get(t.id),v))}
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
