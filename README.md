# Claude J\*b Search Kit

The repo name stays `claude-job-search-kit` (GitHub names cannot hold an asterisk).

A Claude Code skill that runs a new-grad or early-career job search out of a folder of markdown notes.
It finds fresh roles on public job boards, finds the right person to contact (with a source for every
name), drafts short messages, essays and cover letters that only use numbers you have verified, fills
application forms in Chrome up to the Submit button, tells you who to follow up with and when, and
measures what gets replies.

**You click every Submit and every Send. Claude never does.**

| Claude does on its own | Claude never does |
|---|---|
| Sweeps public job boards and reads careers pages | Sends an email, LinkedIn note, InMail or message |
| Researches companies and people, with a source URL for each | Submits an application or clicks Submit |
| Drafts notes, emails, essays, cover letters and form answers | Spends money: paid tools, paid email finders, InMail credits |
| Fills forms in Chrome and attaches your files, then stops | Guesses an email address or invents a number about you |
| Puts follow-up emails into your email drafts (if connected) | Logs a send or an application you have not confirmed |
| Reads and writes notes in your vault | Edits your own fields, Notes sections or protected folders |

It stops and hands control to you at every login, CAPTCHA, attestation, payment and Submit.

## What's new (Dec 7)

- **Better messages.** Claude looks for a real problem you hit that their product solves and uses it as
  your one proof. A take goes in only when it is concrete. Swap the take or the ask with a short reply,
  like "Sam none" to drop the take or "Sam: <your line>" to use your own.
- **A note and an email, as a pair.** Each person gets a LinkedIn note on day 0 and an email 3 business
  days later, written to go together.
- **One clear next step per person.** One rule decides each person's next step, and `loop`, `due`,
  `brief` and `stale` all read it.
- **Kinder timing.** Dates on a weekend move to Monday, and dates over the winter holidays move to early
  January (not the thank-you or dates you set). While someone at a company is talking to you, their colleagues wait.
- **Simpler reminders.** `--event` now only records a call (`--event interview`). For anything else, set
  your own date: asked for a referral? `jsk mark --person X --next-touch YYYY-MM-DD` (3 days out).
- **Human touches.** No hyphens in compounds, lowercase months, one lowercase sentence and one dropped
  comma, because perfect grammar reads as AI. Openers to senior people are about them, and never a funding
  round they already know. Thank-yous and form answers keep normal grammar.
- **Knowing when to stop.** No answer after the first person's follow-up? One second person at the
  company, only if a good one exists, then stop.

The full list and older updates are in [CHANGELOG.md](CHANGELOG.md). Every timing rule is in
`skill/career-coach/references/rules.md`.

## Install

