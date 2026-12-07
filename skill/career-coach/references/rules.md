# Rules

Locked with the owner on 2026-12-07. Change a rule here first, then the code, tests and docs.

The one place for every pipeline and checker rule. The code (`CADENCE`, `pipeline`, `person_step`, `send_day`
and the `Style` warnings in `cc.py`), the tests and the other docs follow this file. When they disagree, this file wins
and the others get fixed.

## 1. A person's states

`outreach` moves: not-contacted, drafted, sent, replied, meeting, then closed or dormant.

| Field | Set by | Meaning |
|---|---|---|
| `sent_on` | `mark --outreach sent` (or the first `--message sent` / cold `--email sent`) | first touch of this round |
| `accepted_on` | `--accepted` | they accepted the note |
| `message_on` | `--message sent` | LinkedIn message after the accept |
| `email_on` | `--email sent` | the pair's email |
| `email_followup_on` | `--email followup` | the one follow-up in the email thread |
| `replied_on`, `last_reply_on` | `--replied-via`, `--outreach replied` | first and latest reply |
| `met_on`, `thanked_on` | `--event interview`, then `--email/--message sent` on or after the call | the call, the thank-you |
| `dormant_on`, `closed_on` | `stale --apply`, `--outreach dormant`, `--outreach closed` | the thread ended |
| `next_touch`, `next_touch_by` | see section 4 | the next date and who set it |

A new round (`--outreach sent` after replied, meeting, dormant or closed) moves the old round's dates to
`earlier_rounds`.

## 2. The next step (`person_step`), first match wins

1. **dormant or closed:** nothing.
2. **The company is interviewing or has an offer, and this person has not replied:** no cold follow-up.
3. **meeting:**
   - call held, no thank-you on or after it: THANK-YOU DUE, the call day (never moved). A call is new only
     when none is on the note: booking the next one (`--outreach meeting`) moves the old `met_on` to
     `earlier_rounds`; logging a call again corrects its date and keeps its thank-you;
   - thank-you sent, a check-in date set after the call: that date;
   - thank-you sent, no check-in: 7 days after the thank-you, set a check-in or close the thread;
   - booked with no call date logged: 7 days after the latest reply, check a date got set.
4. **replied:** a date set for them wins; otherwise 7 days after the latest reply, check a call got booked,
   and if not, one nudge in the thread. A touch before that check day is the answer to their reply, not
   the nudge. After the nudge (a touch on or after the check day): 14 days, then set a date or close the
   thread. No second nudge.
5. **drafted or not contacted, at a company with an application and nobody contacted there:** NOTE FIRST,
   due the day of the application.
6. **sent (the cold path):**

   | After | Next step | Days | Flag |
   |---|---|---|---|
   | note or InMail sent, no accept or reply | the pair's email (sourced address), else an InMail or Open Profile message | 3 business days | EMAIL DUE |
   | note sent and applied | the email naming the role | 3 business days after the later of the two | EMAIL DUE |
   | accepted | the LinkedIn message; the email waits | 1 | MESSAGE DUE |
   | message sent | the pair's email | 7 | EMAIL DUE |
   | email sent, then accepted (LinkedIn first) | the LinkedIn message | the later of email + 7 and accept + 1 | MESSAGE DUE |
   | email sent | one follow-up in the same thread, one new thing | 14 (7 after a later message, if that is later) | FOLLOW-UP DUE |
   | follow-up sent | a second person at the company if a good one is found, else let it go | 7 | none |
   | reached by text or intro | follow up the same way | no date | none |

   A date the user set (`--next-touch`) beats the table, and holds and a live loop never hide it (they
   suppress the cadence's dates only).
7. **Holds (cold steps only, after step 6):** while a colleague at the same company has replied and their
   thread is active (a touch in the last 21 days, or a date ahead), this person's cold step waits: no date
   while any such colleague has no date; until the latest date a colleague asked to wait for; when the
   hold lifts, the step comes due that day, not weeks overdue. The LinkedIn message after an accept waits
   too: colleagues compare notes.
8. **A second person, then stop:** after the first person's follow-up goes unanswered, one second person
   at the company, only if a good one is found. They get the same path (note, email, one follow-up).
   After that the company's cold path ends; an application keeps its own follow-up. Their address may
   reuse the first person's domain and pattern (first.last@, flast@) only when an email to that domain
   was delivered with no bounce; the note records `email_source: pattern from <first person>`, and a
   bounce ends it. With no delivered email there, the address needs a public source, as always.

**Dates:** calendar days, except the pair's email (3 business days, counted on weekdays, then moved like any
date). A cadence date that lands on a Saturday or Sunday moves to Monday; one from Dec 24 to Jan 1 moves to
the first weekday after Jan 1 (a held step that comes due on a lift day moves the same way). The thank-you
and dates the user set never move.

