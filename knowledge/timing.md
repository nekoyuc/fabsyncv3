# FabSync timing guidance

Status: initial human-maintained guidance, not learned estimates.

- Get a small visual concept in front of the client before detailed sourcing or modeling.
  Save the preview, state assumptions and open choices, and ask for direction approval.
  Obtain separate detailed-design approval before purchasing or fabrication.
- Judge a running task by model output, tool activity, and completed artifacts. A quiet console
  or a long elapsed time alone does not prove failure. A status heartbeat is not task progress.
- Use bounded passes: search for compatible products, stop when requirements are met, and split
  substantial modeling or rendering into reviewable steps. Save useful artifacts as work finishes.
- Allow more time for complex geometry or rendering when justified. Choose limits before the run;
  the orchestrator does not automatically increase its own limits. Keep a hard cap even while
  output continues, and inspect the last reported activity after an interruption.
- `--timeout` is the inactivity limit (default 600 seconds) and also bounds startup requests.
  `--max-turn-seconds` caps each AI turn (default 1800 seconds). Human design-review and tool-approval waiting time is excluded.
  `--blender-timeout` limits one Blender process (default 180 seconds); its MCP timeout is that
  limit plus 60 seconds. For a longer modeling call, allow room in both the inactivity and
  total-turn limits as well as the Blender limit. FabSync MCP calls retain a 30-second limit.
- Many tools currently simulate immediate completion. Do not treat their durations as estimates
  for real purchasing, printing, assembly, or delivery. State assumed physical durations and
  uncertainty when using the schedule estimator.
- `request_human_help` is a client-handled interaction available in every role. Human waiting is
  excluded from both AI deadlines and is not subject to the fabrication MCP timeout. `/later`
  saves an unanswered request for resume. Use help for missing human input and also as a final
  recovery attempt before giving up when the human might offer another path.
- Do not collect timing observations or train estimates yet. This file is the shared starting
  policy. When real adapters exist, decide what evidence to collect and review before learning
  task-specific estimates. Ordinary execution logs remain available for troubleshooting.

FabSync loads this file into each new stage's instructions when it exists in the repository.
