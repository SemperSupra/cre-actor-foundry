/* Semantic viewport anchor; no application state or persistent data. */
(function(host){
'use strict';
function capture(ids,top,height){
 if(!ids.length)return Object.freeze({id:null,index:0,fraction:0});
 if(!Number.isFinite(top)||!Number.isFinite(height)||height<=0)throw RangeError('viewport');
 const pos=Math.max(0,top)/height,index=Math.min(ids.length-1,Math.floor(pos));
 return Object.freeze({id:ids[index],index,fraction:Math.max(0,Math.min(.999,pos-index))});
}
function restore(ids,anchor,height,max){
 if(!Number.isFinite(height)||height<=0||!Number.isFinite(max))throw RangeError('viewport');
 let index=ids.indexOf(anchor.id);
 if(index<0)index=Math.max(0,Math.min(ids.length-1,anchor.index));
 return Math.max(0,Math.min((index+anchor.fraction)*height,max));
}
host.CedarRowAnchor=Object.freeze({capture,restore});
})(globalThis);
