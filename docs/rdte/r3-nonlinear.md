# R3-A — Feature-conditioned nonlinear expertise

Owner: [private CRE Actor Foundry #1](https://github.com/SemperSupra/cre-actor-foundry-private/issues/1). Only **original synthetic** training data.

## Executable method

`python3 -m unittest discover -s tests -p test_nonlinear.py -v`

`python3 -m cre_foundry.nonlinear --seed 23`

This experiment pretrains a 25-parameter tanh two-layer feed-forward network on a shared auxiliary linear task, deep-copies it into two separate specialists, and independently trains each on a distinct nonlinear task. All layers are trainable in each specialist. A 2-parameter sigmoid router then learns from held-out-type training examples to choose between frozen specialists **from numerical context**, not from a supplied task-domain label. Inference also evaluates a sparse top-1 selection using the same router. The evaluation retains a family label solely for independent measurement and wrong-route controls.

Three seeds and separate held-out generated examples test generalization. Negative controls: uniform routing, wrong expert, flipped context, empty training set. Source and pull-request checkout identities are independently recorded.

## Scope and next DOE

This is **not** a transformer architecture, pretrained LLM, learned sparse top-k router during training, nor causal system instrumentation. The synthetic context almost perfectly reveals the family, and two specialists together have 50 parameters plus 2 router parameters. A matched dense model, parameter-efficient routed adapters, randomized expert initialization, warmup/freeze DOE, and timing/budget comparison remain necessary before a real architectural conclusion. The current experiment is a useful staged learnability check, not evidence that native MoE is preferable.

No real firmware, private data, elevated privileges, model publication or paid accelerators.
