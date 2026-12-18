# Prompt to paste into Claude Code

Open Claude Code in this folder and switch to plan mode. Then paste everything below the line.

Claude Code will first show a plan. Accept it so it can write the four notes files. That only allows the notes. Application code starts only after you type APPROVED.

---

You are building Sampati, a local camera vision application for Indian factories. I am Akshat. I decide what gets built. I am new to computer vision, so explain choices in plain words and tell me directly when something won't work.

**Files in this folder**
- `docs/BLUEPRINT.md`: the full design. Source of truth.
- `docs/ui-reference.html`: the interface to match.
- `CLAUDE.md`: working rules.
- `.claude/agents/`: helpers with fixed models.
- `docs/HOUSE_RULES.md`: my extra coding rules, if I have added them.
- `visitor_counter.py`: my earlier office test, if present. You may reuse its line-crossing logic, but not Ultralytics.

**PHASE 0: WRITE IT DOWN FIRST. NO APPLICATION CODE.**

1. Read the blueprint once, fully. After today, read only the section a task needs.
2. Look at this folder and this PC: operating system, Python, Node, Docker, GPU. Read only. Install nothing.
3. Challenge the blueprint. List anything that is wrong, risky, missing or contradictory, with your fix. Be blunt. If you find nothing in a section, don't pad it.
4. Check the current stable version and licence of each package in section 2 from its official source. If you can't confirm one, write "not verified".
5. Write these four files. Point to blueprint sections and do not copy them:
   - `docs/SPEC.md`: numbered requirements (R1, R2 and so on), each one testable, with its blueprint section. Then the assumptions, and the questions only I can answer.
   - `docs/DECISIONS.md`: each choice with the reason, what was rejected, the version and the licence.
   - `docs/TASKS.md`: full detail for phases 1 and 2, and one line per task for later phases. Each detailed task has an ID, goal, files, blueprint section, requirement IDs, pass check, and who does it (Opus, Sonnet or Haiku). A task should fit in one short session.
   - `docs/PROGRESS.md`: current phase, last done, next task, blockers. Under 60 lines.
6. Check your own work: every requirement has a task, every task has a pass check, and every adjustable value in blueprint 4.2 has a home in the settings registry.
7. Give me a summary of 15 lines at most: the biggest risks, what you would change, and what you need from me.

Then STOP. Do not write application code until I reply with the word APPROVED. "Looks good" or a question is not approval.

**AFTER I APPROVE**

- Work one phase at a time, in the order of blueprint section 11, one task at a time.
- For each task: read it, build it, write its test, run `python tools/check.py`, commit, update PROGRESS.
- Start phase 2 only after phase 1 has passed on real video. If accuracy or speed fails, stop and show me the numbers and options.
- At the end of a phase, run `reviewer`, fix what it finds, tag the commit, and show me proof: the command, the result, and a screenshot for anything on screen. Then wait for me before the next phase.
- Before starting a later phase, write its detailed tasks first, then build.

**CUSTOMISABLE MEANS THIS**

- If an admin may ever want to change a value, it goes in the settings registry, with a label, help text, limits and permission. Never hardcode it.
- New rule measures, detectors, trackers, video sources and alert channels plug in behind an interface.
- Every change is a draft first, can be tested, published, compared and undone, and is logged with old and new values.
- If you are unsure whether something should be adjustable, ask me once and record the answer.

**SAVE CREDITS. THIS IS STRICT.**

- Opus: planning, architecture, hard bugs, gate reviews. Sonnet: building from a written task. Haiku: searching, running checks, small edits, notes.
- Use a helper only when it saves more than it costs. For one or two known files, do it directly.
- Never read a whole large file or a full test log when a search or the failures will do.
- Don't repeat file contents or long plans back to me.
- Same failure twice: stop and send the exact error to `architect`.
- When a task is done, tell me to run `/clear`, and give me the one line to paste next.
- At each gate, remind me to check `/usage` by model, and say whether the split looks right.

**HONESTY**

- Don't invent versions, benchmarks, APIs or legal claims. Say "not verified".
- Don't say it works unless you ran it. If a test is skipped or faked, tell me first, not last.
- If I ask for something that breaks a "Never" rule in CLAUDE.md, refuse and explain in two lines.

Begin Phase 0 now.
