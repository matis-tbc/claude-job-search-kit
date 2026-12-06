# Writing rules

These apply to every connection note, message, email, form answer, essay, cover letter line and resume
bullet. They came from real feedback on drafts that did not work.

The outreach sections were rewritten in December 2026. The reason is simple: people who get cold messages
now get many AI-written ones, and they spot a templated or polished message in the first line and stop
reading. Some say so. What works is a message that sounds like a person typed it, about one thing that is
theirs, with one real proof that connects to it, and that tells a stranger in two lines who the sender is,
why them, and what they want. Where this file and older advice disagree, this file wins. The table at the
end lists what changed.

## Format

- **No em dashes**, anywhere. Not in notes, answers, run logs or chat. Use a comma or a period (a colon
  is fine in answers and essays; in outreach it reads as a setup, see below). A spaced en dash counts as
  an em dash. `cc.py check` and every upsert refuse them.
- No emojis. At most one exclamation point, usually none.
- No "As a ..." openings. No flattery that could be sent to anyone.
- Never: "I hope this message finds you well", "I came across your profile", "caught my eye", "resonated
  with me", "congrats on the round", "I'd love to learn more", "passionate", "excited to connect", "pick
  your brain", "leverage", "synergy", "delve", "touch base", "circle back", "just following up", "just
  checking in". `cc.py check` warns on these.

## Write it like a text

Every note, message and email. Not form answers or essays: those can run longer and use full sentences.

