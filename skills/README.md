# Shared FabSync skills

Put skills maintained by the FabSync team here, one complete folder per skill:

```text
skills/
  your-skill-name/
    SKILL.md
    references/     # only when needed
    scripts/        # only when needed
    assets/         # only when needed
```

The web app discovers `skills/*/SKILL.md` across all FabSync projects. New web-agent tasks receive
the catalog and paths to the selected source instructions. Skill discovery does not run a skill
or enable tools that the agent session does not have.

Use the same location for a specialist and a master workflow. A specialist handles a focused job;
a workflow describes how to combine specialists, with their prerequisites and review points.
Share the required specialist folders as well as the master workflow so another team member can use both.
Keep applicability in the `SKILL.md` frontmatter description and detailed instructions in its body
or supporting references. Prefer relative links and portable paths to another person's home folder.

To share an existing personal skill, copy its **whole folder**, including required scripts,
references and assets, here after reviewing it for team use. Do not use a symlink into a personal
home folder. Keep private credentials and machine-specific settings outside the skill. Add the
folder to version control and share it through the team's normal repository workflow; merely
putting it here does not synchronize another person's checkout. Personal sources are not moved
or rewritten by the app.

Open **Skills & guidance** in the sidebar and choose **Edit team guidance** directly on a skill
card for a shared FabSync skill to add use cases, exclusions and a team notice, or to link a workflow to its supporting skills.
These notes live in `knowledge/skill-guidance.json`, separately from source instructions. Include
that file when sharing the corresponding guidance through version control.

Personal skills remain available from `$CODEX_HOME/skills` (default `~/.codex/skills`). The catalog
labels each source. If a shared and personal skill have the same folder name, the shared version
is used and the app identifies the duplicate. Team guidance is available only for shared skills;
personal skills use their original instructions. Old notes for personal sources remain on disk but
are not applied. Sharing a personal skill with old notes flags them for review, even when the files
have identical contents. This discovery convention is implemented
by the FabSync web app; it does not install skills into another application's skill directory.
