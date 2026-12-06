# Openers: short, specific, in the user's voice

Read `writing-rules.md` first. It holds the rules (write it like a text, sendable as is, the ask, one
angle per person, subject lines, follow-ups). This file is the structure, the phase asks, the limits and
worked examples.

An opener has three parts. Anything else is cut.

1. **Hook**: one real thing *this company* did recently, named exactly, plus the user's own take on it in
   one plain sentence. Ask the user for the take before drafting (one question per company, or three short
   options to pick from); it is their opinion, never Claude's. Specific enough that it could not be pasted into a note to another company. Dated,
   with a URL kept in the person JSON (`hook`, `hook_date`, `hook_url`). Inside 60 days is best; past 120
   days, find a newer one.
2. **Proof**: one fact about the user that maps to *this role*, from `cc.py facts` only, said the way they
   would say it out loud.
3. **Ask**: one sentence, last: "Would you have 10 min to <tell me X>?", with X fitted to the phase and
   the person.

## The ask by phase (`cc.py doctor` prints today's phase from the config)

A role with an **open req** always gets the application ask, whatever the date. Otherwise:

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

Then one sentence of take if the move did not already carry it ("Testing first is the fast way to find
what breaks."), the proof, the ask.

## Proof points

Build a small table for the user from `cc.py facts` in the first session, one line per role family (ops,
BD, PM, GTM, finance), with the out-loud version next to the resume version, and reuse it. Re-run `cc.py
facts` before each batch: a row can change. Keep wording no stronger than the row ("grew the budget to",
not "raised"). Rotate the wording across a batch so no two drafts share a proof sentence.

## Formats and limits

| Kind | Hard limit (`cc.py check` errors) | Aim | When |
|---|---|---|---|
| `note` (LinkedIn connection note) | the config's note limit: 200 characters free, 300 Premium | One or two lines. The limit is a ceiling, not a target | Works alone, before they accept |
| `message` (LinkedIn DM or InMail) | 120 words | 60 to 100 words (`check` warns above 100) | After they accept, or with InMail |
| `email` | 160 words | 2 to 4 short lines, 50 to 120 words (`check` warns above 120) | The day-3 email in `apply-loop.md`, or when asked; only to a sourced address; no links or attachments |
| `answer` (form answers, essays, bullets) | 300 words; always `--strict` | the form's limit | Every application answer |

Always produce `note` and `message`. Run each through `cc.py check --kind note|message --allow '<sourced
company number>'` and fix every ERROR, then run the whole batch through `cc.py check --batch` and the
review in SKILL.md ("Review before handing over"). The upsert refuses a draft that fails `check`.

## Examples (fake person, fake companies)

Each example uses a different opening move. The first two go to two people at the same company and ask
different questions.

Relationship phase, hiring manager at a hardware startup, cold note (a plain observation):

> **note**: Hi Jane, saw Acme is field testing at the second site before the plant is done. Bold call. I ran sponsorships for my school's robotics club. Would you have 10 min to tell me how your ops team hires?

Same company, someone already doing the job, message after they accept (a question):

> **message**: Hi Sam, why run field tests before the plant is even finished? My bet is you find what breaks a year sooner. I finish CS and Economics at State University in May and want to do ops at a hardware startup. I ran the build schedule and the sponsors for our robotics club. Would you have 10 min to tell me what a normal week looks like on the ops team?

Application phase, open req, alum (a shared link):

> **note**: Hey Sam, we both came through State's robotics club. I just applied for the Business Operations Associate role at Globex. Would you have 10 min to tell me what that role owns in its first year?

Day-3 follow-up email after applying (your reason for writing; template and timing in `apply-loop.md`):

> Subject: Your Springfield line
>
> Hi Sam,
>
> Following up on my LinkedIn note. I applied for the Business Operations Associate role last week.
>
> Doubling output on the Springfield line without a second shift makes planning the bottleneck. That's the part I want to work on.
>
> I ran sponsorships and the build schedule for our robotics club.
>
> Would you have 10 min to tell me what the role owns first?

Intro ask to a connector, batched:

> Hey Riley, hope the new job is going well. I'm trying to talk to a few people at Acme Robotics before I graduate in May. I can send you a short blurb to forward. Do you know Jordan Sample there well enough to intro me?

A calendar invite after they say yes: title `Alex + Jordan`, description `Looking forward to hearing how
you set up testing at the second site`. No greeting, no sign-off.

## Before you hand them over

Run the review in SKILL.md: `cc.py check` on each draft, `cc.py check --batch` on the batch, and the
seven-question read as a recipient who gets 20 AI-written messages a day. Hand over only what passes.
