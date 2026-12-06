# Openers: short, specific, in the user's voice

Read `writing-rules.md` first. It holds the rules (write it like a text, sendable as is, the ask, one
angle per person, subject lines, follow-ups). This file is the structure, the phase asks, the limits and
worked examples.

A LinkedIn message or an email has four parts. Anything else is cut.

1. **Hook**: one real thing *this company* did recently, named exactly. Specific enough that it could not be
   pasted into a note to another company. Dated, with a URL kept in the person JSON (`hook`, `hook_date`,
   `hook_url`). Inside 60 days is best; past 120 days, find a newer one.
2. **Bridge**: one proof about the user that connects to the hook, from a real `cc.py facts` row, said the
   way they would say it out loud. Pick a hook that matches a real proof, or leave the bridge out. Never
   stretch a claim to fit.
3. **Who and why**, in half a line: "I'm a State CS and Econ senior looking at ops roles at hardware
   startups." It is meant to sound alike across a batch, so `check --batch` leaves it out of the
   shared-phrase check.
4. **Ask**: one sentence, last. "Would you have 10 min to <tell me X>?", with X fitted to the phase and the
   person. A cold email or cold note with no open req may instead end on one question about their thing
   (`writing-rules.md`, "The ask").

A **connection note** has three: hook, who and why, ask. The bridge does not fit in 200 characters.

**A take is optional, and only the user's.** Before drafting, ask the user one question about their own
experience with the thing ("Have you run into this yourself?"). A real answer can become one plain line in
their words. No real answer, no take line. Claude never adds a verdict on their company ("Bold call", "My
bet is", "the right call", "smart move"); `cc.py check` warns on them.

## The ask by phase (`cc.py doctor` prints today's phase from the config)

A role with an **open req** always gets the application ask, whatever the date or the path. The cold
question ask is only for when there is no open req. Otherwise:

- **relationship**: the user is not asking for a job yet. Ask to learn how the team works or hires:
  "Would you have 10 min to tell me how your ops team hires new grads?" No "I'm applying", no referral
  ask: a polite no on timing burns the first impression.
- **application**: name the open req and the start date in the message. Ask about the role ("Would you
  have 10 min to tell me what the Business Operations Associate role owns in year one?") or for a
  referral, plainly ("Would you be OK referring me for it?").
- **close**: follow-ups and thank-yous only.

Phase names, dates and advice text are whatever the config's `[[phases]]` say; the three above are the
defaults the example config ships with.

## Vary the opening move

Four moves. Within a batch, rotate them and never reuse a line. Two people at one company never get the
same move or the same question.

| Move | Sounds like |
|---|---|
| A question | "Why run field tests before the plant is even finished?" |
| Your reason for writing | "I'm writing because your battery line runs without a second shift." |
| A plain observation | "Saw Acme is testing at the second site before the plant is done." |
| A shared link | "We both came through State's robotics club." |

Then the bridge (not in a note), the who and why, and the ask.

## Proof points

Build a small table for the user from `cc.py facts` in the first session, one line per role family (ops,
BD, PM, GTM, finance), with the out-loud version next to the resume version, and the kinds of hooks each
one connects to (a tracking tool connects to a new site or a new line; sponsor sales connect to a first
customer or a partnership). Re-run `cc.py facts` before each batch: a row can change. Keep wording no
stronger than the row ("grew the budget to", not "raised"). Rotate the wording across a batch so no two
drafts share a proof sentence.

## Formats and limits

| Kind | Hard limit (`cc.py check` errors) | Aim | When |
|---|---|---|---|
| `note` (LinkedIn connection note) | the config's note limit: 200 characters free, 300 Premium | Hook, who and why, ask, under 200 characters even with Premium. The limit is a ceiling, not a target | Works alone, before they accept |
| `message` (LinkedIn DM or InMail) | 120 words | 60 to 100 words (`check` warns above 100) | After they accept, or with InMail |
| `email` | 160 words | 2 to 4 short lines, 50 to 120 words (`check` warns above 120) | The day-3 email in `apply-loop.md`, or when asked; only to a sourced address; no links or attachments |
| `answer` (form answers, essays, bullets) | 300 words; always `--strict` | the form's limit | Every application answer |

Always produce `note` and `message`. Run each through `cc.py check --kind note|message --allow '<sourced
company number>'` and fix every ERROR, then run the whole batch through `cc.py check --batch` and the
review in SKILL.md ("Review before handing over"). In a batch with notes, messages and emails together,
end each `===` label with its kind (`=== Ines, Quillmoor [note]`); a draft that starts with a `Subject:`
line and has no label is checked as an email. The upsert refuses a draft that fails `check`.

## Examples (fake person, fake companies)

The sender is the example config's student: a CS and Economics senior at State University, graduating in
May. Each example uses a different opening move. The first two go to two people at the same company and ask
different questions.

Relationship phase, hiring manager at a hardware startup, cold note (a plain observation; hook, who and why,
and a cold question as the ask):

> **note**: Hi Jane, saw Acme opened a second test site in October. I'm a State CS and Econ senior looking at hardware ops. Who decides what gets tested there first?

Same company, someone already doing the job, message after they accept (a question; the bridge is the
tracking tool, because the hook is two sites to track):

> **message**: Hi Sam, how do you keep parts straight now that Acme runs two test sites? At my ops internship I built a tracking tool that 150 people used every day. I'm a State CS and Econ senior looking for an ops role at a hardware startup. Would you have 10 min to tell me what a normal week looks like on the ops team?

Application phase, open req, alum (a shared link):

> **note**: Hey Avery, we both came through State's robotics club. I'm a senior and just applied for the Business Operations Associate role at Globex. Would you have 10 min to tell me what it owns first?

Day-3 follow-up email after applying (your reason for writing; the bridge is sponsor sales, because the hook
is a first customer; template and timing in `apply-loop.md`):

> Subject: The first utility deal
>
> Hi Avery,
>
> I sent you a note on LinkedIn and applied for the Business Operations Associate role last week.
>
> Saw Globex signed its first utility customer in November. The closest thing I've done is sponsor sales. I closed 12 corporate sponsors for our robotics club.
>
> I graduate from State in May with CS and Econ and want to work on utility deals.
>
> Would you have 10 min to tell me how the team runs a utility deal from start to finish?

Intro ask to a connector, batched:

> Hey Riley, hope the new job is going well. I'm trying to talk to a few people at Acme Robotics before I graduate in May. I can send you a short blurb to forward. Do you know Jordan Sample there well enough to intro me?

A calendar invite after they say yes: title `Alex + Jordan`, description `Looking forward to hearing how
you set up testing at the second site`. No greeting, no sign-off.

## Before you hand them over

Run the review in SKILL.md: `cc.py check` on each draft, `cc.py check --batch` on the batch, and the
eight-question read as a recipient who gets 20 AI-written messages a day. Hand over only drafts that score
8 of 8.
