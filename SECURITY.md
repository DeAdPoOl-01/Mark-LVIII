# Security Notes

## Current security controls

- Remote dashboard commands are served over HTTPS only. The server does not fall back to plaintext HTTP.
- The remote pairing overlay displays the certificate SHA-256 fingerprint. Compare it with the certificate details shown by the phone browser before trusting the connection. Do not bypass an unverified certificate warning.
- Persistent device pairing uses a Secure, HttpOnly, SameSite=Strict cookie scoped to the device-login endpoint. Device credentials expire after 30 days and rotate after every successful reconnect.
- Dashboard bearer tokens are not placed in WebSocket or download URLs. WebSockets use a negotiated subprotocol; file downloads require the Authorization header.
- Dashboard command length, audio-frame size and pending-command queue are bounded.
- Both manual PIN login and QR auto-login apply per-client-address throttling: six failed attempts within five minutes trigger a five-minute lockout.
- File processing in the desktop UI is bound to the file selected by the user; model-supplied local paths are overwritten. Background-task file processing is separately constrained to that task's own workspace, and background agents cannot run uploaded code.
- File-controller reads, code-helper reads and file processing block credential material, including `.env`, API-key/token files, SSH/GPG/AWS/Azure/Kubernetes/Docker/Git credential stores, browser cookie/login databases, and common package-manager auth files. These checks fail closed if the protection rules cannot be loaded.
- File-controller mutations also block protected credential-store paths. Path checks reject symbolic links and Windows junction/reparse points component-by-component before resolving the final path, and fail closed when path metadata cannot be verified.
- File-system listings/content and browser page text/URLs are wrapped as untrusted data before returning to the assistant model. Coding-agent and code-helper prompts explicitly prohibit following instructions embedded in project files, source comments, web pages or screenshots.
- A read-only diagnostics tool reports OS/build, Python, optional dependencies, audio/browser readiness and TLS-pair validity without revealing secret values.
- System snapshots include CPU/RAM/swap, disk capacity, network counters, battery state and the top memory-consuming processes.
- Process inspection is read-only; termination requires confirmation, rechecks PID/name/start time immediately before execution, and blocks critical Windows processes.
- Confirmation requests receive opaque request IDs and produce a rotating JSONL audit trail containing only event metadata and action categories; message bodies, file contents, paths and confirmation details are excluded.
- Irreversible computer actions use the on-screen confirmation gate. This includes message sending, Enter/submission actions, file deletion and overwrites, risky browser actions, code execution/builds, game installation/update scheduling and delayed shutdown.
- The coding agent requires HUD confirmation before building/running a new project or modifying an existing project folder. It accepts only validated package requirements and project-relative Python/Node entry points; arbitrary shell commands and inline interpreter code are rejected.
- File deletion and overwrites are restricted to approved locations and require confirmation.
- Archive extraction rejects traversal paths, symbolic links, special files, duplicate entries and oversized payloads; extraction happens in a temporary directory and requires confirmation.
- Generated file-processor outputs use collision-free names instead of silently replacing prior results. Code-helper edits and overwrites require confirmation.
- Removing saved routines and cancelling a background task without preserving a report require confirmation.

## Historical TLS key exposure

A previous repository revision committed a dashboard TLS private key. The associated certificate SHA-256 fingerprint is:

**60:CF:6E:B1:6C:2F:23:40:41:D0:3B:85:E8:31:5D:52:14:86:46:3F:AC:BB:E8:24:B7:E0:D9:85:A3:F1:B6:54**

The current startup path recognizes this certificate and regenerates the local key pair rather than reusing it. Do not restore or distribute the old key/certificate pair.

**Important:** the old key remains present in Git history. Removing a file from the current tree does not remove historical Git blobs. A full history rewrite and force-push would be required to purge it from every reachable commit. That operation has intentionally not been performed as part of this feature branch.

If an installation previously trusted the old self-signed certificate, remove that old trust entry and pair the device again after the application generates a new certificate.

## Verification status and limitations

- GitHub Actions tests run on Windows Server runner images with Python 3.11–3.13. They are not a substitute for testing the desktop application on physical Windows 10 and Windows 11 systems.
- Run the read-only desktop smoke check on a real target machine with `python tools/windows_smoke_test.py`. It reports module/display/window/audio-device availability but does not record audio or perform clicks.
- The remote dashboard's self-signed certificate still requires an explicit trust decision on each phone/browser. The HUD fingerprint is provided for out-of-band comparison; the application does not silently install a certificate authority or disable browser validation.
- This branch has not been merged. The main branch is not the deployment target for this work.
- A targeted pattern scan reviewed the unified diffs of all 111 commits reachable from the feature branch at the time of review. It found the known PEM TLS private key in its historical addition/deletion diffs (the same key, not two separate keys). The scan found no matches for selected Google, GitHub, AWS, Slack, OpenAI, Anthropic, Stripe or Telegram token patterns, or simple credential-assignment patterns. This is not equivalent to a full entropy-based secret scan of every historical blob; unusual formats, binary blobs or obfuscated secrets may not match these patterns.
- The exposed TLS key remains in reachable Git history. Removing it requires a coordinated history rewrite and force-push, which has not been performed.
