# Cold email diagnosis: "I sent 30 to 40 and got zero replies"

Use this when the user says nobody answers. Work the steps in order: a later step does not matter until
the earlier ones hold.

**Check steps 1 and 2 first.** A wave with 0 replies most often failed at deliverability or targeting
(guessed addresses, the wrong person) before anyone read it. Rewriting the message fixes neither.

Do not quote industry reply-rate benchmarks. Compare the user's own variants with each other.

**First, collect what was sent:** the list (name, title, company, address, where each address came from,
date sent), 3 or 4 of the actual emails, and the mailbox they went from. With an email connector, read
the Sent folder yourself instead of asking. Write the findings into a note before changing anything.

## 1. Deliverability: did it arrive?

- [ ] **Bounces.** Search the mailbox for `"Delivery Status Notification"`, `"Undeliverable"`, `"Address
  not found"` and `from:mailer-daemon`. Any bounce means some addresses were guessed. Treat every
  address on the list without a source as suspect.
- [ ] **Verified addresses only.** An address counts when it is published (team page, press release, a
  paper, their own site, a signature in a thread) or the person gave it to the user. A pattern like
  `first.last@company.com` is a guess, even when it looks right. The one exception: a second person at a
  company where an email to that domain was delivered with no bounce may get the same pattern
  (`people.md`); a bounce ends it. Record each address with its source in `Data/reach.tsv` and run
  `cc.py reach`.
- [ ] **Plain text.** No HTML template, no images, no tracking pixel, no mail-merge tool that adds them.
- [ ] **No links or attachments in a first email.** No resume PDF, no portfolio link, no link shortener.
  Send the resume when they reply.
- [ ] **A normal mailbox.** Send from the address the user already uses for real mail, with their real
  name in the From field and a plain signature. Not a brand-new domain, not a bulk-send tool.
- [ ] **Small batches.** A few a day, spread out. Not 40 in one sitting.
- [ ] **Never identical bodies.** Spam filters notice the same text sent many times, and so do people who
  compare notes. `cc.py check --batch` flags shared lines.
- [ ] **Sent and spam.** Check the Sent folder (did they all go out?). Have one friend at a different
  email provider receive a copy and say which folder it landed in.

## 2. Targeting: did it reach the right person?

- [ ] **The right person:** the manager who owns the team the user would join (BD or partnerships
  manager, head of business operations, chief of staff), or someone doing the job. Not the CEO of a big
  company, not a careers@ inbox. Founders only at companies under about 50 people.
- [ ] **A fresh reason:** something the company did in the last 60 days (a posting, a raise, a launch, a
  contract). Without one, the first line has nothing real to say and reads like a template.
- [ ] **At most 2 people per company per wave**, each with their own question.
- [ ] **Warm paths first.** Check connections, alumni, old coworkers and club contacts at the company
  before writing cold (`cc.py warm`).

## 3. The message itself

Read 3 of the sent emails as the recipient, who gets about 20 AI-written messages a day and reads them on
a phone. Then check each against `writing-rules.md`:

- [ ] **50 to 120 words**, a body of 2 to 4 short lines.
- [ ] **The first line is their thing (the hook):** one real, dated thing they did, named exactly, that
  they would be glad you noticed. Not "My name is", not "I hope this finds you well", not a summary of
  their own press release, never their bad news.
- [ ] **A take only if it says something real:** one short sentence on what their thing means. No verdict
  ("Bold call", "My bet is", "the right call").
- [ ] **Written like a text:** short sentences, at most one comma each, normal capitals, no hedges, no
  old template frames.
- [ ] **One bridge:** one proof from a real Fact Sheet row that connects to the hook or to their work, said
  the way the user would say it out loud. If no proof connects, leave it out. A proof that has nothing to
  do with them reads as a pasted line.
- [ ] **Who and why in half a line:** "I'm a State CS and Econ senior looking at ops roles at hardware
  startups." A stranger should know in two lines who this is, why them and what they want.
- [ ] **One ask, last:** "Would you have 10 min to <tell me X>?" (the default), or on a cold email, one
  question about their thing that can be answered in a sentence. No time or meeting request in that
  question, nothing about the user's fit, and no job ask.
- [ ] **Subject:** a short phrase about their thing, and not the same first word on most of the wave.
- [ ] **Its own angle.** If two emails share an opening, a take or an ask, the whole wave reads as a
  template. The who and why line, the best proof line and the "I applied" line may repeat.

