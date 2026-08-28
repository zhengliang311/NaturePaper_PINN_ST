# T2 server-only traffic-execution amendment (2026-08-27)

## Authority and scope

The project owner requires every experiment to run on the supplied servers.
For T2, any process that advances SUMO traffic time is an experiment,
including SV/DB-SV API micro-gates, route-completion checks, smoke runs,
development pairs, and confirmatory campaigns.

Local work is limited to pure-Python tests, static validation, artifact
generation, XML parsing, and `netconvert` compiler compatibility checks that
do not advance road traffic. “Network” means only the road transportation
network; this amendment has no computer-network or cyber-security scope.

## Consequence for current drafts

The current v0.4/v0.5 wording requires some SUMO micro-gates both locally and
remotely. That wording is not execution authority and is superseded by this
owner constraint. Before the first traffic step, the machine contracts and
protocols must be versioned to name only frozen server environments.

At least two retained server-side environment manifests should be used when
feasible: the existing GPU2 SUMO 1.18 candidate and a separately installed,
hash-frozen SUMO 1.25 reference on an authorized server. Sharing one host is
not equivalent to independent hosts and must be reported if unavoidable.

No local or remote SUMO traffic simulation has been authorized by this note;
SV01--SV13 and DB-SV01--DB-SV13 remain `NOT_RUN`.
