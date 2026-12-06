# Vault layout and note formats

The vault is any folder of markdown files: an Obsidian vault, or a plain folder. Its root and every path
below come from the config (`[paths]`); the defaults are shown. Override the root with `--vault` or
`CAREER_VAULT` (that is how tests run on a temp copy). All writes go through `cc.py`; do not hand-write
company or person notes.

```
<job_search> = Career/Job Search
  Companies/<Company>.md        one note per company (cc.py upsert-company)
  Runs/Run, YYYY-MM-DD <mode>.md   one log per run (cc.py log-run)
  Data/ats.tsv                  job boards for sweep (seeded by cc.py setup, appended by cc.py jobs)
  Data/Connections.csv          optional LinkedIn export (read by cc.py warm)
  Data/messaged.tsv             optional: name, messages, last (no message content)
  Data/reach.tsv                optional, kept by hand: name, email, linkedin_degree, source (cc.py reach)
  Data/Company Follows.csv      optional seed list
  Application Tracker.md        hand-kept table (cc.py import-tracker reads it)
  Standard Answers.md           every repeated form answer
  Story Bank.md                 STAR stories with a lesson line: the source for every essay
  Next Session.md               the handoff note, read first each session
  Connectors.md                 people who can make intros
  Target Companies.md           optional list of companies the user already wants
  Templates/                    the Company, Person, Form Prep and Apply Loop Batch formats, and
                                cover_letter_template.tex
<fact_sheet> = Career/Resume/Fact Sheet.md
<resume_dir> = Career/Resume/Ready to Send   upload-ready PDFs only
<people> = People/<Full Name>.md              career contacts (cc.py upsert-person)
```

People who already have a note in `<people>` or any folder in `[warm.people_dirs]` are never duplicated:
the script adds a `## Career outreach` block to the existing note and leaves the rest alone. Any note in
those folders with that block counts as a career contact (for `loop`, `metrics`, `brief`, `stale` and
`reach`), with or without the `career/research` tag.

**How the script edits your notes.** `mark`, `stale --apply` and `reach --apply` change only the lines of
the keys they set (or add a line before the closing `---`), so other keys, comments, block values, nested
maps, line ends and the body stay byte for byte. They read strictly as UTF-8 and write through a temp file
in the same folder, so a symlinked note stays a symlink and its permissions stay as they were. A note they
cannot edit that way is left alone with a WARN line naming it (`mark` stops instead): not UTF-8, no
frontmatter, a repeated key, a list, block or flow value (`[a, b]`) where one value goes, read-only, or in
a `[paths] protected` folder. `stale --apply` and `reach --apply` print how many notes they wrote and
skipped, and exit 1 when they skipped any.

