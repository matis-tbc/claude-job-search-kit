# The Apply Loop

One repeatable cycle per role: **touch a real person, apply, follow up by email, record what happened,
learn from the numbers.** Every step is logged with `cc.py`, so any session can pick it up cold and the
rates come from the vault, not memory.

Claude does the work: finds the roles and the people, writes the notes, essays and cover letters, fills
the forms, attaches the files, drafts the emails and logs everything. The user clicks Submit and Send,
and says what they sent or heard. Do not hand the user a to-do list for anything Claude can do itself.

## The loop

```
 find role --> name the best person (a second only if good) --> draft their pair: the note and the email
                                          |
                                          v
                 LinkedIn note (day 0), then apply (same day or next) --> confirm in the inbox
                                          |
             reply on LinkedIn? ----------+-- yes --> answer there, book the 10 minutes --> outcome
             accepted, no reply? ---------+-- yes --> the LinkedIn message, then the email if still no
                                          |           reply (either order works)
                                          no accept or reply, after both the touch and the application
                                          v
                 the pair's email: "I applied for <role> and sent you a note on LinkedIn"
                                          |
             reply? ----------------------+-- yes --> book the call --> outcome
                                          |
                                          no reply
                                          v
                 one follow-up in the same thread, with one new thing
                                          |
                                          no reply
                                          v
                 a second person at the company if a good one is found (same path), then stop
                                          |
                                          no reply and no touch for a while --> dormant
                                          |    (`cc.py stale` lists them; --apply marks them)
                                          v
                 metrics: what got replies, what got screens --> change the next batch
```

Outcomes: `replied`, `meeting`, a screen (company status `interviewing`), or `dormant`.

**Timing:** every wait, every date rule and every flag is in `rules.md` (sections 2 to 5). `cc.py loop` and
`cc.py due` apply them, so read a date from there; never work one out by hand.

Once someone has replied, their date stays put: a date they gave you, or a check-in you set, changes only
with `--next-touch`, `--event interview` or a new reply, never because you logged an accept, a message or
an email. A first LinkedIn message (`--message sent` on someone not yet contacted) counts as the first
touch. A new round of outreach moves the old round's dates, the call date included, to `earlier_rounds`.

Two rules sit on top of the cadence. **A colleague is talking:** while someone at the company has replied,
cold follow-ups to the others there hold. The hold lifts on the date that person asked to wait for, when
they are closed or dormant, or once their own thread goes quiet with no date ahead (a second talker with
no date keeps it on). When it lifts, the held step comes due that day, not weeks overdue, and `stale`
leaves the person alone for 21 days after it. **Weekends and holidays:** a date on a Saturday or Sunday
moves to Monday, and one over the winter holidays moves to the first weekday after New Year's Day. The
thank-you and dates you set never move. `stale` holds people at live companies (talking, interviewing,
offer); at a company the user only applied to, a person's own finished thread can go dormant, and the
application stays on the company note. A held person never shows as overdue. When a thread is over and
`stale` will not take it (a colleague is still talking), close it by hand: `cc.py mark --person "X"
--outreach dormant` (it records `dormant_on`), or `--outreach closed` (it records `closed_on`).

**Reminders are your own dates.** `--event` takes only `interview`. For anything else you want a nudge on
(you asked for a referral, they said to check back), set the date yourself: `cc.py mark --person "X"
--next-touch <date>`. It stands until it passes.

Order matters: touch first, then apply, so the email can say both. If the role is already applied for,
send the note the same day (`cc.py loop` flags this `NOTE FIRST`).

## Runbook (a session can follow this cold)

1. **See the board.** `cc.py brief` is the one-screen start: live loops, replies, ranked next steps.
   `cc.py loop --due --days 3` lists every person with the next step and its date.
   Flags: `EMAIL DUE` (the pair's email is due: a note sent with no accept or reply; a note sent and the
   role applied for, so the email names the role; or no reply to the LinkedIn message), `MESSAGE DUE`
   (they accepted: send the LinkedIn message), `FOLLOW-UP DUE` (no reply to the email: the one follow-up),
   `THANK-YOU DUE` (the call happened), `NOTE FIRST` (applied but nobody at the company contacted),
   `APPLIED COLD` (no person named yet). `cc.py due` shows the same steps merged with every other
   follow-up, one line per person.
