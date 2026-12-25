# SignPath certificates

`signpath-test-cert.cer` is the PUBLIC test certificate issued by SignPath for the Save Garage [OSS] project (self
signed, DER). It carries no private key. The Windows release workflow pins its SHA-256 fingerprint and uses it only to
verify test-signed builds on a disposable GitHub-hosted runner. It is never used to sign and is never trusted on any
machine other than an ephemeral CI runner.

Pinned SHA-256: A03FA1CE3936C920B87A3C33BB665FCD3AF23C08E59023499F008988A3FD9395
Subject/Issuer: CN=Test certificate for 'Save Garage [OSS]' (self signed)
Valid: 2026-12-21 to 2029-12-21

The production certificate, once issued, chains to a public trusted root, so production verification uses the normal
trusted chain and does NOT trust this test certificate.
