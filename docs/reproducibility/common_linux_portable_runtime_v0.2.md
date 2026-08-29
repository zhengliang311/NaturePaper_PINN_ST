# Common Linux portable scientific runtime v0.2.1

This is a **non-submission reproducibility record** for the urban road traffic
network simulation and PINN study. Internal terms such as contract version,
stager, admission status, fingerprints and receipt states belong here; they
must not appear in a Nature-family manuscript or its scientific Supplementary
Information.

## Result and boundary

The v0.2.1 contract freezes a complete cross-GPU1/GPU2 *candidate* userspace:
CPython 3.11.15, uv 0.12.7, 39 exact scientific distributions, PyTorch
2.6.0+cu118 with its CUDA 11.8 closure, and eclipse-sumo 1.25.0. Every artifact
has an exact filename, byte count, SHA-256 and publisher URL. The verifier
deterministically projects those records into the canonical schema accepted by
the existing stager.

This is not a provisioned runtime. No server was contacted, no artifact was
downloaded or staged, no archive or wheel was unpacked, no scientific package
was imported, no CUDA context was initialized, no SUMO traffic process or
TraCI connection was started, and no PINN training was run. All host receipts
remain `NOT_RUN`; the only valid local result is `PASS_DRAFT_ONLY`. Formal
eligibility and research-execution authority remain false.

The v0.2.1 contract is an independent portable successor. It does not edit,
reinterpret or promote v0.1. In particular, it does not inherit the earlier
project-selected glibc 2.28 floor.

## Frozen artifact accounting

| Artifact group | Count | Exact bytes |
| --- | ---: | ---: |
| CPython publisher archive | 1 | 30,939,767 |
| uv publisher archive | 1 | 19,419,908 |
| Scientific virtual-environment wheels | 39 | 3,057,870,180 |
| Isolated eclipse-sumo wheel | 1 | 105,816,894 |
| **Complete projected bundle** | **42** | **3,214,046,749** |

The canonical 42-artifact manifest is 17,825 bytes with SHA-256
`84710197aa93a21b43f4bb3c2016889f54dcc3e39ab4448cd89f7b4597004ac4`.
The source contract is 46,993 bytes with raw SHA-256
`164f6ccbe231ae82a56ee37a3ae0ac1d19536b5d94ea462913aa4b6cb59f5786`.
Its canonical 39-record artifact set has SHA-256
`880f78a862eb914cf0713fa95ed0ea958249febc739bda192a11e29ca58d714a`.

The exact installed-distribution target is:

| Distribution | Version | Wheel class |
| --- | --- | --- |
| annotated-types | 0.8.0 | pure Python |
| cffi | 2.1.1 | CPython 3.11, manylinux_2_17/manylinux2014 |
| cryptography | 46.0.7 | exact CPython 3.11 `abi3`, manylinux_2_17/manylinux2014 exception |
| filelock | 3.32.4 | pure Python |
| fsspec | 2026.7.0 | pure Python |
| jinja2 | 3.1.6 | pure Python |
| markupsafe | 3.0.3 | CPython 3.11, allowed platform-tag intersection |
| mpmath | 1.3.0 | pure Python |
| networkx | 3.6.1 | pure Python |
| numpy | 2.0.2 | CPython 3.11, manylinux_2_17/manylinux2014 |
| nvidia-cublas-cu11 | 11.11.3.6 | CUDA 11, manylinux2014 |
| nvidia-cuda-cupti-cu11 | 11.8.87 | CUDA 11, manylinux2014 |
| nvidia-cuda-nvrtc-cu11 | 11.8.89 | CUDA 11, manylinux2014 |
| nvidia-cuda-runtime-cu11 | 11.8.89 | CUDA 11, manylinux2014 |
| nvidia-cudnn-cu11 | 9.1.0.70 | CUDA 11, manylinux2014 |
| nvidia-cufft-cu11 | 10.9.0.58 | CUDA 11, manylinux2014 |
| nvidia-curand-cu11 | 10.3.0.86 | CUDA 11, manylinux2014 |
| nvidia-cusolver-cu11 | 11.4.1.48 | CUDA 11, manylinux2014 |
| nvidia-cusparse-cu11 | 11.7.5.86 | CUDA 11, manylinux2014 |
| nvidia-nccl-cu11 | 2.21.5 | CUDA 11, manylinux2014 |
| nvidia-nvtx-cu11 | 11.8.86 | CUDA 11, manylinux2014 |
| pandas | 2.2.3 | CPython 3.11, manylinux_2_17/manylinux2014 |
| pyarrow | 17.0.0 | CPython 3.11, manylinux_2_17/manylinux2014 |
| pycparser | 3.0 | pure Python |
| pydantic | 2.10.6 | pure Python |
| pydantic-core | 2.27.2 | CPython 3.11, manylinux_2_17/manylinux2014 |
| python-dateutil | 2.9.0.post0 | pure Python (`py2.py3-none-any`) |
| pytz | 2026.3.post1 | pure Python (`py2.py3-none-any`) |
| PyYAML | 6.0.2 | CPython 3.11, manylinux_2_17/manylinux2014 |
| ruamel.yaml | 0.18.17 | pure Python |
| ruamel.yaml.clib | 0.2.15 | CPython 3.11, allowed platform-tag intersection |
| scipy | 1.13.1 | CPython 3.11, manylinux_2_17/manylinux2014 |
| six | 1.17.0 | pure Python (`py2.py3-none-any`) |
| sympy | 1.13.1 | pure Python |
| threadpoolctl | 3.6.0 | pure Python |
| torch | 2.6.0+cu118 | exact legacy `linux_x86_64` exception |
| triton | 3.2.0 | CPython 3.11, manylinux_2_17/manylinux2014 |
| typing-extensions | 4.16.0 | pure Python |
| tzdata | 2026.3 | pure Python (`py2.py3-none-any`) |