2. **Find roles.** `cc.py sweep --days 7`, plus open roles at companies where someone already knows the
   user's name (the highest-odds applications). Vet per `writing-rules.md#vetting`: skip roles that ask
   for more experience than the user has (`max_years` in the config) unless they ask for a stretch. Run
   `cc.py questions` on every form first; a `FLAG transcript required` line means skip it (unless the
   Standard Answers transcript row says otherwise).
3. **Name the people.** Warm paths first (`cc.py warm`), then the manager who owns the team the user
   would join. Executives only through an intro. The best person first, a second only if a good one is
   found: at most 2 per company per batch, never the same text, each with their own question. Friends
   get a text in the user's own words, not a LinkedIn draft (`people.md`).
4. **Touch.** Write each person's pair, the note and the email that follows it (`writing-rules.md`, "A
   note and an email, as a pair"), per `openers.md`, run the review in SKILL.md
   (`cc.py check --kind note` per draft, `cc.py check --batch` across the batch, the recipient read), and
   stage it in Chrome per `browser-apply.md` (never press Enter). After the user sends:
   `cc.py mark --person "X" --outreach sent --channel note|inmail|open-profile|email|text|intro --variant
   <tag>`. The variant tags this first-touch send; later marks keep it. A cold email as the first touch
   (`--channel email`) also records the email, so the loop does not ask for a second one.
5. **Apply.** Claude writes every essay in full from the Story Bank, builds the cover letter
   (`cover-letter.md`), and fills up to five forms in tabs at once from Standard Answers. The user reads
   each and clicks Submit. Claude then checks the inbox for the ATS confirmation and runs
   `cc.py applied --company X --role "Title" --resume <exact PDF> --url <posting>`.
6. **Draft the follow-up email** the day the application goes in (template below), into this batch's note
   (a copy of `Templates/Apply Loop Batch.md`; the template itself stays as it is), review the batch, and, once a sourced address exists and the user
   has an email connector, put it into an email draft with no attachment and no links:
   `cc.py mark --person "X" --email drafted`. Never guess an address; `cc.py reach` puts verified ones
   from `Data/reach.tsv` on the person notes. (A second person at a company may reuse a delivered
   pattern: `people.md`.)