`upsert-company`, `upsert-person` and `applied` are different: they rewrite the whole frontmatter of the
note they update (the order and the quoting are the script's). On a note you edited by hand they may drop
comments, keys with spaces, `|` block values and nested maps. Keep those in the `## Notes` section instead.
They refuse a note that is not UTF-8, read-only or protected, and they keep its line endings (LF or CRLF).

Tags: companies `career/research` + `type/tracker`; people `career/research` + `type/reference`; run logs
`career/research` + `type/log`. If the user has their own tag system, ask before adding new tags.

Optional Obsidian Bases: a `Pipeline.base` over `Companies/` (group by `status`, sort by `fit`) and a
`People.base` over notes tagged `career/research` with an `outreach` property give a dashboard. They are
not required; `cc.py status` and `cc.py due` print the same information.

## Ownership

| Field | Owner | Script behavior |
|---|---|---|
| `fit`, `stage`, `last_round`, `hq`, `home_region`, `best_role`, `roles_open`, `signal`, `signal_date`, `warm`, `lane`, `sector`, `domain`, `updated` | skill | overwritten each run when provided |
| `status`, `priority`, `next_action`, `next_date` | user | set only when empty; `--force-human` only if they asked |
| `outreach`, `last_contact`, `next_touch` (people) | user | set only when empty |
| `channel`, `sent_on`, `accepted_on`, `email_drafted`, `email_on`, `replied_on`, `replied_via`, `proof`, `tier`, `variant`, `earlier_rounds` (people) | user, via `cc.py mark` | written only by `mark` on the user's say-so; read by `loop` and `metrics` |
| `email`, `email_source`, `linkedin_degree` (`1st` or `pending`), `degree_source` (people) | user, via `cc.py reach --apply` | filled from `Data/reach.tsv` and `Connections.csv`; an email already on a note is never replaced, a degree only moves up |
| `dormant_on` (people) | user, via `cc.py stale --apply` | set with `outreach: dormant` after the user agrees to the dry-run list |
| `focus` (companies, `true`) | user | optional; keeps a company in `brief`'s live loops and holds its people back from `stale` |
| `<!-- cc:x -->` blocks | skill | replaced (signals and people are merged, log is appended) |
| `## Notes` and anything outside blocks | user | never touched |

Company `status`: research, reach-out, contacted, talking, applied, interviewing, offer, closed, parked.
Person `outreach`: not-contacted, drafted, sent, replied, meeting, dormant, closed. `cc.py lint` flags any
other value. When the user says they sent something, run `cc.py mark --person X --outreach sent` (sets
`last_contact`, `next_touch` from the cadence table, and the company `status: contacted` if it was
`research` or `reach-out`). When they say they applied, run `cc.py applied`.

Apply Loop flags on `mark --person X` (`apply-loop.md`): `--channel note|inmail|open-profile|email|text|intro`
(first touch; `sent_on` is set on the first `--outreach sent` of a round and does not move until a new
round), `--accepted` (`accepted_on`, `next_touch` the next day for the message), `--email drafted|sent`
(`email_drafted`, `email_on`; `sent` also sets `last_contact` and `next_touch` 7 days out, and on a person
not yet contacted it counts as the first touch: `outreach: sent`, `channel: email`), `--replied-via
linkedin|email|text|phone` (`replied_via`, `replied_on` if empty, `outreach: replied`, and `next_touch` 7
days out from the `replied` row, the day to check a call got booked, but never earlier than a date already
there; `--outreach replied` does the same, `--outreach meeting` keeps the date, and `--next-touch` wins;
for someone who replied, `due` and `loop` read a `next_touch` before `replied_on`, or the spent cold
nudge, as 7 days after the reply), `--proof <tag>`
(a `[[proofs]]` tag from the config; otherwise `metrics` infers it from the draft matching the channel) and
`--tier 1|2|3` and `--variant <tag>` (which version of the message went out; `metrics` groups by it). The
variant belongs to the first-touch send of a round: a later mark keeps it, and a new round clears it.
`--outreach sent --channel email` (a cold email as the first touch) also sets `email_on` and the
`email-sent` follow-up, so `loop` never asks for a second cold email. `--replied-via` on a dormant person
brings them back (`outreach: replied`; `dormant_on` moves to `earlier_rounds`). A new `--outreach sent`
after `replied`, `meeting`, `dormant` or `closed` starts a new
round: the old loop dates, `dormant_on` and `variant` move to `earlier_rounds` so `loop` and `metrics` see
the new send, not the old reply. Person flags without `--person`, bad dates and multi-line values exit 2 and change nothing.
`cc.py lint` flags a `channel` outside that list.

## reach.tsv (`cc.py reach`)

A hand-kept, tab-separated file in `Data/` for verified contact facts: `name`, `email`, `linkedin_degree`
(`1st`, `pending` or empty) and `source` (where the address was published, or "they gave it to me in the
thread"). A row with an email and no source is refused: never a guessed address. `cc.py reach` prints what
it would change; `cc.py reach --apply` writes `email`, `email_source`, `linkedin_degree` and
`degree_source` on matching People notes. A row matches the note whose file name is exactly its name
first, else the one note with the same name ignoring case, accents and punctuation (any script works). A
parenthetical is part of the name, so `Jane Doe (Acme)` never fills `Jane Doe (Globex)`. `Connections.csv`
adds `linkedin_degree: 1st` when the profile URL matches, or the name and company do. Anything ambiguous (a
row that fits two notes, two rows for one note, two connections for one note) is reported and nothing is
written for it. A different email already on a note is reported as a conflict and left alone. The file is
read as UTF-8 (a byte order mark is fine), the header may use any case or spaces (`LinkedIn Degree`), and
a value with a line break or an em dash is refused with its line number. `cc.py setup` creates it with
just the header line.

## Brief, due and stale

`cc.py brief` prints live loops (company status talking, interviewing or offer, or `focus: true`), people
who replied (`outreach` replied or meeting, or a `replied_on` date), the next steps due within 3 days ranked
(live loops, then replies, then applications, then the rest) and a pipeline line. `cc.py due` and `brief`
fold only plain items more than 7 days overdue into one "stale: N" line (`due --all` lists them): a person
with outreach sent and no reply whose company is not held, or a company's own next date at a company that
is not held. Follow-up emails (EMAIL DUE, NOTE FIRST) and application follow-ups never fold. `cc.py stale`
lists people with `outreach: sent`, no reply and no touch in 21 days (`--days N`, 1 or more), holding back
anyone who replied, anyone at a company that is applied, talking, interviewing or has an offer, a
`focus: true` company, anyone with no dated touch, and anyone whose `next_touch` is today or later.
`--apply` sets `outreach: dormant` and `dormant_on` (and `sent_on` from `last_contact` when it is missing),
only after the user says yes. Company names match however the note links them: `[[Acme]]`,
`[[Companies/Acme]]` and `[[Acme Inc]]` are one company.

## Applications block (`cc.py applied`)

Each company note gets a `## Applications` section with a `<!-- cc:applications -->` table, one row per
role and location: `| Role | Applied | Resume | Referral | Follow up | Link |` (empty cells are `-`). A row
is keyed by role and link, so a rerun adds nothing. `applied` also sets `status: applied` (only forward),
`next_action` and `next_date` (applied + 10 days, only while the status is at or before `applied`) and
appends a log line. `cc.py due` merges company `next_date`, person `next_touch` (else `last_contact` + 7
for `sent`) and each row's follow-up date, plus a day-3 item for an application with no referral and no
one in the People block. Once a company is `interviewing` or has an `offer`, its application follow-ups
and its EMAIL DUE and NOTE FIRST items stop: the loop is live.

## Company JSON (`cc.py upsert-company file.json`)

```json
{
  "name": "Northwind Robotics",
  "domain": "northwind.example",
  "lane": "A",
  "sector": "autonomous construction robotics",
  "stage": "Series B",
  "last_round": "$90M Series B, Sep 2026",
  "hq": "Springfield, IL",
  "home_region": true,
  "fit": 78,
  "best_role": "Program Manager",
  "warm": "cold",
  "why": "Two to five sentences: what they do, why the user fits, the risk.\n\n**Fit 78**: family 22, evidence 18, level 15, stage 15, warm 0, momentum 5, location 3.",
  "signals": [
    {"date": "2026-09-18", "kind": "funding", "what": "Raised a $90M Series B", "url": "https://example.com/news/1"},
    {"date": "2026-10-07", "kind": "posting", "what": "Posted 6 ops and program roles", "url": "https://jobs.ashbyhq.com/northwind"}
  ],
  "roles": [
    {"title": "Program Manager", "url": "https://example.com/jobs/1", "family": "ops", "seniority": "entry",
     "location": "Springfield, IL", "posted": "2026-08-28", "fit": 78, "resume": "Resume_Ops.pdf",
     "why": "owns schedule and deliverables, 0 to 2 years"}
  ],
  "roles_checked": "2026-10-23",
  "people": ["Jane Doe", "John Roe"],
  "openers": "optional markdown summary; the drafts themselves live on the person notes",
  "next_action": "only used when the note is new",
  "log": "scan: added, fit 78"
}
```

Required: `name`. Every signal needs `date` and `url`; give it a `kind` (funding, launch, contract,
posting, news) so the headline picks the strongest recent one, or set `"headline": true`. Omit `roles` to
leave the roles block as it was; pass `"roles": []` to record that nothing matched. `"seeded": true`
marks a stub that still needs research.

## Person JSON (`cc.py upsert-person file.json`)

```json
{
  "name": "Jane Doe",
  "company": "Northwind Robotics",
  "title": "Head of Program Management",
  "kind": "hiring-manager",
  "warm": "cold",
  "via": "Riley Mentor",
  "source": "https://www.linkedin.com/in/example-jane",
  "linkedin": "https://www.linkedin.com/in/example-jane",
  "verify": false,
  "why": "the Program Manager req reports to her team",
  "opener": {
    "hook": "new test site opened",
    "hook_date": "2026-10-15",
    "hook_url": "https://example.com/news/2",
    "note": "<= the config's note limit",
    "message": "<= 120 words",
    "allow": ["$90M", "10"]
  }
}
```

Required: `name`, `company`, `source`. `via` only when the path is an intro. An `email` anywhere is
refused unless `email_source` holds the public URL it came from. `allow` lists sourced company numbers
(and the minutes in the ask) the checker should accept.

## Run log body (`cc.py log-run --mode scan --body-file run.md`)

```markdown
## Asked
<what the user asked, in a line>

## Searches
- <query> (n useful results)

## Kept
| Company | Fit | Signal | Why |

## Dropped
| Company | Reason |

## Skipped roles (vetting)
| Company | Role | Reason |

## Warm paths found
## Home-region share
3 of 10 (30%)

## Open questions for the user
```
