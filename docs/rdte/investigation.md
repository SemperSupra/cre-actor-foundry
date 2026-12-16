# First blind investigation · guestless resource diagnosis

The operator gives a minimum CPU count and minimum base RAM in MiB. The actor has to determine what evidence is missing, choose a read-only sensor for each gap and explain the result. The host creates paused Q35 machines with TCG, no network and no guest media. This is a local disposable laboratory. It grants no access to another runtime.

## Run

Use Linux with a readable process filesystem, Python 3.11+ and QEMU system x86 with multithreaded TCG. The [four independent Ubuntu jobs](../../.github/workflows/investigation.yml) record the distribution package, binary hash, effective source and checkout, timing and complete results. Run as an ordinary user.

```sh
python3 -B -m unittest discover -s tests -p test_lab_machine.py -v
python3 -B -m cre_foundry.investigation alpha
python3 -B -m cre_foundry.investigation beta
```

The same JSON result serves humans, automation and other actors. Inspect each trial's host, evidence, requests, finding and retired fields. The final line contains no launch path, process ID or job data. The runner records provenance separately. Any disagreement, incomplete cleanup or excess request fails the run.

## Evidence contract

- A fresh isolated interpreter receives a goal and zero or one prior observation. Each cycle resends only the goal and evidence collected so far. The fixed rule-based actor has no labels, environment from the runner, machine arguments, test order, host observations or future cases. This trusted-code experiment tests information flow.
- The actor selects from two sensor programs. An external validator admits only the exact query, operation and metric. It checks unique CPU indices or exact positive whole-MiB RAM. Each measurement uses the job's own Unix socket. At most two observations count, including any prior reading.
- Independently of QMP, the Linux host checks the CPU thread indices and the entire shared RAM file mapping and size. Both must match the launch plan. The validator reconstructs numerical shortfalls, checks the explanation and requires process retirement.
- Alpha requires two CPUs and 128 MiB. Beta changes the goal to three CPUs and 192 MiB and varies surplus, order and which measurements are supplied. Each panel includes sufficient resources, isolated CPU and RAM deficits, a joint deficit and a new process with restored resources. Each also tests marked stale, missing and contradictory synthetic observations. Those three must produce unknown with no extra reads. Separate tests reject mismatched QMP IDs.
- The host owns startup and shutdown. A restored allocation is a new process. No actor alters a machine. The independent evidence verifies configuration, without inferring application speed or why a resource deficit arose.

This first control selects known programs. Open-ended tool discovery, arbitrary code synthesis, guest operation, a learned investigator and a shared runtime assignment are outside its scope. The [reference-loss](r8.md) and [transformer](r12.md) experiments run independently and do not choose its verdict.
