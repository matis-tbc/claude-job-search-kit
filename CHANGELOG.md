# Changelog

Newest first. Older entries are kept as they were written. Where one disagrees with
`skill/career-coach/references/rules.md`, rules.md wins.

## 2026-12-07

This update also carries the Dec 6 second round of changes, which never shipped on its own.

**Messages**

- **Human touches.** Perfect grammar reads as AI. On notes, messages and outreach emails: no hyphens in
  compounds ("on robot", "open source"; a compound used twice keeps the hyphen on its second use only),
  month names in lowercase, one unimportant sentence (usually the who-and-why line) starting lowercase, and
  one dropped comma. `check` adds a STYLE line for the first three. Thank-yous, scheduling replies, cover
  letters and form answers keep normal grammar.
- **Openers about them.** A hiring manager or anyone senior gets an opener about them and their work; a
  recruiter may get one about you. Never open on a funding round they already know ("closed a Series A in
  October"): `check` flags it. Open on what you noticed or wondered about what the money pays for.
- **After the one nudge.** Someone who replied, then went quiet after your one nudge: 14 days later the
  step says set a date or close the thread. No second nudge.
- **Your own story first.** The best line in a cold message is a real problem you hit that their product
  solves. Claude looks for one in your Fact Sheet and Story Bank, and when the detail is missing it drafts
  the line for you to confirm ("Sam s", only if true). It never puts an unconfirmed detail in a draft.
- **Takes: concrete or none.** A take must say who gains or what changes for them; general truths and dull
  lines are cut. Swap with "Sam b", drop with "Sam none", or use your own with "Sam: <your line>". Nothing
  is asked before drafting.
- **One proof, with its number.** "I built a tracking tool that 150 people used every day" sticks; two
  proofs read like resume bullets.
- **The 10 min ask is the default.** On a cold note or email you also get a question ending to swap in
  ("Sam q"). If you prefer questions, add `cold_ask = "question"` under `[writing]` in your config. Without
  that line you get the 10 min ask.
- **Reuse what works.** Your who-and-why line, your best proof line and your "I applied" line can repeat
  word for word across a batch. Each person sees only their own message, so `check --batch` no longer
  flags them. Two people at one company (Acme and Acme Inc count as one) never get the same line.
- **Fewer rewrite rounds.** `check` prints WARN for must-fix lines (weak asks, hedges, stock phrases,
  verdicts, numbers not on your Fact Sheet) and STYLE for judgment calls (commas, sentence length, word
  count, batch likeness), which Claude fixes or keeps with a reason. A draft passes at 8/8, or 7/8 with the
  miss named, after at most two rewrites.
- **The message shape:** their good news (never a delay, layoffs or a lawsuit), an optional take, one proof
  (never two) that connects to the news or to their work, who you are and why in half a line (until they
  know you), and an ask worth answering: their work, a call they made or their path, not how the team
  hires. The application ask only goes with a role you applied to.
- **`check`:** dates and times like "Nov 18th", "Tue 12/8" and "at 11" are no longer read as claims (an
  exact date gets a STYLE line: it reads scraped), while counts like "9/10 sponsors" still are; "I'm
  reaching out" and asks about hiring get STYLE lines; `doctor` flags old phase advice that still says to
  ask how the team hires or to name an open req you did not apply to.
- **A quicker first session:** drafts come as soon as your Fact Sheet is in. Standard Answers, the Story
  Bank and the first sweep wait until you need them.
- **Fixes:** "congrats on" is no longer flagged, Premium notes have no 200-character target, "what a normal
  week looks like?" no longer reads as a hedge, numbers inside names (p95, EC2) are not read as claims, and
  `metrics` shows replies by ask type.

**Follow-ups**

- **A note and an email, as a pair.** Each person gets a LinkedIn note on day 0 and, when there is a
  sourced address, an email 3 business days later, written to go with it: it says you sent a note, adds
  the proof the note had no room for, and asks something different. The message after they accept is
  written when they accept.
- **A clear path for each person.** `jsk loop` flags MESSAGE DUE, EMAIL DUE, FOLLOW-UP DUE and THANK-YOU
  DUE, `jsk due` lists each person once with the step in words, and `jsk brief` puts a reply from today
  first. Every email gets one follow-up in the same thread (`jsk mark --email followup`). A booked call
  (`--outreach meeting --next-touch <date>`) makes the company a live loop; after it, `--event interview`
  puts the thank-you on that day.
- **One rule for every date.** One rule decides each person's next step and date, and `mark`, `loop`,
  `due`, `brief` and `stale` all read it. A date you set with `--next-touch` is saved as yours
  (`next_touch_by: user`) and stands until it passes. A booked call date, a thank-you sent after the call
  and a colleague's hold are no longer overwritten or lost. A call moves the company to talking and clears
  its "Call with" date, and closing the thread clears it too. Old follow-ups from the 7-day cadence show on
  time.
- **Weekends and holidays.** A follow-up date on a Saturday or Sunday moves to Monday. One from Dec 24 to
  Jan 1 moves to the first weekday after Jan 1. The thank-you and dates you set never move.
- **Holds.** While someone at a company is talking to you, cold follow-ups to their colleagues wait (until
  the date they gave, if any). When the hold lifts, the step comes due that day, not weeks overdue, and
  `jsk stale` waits 21 days after it.
- **Reminders.** `jsk mark --event` now takes only `interview` (it records the call). The
  `pending-withdraw`, `referral-asked` and `second-touch` reminders are gone. For any reminder, set your own
  date: asked for a referral? `jsk mark --person X --next-touch YYYY-MM-DD` (3 days out). A note that already has one
  of the old reminders keeps its date as yours.
- **A second person, then stop.** After the first person's follow-up goes unanswered, Claude looks for one
  second person at the company, only if a good one exists. Their address may reuse the domain and pattern
  of an email to that domain that was delivered with no bounce (`email_source: pattern from <first
  person>`), and a bounce ends it. After that the company's cold path ends.
- **Closing.** `--outreach closed` records `closed_on`. `jsk stale` can mark a finished thread dormant at
  a company you applied to (`--person X` for one person).

## 2026-12-06 (Dec 6 update)

**Dec 6, first update.** Logged replies stop showing as overdue and never pull a date you set earlier;
`doctor` lists config values still copied from the example; the update copies only after a clean `git pull
--ff-only` (clones from before 11/18 move aside and re-clone, see the README, Updating an existing install, step 2); `check --batch` takes mixed
batches (end a label with `[note]`, `[message]` or `[email]`; a draft with a `Subject:` line counts as an
email); `check` flags more stock lines ("caught my eye") and weak asks ("any advice"); and engineering roles
are listed with `jsk jobs --company X --all` (the sweep keeps business titles only).

## 2026-12-06 (outreach upgrade)

**Earlier in December.** Cold messages that read as templated or AI-written get ignored, and recipients say
so. That update rewrote the outreach rules around it and added tools that catch it before you send.

- **Write it like a text.** Short sentences, at most one comma each, proof said the way you would say it
  out loud, normal capitals. The ask is one sentence, last: "Would you have 10 min to <tell me X>?" (on a
  cold note or email you can swap in a question ending). Limits are ceilings now: a short connection note is
  fine. The full list, and which older advice it replaces, is in `references/writing-rules.md`.
- **Every claim about you is sourced.** It comes from your Fact Sheet, your Story Bank or a line you wrote
  yourself.
- **A review step before anything is handed to you.** Claude lints every draft, compares the whole batch,
  then scores each draft on eight questions the way a busy recipient would read it. Saved templates get the
  same review.
- **`jsk check` catches more:** old template frames, weak asks ("Open to a call sometime?"), hedges, stock
  phrases, no-name greetings, links or attachments in a first email, sentences with 3+ commas or 28+ words,
  colon setups, all-lowercase text, subjects about you, and your own retired lines (`[writing]
  burned_phrases` in the config).
- **`jsk check --batch`** compares drafts with each other: the same ask, the same first sentence or opening
  words, the same subject, and shared 5-word phrases (a shared skeleton). It reads a file split by `===`
  lines, the Apply Loop Batch note itself, or a folder of drafts.
- **A diagnosis checklist** for "I sent 30 to 40 cold emails and got zero replies":
  `references/cold-email-diagnosis.md` (deliverability, targeting, the message, timing, follow-up,
  measurement, plus a before and after).
- **New commands:** `jsk brief` (one screen to start a session), `jsk stale` (who has gone cold; `--apply`
  marks them dormant), `jsk reach` (shows the verified emails from `Data/reach.tsv` and the 1st-degree
  status from `Connections.csv` it would add to your people notes; `--apply` writes them), and `jsk mark
  --variant <tag>` so `jsk metrics` shows reply rates per version of your message.
- **Changed:** the day-3 follow-up email no longer attaches the resume (no links or attachments in a first
  email). `jsk mark --outreach sent --channel email` now also records the email, so nothing asks you to send
  it again. `jsk due` folds plain items more than 7 days overdue into one "stale" line (`jsk due --all`
  shows them); the steps that matter (a message after an accept, a thank-you, an email about a role you
  applied to, application follow-ups) never fold.
