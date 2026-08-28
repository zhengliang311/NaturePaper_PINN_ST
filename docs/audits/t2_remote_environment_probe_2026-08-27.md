# T2 remote road-traffic environment probe (2026-08-27)

## Scope and credential handling

This was a read-only environment and compiler probe for SUMO road-traffic
work. Existing SSH public-key authentication succeeded on all four declared
ports. No password was sent, written to a file, or placed on a command line.
No SUMO traffic simulation was run.

## Observed hosts

- GPU1 server slot (`<GPU1_SSH_ENDPOINT>`, port `<GPU1_SSH_PORT>`): Linux and Python 3.6.9; no SUMO trio,
  traci, or sumolib on PATH; two RTX 3080 Ti. Not T2-ready.
- GPU2 server slot (`<GPU2_SSH_ENDPOINT>`, port `<GPU2_SSH_PORT>`): Linux and Python 3.12.3; SUMO trio
  1.18.0, traci, and sumolib present; two RTX 3080 Ti. Compatibility candidate
  only.
- CPU1 server slot (`<CPU1_SSH_ENDPOINT>`, port `<CPU1_SSH_PORT>`): Windows; no Python or SUMO trio on PATH;
  one NVIDIA T1000. Not T2-ready.
- CPU2 server slot (`<CPU2_SSH_ENDPOINT>`, port `<CPU2_SSH_PORT>`): Windows and Python 3.12.7; no SUMO trio,
  traci, or sumolib on PATH; one NVIDIA T1000. Not T2-ready.

GPU1 and GPU2 each exposed about 540 GB system memory and 24 logical
processors. GPU2 reported 11,872 MB and 12,035 MB free on its two 12,288 MB
GPUs during the probe. These are availability observations, not reservations.

CPU-host CIM hardware fields were unavailable under the probe account, so no
CPU or system-memory values are inferred for CPU1 or CPU2.

## Isolated SUMO 1.25.0 provisioning addendum

After the read-only probe, the official `eclipse-sumo==1.25.0` Linux wheel was
installed into a new project-specific target directory on GPU1 and GPU2:

- GPU1: `<GPU1_REMOTE_HOME>/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget`
- GPU2: `<GPU2_REMOTE_HOME>/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget`

GPU1 used an existing Python 3.11.15 interpreter only to perform the isolated
`--target` installation; that interpreter environment was not modified. GPU2
used Python 3.12.3. On both hosts, the wheel-provided `sumo --version` reported
1.25.0, and TraCI plus sumolib imported from the target's `sumo/tools` tree.
The wheel's top-level `bin/sumo` entry is a Python launcher and is not treated
as the authoritative executable. The hashes below bind the native
`sumo/bin/sumo` and `sumo/bin/netconvert` files; invocation also has to bind
the selected Python interpreter and `sumo/tools` import tree.
The two hosts produced the same executable digests:

- sumo: `19a464e239897f301436ede0a8a26ce5b84b6445d1fefb416625cf2f7d3adb85`
- netconvert: `a2a34bf584871b2128424130f14aa466b251cd6bd6e7efaeed44cd75e5358fa9`

A first attempt to create a conventional GPU2 virtual environment could not
bootstrap pip because the host lacked the required ensurepip/venv component.
Its incomplete directory
`<GPU2_REMOTE_HOME>/NaturePaper_PINN_ST_envs/sumo-1.25` is not an authorized
runtime and must not be used. The successful `sumo-1.25-pytarget` directory is
separate from it.

Provisioning and import/version/hash checks did not advance SUMO traffic time.
These directories remain candidate runtimes until their complete environment
manifests and server-only validation gates are durably attested.
## GPU2 candidate byte digests

The following read-only SHA-256 observations bind the candidate binaries and
source/schema trees. They are not yet an accepted environment manifest.

- sumo executable:
  362ee67a1132841c70e5aa3153907af3e6f55b392917a8e33312df79a8f1000b
- netconvert executable:
  9ec5ab72d4e4a4c5d1447423d83a29bbbeb7e7191b3937ce6ea0b2aa340f1796
- duarouter executable:
  10d7b80152a749b44d3e041368b726b22aa0e84ec3743d0c85f272f10298989d
- Python 3.12 executable:
  1643dacd9feaedc58f3cc581e4d22577dfe25c09b10282936186ccf0f2e61118
- TraCI source tree, 35 files and 341,275 bytes:
  458de9a9ea791bb39e6336c29599d444a5ae7c013e1ee4f2e6035f52403e3d4d