The SUMO wheel is deliberately outside the 39-distribution scientific virtual
environment and is intended for a separately frozen target tree.

The two ruamel distributions are runtime dependencies, not development-only
tools. `run_evidence_v05._load_contract` imports `ruamel.yaml` whenever it
loads the strict unique-key YAML authority, and ruamel.yaml 0.18.17 requires
ruamel.yaml.clib 0.2.15 or newer on CPython below 3.15. An exact uv 0.12.7
wheel-only resolution for CPython 3.11 on `x86_64-manylinux_2_17` selected
0.18.17 and 0.2.15. Both identities were then frozen from official PyPI JSON;
no ruamel.yaml or ruamel.yaml.clib wheel payload was downloaded or installed
for this metadata resolution.

The contract also binds the current 953-byte `pyproject.toml`, its eight base
requirement declarations, the requested `pinn` extra, the exact source bytes
containing the runtime ruamel and cryptography imports, and the additional operational
`threadpoolctl` readback requirement. A full uv 0.12.7 target resolution was
replayed for CPython 3.11 on `x86_64-manylinux_2_17`, with wheel-only mode and
the exact ten frozen root requirements. PyTorch was supplied as its exact
hash-fragmented CUDA 11.8 wheel URL, while all registry dependencies used the
default PyPI index with the safer `first-index` strategy. The replay returned
the same 39 name/version pairs. The canonical root-requirement,
resolved-name/version and 36-edge
dependency projections are all hashed in the contract; the repository CLI
also rejects a changed `pyproject.toml` or import-source byte sequence.

This resolver replay establishes a version-compatibility solution, not a
trusted build or installed closure. Its local resolver executable was bound by
version and target but not by a captured executable-byte receipt, and registry
resolution is explicitly not artifact-source authority. The individual
frozen filenames, sizes, hashes and URLs remain the artifact
authority, while future static and dynamic receipts remain required before
any import or scientific execution.

## Portable-wheel rule

The selected CPython publisher archive declares a glibc 2.17 baseline. Native
PyPI wheels must declare CPython 3.11 and at least one platform tag equal to
`manylinux_2_17_x86_64` or `manylinux2014_x86_64`. Dot-separated platform tags
in a wheel filename are alternatives, so compatibility is an intersection
test, not a substring ban.

This distinction matters for MarkupSafe 3.0.3 and ruamel.yaml.clib 0.2.15.
Their selected official wheels declare `manylinux2014_x86_64`,
`manylinux_2_17_x86_64` and `manylinux_2_28_x86_64`. They are compatible
because two declared alternatives intersect the allowed set. A
`manylinux_2_28-only` or higher-only wheel has no such intersection and is a
hard failure. The tests explicitly cover both cases, preventing a valid
multi-tag wheel from being rejected merely because its filename also
advertises a newer alternative.

Universal `py3-none-any` and `py2.py3-none-any` wheels are accepted as pure
Python. NVIDIA CUDA 11 wheels use `py3-none-manylinux2014_x86_64`. The pinned
PyTorch wheel predates its publisher's manylinux tag transition and uses
`cp311-cp311-linux_x86_64`; this is a one-filename, one-hash exception. The
selected cryptography 46.0.7 wheel uses `cp311-abi3` and declares both allowed
Linux tags; it is accepted only for its exact filename and exact official
SHA-256, while all other `abi3` filenames remain rejected. After
hash verification, a separately authorized diagnostic may perform controlled
static unpack without executing any extracted byte. Execution of the locked
CPython remains forbidden until the unpacked archive/tree and static ELF
closure pass. The later load/import probe creates the dynamic ELF/loader
receipts; those receipts are required for runtime admission, not circularly
required before static unpack.

## Publisher evidence

