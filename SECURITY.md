# Security policy

Security fixes are evaluated for the current `main` branch. Use the [private vulnerability reporting form](https://github.com/JustAppTools/hospitalscope/security/advisories/new) to contact the maintainers. Provide affected versions, impact, and reproducible details using synthetic data. Keep sensitive details out of public issues and pull requests.

HospitalScope runs as static browser code and reads bundled demonstration data. It has no registration, analytics, or patient record upload. Third-party sites are reached only through user-selected reference links. Treat public datasets as untrusted input. Keep credentials, PII, PHI, and private institutional records outside the project.

CI separately audits production dependencies and the complete npm dependency tree. Review remediation impact and test any upgrades before merging.