- sumolib source tree, 72 files and 543,121 bytes:
  1b46f9651826c203b11e11e2f9f5c74b7f6396a1bb90db90204d259506659890
- SUMO XSD tree, 59 files and 442,687 bytes:
  b4098df567c23b8fb691f17663aea48a43abcac5245ed410f51169356f679fcd
- SUMO typemap tree, 18 files and 26,488 bytes:
  9f3a09f824a9c119615fcfc015c5e525f0942574bdebd962bfdf9c043e0f9aeb

Tree digests use canonical sorted records and normalization
SOURCE_TREE_EXCLUDE_PYC_SYMLINKS-v1.
## GPU2 API compatibility observation

The SUMO 1.18.0 Python modules exposed every API required by the current
adapter design: simulation time and option readback, last-step emergency-stop
IDs, lane permission/speed getters and setters, active vehicle IDs, vehicle
type ID and lane ID, type-class lookup, route lookup, and updateBestLanes.

SUMO 1.18.0 also exposed vehicle.getVehicleClass, whereas the local 1.25.0
probe did not. The adapter therefore continues to use the cross-version chain
vehicle.getTypeID followed by vehicletype.getVehicleClass and does not depend
on the extra 1.18.0 method.

## Remote netconvert 1.18.0 falsification result

Two independent compiles with absolute input paths produced different raw
network hashes because five metadata lines embedded the two different working
directories:

- run 1 raw SHA-256:
  8b5123840c7a5105429d43a834617ad4503c7a9426399c5792f3fab2380bec16
- run 2 raw SHA-256:
  d3d3fc3e3d4dbf16679fdf41f54fd3626405d93dfe85fd27ca75f27f5e98dfcb

Two further compiles used identical relative arguments and were deliberately
separated in time. Their raw files differed on exactly one line: the generated
timestamp in the leading comment.

- relative run 1 raw SHA-256:
  356a0618133dcb9217b4f451a84475511a9bb607ecde09c14d94bd2af3957385
- relative run 2 raw SHA-256:
  a29c2174d3dda94a7d1b27a0891c7cdd5a14309ab97c6bac3459f7f396148b4b

Both relative outputs passed the complete parser audit. They had identical 12
movement/via records, eight green-foe checks, committed-via sets, and these
semantic digests:

- movement-binding SHA-256:
  c0e96f7eec8c2c407337a17779de631a3a2346235eb736187434e49b8de9b354
- compiled-structure SHA-256:
  4481e5b7cfd6b20c9cc4e21359cf1c2622883375db77e04e36c14a0a37bfe8c1
- current checker normalized net-root SHA-256 for SUMO 1.18.0:
  25c8c559e9d64632e108caabde5ef219f0a2705a427decbe6fa880185ce50c2e
- current checker canonical report SHA-256 for SUMO 1.18.0:
  31c0271a87ff395fc54ba23ba516cd8bdc2059f8f231b6e3ede36eda2227e9a2
- independent comment-free, whitespace-stripped C14N SHA-256 for SUMO 1.18.0:
  5414e1de5d451126a206ade0f75853975ce4b380d516990f51bfab314fe7e0fd

The current checker normalized net-root digest from local SUMO 1.25.0 was
03c6fbcc609bae77fc4edc736960f4a154022c0da3d91a10552da78109c4d76a.
Its independent whitespace-stripped C14N digest was
1c56bd5bef3fd244a097a08689c3ab57b6c54946c45971225b1f64ba8943a001.
Full normalized XML is therefore version-specific, while the frozen movement
and required-structure digests matched across 1.18.0 and 1.25.0.

The host contains /usr/share/sumo/data/xsd, data/typemap, and tools. A further
compile with SUMO_HOME=/usr/share/sumo completed without the prior validation
warning and produced the same normalized net-root and canonical report digests
recorded above.
## Hard consequences

GPU2 is not yet a frozen campaign environment. Its netconvert warned that
SUMO_HOME was unset and XML validation was disabled. Before any micro-suite,
SUMO_HOME and schema resolution must be frozen and verified.

The execution contract must distinguish the retained raw network artifact
hash from a timestamp/path-insensitive semantic network digest. A repeated
compile test that happens within one second is insufficient evidence of raw
byte determinism. The failed raw comparisons above remain part of the audit.

SV01-SV13, smoke, the 12 development pairs, and the 120 frozen pairs remain
NOT_RUN. No traffic effect, scientific Gate, or publication-readiness claim is
supported by this environment probe.