Artifact identities were checked against the official per-release
[PyPI JSON API](https://docs.pypi.org/api/json/), the official
[PyTorch CUDA 11.8 wheel index](https://download.pytorch.org/whl/cu118/torch/),
the [python-build-standalone 20260807 release](https://github.com/astral-sh/python-build-standalone/releases/tag/20260807),
its official
[Linux runtime requirements](https://github.com/astral-sh/python-build-standalone/blob/main/docs/running.rst#linux),
the [uv 0.12.7 release](https://github.com/astral-sh/uv/releases/tag/0.12.7),
and the official
[eclipse-sumo 1.25.0 metadata](https://pypi.org/pypi/eclipse-sumo/1.25.0/json).
The three newly required distribution identities were checked against the
official [cryptography 46.0.7](https://pypi.org/pypi/cryptography/46.0.7/json),
[cffi 2.1.1](https://pypi.org/pypi/cffi/2.1.1/json), and
[pycparser 3.0](https://pypi.org/pypi/pycparser/3.0/json) release metadata.
URLs alone are not installation authority: filename, size and SHA-256 must all
match the contract. These metadata checks are neither publisher authentication
nor a reproducible-build proof.

## Canonical stager projection

The verifier constructs the complete manifest in memory from the three
publisher artifacts and 39 distribution records. It uses the exact
`LOCKED_ARTIFACT_BUNDLE-v0.1` schema, seven-host HTTPS allowlist, sorted unique
artifact IDs and five false execution-policy flags required by the existing
stager. The projection validator mirrors the stager's 246-character filename,
512-artifact and 16-GiB aggregate-size bounds. Tests pass the emitted canonical bytes directly to
`stager.validate_manifest`; no duplicate hand-maintained manifest is needed.

Local read-only validation:

```text
python scripts/remote/verify_common_linux_portable_runtime_v02.py --repo .
python -m pytest -q tests/workflows/test_common_linux_portable_runtime_v02.py
```

Canonical manifest emission to standard output:

```text
python -c "import pathlib,subprocess,sys; pathlib.Path('bundle_manifest.canonical.json').write_bytes(subprocess.check_output([sys.executable,'scripts/remote/verify_common_linux_portable_runtime_v02.py','--repo','.','--emit-stage-manifest']))"
```

Emission only materializes contract-derived JSON. It does not download or
stage the 3,214,046,749 artifact bytes. Any future invocation of the downloader
requires separate operational authority and must provide the externally
expected canonical manifest SHA-256. The stager itself still forbids artifact
unpacking and execution, SUMO traffic, TraCI connections and PINN training.

## What the glibc floor does and does not prove

The corrected read-only diagnostics report glibc 2.27 on GPU1 and 2.39 on GPU2.
GPU1 is corroborated by the runtime version query, the Ubuntu GLIBC 2.27-3ubuntu1.6
`ldd` identity and the resolved `libc-2.27.so` bytes. The earlier 2.25 value was a
transcription/diagnostic-reading error and is retained only inside immutable v0.1
historical bytes; it does not represent the current GPU1 host. Both corrected versions
exceed the publisher's 2.17 floor, so both hosts are
*version-compatible candidates*. That statement does not prove that the exact
CPython archive loads, that every native wheel resolves the same ELF closure,
or that CUDA and SUMO behave correctly on either host.

The future diagnostic sequence is deliberately acyclic:

1. stage and verify the exact bundle and source-manifest bytes without
   unpacking;
2. under separate authority, perform controlled static unpack without
   executing an archive, wheel, interpreter or shared object;
3. hash the extracted trees and inspect the interpreter, ELF loader,
   `DT_NEEDED` records and recursively resolved static library closure;
4. only if that static closure passes, execute the locked CPython for bounded
   load/import probes and capture dynamic mappings and import origins;
5. replay installed wheel `RECORD` entries and compare complete trees;
6. run a bounded CUDA driver allocation/synchronization probe; and
7. check SUMO tool versions and imports without starting a traffic process or
   opening a TraCI connection.

Only after those observations may the two installed userspaces be compared.
Any mismatch fails closed and requires a new versioned record rather than an
in-place edit.

## Machine-configuration and scientific-claim boundary

Equal application bytes would establish only a common-userspace candidate.
They do not establish seven-axis runtime equivalence. GPU1 and GPU2 have
historically differed in kernel, glibc, NVIDIA driver and CPU microcode even
when their GPU product names match. Scheduler placement, device firmware,
loaded driver libraries, CPU features, thread libraries, clocks, power,
temperature and co-tenant load can also change numerical or wall-clock
outcomes.

Consequently, the roles cannot be pooled as interchangeable replicates. A
future workflow must first demonstrate same-host repeatability, retain the
machine configuration as an experimental factor, and treat cross-host results
as a predeclared multi-axis robustness analysis unless every relevant axis is
observed equal. Performance claims additionally require exclusive-resource,
clock, power, thermal and load evidence. This v0.2.1 record supports none of
those scientific claims by itself.
