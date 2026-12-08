# Workshop reply runtime failure — 2026-11-10

Workshop event63 and all three attached photos reached FabSync. The intake and one automatic recovery failed before any agent turn: the pinned Codex0.166.0 executable was removed during an update. Current Codex0.167.1 is installed, but its real sandbox probe fails because the host AppArmor attachment covers only0.165.0/0.166.0.

The prepared repair updates only that existing Codex attachment to cover this user's installed release binaries. It leaves global AppArmor restrictions and Codex sandbox enforcement enabled. The profile compiles without kernel installation. See host-profile.patch and runtime.patch for exact changes.

Run in your own terminal:

```bash
cd /home/yucblob/src/fab_sync_v3/validation/workshop-runtime-20261110
sudo python3 install-host-profile.py && python3 finish-repair.py
```

The first script backs up and reloads only the Codex host profile. The second runs as the normal user, verifies actual sandbox writes and denied outside writes plus the approved MCP catalog, then changes the existing service override to Codex's stable launcher. It restarts FabSync only when all projects, Guides and discussions are idle, preserves pause/stop instructions, verifies the original photos, and submits one idempotent recovery through normal intake. It does not restart the workshop or send another workshop request. Recovery receipt and native verification files record the results; queued intake alone does not prove successful model execution.

If the project becomes busy or paused, the completion script stops before changing the service; rerun it after the existing work ends, preserving any human pause instruction.

Documentation: https://learn.chatgpt.com/docs/sandboxing
