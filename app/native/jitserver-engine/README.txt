JIT轻启 · JITserver headless core

This is a local, non-commercial derivative of CelloSerenity/JITserver 1.2.0.
See UPSTREAM.json and UPSTREAM_README.md for the pinned source and original terms.
The upstream notice requires explicit written permission for commercial use.
Full AGPL-3.0 text is retained in LICENSE; do not remove upstream notices.

Device communication, Cryptex/personalized DDI installation, CoreDevice USB
tunnel, debug proxy and QuickJS bindings come from upstream device.rs/scripts.rs.
Bundled JavaScript scripts are retained from the upstream project.

Local changes: JSON stdin/stdout bridge; USB-only selected-device routing;
no automatic wireless-debugging setting change; app entitlement validation;
script matching; mandatory memory-region and detach evidence; bounded script
runtime; ownership/cancellation via the Python parent; variable-size RSP packet
boundaries instead of assuming every address produces a 19-byte packet;
skip redundant DDI downloads if the device already has its development image.

Build with PowerShell: .\build.ps1 (Rust MSVC toolchain, VS Build Tools and CMake).
Build cache and output default to the installed application's D-drive directory.
The binary reads one JSON request line, then keeps stdin open for cancellation.
Actions: version / prepare / apps / execute. It is an internal backend, not a
network server. It does not listen on any external TCP endpoint.

An attach or script result is not proof of actual JIT execution inside an app.
Only explicit compatible targets should be selected; unknown targets require
manual script choice and must implement that script's JIT interface.