Run `cc.py check --kind email` on each, `cc.py check --batch` on the wave, then the review in SKILL.md
("Review before handing over"). Rewrite the template before sending another email.

## 4. Timing

- [ ] **A weekday, during their working hours**, in their time zone. Not Friday night, not a holiday week.
- [ ] **Close to the signal:** within days of the posting, raise or launch, not two months later.
- [ ] **An ask worth answering:** about their work, a call they made or their path, never how the team
  hires. Name a role only when the user applied to it (`openers.md`).

## 5. Follow-up

- [ ] **One follow-up per email**, in the same thread, with one new thing (a new detail, a narrower
  question), on the date `cc.py loop` gives (`rules.md` has the wait). Then stop, or try a second person
  at the company if a good one is found.
- [ ] **If they named a date** ("let me check next week"), wait until a little past it (`rules.md`, section 4).
- [ ] **No "just following up" or "bumping this"**, and never a public comment on their post.
- [ ] **With LinkedIn in the mix:** a LinkedIn note first and the pair's email after it, so the email is
  the second touch (`apply-loop.md`).

## 6. Measurement

- [ ] **Tag every send with a variant:** `cc.py mark --person "Jordan Rivera" --outreach sent --channel
  email --variant question-open`. That also records the email (`email_on`), so `loop` will not ask for a
  second cold email. The tag belongs to the first send of a round. Log replies with `--replied-via email`.
- [ ] **`cc.py metrics`** shows the reply rate by variant. Without the kit, a sheet with name, company,
  date, variant, delivered and replied works.
- [ ] **Change one thing at a time:** the subject, the opening move, the proof, the ask, or who gets it.
  Keep the rest the same, or the numbers cannot say what worked.
- [ ] **Count only good sends:** delivered, verified address, right person. If a variant gets 0 replies
  after about 15 to 20 good sends, change it.
- [ ] **Compare variants with each other**, not with reply rates from the internet.

## Before and after (fictional)

Alex Example, a senior at State University, wants an ops role at Acme Robotics. The person who owns the
team is Jordan Rivera, head of business operations. Acme opened a second test site last month.

Before: one of 35 sent the same day, identical apart from the name.

```text
Subject: State University Senior Seeking Operations Opportunities

Dear Jordan,

I hope this message finds you well. My name is Alex Example, and I am a senior at State University
studying Computer Science and Economics. I came across Acme Robotics and was impressed by your
innovative work in autonomous systems.

I am passionate about operations, and I believe my experience leading corporate sponsorships for the
State Robotics Club, where I closed 12 corporate sponsors, managed a growing budget, and coordinated
logistics for competitions, would make me a strong fit for your team.

I would love to connect and learn more about any opportunities. Would you be open to a quick call
sometime? I have attached my resume for your reference.

Best regards,
Alex Example
example.com/alex | linkedin.com/in/alex-example
```

What is wrong, in checklist order:

1. **Deliverability:** an attachment and two links in a first email, sent as one of 35 identical bodies
   from one mailbox in one sitting.
2. **Targeting:** no reason this went to Jordan this month. The second test site is not mentioned.
3. **Message:** over 120 words. The subject and the first two lines are about Alex. "I hope this message
   finds you well", "came across", "passionate" and "I believe" are stock lines or hedges. The proof is a
   resume bullet with 3 commas in one sentence, and it has nothing to do with Acme. Who Alex is takes two
   paragraphs, not half a line. "Would love to connect" and "open to a quick call sometime" are weak asks.
   Nothing in it is specific to Acme.
4. **Follow-up and measurement:** none planned and nothing tagged, so the next wave would repeat it.

After: about 60 words, no links, no attachment. The hook is the second site, the bridge is the one proof
that connects to it (a tracking tool), then who Alex is and why in half a line, then the ask.

> Subject: Two test sites
>
> Hi Jordan,
>
> Saw Acme started field tests at the second site in october.
>
> My ops internship had me build a tracking tool. It ended up with 150 daily users.
>
> i'm a State CS and Econ senior looking at ops roles at hardware startups.
>
> Would you have 10 min to tell me how your team tracks work across the two sites?

The one follow-up, in the same thread, if there is still no reply by its date:

> Hi Jordan, one more thing I keep wondering about. Who decides what gets tested at the new site first?

The next person on the list gets a different opening move and a different question, not this email with
the name changed.
