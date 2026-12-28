"""Pure, application-independent artifact uplift admission/receipt contract.

No files, converters, processes, network, or credentials are opened here.
A caller supplies authorized immutable observations from independent adapters.
"""
from dataclasses import dataclass
from hashlib import sha256
import json,re

PAIRS={"doc":"docx","xls":"xlsx","ppt":"pptx","vsd":"vsdx","mpp":"mpp"}
STAGES=("probe","source_semantics","convert","target_semantics","compare","native_accept")
REQUIRED={
 "doc":("text","paragraphs","tables","styles","notes","embedded"),
 "xls":("sheets","formulas","cached_values","hidden_data","styles","embedded"),
 "ppt":("slides","text","notes","shapes","links","embedded"),
 "vsd":("pages","shapes","glue","styles","embedded"),
 "mpp":("tasks","dependencies","constraints","baseline","calendars","resources")
}
def digest(v):
    return sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def valid_hash(v):
    return isinstance(v,str) and re.fullmatch(r"[a-f0-9]{64}",v) is not None
@dataclass(frozen=True)
class Plan:
    source_sha:str
    source_format:str
    target_format:str
    policy:str
    protected:bool
    required:tuple
    plan_id:str

def plan(source_sha,source_format,target_format,*,protected=False,policy="uplift-v1"):
    if not valid_hash(source_sha) or type(protected) is not bool or policy!="uplift-v1":raise ValueError("invalid input")
    if PAIRS.get(source_format)!=target_format or source_format not in REQUIRED:raise ValueError("unsupported route")
    info=dict(source_sha=source_sha,source_format=source_format,target_format=target_format,policy=policy,protected=protected,required=REQUIRED[source_format])
    return Plan(**info,plan_id=digest(info))

def evaluate(p,observations):
    """Assess explicit evidence. Never grants execution or replacement rights."""
    if p!=plan(p.source_sha,p.source_format,p.target_format,protected=p.protected,policy=p.policy):raise ValueError("plan drift")
    if p.protected:return {"status":"PRESERVE_ONLY","plan_id":p.plan_id,"replace_original":False}
    current={};prev=None;target=None
    for o in observations:
        keys={"plan_id","stage","source_sha","target_sha","result","evidence_sha","previous","observations"}
        if not isinstance(o,dict) or set(o)!=keys or o["plan_id"]!=p.plan_id or o["source_sha"]!=p.source_sha or not valid_hash(o["evidence_sha"]):raise ValueError("unbound evidence")
        stage=o["stage"];fingerprint=digest(o)
        if stage in current:
            if current[stage][0]!=fingerprint:raise ValueError("conflicting retry")
            continue
        if len(current)>=len(STAGES) or stage!=STAGES[len(current)] or o["previous"]!=prev:raise ValueError("stage/chain drift")
        if o["result"] not in ("pass","fail","hold") or not isinstance(o["observations"],dict):raise ValueError("observation invalid")
        if stage in ("probe","source_semantics"):
            if o["target_sha"] is not None:raise ValueError("uncreated output")
        elif stage=="convert":
            target=o["target_sha"]
            if o["result"]=="pass" and (not valid_hash(target) or target==p.source_sha):raise ValueError("target must be distinct")
        elif o["target_sha"]!=target:raise ValueError("target changed")
        if current and current[STAGES[len(current)-1]][1]["result"]!="pass":raise ValueError("continued after stop")
        if stage=="probe" and o["result"]=="pass" and o["observations"]!={"identified_format":p.source_format,"protected":False}:raise ValueError("probe not admitted")
        if stage in ("source_semantics","target_semantics") and o["result"]=="pass":
            if set(o["observations"])!=set(p.required) or not all(valid_hash(v) for v in o["observations"].values()):raise ValueError("missing canonical semantic witnesses")
        if stage=="compare" and o["result"]=="pass":
            source=current["source_semantics"][1]["observations"]
            converted=current["target_semantics"][1]["observations"]
            if source!=converted or set(o["observations"])!=set(p.required) or any(v!="equal" for v in o["observations"].values()):raise ValueError("unexplained or missing fidelity")
        if stage=="native_accept" and o["result"]=="pass" and o["observations"]!={"open":True,"edit":True,"resave":True,"reopen":True,"repair_prompt":False,"semantic_recheck":True}:raise ValueError("incomplete native acceptance")
        current[stage]=(fingerprint,o);prev=fingerprint
    result="HOLD"
    if current:
        last=list(current.values())[-1][1]
        if last["result"]=="fail":result="REJECTED"
        elif last["result"]=="pass" and last["stage"]=="compare":result="SEMANTIC_PASS_NATIVE_HOLD"
        elif last["result"]=="pass" and last["stage"]=="native_accept":result="NATIVE_EVIDENCE_PASS"
    return {"status":result,"plan_id":p.plan_id,"target_sha":target,"completed":list(current),"receipt_sha":prev,"replace_original":False}
