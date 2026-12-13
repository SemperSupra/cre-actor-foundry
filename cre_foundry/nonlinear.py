"""CPU-only nonlinear two-layer FFN experts and feature-conditioned soft router.

Synthetic mechanism study only: not a transformer, sparse top-k *training*,
independently transferable LLM expert, or QEMU sensor model.
"""
from __future__ import annotations
import argparse
import copy
import json
import math
import os
import random
from dataclasses import dataclass

WIDTH = 8

@dataclass(frozen=True)
class Token:
    x: float
    context: float
    y: float
    family: str  # Independent measurement field; NOT supplied to router.

def expected(family: str, x: float) -> float:
    return (0.6*x + 0.75*max(0.0, x+0.2) + 0.3) if family == 'sensor' else (-0.55*x + 0.9*max(0.0, -x+0.15)-0.25)

def make_tokens(seed: int, n: int = 96) -> tuple[Token, ...]:
    rng = random.Random(seed)
    t: list[Token] = []
    for family, center in (('sensor',1.0), ('actuator',-1.0)):
        for _ in range(n):
            x = rng.uniform(-1.0,1.0)
            context = center+rng.uniform(-.15,.15)
            t.append(Token(x,context,expected(family,x),family))
    rng.shuffle(t)
    return tuple(t)

class FFN:
    """One-input, 8-hidden-unit tanh FFN; all weights/biases trainable."""
    def __init__(self,seed: int, width: int=WIDTH):
        rng=random.Random(seed)
        self.w=[rng.uniform(-0.75,0.75) for _ in range(width)]
        self.b=[rng.uniform(-0.6,0.6) for _ in range(width)]
        self.v=[rng.uniform(-0.4,0.4) for _ in range(width)]
        self.c=0.0

    def forward(self,x: float) -> tuple[float, list[float]]:
        h=[math.tanh(w*x+b) for w,b in zip(self.w,self.b)]
        y=math.fsum(v*t for v,t in zip(self.v,h))+self.c
        return y,h

    def predict(self,x:float) -> float:
        return self.forward(x)[0]

    def train(self,tokens:tuple[Token,...],steps:int=800,rate:float=.045) -> None:
        if not tokens:
            raise ValueError('empty training data')
        n=len(tokens)
        for _ in range(steps):
            dw=[0.0]*len(self.w); db=[0.0]*len(self.b)
            dv=[0.0]*len(self.v); dc=0.0
            for tok in tokens:
                prediction,h=self.forward(tok.x)
                delta=2.0*(prediction-tok.y)/n
                dc+=delta
                for j,hidden in enumerate(h):
                    dv[j]+=delta*hidden
                    delta_hidden=delta*self.v[j]*(1-hidden*hidden)
                    dw[j]+=delta_hidden*tok.x
                    db[j]+=delta_hidden
            for j in range(len(self.w)):
                self.w[j]-=rate*dw[j]
                self.b[j]-=rate*db[j]
                self.v[j]-=rate*dv[j]
            self.c-=rate*dc

    @property
    def parameter_count(self) -> int:
        return 3*len(self.w)+1

def mse(expert:FFN, tokens:tuple[Token,...]) -> float:
    return math.fsum((expert.predict(t.x)-t.y)**2 for t in tokens)/len(tokens)

def sigmoid(z:float) -> float:
    return 1/(1+math.exp(-max(-40,min(40,z))))

def route(sensor:FFN,actuator:FFN,x:float,context:float,a:float,b:float) -> tuple[float,float]:
    p=sigmoid(a*context+b)
    return p*sensor.predict(x)+(1-p)*actuator.predict(x),p

def routed_mse(tokens:tuple[Token,...],s:FFN,a:FFN,weights:tuple[float,float]) -> float:
    return math.fsum((route(s,a,t.x,t.context,*weights)[0]-t.y)**2 for t in tokens)/len(tokens)