| Need | Required? | Why |
|---|---|---|
| [Claude Code](https://docs.claude.com/en/docs/claude-code) | Required | Runs the skill |
| Python 3.9 or newer (`python3 --version`) | Required | Runs `cc.py`. No packages to install. macOS ships 3.9 |
| git (`git --version`) | Required | Clones and updates the kit |
| macOS: Xcode Command Line Tools (`xcode-select --install`) | Required on a Mac | Provide the `python3` and `git` that macOS ships |
| A notes folder | Required | Any folder of markdown files. [Obsidian](https://obsidian.md) is optional but nicer |
| [Claude in Chrome](https://claude.ai/chrome) extension | Optional | Form filling and LinkedIn staging. Without it, Claude gives you answers to paste |
| An email connector in Claude (for example Gmail) | Optional | Finds confirmations and replies, writes follow-up drafts. Drafts only |
| TeX (`tectonic` or `pdflatex`) | Optional | Builds cover letter PDFs from the template |

### New install (10 minutes)

**1. Install the skill:**

```bash
git clone https://github.com/matis-tbc/claude-job-search-kit ~/claude-job-search-kit
mkdir -p ~/.claude/skills
cp -R ~/claude-job-search-kit/skill/career-coach ~/.claude/skills/career-coach
alias jsk='python3 -I ~/.claude/skills/career-coach/scripts/cc.py'   # shortcut for this terminal
```

The alias lasts one terminal window; add the line to `~/.zshrc` to keep it. Do not name it `cc`: that is
the system C compiler.

**2. Create your config and vault.** Use an existing Obsidian vault or a new folder. Neither command
overwrites a file that exists.

```bash
jsk init --vault-path "$HOME/Documents/Job Search Vault"   # writes ~/.config/job-search-kit/config.toml
jsk setup                                                  # creates the folder, notes and job board list
```

**3. Edit the config.** Open `~/.config/job-search-kit/config.toml` and replace every example value (see
[Fill in your profile](#fill-in-your-profile)).

**4. Check it:**

```bash
jsk doctor          # every line should read ok or todo; add --net to test the job board APIs
python3 -I ~/.claude/skills/career-coach/scripts/test_cc.py   # the test suite on a temp vault
```

**5. Start.** Open Claude Code in any folder and say **"let's set up my job search"**. Claude reads your
config, interviews you for your Fact Sheet, and drafts as soon as it is in.

<details>
<summary>Or let Claude do all of it: paste this prompt into a new Claude Code session</summary>

Fill in the bracketed lines first, or delete them and Claude will ask.

```text
Set up claude-job-search-kit for my job search and take me from zero to my first Apply Loop batch.

About me: [name, school, degree(s), graduation month and year, earliest start date]
What I'm looking for: [role types, industries, cities or regions, and how much of my list should be in my home region]
My notes folder: [path to an Obsidian vault or any folder, e.g. ~/Documents/Job Search]
LinkedIn: [free or Premium / Sales Navigator]

Do it in this order, and stop and show me the result after each step:
1. Clone https://github.com/matis-tbc/claude-job-search-kit into ~/claude-job-search-kit and copy
   skill/career-coach into ~/.claude/skills/career-coach. If that skill folder already exists, ask
   before replacing it.
2. Run `cc.py init --vault-path "<my notes folder>"`, then fill config.toml from what I told you
   above (set [linkedin] premium to match my account). Ask me only for the values you can't fill.
   Show me the finished config.
3. Run `cc.py setup`, `cc.py doctor --net` and `test_cc.py`. Tell me if anything fails.
4. Read the README, skill/career-coach/SKILL.md, references/rules.md and references/apply-loop.md so
   you know the rules: you never send or submit anything, no paid tools, numbers about me only from
   verified Fact Sheet rows, a source URL for every person, never guess an email, no em dashes, every
   message written like a text and reviewed before it reaches me (references/writing-rules.md), and you
   do every step yourself except my Submit and Send clicks.
5. Interview me for the Fact Sheet. Ask for my resume (I'll paste it or give you the PDF path),
   then go line by line: one row per number, title and date. Each row starts blocked, and I mark it
   verified or decided. Keep it moving: skip small numbers that will never be printed.
6. Fill Standard Answers with me: contact details, every degree as its own entry, GPA, start date,
   work authorization, sponsorship, relocation, transcript policy, EEO (decline by default) and my
   work history with exact titles and dates.
7. Fill the Story Bank with me: 5 real STAR stories (a sales or persistence story, a failure, a team
   conflict, a crisis, something I built), each with a one-line lesson. Then add one [[proofs]] tag
   per proof point to the config.
8. Ask where my upload-ready resume PDFs are and record their exact file names. If I have TeX
   (tectonic or pdflatex), build one cover letter from the template so I can see the format.
9. Run the first sweep ("what got posted this week"), skip anything that asks for more experience
   than I have or requires a transcript, and give me a ranked shortlist of 5 with one line of
   reasoning each.
10. Run my first Apply Loop batch on the roles I pick: name the best person per role (warm paths
   first, then the manager who owns the team; a second only if a good one exists), draft the LinkedIn
   notes and run the review step on them (cc.py check, cc.py check --batch, the recipient read), write
   the essays and cover letters, fill the forms in Chrome up to Submit if the extension is connected,
   and draft the follow-up emails into a batch note. I click every Submit and Send and tell you what I
   sent.
11. Finish by writing the Next Session note, with the date the follow-up emails go out and the date
   to run `cc.py metrics`.
```

</details>

**Matis says you should install gstack too:** free Claude Code skills for planning and reviewing your
work (https://github.com/garrytan/gstack). Install (it needs Bun; its README has the details):

```bash
git clone --single-branch --depth 1 https://github.com/garrytan/gstack.git ~/.claude/skills/gstack && cd ~/.claude/skills/gstack && ./setup
```

### Updating an existing install

An update never touches your config (`~/.config/job-search-kit/`) or your vault. It does overwrite the
installed skill files, so step 1 finds any you edited yourself.

1. **Look for your own edits first.**

   ```bash
   [ -d ~/claude-job-search-kit ] || git clone https://github.com/matis-tbc/claude-job-search-kit ~/claude-job-search-kit
   diff -rq -x __pycache__ ~/claude-job-search-kit/skill/career-coach ~/.claude/skills/career-coach
   ```

   Each file listed differs between your clone and your install. If you edited one, copy it aside now. (If
   the first line just cloned the kit, the list also includes this update's changes.)
2. **Pull and copy.** The `&&` means the copy runs only if the pull worked.

   ```bash
   cd ~/claude-job-search-kit && git pull --ff-only &&
     cp -R ~/claude-job-search-kit/skill/career-coach/. ~/.claude/skills/career-coach/   # note the /. at the end
   ```

   If the pull fails (clones from before 11/18 do), move the old clone aside and clone again. First check
   it for anything of yours: the first command lists files you changed, the second lists commits that are
   not on GitHub (on a clone from before 11/18 that includes the old history, which is expected):

   ```bash
   cd ~/claude-job-search-kit && git status --short && git log @{u}.. --oneline
   ```

   Copy out anything you wrote yourself. Then move the clone aside, clone again and copy (the copy runs
   only if the clone worked). Delete the `.old-` folder once the update works.

   ```bash
   cd ~ && mv ~/claude-job-search-kit ~/claude-job-search-kit.old-$(date +%F)
   git clone https://github.com/matis-tbc/claude-job-search-kit ~/claude-job-search-kit &&
     cp -R ~/claude-job-search-kit/skill/career-coach/. ~/.claude/skills/career-coach/
   ```

3. **Check.** Every line of `doctor` should read ok or todo, and the tests should end in OK
   (`OK (skipped=3)` is a pass too; they take 2 to 4 minutes). A `todo example value` line names a config
   value still copied from the example: replace it with yours. A `todo phase advice` line means your
   `[[phases]]` advice is the old wording: copy the `advice =` lines from
   `~/.claude/skills/career-coach/config.example.toml` over yours.

   ```bash
   python3 -I ~/.claude/skills/career-coach/scripts/cc.py doctor
   python3 -I ~/.claude/skills/career-coach/scripts/test_cc.py
   ```

4. **Optional: refresh the example notes.** `setup` never overwrites, so the copies in your vault's
   `Templates/` folder keep the old wording. Delete `Person note.md`, `Apply Loop Batch.md` and
   `Form Prep.md` there, then run `python3 -I ~/.claude/skills/career-coach/scripts/cc.py setup`. It also
   creates an empty `Data/reach.tsv` for verified addresses. If your Story Bank has no
   `## Problems I have run into` section, copy it in from
   `~/.claude/skills/career-coach/templates/Story Bank.md` (Claude looks there for your proof).
5. **Optional: your `[writing]` settings.** Your config already has a `[writing]` line. Do not add a
   second one (Python 3.11 and newer refuse a config with two). Under the one you have, fill in
   `burned_phrases` with lines from your old templates that `check` should flag (keep the list on one
   line; the Python 3.9 config reader needs that), and add a `cold_ask` line. `cold_ask` picks how cold
   notes and emails end; without it you get the 10 min ask.

   ```toml
   burned_phrases = ["what I find interesting about", "a line from your old template"]
   cold_ask = "call"   # or "question": end on one question about their thing
   ```

6. **Set up the `jsk` shortcut for good.** This README says `jsk`, not `cc` (on a Mac `cc` is the C
   compiler, and an old `alias cc=...` line hides it). Remove any old line, then add the new one (use
   `~/.bashrc` instead of `~/.zshrc` if your shell is bash):

   ```bash
   grep -n "alias cc=" ~/.zshrc ~/.bashrc ~/.bash_profile 2>/dev/null   # delete every line this prints
   grep -q "alias jsk=" ~/.zshrc 2>/dev/null || echo "alias jsk='python3 -I ~/.claude/skills/career-coach/scripts/cc.py'" >> ~/.zshrc
   source ~/.zshrc
   ```

7. **Restart Claude Code**, then run `jsk due --all` and `jsk loop` to see what is waiting. On an install
   from November, anyone you logged with `--outreach sent --channel email` may show EMAIL DUE once,
   because the old command did not record the email. Fix each with
   `jsk mark --person "Name" --email sent --date <the day you sent it>`.

<details>
<summary>Or let Claude do the update: paste this prompt into a new Claude Code session</summary>

```text
Update my claude-job-search-kit install to the latest version. Stop and show me the result after each step.
1. If ~/claude-job-search-kit is missing, clone https://github.com/matis-tbc/claude-job-search-kit there.
   Then run `diff -rq -x __pycache__ ~/claude-job-search-kit/skill/career-coach ~/.claude/skills/career-coach`
   and tell me which files differ before you change anything. If any look like my own edits, copy them
   to ~/claude-job-search-kit-backup first.
2. Run `git pull --ff-only` in ~/claude-job-search-kit and, only if it succeeds,
   `cp -R ~/claude-job-search-kit/skill/career-coach/. ~/.claude/skills/career-coach/`.
   If the pull fails (clones from before 11/18 do), run `git status --short` and
   `git log @{u}.. --oneline` in ~/claude-job-search-kit and show me the output. Then ask me before
   moving it aside with `mv ~/claude-job-search-kit ~/claude-job-search-kit.old-$(date +%F)`. After I say
   yes, move it, then run `git clone https://github.com/matis-tbc/claude-job-search-kit ~/claude-job-search-kit
   && cp -R ~/claude-job-search-kit/skill/career-coach/. ~/.claude/skills/career-coach/`.
3. Run `python3 -I ~/.claude/skills/career-coach/scripts/cc.py doctor` and
   `python3 -I ~/.claude/skills/career-coach/scripts/test_cc.py` (2 to 4 minutes; `OK (skipped=3)` is a
   pass). Tell me if anything fails, and list any `todo example value` lines so I can replace those config
   values. If doctor shows `todo phase advice`, offer to copy the `advice =` lines from
   config.example.toml over mine.
4. Ask me whether to refresh the Person note, Apply Loop Batch and Form Prep templates in my vault (delete
   them in Templates/, then run cc.py setup), and add the "## Problems I have run into" section from
   templates/Story Bank.md to my Story Bank if it is missing. Then ask whether to set burned_phrases and
   add cold_ask (see config.example.toml) in my config: edit the [writing] section I already have, never
   add a second [writing] header, then run doctor again.
5. Show me any `alias cc=` line in ~/.zshrc, ~/.bashrc or ~/.bash_profile and remove it after I say yes.
   Then add `alias jsk='python3 -I ~/.claude/skills/career-coach/scripts/cc.py'` to my shell profile if
   it is not there.
6. Read the README's "What's new" section and references/writing-rules.md. Then run cc.py due --all and
   cc.py loop and tell me what is waiting. If someone I emailed cold before this update shows EMAIL DUE,
   ask me the date I sent it and run cc.py mark --person "Name" --email sent --date <that date>.
7. Tell me to restart Claude Code so it loads the new skill.
```

</details>

### Fill in your profile

Four things make the output yours. Claude interviews you for the last three; you can also edit the notes
by hand. Paths are inside your vault and set in `[paths]` in the config.

| What | Where | What goes in it |
|---|---|---|
| Config | `~/.config/job-search-kit/config.toml` | `[profile]` name, school, degrees, graduation, start date. `[search]` home region and its share of each shortlist (`0` turns it off), role families, max years. `[[lanes]]` the kinds of roles you want. `[[phases]]` your search calendar. `[linkedin] premium` (300-character notes) or free (200). `[[proofs]]` one tag per proof point you cite. `[writing]` (optional) |
| Fact Sheet | `Career/Resume/Fact Sheet.md` | One row per number, title and date on your resume. Every row starts blocked. Mark it `verified` (a record backs it) or `decided` (you will defend it in an interview). Only those rows can appear in anything Claude writes |
| Standard Answers | `Career/Job Search/Standard Answers.md` | Contact details, each degree, GPA, start date, work authorization, sponsorship, relocation, transcript policy, EEO (decline by default), work history with exact titles and dates |
| Story Bank | `Career/Job Search/Story Bank.md` | Five real STAR stories, each with a one-line lesson. Every essay is written from these |

Put your upload-ready resume PDFs in `Career/Resume/Ready to Send/`; Claude recommends only those, by
exact name. Optional: drop LinkedIn's `Connections.csv` export (Settings, Data privacy, Get a copy of your
data, Connections) into `Career/Job Search/Data/` so warm paths use your real network.

## Daily use

Say these to Claude. The CLI line is what Claude runs, or what you can run yourself.

| Step | You say | What happens | CLI |
|---|---|---|---|
| 0. Start | "where am I" or "brief me" | Live loops, people who replied, the next steps ranked | `jsk brief` |
| 1. What's due | "what's due" or "run the apply loop" | Follow-ups due today: whose email is due, who needs a LinkedIn note first, what you applied to cold | `jsk loop --due --days 3`, `jsk due` |
| 2. Find roles | "what got posted this week" | Sweeps 138 public job boards for business roles posted in the last 7 days asking for at most 2 years, then vets and ranks them. Engineering roles: every open role at one company | `jsk sweep`, `jsk jobs --company X --all` |
| 3. Find people | "who should I reach out to at Acme" | Warm paths first, then the manager who owns the team, each with a source URL | `jsk warm --company Acme` |
| 4. Draft | "draft openers for Jane" | A LinkedIn note and the email that follows it, as a pair, written like a text: their good news, a take only if it is concrete, one verified fact that connects, who you are in half a line, and "Would you have 10 min to <tell me X>?". Reviewed before you see it | `jsk check --kind note`, `jsk check --batch` |
| 5. Apply | "prep the form", then "fill it" | Form questions (transcript-required roles flagged), answers, essays, cover letter; Chrome fills up to 5 tabs and stops before Submit | `jsk questions` |
| 6. Log | "sent Jane a note", "I applied to Acme" | Records the send and the application, checks your inbox for the confirmation, sets follow-up dates | `jsk mark`, `jsk applied` |
| 7. Weekly | "what's working" | Reply, accept and screen rates by week, channel, person kind, proof, opening move and variant; who has gone cold | `jsk metrics`, `jsk stale` |

Logging by hand, if you prefer:

```bash
jsk mark --person "Jane Doe" --outreach sent --channel note --variant question-open   # sent a note today
jsk mark --person "Jane Doe" --accepted                           # she accepted: the LinkedIn message is next
jsk mark --person "Jane Doe" --message sent                       # sent it; the email is next if she stays quiet
jsk applied --company "Acme" --role "BizOps Associate" --resume "Resume.pdf"
jsk mark --person "Jane Doe" --email sent                         # sent the email; one follow-up later if no reply
jsk mark --person "Jane Doe" --email followup                     # sent that one follow-up in the same thread
jsk mark --person "Jane Doe" --replied-via email                  # she replied: answer now; the loop checks a call got booked
jsk mark --person "Jane Doe" --next-touch 2027-01-08              # any reminder you want (say, after asking for a referral)
jsk mark --person "Jane Doe" --outreach meeting --next-touch 2027-01-12   # a call is booked for Jan 12
jsk mark --person "Jane Doe" --event interview                    # the call happened: thank-you today
jsk mark --person "Jane Doe" --outreach closed                    # the thread is done
```

The full cycle and the email template are in `skill/career-coach/references/apply-loop.md`. Claude
writes a Next Session note at the end of long sessions, so the next session starts from your vault, not
from an old chat.

### Using the review step and the diagnosis

- **Before you send anything:** say "review these drafts" (or paste your own template and say "review my
  template"). Claude checks each draft and the batch, reads each one as a busy recipient would, rewrites
  at most twice, then hands them over with the take and ask swaps. By hand:

  ```bash
  jsk check --kind email --file draft.txt          # one draft
  jsk check --batch drafts.md --kind email         # many: one file, each draft under a line like "=== Jane Doe, Acme"
  jsk check --batch drafts/ --kind note            # or a folder with one .md or .txt file per draft
  ```

- **If nobody is replying:** say "I sent 30 cold emails and got zero replies". Claude works through
  `references/cold-email-diagnosis.md` in order and writes down the one change to test first. Tag each new
  cold email with `jsk mark --person "Name" --outreach sent --channel email --variant <tag>` and compare
  variants with `jsk metrics`.

## Share your drafts for review

Matis and Claude read them for anything that sounds like AI and send a few fixes back. Paste this into
Claude Code:

```text
Collect my outreach drafts for a review by Matis.
1. In my person notes (the People folder and any folder in [warm.people_dirs] in my config), find the
   drafts I actually sent: only drafts with a sent date (sent_on for the first touch, message_on for a
   LinkedIn message, email_on or email_followup_on for an email). Take the last 5 to 10.
2. For each, keep the draft text, the company, the kind (note, message or email), the day it was sent
   and whether they replied (yes or no).
3. Replace each recipient's name and email address with a placeholder: Person 1, Person 2 and so on.
   Include nothing else personal: no links, no phone numbers, nothing from my Notes sections.
4. Write it all to one file in my vault named "Shared drafts YYYY-MM-DD.md" (today's date).
5. Show me the file so I can check it. Do not send it anywhere. Then tell me to text or email it to Matis.
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `no config at ...` | Run `jsk init --vault-path "<folder>"`, or set `JOB_KIT_CONFIG=/path/to/config.toml` |
| `vault not found at ...` | Run `jsk setup` (it creates the folder), or fix `[paths] vault` in the config |
| `config ... could not be read` on Python 3.9 or 3.10 | The fallback parser reads a subset of TOML: keep arrays on one line and quote every string |
| `Cannot declare ('writing',) twice` (or another section) | The config has the same `[section]` header twice. Merge them into one |
| `doctor` shows `todo profile` | `[profile] name` is still the example. Replace every example value in the config |
| `doctor` shows `todo example value` | That config value is still the one from `config.example.toml`. Replace it with yours |
| `sweep` shows no engineering roles | By design: it keeps business titles only. Run `jsk jobs --company "Acme" --all` for every open role at one company |
| `sweep` finds nothing | Run `jsk doctor --net` to test the board APIs; try `jsk sweep --days 30`; add your own boards with "add Acme's job board" |
| `check` refuses a number about you | Mark its Fact Sheet row `verified` or `decided`, or drop the number. Company numbers you cite: `--allow '$140M'` |
| `check --batch` says the drafts share a phrase | A STYLE line, your call. The who-and-why line, one proof line and the "I applied" line may repeat; any other shared line reads as a template. Between two people at one company it is a WARN: fix it |
| `clang: error: no input files` after typing `cc ...` | `cc` is the system C compiler. The kit's shortcut is `jsk`: run the alias line from the install again, or add it to `~/.zshrc` |
| `mark --event` refuses a name | `--event` takes only `interview`. For any other reminder, set your own date with `--next-touch YYYY-MM-DD` |
| `mark` changed nothing | Person fields (`--channel`, `--email`, `--tier`, `--variant` ...) need `--person`; company changes need `--company` and `--status` |
| `due` shows a "stale: N" line | Those items are long overdue. `jsk due --all` lists them; `jsk stale` marks people dormant after you say yes |
| `reach` says ambiguous | Two notes or two `reach.tsv` rows fit one name. Make the `reach.tsv` name match the note's file name exactly, and keep one row per person |
| `metrics` is all zeros | Nothing is logged yet. Log sends with `jsk mark --person ... --outreach sent --channel note` |
| The skill does not trigger | Check `~/.claude/skills/career-coach/SKILL.md` exists, restart Claude Code, then say "career coach" |
| Claude cannot fill forms | Install Claude in Chrome, sign in, connect it to Claude Code and allow it on the job board sites |

## Privacy

- **Everything stays local.** Your config lives in `~/.config/job-search-kit/`, your notes in your vault.
  `.gitignore` blocks `config.toml`, `Connections.csv`, `messaged.tsv`, `reach.tsv` and
  `Company Follows.csv` in case you work inside the clone.
- **Network calls** from `cc.py` go only to public job board APIs (Greenhouse, Lever, Ashby, BambooHR)
  and careers pages you point it at. No telemetry, no accounts, no API keys.
- **Claude sees what you share in a session**, as with any Claude Code use. Leave out anything you would
  not paste into Claude.
- **Do not publish your vault.** It holds your contacts, drafts, Standard Answers and your LinkedIn export
  with your connections' names.
- **Transcripts:** by default Claude skips roles that require one and leaves optional transcript uploads
  blank.

## Limits

- `cc.py` reads Greenhouse, Lever, Ashby and BambooHR boards. Workday, Oracle, Eightfold, Rippling and
  custom career pages are checked by hand or in the browser.
- The sweep keeps business roles (ops, BD, finance, PM, go-to-market). For engineering roles use
  `jsk jobs --company X --all`, or edit `FAMILIES` and `EXCLUDE` in `cc.py`.
- The number checker is good but not context-perfect: a verified number reused for a different claim can
  pass. Read every claim before you send it.
- The seed boards lean toward hardware, energy, space, robotics and AI startups. Add your own sectors.
- The non-US location filter and the default phase advice assume a US search; `us_only = false` turns the
  filter off.

The skill itself is `skill/career-coach/`: `SKILL.md` is what Claude reads, and `references/` holds the
rules.

## License

MIT. See `LICENSE`.
