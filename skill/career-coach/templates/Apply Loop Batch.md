---
created: {{date}}
tags:
  - career/application
  - type/notes
---
# Apply Loop, Batch YYYY-MM-DD

One note per batch (about 5 to 15 roles). The runbook is `references/apply-loop.md` in the skill. Claude fills this in; you click Submit and Send and say what you sent.

**Emails go out:** <send day: the date `cc.py loop` gives>. **Metrics check:** <the Friday after>.

## Roles

| # | Company | Role | Person (touch) | Channel | Variant | Touched | Applied | Resume | Email drafted | Email sent | Reply |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Acme Robotics | Business Operations Associate | [[Jordan Sample]] | note | question-open | 2026-11-02 | 2026-11-02 | Resume_Ops.pdf | yes | - | - |

Skipped (reason): <company, role: transcript required / asks 3+ years / start date too early>.

## Follow-up emails (drafts)

Each email gets its own subject, opening and question, and the subjects do not all start with the same word. No attachment and no links: the resume is already in with the application. Rules: `references/writing-rules.md`. Template: `references/apply-loop.md`.

### 1. Jordan Sample, Acme Robotics
**Subject:** <a short phrase about their thing, not about you>

Hi Jordan,
<one short line, in your own words: you sent a note on LinkedIn and applied for the Business Operations Associate role>
<hook, take and bridge on one line: one real, dated thing they did, Claude's take on what it means (optional), then one Fact Sheet proof that connects to it or to their work (none connects: leave it out)>
<who and why in half a line: "I'm a State CS and Econ senior looking at ops roles">
Would you have 10 min to tell me <what the role owns first>?

## Review (before handing over)

`cc.py check --kind email` on each draft, then `cc.py check --batch` on this batch. Then score each draft as a recipient who gets 20 AI-written messages a day (SKILL.md, "Review before handing over"). A draft passes at 8/8, or 7/8 with the miss named (rows 1, 2, 4 and 7 must pass: a miss there is never a 7/8); at most two rewrites. Hand them over with the take and ask swaps (SKILL.md, "Handing drafts over"). `cc.py check --batch` can read this note directly: it takes each `### N. Name` section as one draft.

| # | Person | Specific, good news | Take says something | Proof connects | One ask | Reads like a text | Length | Claims sourced | Who, why, what | Score |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | [[Jordan Sample]] | yes | yes | yes | yes | yes | yes | yes | yes | 8/8 |

Batch check: <ok, or what was shared and how it was fixed>. STYLE lines kept on purpose: <the line, and why>.

## What changed from the last batch
- <one line from `cc.py metrics --since <last batch date>`: what got replies, by variant>
- <the one thing this batch changes (subject, opening move, proof, ask or who gets it); everything else stays the same>

---
[[Next Session]] | [[Application Tracker]]