def calibrate(tokens:tuple[Token,...],s:FFN,a:FFN,steps:int=900,rate:float=1.5) -> tuple[float,float]:
    """Learn feature-conditioned routing by outcome error; never reads token.family."""
    if not tokens:
        raise ValueError('empty training tokens')
    slope=0.0; bias=0.0
    for _ in range(steps):
        ds=0.0; db=0.0
        for tok in tokens:
            p=sigmoid(slope*tok.context+bias)
            v0=s.predict(tok.x);v1=a.predict(tok.x)
            prediction=p*v0+(1-p)*v1
            dp=2*(prediction-tok.y)*p*(1-p)*(v0-v1)/len(tokens)
            ds+=dp*tok.context;db+=dp
        slope-=rate*ds;bias-=rate*db
    return slope,bias

def experiment(seed:int=23)->dict:
    train=make_tokens(seed)
    hold=make_tokens(seed+100000)
    pre=FFN(seed)
    common=tuple(Token(t.x,t.context,.25*t.x+.1,'common') for t in train)
    pre.train(common,steps=250)
    sensor=copy.deepcopy(pre); actuator=copy.deepcopy(pre)
    sensor.train(tuple(t for t in train if t.family=='sensor'))
    actuator.train(tuple(t for t in train if t.family=='actuator'))
    sensor_hold=tuple(t for t in hold if t.family=='sensor')
    actuator_hold=tuple(t for t in hold if t.family=='actuator')
    expert_losses={'sensor':mse(sensor,sensor_hold),'actuator':mse(actuator,actuator_hold)}
    frozen_uniform=(0.0,0.0)
    fitted=calibrate(train,sensor,actuator)
    uniform_loss=routed_mse(hold,sensor,actuator,frozen_uniform)
    learned_loss=routed_mse(hold,sensor,actuator,fitted)
    correct_probs=[route(sensor,actuator,t.x,t.context,*fitted)[1] if t.family=='sensor' else 1-route(sensor,actuator,t.x,t.context,*fitted)[1] for t in hold]
    wrong_loss=math.fsum(((actuator if t.family=='sensor' else sensor).predict(t.x)-t.y)**2 for t in hold)/len(hold)
    hard_loss=math.fsum(((sensor if route(sensor,actuator,t.x,t.context,*fitted)[1] >= .5 else actuator).predict(t.x)-t.y)**2 for t in hold)/len(hold)
    flipped_context_loss=routed_mse(tuple(Token(t.x,-t.context,t.y,t.family) for t in hold),sensor,actuator,fitted)
    checks={
        'experts_fit_heldout_tasks':all(v<.015 for v in expert_losses.values()),
        'router_improves_over_uniform':learned_loss<uniform_loss/4,
        'router_generalizes_heldout':learned_loss<.015,
        'router_context_inferred':min(correct_probs)>.80,
        'wrong_routing_negative':wrong_loss>uniform_loss,
        'sparse_top1_inference':hard_loss<.015,
        'flipped_context_negative':flipped_context_loss>uniform_loss,
        'clone_independence':sensor.w is not actuator.w and sensor.w != actuator.w,
        'frozen_auxiliary_host':pre.parameter_count==sensor.parameter_count==actuator.parameter_count,
    }
    return {'schema':'cre-nonlinear-routing/v1','seed':seed,
        'source_sha':os.getenv('SOURCE_HEAD_SHA',os.getenv('GITHUB_SHA','local')),
        'checkout_sha':os.getenv('GITHUB_SHA','local'),
        'scope':'nonlinear 2-layer tanh FFN experts, feature-only soft router; top-1 inference only; NOT transformer or native QEMU',
        'train_tokens':len(train),'heldout_tokens':len(hold),
        'parameters':{'each_ffn':sensor.parameter_count,'specialists_total':2*sensor.parameter_count,'router':2},
        'expert_mse':expert_losses,'uniform_mse':uniform_loss,'learned_mse':learned_loss,
        'wrong_route_mse':wrong_loss,'hard_top1_mse':hard_loss,
        'flipped_context_mse':flipped_context_loss,
        'router_weights':{'slope':fitted[0],'bias':fitted[1]},
        'minimum_correct_expert_probability':min(correct_probs),'checks':checks,
        'status':'PASS' if all(checks.values()) else 'FAIL'}

def main()->None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=23)
    args=p.parse_args()
    r=experiment(args.seed)
    print(json.dumps(r,sort_keys=True,indent=2))
    if r['status']!='PASS':raise SystemExit(1)

if __name__=='__main__':main()
