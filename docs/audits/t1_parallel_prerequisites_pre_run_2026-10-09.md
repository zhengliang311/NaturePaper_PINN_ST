# Parallel P/R prerequisites

Current state: source preparation only; both scientific calculations are NOT_RUN. New fixed designs are `configs/physics/t1_point_capacity_interface_development_design.json` and `configs/physics/t1_causal_prefix_contract_development_design.json`. The shared parent is `scripts/remote/run_t1_measurement_prerequisite.py` and automatically follows construction with a distinct independent reader.

GPU2's current interpreter/NumPy/kernel/CPU23/single-thread environment matches the existing two-signal profile. GPU1 forwarding was refused; no repeated empty attempt was made. A runtime-only node001 job (19331) exited zero and supports the new node001-specific profile, not a scientific result. Actual work will use a new allocation and isolated source/output directories. Current commit and PRE/POST parent/child environment, input preservation and actual exits remain required by SOP §9.

Only this new interface, prefix projection and independent equations are being checked. The completed H/data and finite-support studies are not repeated. Formal R+ remains negative, the protected RW/2700 task is unused, T2 remains on hold, and no calibration or final holdout is generated. The real-event access gap remains separate; NDW is not accessed by these tasks. Manuscript updates await actual scientific evidence.