**Flags** show only once the date is today or past.

## 3. Applications and company status

- `applied`: status moves to `applied` (never backward); the role's follow-up is 10 days later, once per
  role from its latest filing. It hides while an email or a reply at the company on or after the
  application covers it, and once the company is interviewing or has an offer.
- Applied with no referral, nobody staged at the company (staged: an open person note there, any outreach
  but dormant or closed) and the company not talking, interviewing or offering: find and stage one person, 3 days after the first such application, once
  per company. Names in the company note's People block are shown with it.
- The `applied` follow-up written as the company's `next_date` is that application's item, never a second
  company item.
- First send to anyone there: `contacted`. A booked or held call: `talking`. Never backward.

## 4. Who sets a date (`next_touch_by`)

- `user` (`--next-touch`): stands until it passes; the next `mark` on a later day clears it, and a reply on
  or after it restarts the 7-day check. A new round and a new call clear it too. Older notes with
  `event:<name>` read as user dates.
- `cadence`: `mark` writes the next step's date for reading. `loop`, `due`, `brief` and `stale` work it
  out again from the rule each time, so the rule, not the written date, is the truth.

**They named a date** ("I'll know by Tuesday"): the user sets `--next-touch` 2 to 3 business days past it,
later over holidays or while they do something for the user (a referral, a special ask). Nudge sooner only
when a competing deadline forces it.

`--event` takes only `interview` (the call happened). Any other reminder is a date the user sets with
`--next-touch` (asked for a referral: 3 days out; a request still pending: 14 days out).

## 5. Lists

- **`due`:** every date on or before today + N days. Plain items more than 7 days overdue fold into one
  "stale: N" line. Never folded: MESSAGE DUE, THANK-YOU DUE, NOTE FIRST, an EMAIL DUE naming a role,
  application follow-ups, anyone who replied, anyone at an applied, live or `focus` company.
- **`stale`:** outreach sent, no reply, no touch in 21 days, not held by a colleague (or a hold lifted 21+
  days ago), not at a talking, interviewing, offer or `focus` company, no step dated today or later. Marked
  dormant only after the user says yes.
- **`brief`:** live loops, then replies, then applications, then the rest, oldest first. A reply from
  today or yesterday is listed first.

## 6. The checker (`check`)

**ERROR (blocks):** an em dash or spaced en dash; over the hard limit (note 200 characters, 300 with
Premium; message 120 words; email 160; answer 300); a number from a blocked Fact Sheet row; with
`--strict` (resume lines, form answers), any number not on the Fact Sheet; in a batch, the same ask or
the same first sentence twice.

**WARN (must fix):** no closing question; a weak ask; a hedge; a stock phrase; a verdict; an old template
frame; a burned phrase; a job ask; a subject about the user; opening with who sent you; a no-name
greeting; a link or attachment in a first note or email; a number not on the Fact Sheet; two people at
one company sharing a line.

**STYLE (Claude's call: fix it, or keep it and say why in one line; the tier is set where each warning is
made):** more than 2 commas in a sentence; a
sentence over 27 words; a colon setup; all lowercase; over the word aim (message 100, email 120); a
subject over 8 words; drafts opening with the same 3 words; a shared 5-word phrase; the same subject;
most asks or subjects starting alike (4+ drafts); an ask about hiring or staffing; "I'm writing" or "I'm
reaching out"; an exact date. In notes, messages and emails also: a hyphenated compound on its first use
(names and single letters exempt; a compound used twice keeps the hyphen on its second use only); a
capitalized month name; no sentence starting lowercase, or more than one; a first sentence about a
funding round.

**Not claims:** years 1990 to 2035; dates and times in outreach ("Nov 18th", "Tue 12/8", "at 11"); the
ask's own "10 min" or "first 90 days"; in answers, only availability ("3 days a week", "2 weeks' notice").
"From 10 days to 4 days" is a claim. Counts are claims ("9/10
sponsors").

**May repeat across a batch** (never between two people at one company, where any shared 5-word run is a
WARN): the who-and-why line, one proof line, the "I applied" line.

**Pass bar:** 8/8, or 7/8 with the miss named and in row 3, 5, 6 or 8 (rows 1, 2, 4 and 7 must pass). At
most 2 rewrite rounds; then drop the take, then the bridge; a must-fix still standing goes to the user
marked "needs you".
