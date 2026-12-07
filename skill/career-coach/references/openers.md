# Openers: short, specific, in the user's voice

Read `writing-rules.md` first. It holds the rules (write it like a text, sendable as is, the ask, one
angle per person, subject lines, follow-ups). This file is the structure, the phase asks, the limits and
worked examples.

A LinkedIn message or an email has up to five parts, in this order. Anything else is cut.

1. **Hook**: one real thing *this company* did recently, named exactly, that they would be glad you noticed
   (a launch, a site, a customer, a round; never a delay, layoffs or a lawsuit). Specific enough that it
   could not be pasted into a note to another company. Not a news recap they already know ("X closed a
   Series A in October"): open on what the user noticed or wondered about it. To a senior person, the
   opener is about them and their work; a recruiter may get one about the user (after an application, the
   "I applied" line still goes first). Dated, with a URL kept in the person JSON (`hook`,
   `hook_date`, `hook_url`); in the message itself, "last month" or no date, never "on Nov 18". Inside 60
   days is best; past 120 days, find a newer one.
2. **Take** (optional, only when it earns its space): one short sentence that names who gains or what
   changes for them. "A Springfield plant means your next ops hires can come straight out of Illinois schools."
   Never a general truth, a verdict ("Bold call", "My bet is", "the right call", "smart move": `cc.py check`
   warns) or a fact beyond the hook's source. A dull take is cut; most drafts need none.
3. **Bridge**: one proof, with its verified number when it has one, said the way the user would say it out
   loud. Best is the user's real pain story: a problem they hit that this company solves. Otherwise a
   `cc.py facts` row that connects to the hook or to the work this person does. Never two, never stretched.
4. **Who and why**, in half a line: "I'm a State CS and Econ senior looking at ops roles at hardware
   startups." Skip it once they know who the user is (they replied, or accepted a note that said it). The
   same line can go to everyone; `check --batch` leaves it out.
5. **Ask**: one sentence, last. "Would you have 10 min to <tell me X>?", with X fitted to the phase and the
   person. On a cold note or email the handoff also offers a question ending to swap in (`writing-rules.md`,
   "The ask").

A **connection note** is the hook, who and why, and the ask, plus the take only if it fits the limit.

**Story first, then a take only if it earns its place.** Claude looks for the user's pain story in the Fact
Sheet and the Story Bank. When the facts point to one but the detail is missing, it drafts the line and
offers it in the handoff as "s", marked "only if true" (SKILL.md, "Handing drafts over"). Takes are
concrete or none. The user's own line always wins.

## The ask by phase (`cc.py doctor` prints today's phase from the config)

A role the user has **applied to, or is applying to now**, gets the application ask, whatever the date or
the path. A posted role they will not apply to (more experience than they have, or not their lane) does
not. Otherwise:

- **relationship**: the user is not asking for a job yet. Ask about their work, a call they made or their
  path: "Would you have 10 min to tell me why you opened Springfield before Chicago?" Not how the team hires
  or staffs (dull, and a job ask in disguise). No "I'm applying", no referral ask: a polite no on timing
  burns the first impression. When reqs open comes up on the call.
- **application**: name the role the user applied to and the start date in the message. Ask about the role ("Would you
  have 10 min to tell me what the Business Operations Associate role owns in year one?") or for a
  referral, plainly ("Would you be OK referring me for it?").
- **close**: follow-ups and thank-yous only.

Phase names, dates and advice text are whatever the config's `[[phases]]` say; the three above are the
defaults the example config ships with.

## Vary the opening move

Four moves. Within a batch, rotate them; the opening, the take and the ask are each person's own. Two
people at one company never get the same move or the same question.

| Move | Sounds like |
|---|---|
| A question | "How do you pick what gets tested first at the new site?" |
| Your reason for writing | "Your battery line runs without a second shift, and I want to learn how." (Never "I'm writing because".) |
| A plain observation | "Saw Acme is testing at the second site before the plant is done." |
| A shared link | "We both came through State's robotics club." |

Then the take if there is one, the bridge (not in a note), the who and why, and the ask.

## Proof points

Build a small table for the user from `cc.py facts` in the first session, one line per role family (ops,
BD, PM, GTM, finance), with the out-loud version next to the resume version, and the kinds of hooks each
one connects to (a tracking tool connects to a new site or a new line; sponsor sales connect to a first
customer or a partnership; running a build schedule connects to scheduling software). Re-run `cc.py facts`
before each batch: a row can change. Keep wording no stronger than the row ("grew the budget to", not
"raised"). Once a proof line reads well out loud, reuse it word for word: it may repeat across a batch.

## Formats and limits

| Kind | Hard limit (`cc.py check` errors) | Aim | When |
|---|---|---|---|
| `note` (LinkedIn connection note) | the config's note limit: 200 characters free, 300 Premium | Hook, who and why, ask, plus the take if it fits. The limit is a ceiling, not a target | Works alone, before they accept |
| `message` (LinkedIn DM or InMail) | 120 words | 60 to 100 words (`check` adds a STYLE line above 100) | After they accept, or with InMail |
| `email` | 160 words | 2 to 4 short lines, 50 to 120 words (`check` adds a STYLE line above 120) | The pair's email in `apply-loop.md`, or when asked; only to a sourced address; no links or attachments |
| `answer` (form answers, essays, bullets) | 300 words; always `--strict` | the form's limit | Every application answer |

Write the drafts the user asked for; when they named none, each person gets a pair: a `note` and, with a
sourced address, the `email` that follows it (`writing-rules.md`, "A note and an email, as a pair").
The `message` is written when they accept. Run each through `cc.py check --kind note|message --allow '<sourced
company number>'` and fix every ERROR, then run the whole batch through `cc.py check --batch` and the
review in SKILL.md ("Review before handing over"). In a batch with notes, messages and emails together,
end each `===` label with its kind (`=== Ines, Quillmoor [note]`); a draft that starts with a `Subject:`
line and has no label is checked as an email. The upsert refuses a draft with an ERROR and writes each
WARN under the draft in the note.

## Examples (fake person, fake companies)

The sender is the example config's student: a CS and Economics senior at State University, graduating in
May. Each example uses a different opening move. The first two go to two people at the same company and ask
different questions.

Relationship phase, hiring manager at a hardware startup, cold note (a plain observation; hook, who and why,
the 10 min ask):

> **note**: Hi Jane, saw Acme opened a second test site in october. i'm a State CS and Econ senior looking at hardware ops. Would you have 10 min to tell me why you opened it before the plant?

Its ask swap in the handoff (a cold note): "Who decides what gets tested there first?"

Same company, someone already doing the job, message after he accepted a blank connection request (a
question; no take; the bridge is the user's confirmed pain story, because the hook is two sites to track):

> **message**: Hi Sam, how do you keep parts straight now that Acme runs two test sites? At my ops internship parts kept going missing between our two shops, so I built a tracking tool that 150 people used every day. i'm a State CS and Econ senior looking for an ops role at a hardware startup. Would you have 10 min to tell me what a normal week looks like on the ops team?

Application phase, a role the user applied to, alum: a pair. The note goes first (a shared link):

> **note**: Hey Avery, we both came through State's robotics club. i'm a senior and just applied for the Business Operations Associate role at Globex. Would you have 10 min to tell me what it owns first?

The same person's email, sent when the note got no reply. It does not repeat the note: it adds the one
proof, with its number and a true detail, and asks a different question (your reason for writing; the
bridge is sponsor sales, because the hook is a first customer; template in `apply-loop.md`, timing in
`rules.md`):

> Subject: The first utility deal
>
> Hi Avery,
>
> I sent you a note on LinkedIn and applied for the Business Operations Associate role last week.
>
> Saw Globex signed its first utility customer in november. I closed 12 corporate sponsors for our robotics club, and the first one took longer than the next five.
>
> i graduate from State in may with CS and Econ and want to work on utility deals.
>
> Would you have 10 min to tell me how the team runs a utility deal from start to finish?

Intro ask to a connector, batched:

> Hey Riley, hope the new job is going well. i'm trying to talk to a few people at Acme Robotics before I graduate in may. I can send you a short blurb to forward. Do you know Jordan Sample there well enough to intro me?

A calendar invite after they say yes: title `Alex + Jordan`, description `Looking forward to hearing how
you set up testing at the second site`. No greeting, no sign-off.

## Before you hand them over

Run the review in SKILL.md: `cc.py check` on each draft, `cc.py check --batch` on the batch, and the
eight-question read as a recipient who gets 20 AI-written messages a day (8 of 8, or 7 of 8 with the miss
named). Then hand them over in the format in SKILL.md, "Handing drafts over".
