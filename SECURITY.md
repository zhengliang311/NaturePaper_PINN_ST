# Security policy

## Credentials

- Do not commit passwords, private keys, tokens, host-key bypasses, or credential-bearing command files.
- Treat credentials disclosed in chat, screenshots, shell history, or logs as compromised and rotate them.
- Use project-specific, passphrase-protected SSH keys and a trusted agent or secret manager.
- Verify server host-key fingerprints out of band before the first connection. Never disable host-key checking.

## Restricted transport data

Raw trajectories, operational signal identifiers, critical-facility locations, and control interfaces are `Restricted` unless a data owner explicitly classifies them otherwise. Store them outside Git with least-privilege access, encryption, retention limits, and an audit log.

## Control safety

Research software must not bypass local phase-conflict, yellow, all-red, pedestrian-clearance, pre-emption, or fail-safe logic. No action may be sent to a live system before GP5, G9, G12, ethics/operations approval, and an independent safety decision.

## Reporting

Record suspected data leakage, credential exposure, unsafe control behavior, or result tampering in the private risk register and notify the project PI and security owner. Do not include sensitive reproduction details in a public issue.