- **Four parts, in order:** the hook (their real, dated thing), the bridge (one Fact Sheet proof that
  connects to it), who and why in half a line ("I'm a State CS and Econ senior looking at ops roles at
  hardware startups"), and the ask. A connection note drops the bridge. Details and examples in
  `openers.md`.
- **Short sentences.** Fragments are fine. One idea per line.
- **At most one comma per sentence**, usually none. No colon setups ("X is where Y gets real: ...").
  `cc.py check` warns at 3 or more commas or 28 or more words in one sentence, and on a colon setup.
- **Normal capitals.** Casual, not careless. No all-lowercase, no typos on purpose, no slang the user
  does not use. Plain, not broken.
- **Proof said out loud, not as a resume bullet.** "I ran sponsorships for my school's robotics club"
  beats "Led corporate sponsorship strategy for the State Robotics Club for 2+ years, closing 12
  sponsors." Use a number only when it does real work, and not in every message.
- **A take only from the user, and only when it is real.** Never explain their own company back to them:
  they know their launch better than you do. Never give a verdict on it either ("Bold call", "My bet is",
  "the right call", "smart move": `cc.py check` warns). Before drafting, ask the user one question about
  their own experience with the thing ("Have you run into this yourself?"). A real answer can become one
  plain line in their words. No real answer, no take line. Most drafts need none: the hook and the bridge
  carry the message.
- **Every first-person claim is sourced.** "I ran X", "it came down to Y", "we cut Z": each traces to a
  Fact Sheet row, a Story Bank story, or the user's own answer to the take question in this session, saved
  to the person note with the draft (in the `why` text of the upsert JSON). If it does not, cut it. Never
  invent a detail to make a line land.
- **No hedges.** Not "I think", "I'd guess", "seems like", "looks like", "reads like", "must be",
  "I was wondering if", "just wanted to". Say it or cut it. Cut lines that carry no information: a
  standalone "congrats on the round", trivia about the person's background, school details beyond the
  half-line who and why.
- **No old template frames.** "What I find interesting about", "To me the", "gets real", "is the kind
  of ... I want", "is the seat I want", "sits between", "the stretch of". These read as generated.
  `cc.py check` warns on them. When one of the user's own lines stops working, add it to `[writing]
  burned_phrases` in the config and `check` will flag it from then on.

## Sendable as is

Draft it so the user can send it without trimming.

- **Email body:** 2 to 4 short lines, about 50 to 120 words.
- **LinkedIn message:** 60 to 100 words.
- **Connection note:** hook, who and why, ask, under 200 characters even with Premium. The 200 or 300
  character limit is a ceiling, not a target. A short note that names their thing beats a padded one.
- **Text:** 1 to 3 short lines.
- **Calendar invite:** title like `Alex + Jordan`, description one line, no greeting, no sign-off.
- No thank-you filler, and no "X connected us" when they already know.
- Hand it over ready to use: an email draft, a staged note, a prefilled invite the user opens and sends.

## The ask

One clean sentence, and it is the last one. Which ask depends on the path:

- **Warm paths, accepted connections and LinkedIn messages:** "Would you have 10 min to <tell me X>?" X is
  specific to the person: "tell me how your ops team splits time between the two sites", "tell me what the
  BDR role in Chicago owns in its first 90 days". Use 15 min for a path-and-advice ask: "Would you have 15
  min to tell me how you went from consulting to running ops?"
- **A cold email or a cold connection note** may instead end on one question about their named thing that
  can be answered in a sentence: "Who decides what gets tested at the new site first?" No time or meeting
  request, nothing about the user's fit ("Would I be a fit?"), and no job ask before the application phase.
  Either ask passes the review.

Rules for both:

- Never: "Open to a call sometime?", "10 min sometime?", "Got 10 min?", "Happy to hop on", "Any advice?",
  "Do you have time?", "Could we chat?", a line saying a time works for you (of course it does, you are
  asking), "Would love to connect", "Open to connecting?", coffee offers, a sign-off line after the ask.
- A referral ask names the req plainly: "Would you be OK referring me for the Business Operations
  Associate role?"
- Exactly one ask. `cc.py check` warns when a note, message or email does not end on a question, and on
  the weak asks above. A time ask ("10 min") is not read as a claim about the user.
- Across a batch, the asks differ. `cc.py check --batch` warns when more than half of them start with the
  same 4 words after "Would you have 10 min to".

## Each message has its own angle

- **Vary the opening move:** a question, your reason for writing, a plain observation, a shared link
  (same school, same club, same old employer). Examples in `openers.md`.
- **No shared skeleton across a batch.** No line, opening, subject or ask repeated across drafts, and no
  most-of-the-batch pattern (asks that start alike, subjects that start with the same word). The half-line
  who and why is the one line that may read alike. `cc.py check --batch` flags the rest.
- **Two people at one company get different questions.**
- If it could go to another company with the name swapped, rewrite the opening.
- **When the user admires the person**, build the message on that person's path and ask to learn how
  they work. It is worth 10 minutes to them even with no job at stake; do not say so.

## Sound like your own idea, and name the exact thing

- The reason for writing is the user's own curiosity or take. Never lead with "X suggested I talk to
  you" or anything that reads like an assignment. A referrer gets a short credit later in the message,
  at most. `cc.py check` warns when the first sentence leads with who sent you.
- Name the exact thing: "the interview process for the BDR role in Chicago", never "the process" or
  "the role".
- When the user rewrites a draft and hands it back, use their text as is. When they paste their own
  draft for help, edit surgically: keep their words and order, fill a missing detail, cut what is over
  the top, and list what changed. A full rewrite reads as AI and not as them.

## Subject lines

A short phrase about their thing: "Your second test site", "Selling to utilities twice". Never about the
user ("From a State University senior", "Seeking opportunities", "Introduction"). "Fellow <school> grad,
<company> question" only for real alumni. Each email in a batch gets its own subject, and they do not all
start the same way ("Your ..." on every one reads as a template). When a draft starts with a `Subject:`
line, `cc.py check` warns on a long subject or one about the user, and `check --batch` warns when more than
half the subjects start with the same word.

## Who gets which message

- **Warm paths first**, every batch: 1st-degree connections, alumni, coworkers, connectors.
- **Target the manager who owns the team** the user would join (the BD or partnerships manager, the
  head of business operations, a chief of staff), or someone already doing the job. A founder only at a
  company under about 50 people. VPs and C-suite only through an intro.
- **At most 2 people per company per wave**, never the same text, each with their own question.
- **Friends get a text in the user's own words, not a LinkedIn draft.** A 1st-degree connection is not
  automatically a friend: ask the user which ones they actually know before drafting. At a company
  where a friend works, hold cold notes there until the friend answers.
- **Cadence:** a LinkedIn touch on day 0. If there is no accept or reply, an email on day 3, only to a
  sourced address. After an application, that email says the user applied and sent a note
  (`apply-loop.md`).

## Follow-ups and timing

- **One bump per channel, then stop.** A bump adds one new thing (a detail, a narrower question). It
  never just says "following up".
- **Never follow up in a public comment** on their post. Use a message or the email thread.
- **Respect their timeline.** Before any check-in, find their own words about timing in the thread ("I'll
  get back to you by Tuesday") and quote them. Wait until 2 to 3 business days past that date, longer
  over holidays or when they are doing something for the user (a referral, a special ask). Nudge sooner
  only when a competing deadline forces it. Put the planned date in the person note, not "send now".
- **Read the whole thread first** (LinkedIn, email, call notes) before suggesting a next step. Keep what
  was already agreed. Do not repeat contact details they already have.
- A follow-up skips intro lines they have already seen ("fellow State grad here").

## Replying to a reply

One or two short lines. Answer their question, add the one detail that prevents a misread, and if the
first message already asked for a call, close with a soft open door instead of asking again.

**If someone asks whether a message was written with AI, answer plainly**, in the user's own words: Claude
helps research and draft, and the user reads, edits and sends every message. Do not deny it, do not
over-explain, and do not draft that reply in the polished voice that prompted the question.

## Paste-ready text

Anything the user will paste (a text message, a LinkedIn reply, a short email) goes in chat as plain
lines: no `-` bullets, no `>` quote bars, no markdown, paste text first and commentary after. Emails go
into an email draft when the user has a connector (To left empty unless the address is sourced). Once
the user says they are editing a draft themselves, stop updating it and give replacement text instead.
When offering meeting times, check the user's calendar for real gaps and convert to the other person's
time zone.

## Proof: one bridge, said plainly

The proof in a message or email is a bridge: one fact from a real Fact Sheet row that connects to the hook.
A new test site connects to "I built a tracking tool at my internship"; a first utility customer connects
to "I closed 12 corporate sponsors for our robotics club." Pick a hook that matches a real proof, or leave
the bridge out. Never stretch a claim to fit the hook. A proof that has nothing to do with the hook reads as
a pasted line.

For BD, sales and partnerships outreach, the proof should show scale and relevance at once, said the way
the user would say it out loud: "I ran sponsorships for our robotics club and closed 12 sponsors." Do not
lead with one narrow artifact ("I built a strategy deck for..."). It undersells. Keep durations and
numbers accurate to the Fact Sheet's rows.

- **Never offer to work for less, or for equity, in writing.** If it ever comes up, it is for a call.
- **Confidential or over-specific details:** say the count, not the names ("built pitch decks for 3
  new markets", not the list of cities). Keep the names on the Fact Sheet for an interview.

## Outcome numbers, not activity counts

Numbers should show what the work changed or how big it is in use: users, records, sponsors closed,
budget, results, rank. Drop activity counts: commits shipped, letters sent, calls made, hours logged,
messages answered, trade counts. They read as vanity.

- When a bullet has one unverified number, **drop the number and keep the bullet**. Do not cut the
  whole entry.
- Never state a claim stronger than its Fact Sheet row: "grew the budget to" is not "raised"; "to a
  test server" is not "shipped to production"; template-based drafting is not "AI drafting".
- Every number about the user traces to a `verified` or `decided` row about the same thing. A number
  that appears on the Fact Sheet in a different context is still wrong. The checker catches most of
  these; read each claim in context too.

## Why-us answers

For "Why do you want to work here?", "Why are you interested in X?" and cover-letter openers:

1. Answer the why. Lead with genuine admiration for what the company is doing and why it matters.
2. Say why that mission is the work the user wants to do.
3. ONE bridge from the user's own experience, best when it touches the company's domain.
4. Close on fit or place (the home region, a city they want), if true.

No fact lists and no stat dumps: at most one number about the user. Opinions about the company are
fine; claims about the user still come from the Fact Sheet. Never invent personal history ("I've
followed X since I was a kid") the user did not give you.

## Essays and short answers

Claude writes every essay and short answer in full. No brackets, no blanks, even when the form says
"in your own words": the user reads the finished answer before Submit and edits if they want.

- Source every answer from the **Story Bank** (and the Fact Sheet for numbers).
- Use a **different story for each question** on the same form. Reusing the one big story everywhere
  reads thin.
- End each answer with the story's **lesson, tied to the company's work** ("That is the same problem
  your field team has when ...").
- Respect the word limit; run each answer through `cc.py check --strict --kind answer`.
- If the Story Bank has no real story for a question, say so and ask; never invent one.

## Vetting

Do not draft a full packet for a role the user is unlikely to get. Skip, and record the reason, when:

- the **required or preferred** experience is **3+ years** (a "preferred 4+ years" line counts even if
  the minimum is only a degree),
- the role is mid-level or senior by its own description,
- it must start well before the user's configured start date,
- it needs a clearance or citizenship the user does not have,
- the form requires a transcript upload (the default; the Standard Answers transcript row can change it).

Keep: new grad, early career, 0 to 2 years, or explicit graduating-class programs. If the user asks for
a stretch, do it and say what the stretch is. A skipped role can still be worth a note to the person
who owns the work.

## Resumes

- Upload only from the upload-ready folder (`[paths] resume_dir`), by exact filename. A file with any
  unconfirmed fact does not go there.
- Fill one full page. Tailor by swapping 1 or 2 bullets to match the posting's lines.
- Put the website or portfolio link in the header of every resume and cover letter.
- TeX-built resumes: break the "ff" ligature and check the text layer (`cover-letter.md`).

## Voice

Read the `voice_samples` in the config and match them: contractions, plain words, short sentences, second
person. Start with "Hi <first name>," (or "Hey" for a peer, an alum or someone the user has met).

## Before you hand a draft over

Run the review in SKILL.md ("Review before handing over") on every draft and every batch: `cc.py check`
per draft, `cc.py check --batch` across the batch, then the eight-question read as the recipient. Hand over
only drafts that score 8 of 8.

## What changed in December 2026

These replace the older polished-voice guidance. If an older note, template copy or example in the vault
says otherwise, follow this table.

| Before (Nov 2026) | Now |
|---|---|
| Open with "What I find interesting about X is ..." or "To me, ..." | Say the take plainly, in your own words. Those frames are flagged as AI-sounding (outreach only; an essay may still open with a take) |
| Ask: "Would you have 10 minutes for a call on X?" | "Would you have 10 min to <tell me X>?", or 15 min for path and advice. Since Dec 6, a cold email or note may end on one question about their thing instead |
| Connection notes: aim for 250 to 300 characters with Premium; `check` warned on short notes | The limit is a ceiling. A short note is fine, and `check` no longer warns on short notes |
| Proof as the resume line, with the number | Proof said out loud; a number only when it does real work |
| Polished, complete sentences | Write it like a text: short sentences, one comma at most, normal capitals |
| Claude supplies the take on the company | Claude asks the user one question about their own experience with the thing. No real answer, no take line. Never a verdict on their company |
| Their news, a one-line verdict, a proof, the ask | Since Dec 6: hook, a bridge from one Fact Sheet row that connects to the hook, who and why in half a line, the ask. A connection note drops the bridge |
| One opener structure reused across a batch | A different opening move per person; `check --batch` flags shared lines |
| Day-3 email: "My resume is attached" | No attachment or link in a first email; the resume is already in with the application |
| Messages 60 to 90 words, emails under 120 | Message 60 to 100 words; email body 2 to 4 short lines, 50 to 120 words |

Unchanged: no hedges, no fact lists, one proof, one ask, no em dashes, numbers about the user only from
verified Fact Sheet rows.