7. **Send day** (the date `cc.py loop` gives): check the inbox and LinkedIn for replies first, and read the
   whole thread. If the person named a date ("I'll know more next week"), hold the email until a little
   past it (`rules.md`, section 4, says how long). Replied: answer there,
   `cc.py mark --person "X" --outreach replied --replied-via linkedin`, and delete the unsent draft with
   the user's OK. Accepted with no reply: the LinkedIn message goes first, `cc.py mark --person "X"
   --message sent`, and the email later if still nothing (either order works). No accept or reply: the
   user sends the email, then `cc.py mark --person "X" --email sent` (it sets the date for the one
   follow-up). Still no reply by then: one follow-up in the same thread with one new thing, then `cc.py
   mark --person "X" --email followup`. After that, a second person at the company only if a good one is
   found (same path: note, email, one follow-up), then stop. An application keeps its own follow-up.
8. **Replies.** Search the inbox (`from:<company domain> newer_than:14d`) and LinkedIn messages each
   session. Log every reply with `--replied-via email|linkedin|text|phone`; accepted connection
   requests with `--accepted`. Reply to a reply in one or two short lines (`writing-rules.md`), right away.
   Logging a reply sets `next_touch` to the day to check a call got booked, not the day to answer. A date
   you set that is still ahead stays. If they named a date, pass it with `--next-touch YYYY-MM-DD`
   instead. A booked call is `--outreach meeting --next-touch <call date>` (the company moves
   to `talking`); after the call, `--event interview` records it (`met_on`) and puts the thank-you on that
   day. Log the thank-you with `--email sent` or `--message sent` (it records `thanked_on`), then set a
   check-in with `--next-touch`, or close the thread with `--outreach closed` (it records `closed_on`). If
   you do neither, the loop reminds you to pick one. A second reply in the same round is logged the same
   way (`--replied-via`); it records `last_reply_on`, and `brief` lists it first.
9. **Measure every week.** `cc.py metrics`, and `cc.py metrics --since <batch date>` per batch. Write
   one line of what to change into the next batch note, and change one thing at a time (tag it with a new
   `--variant`). Every week or two, `cc.py stale` lists people to mark dormant.

## The follow-up email (template)

Write it like a text (`writing-rules.md`): 2 to 4 short lines, about 50 to 120 words (`cc.py check --kind
email` adds a STYLE line above 120 and stops at 160). No attachment and no links: the resume is already in with the
application, so send it only if they ask. Subject: a short phrase about their thing, different for each
person in the batch, and not the same first word on most of them.

The parts, in this order:

- One short line saying the user applied and sent a note on LinkedIn, in their own words. It stays first,
  even to someone senior: the line about them comes right after it. Once it reads well, the same line can
  go in every email of the batch; `cc.py check --batch` leaves it out.
- **Hook, take and bridge, on one line:** one real, dated thing the company did, named exactly (not the
  LinkedIn note restated), Claude's take on it if one says something real (the user can swap or drop it),
  then one proof from a real Fact Sheet row that connects to it or to their work, said out loud. If no
  proof connects, leave it out.
- **Who and why** in half a line, since they have not answered the note: "I graduate from State in May
  with CS and Econ and want to work on utility deals."
- **The ask**, last, and not the question the note asked: "Would you have 10 min to tell me <what the role
  owns first | how the team runs X | why you picked Y>?"

That is four short lines, inside the 2 to 4 the rules allow.

A worked example is in `openers.md`. No hedges, no verdict on their company, no list of facts about their
own company, and no offers to work for less or for equity in writing (save that for a call, if ever).

## What gets measured (`cc.py metrics`)

| Question | Where the data comes from |
|---|---|
| Reply rate overall and by week sent | `outreach`, `sent_on` (else `last_contact` while outreach is still `sent`; older notes past `sent` show as week `undated`), `replied_on` |
| Connection-note acceptance rate | `channel: note` and `accepted_on` (record accepts with `--accepted`) |
| Reply rate by channel: note, InMail, Open Profile, email | `channel`, `replied_via`, `email_on` |
| Reply rate by person kind, warm path and tier | `kind`, `warm`, `tier` |
| Reply rate by proof point and opening move | `proof` (else matched from the sent draft with the config's `[[proofs]]` patterns) and the opening move guessed from the draft's first sentence (`question`, `reason`, `shared-link`, `observation`, or `old-frame` for a retired template frame) |
| Reply rate by variant | `variant`, the tag set with `mark --variant` (the precise way to compare two versions of a message) |
| Application to screen, with a contact vs cold | Applications blocks (one per company and role, however many locations) plus company status `interviewing` or `offer` |

Read the numbers as direction until a group has 30 or more people. One exception: a variant with 0
replies after about 15 to 20 good sends (delivered, verified address, right person) gets changed now.
Compare variants with each other, not with reply rates from elsewhere (`cold-email-diagnosis.md`). Compare by week sent: a fresh batch
has had less time to reply. Record the channel on every send from day one, or the channel rates have
nothing to work with.

## Person fields the loop adds (all optional, all set by `cc.py mark`)

`channel`, `sent_on`, `accepted_on`, `message_on`, `email_drafted`, `email_on`, `email_followup_on`,
`replied_on`, `replied_via`, `last_reply_on`, `met_on`, `thanked_on`, `dormant_on` (also set by
`stale --apply`), `closed_on`, `proof`, `tier`, `variant`, `next_touch_by` (who set `next_touch`) and
`earlier_rounds`. See `vault.md#ownership`.
