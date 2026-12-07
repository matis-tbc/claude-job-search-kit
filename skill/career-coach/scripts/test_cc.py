#!/usr/bin/env python3
"""Tests for cc.py on a throwaway vault and config. Run: python3 -I test_cc.py (no network needed)."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import warnings

warnings.simplefilter("ignore", ResourceWarning)

HERE = os.path.dirname(os.path.abspath(__file__))
CC = os.path.join(HERE, "cc.py")
EXAMPLE = os.path.join(os.path.dirname(HERE), "config.example.toml")

FACT_SHEET = """---
created: 2026-10-10
---
# Fact Sheet

## State Robotics Club

| Fact | Value to use | Status | Source / note |
|---|---|---|---|
| Team size | 60 | **conflict** | Resume says 60; LinkedIn says 48 |
| Competition result 2026 | 4th in the nation, Mar 2026 | verified | results page |
| Record annual budget | $180K (2025-26 season) | verified as budget | say grew the budget to |
| Budget before the user led sponsorships | $45K or $70K | **conflict** | "4x" holds only from $45K |
| Corporate sponsors | 31 | verified | sponsor tracker |
| Sponsored share of build cost | 70%+ | estimate | the user's guess |

## Example Corp internship

| Fact | Value to use | Status | Source / note |
|---|---|---|---|
| Shelf audit | 60 shelves recounted | verified (offer letter) | |
| Overtime cut | about $25K a year | self-reported, not independently verified | |
| Orders shipped | 8,000+ | blocked | retired, double counted |

## Education

| Fact | Value to use | Status |
|---|---|---|
| GPA | 3.9/4.0 | **conflict** on label (major vs cumulative) |
"""

TRACKER = """---
tags:
  - type/tracker
---
# Application Tracker

## Active

| Company | Role | Lane | Status | Resume sent | Next action | Date |
|---|---|---|---|---|---|---|
| Northwind Aero | Special Projects Analyst | A | Not applied | - | Recruiting event next week | 2026-09-23 |
| Globex Signal | Business Development Representative | B | **Applied 2026-11-10** | Resume_BD.pdf | Send [[Jordan Sample]] the note today | 2026-11-10 |
| Acme Robotics | BizOps Associate | A | applied | - | Follow up. [apply](https://a.com/j) | 2026-11-08 |
| Initech Launch | BD Engineer I, **Springfield IL** | A | APPLIED 2026-11-09 (online) | [[Resume_BD]] | See [[Ready to Send\\|Ready]] | - |
| Umbrella Defense | Operations Analyst | A | Apply by **Fri 11-13** | Resume_Ops | Apply | - |
| Hooli Forge | Strategic Finance Associate | A | Applied | - | [[Casey Placeholder]] | - |
| Broken | row | only |
| Vandelay Print | Technical Sales | B | Not applied | Resume_BD | Built for 2027 grads | 2026-11-10 |

## Logging rules
- Log the exact PDF filename.
"""


def write_config(path, vault, extra=""):
    text = open(EXAMPLE, encoding="utf-8").read()
    text = re.sub(r'^vault = ".*"$', "vault = " + json.dumps(vault), text, count=1, flags=re.M)
    open(path, "w", encoding="utf-8").write(text + extra)


def load_cc():
    spec = importlib.util.spec_from_file_location("cc_under_test", CC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CCTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.v = os.path.join(self.tmp.name, "vault")
        self.cfg = os.path.join(self.tmp.name, "config.toml")
        write_config(self.cfg, self.v)
        os.makedirs(os.path.join(self.v, "Career/Resume"))
        os.makedirs(os.path.join(self.v, "People"))
        os.makedirs(os.path.join(self.v, "Work/People"))
        os.makedirs(os.path.join(self.v, "Career/Job Search/Data"))
        open(os.path.join(self.v, "Career/Resume/Fact Sheet.md"), "w").write(FACT_SHEET)
        open(os.path.join(self.v, "Work/People/Riley Mentor.md"), "w").write(
            "---\ntags:\n  - work/ops\n  - type/reference\n---\n# Riley Mentor\n\nKnows people at Castor Labs.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cc(self, *args, stdin=None, today=None, config=None):
        env = dict(os.environ, JOB_KIT_CONFIG=config or self.cfg)
        for k in ("CAREER_TODAY", "CAREER_VAULT", "CAREER_PRENAMED_GLOB", "CAREER_FACT_SHEET"):
            env.pop(k, None)
        if today:
            env["CAREER_TODAY"] = today
        return subprocess.run([sys.executable, "-I", CC, *args], input=stdin, capture_output=True,
                              text=True, env=env)

    def write_json(self, name, obj):
        p = os.path.join(self.tmp.name, name)
        json.dump(obj, open(p, "w"))
        return p

    # config
    def test_missing_config_gives_fix_line(self):
        r = self.run_cc("facts", config=os.path.join(self.tmp.name, "nope.toml"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("cc.py init", r.stderr)

    def test_init_writes_once_and_setup_never_overwrites(self):
        cfg = os.path.join(self.tmp.name, "sub", "config.toml")
        fresh = os.path.join(self.tmp.name, "fresh vault")
        os.makedirs(fresh)
        r = self.run_cc("init", "--vault-path", fresh, config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(json.dumps(fresh), open(cfg).read())
        self.assertIn("already exists", self.run_cc("init", config=cfg).stdout)
        r = self.run_cc("setup", config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        fs = os.path.join(fresh, "Career/Resume/Fact Sheet.md")
        self.assertTrue(os.path.exists(fs))
        self.assertTrue(os.path.exists(os.path.join(fresh, "Career/Job Search/Standard Answers.md")))
        self.assertTrue(os.path.exists(os.path.join(fresh, "Career/Job Search/Templates/Form Prep.md")))
        self.assertTrue(os.path.exists(os.path.join(fresh, "Career/Job Search/Story Bank.md")))
        self.assertTrue(os.path.exists(os.path.join(fresh, "Career/Job Search/Templates/cover_letter_template.tex")))
        ats = os.path.join(fresh, "Career/Job Search/Data/ats.tsv")
        self.assertGreater(len(open(ats).read().splitlines()), 50)
        open(fs, "w").write("MINE")
        self.run_cc("setup", config=cfg)
        self.assertEqual(open(fs).read(), "MINE")
        r = self.run_cc("doctor", config=cfg)
        self.assertIn("boards for sweep", r.stdout)

    def test_toml_fallback_matches_tomllib(self):
        cc = load_cc()
        text = open(EXAMPLE, encoding="utf-8").read()
        mine = cc.parse_toml_subset(text)
        self.assertEqual(mine["profile"]["degrees"], ["B.S. Computer Science", "B.A. Economics"])
        self.assertEqual(mine["warm"]["people_dirs"]["coworker"], "Work/People")
        self.assertEqual(mine["search"]["home_region_pattern"], r"illinois|chicago|springfield|evanston|naperville|\bil\b")
        self.assertEqual([p["name"] for p in mine["phases"]], ["relationship", "application", "close"])
        try:
            import tomllib
        except ImportError:
            return
        self.assertEqual(mine, tomllib.loads(text))

    def test_phase_comes_from_config(self):
        self.assertIn("phase: relationship", self.run_cc("doctor", today="2026-11-10").stdout)
        self.assertIn("phase: application", self.run_cc("doctor", today="2027-02-01").stdout)
        self.assertIn("phase: close", self.run_cc("doctor", today="2027-06-01").stdout)

    # facts and check
    def test_facts_only_usable(self):
        out = self.run_cc("facts").stdout
        self.assertIn("Corporate sponsors: 31", out)
        self.assertNotIn("Team size", out)
        self.assertNotIn("Overtime cut", out)
        self.assertNotIn("Orders shipped", out)
        self.assertIn("4 usable facts", out)
        self.assertIn("[BLOCKED: blocked]", self.run_cc("facts", "--all").stdout)

    def test_check_blocks_conflict_number_in_context(self):
        r = self.run_cc("check", "--kind", "message", stdin="I led a 60-person team at the robotics club.")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Team size", r.stdout)

    def test_check_allows_same_number_in_other_context(self):
        r = self.run_cc("check", stdin="I recounted 60 shelves in the audit.")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_blocks_note_only_numbers_and_estimates(self):
        for text in ("We grew the budget 4x.", "Sponsors covered 70%+ of the build.", "Led a team of 48 engineers.",
                     "Shipped 8,000+ orders."):
            r = self.run_cc("check", stdin=text)
            self.assertEqual(r.returncode, 1, text + r.stdout)

    def test_check_verified_numbers_pass(self):
        r = self.run_cc("check", stdin="We placed 4th in the nation, closed 31 sponsors and grew the budget to "
                                       "$180K. Would you have 10 minutes for a quick call in 2026?")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_em_dash_and_length(self):
        r = self.run_cc("check", "--kind", "note", stdin="Hi Sam \u2014 quick one. " + "x" * 200)
        self.assertEqual(r.returncode, 1)
        self.assertIn("em dash", r.stdout)
        self.assertIn("limit is 200", r.stdout)

    def test_premium_note_limit(self):
        cfg = os.path.join(self.tmp.name, "premium.toml")
        write_config(cfg, self.v)
        text = open(cfg).read().replace("premium = false", "premium = true")
        open(cfg, "w").write(text)
        note = "Hi Sam, " + "x" * 250
        self.assertEqual(self.run_cc("check", "--kind", "note", stdin=note).returncode, 1)
        self.assertEqual(self.run_cc("check", "--kind", "note", stdin=note, config=cfg).returncode, 0)

    def test_check_unknown_number_warns_and_allow(self):
        r = self.run_cc("check", stdin="Saw the $140M raise.")
        self.assertEqual(r.returncode, 0)
        self.assertIn("'$140M' is not on the Fact Sheet", r.stdout)
        r = self.run_cc("check", "--allow", "$140M",
                        stdin="Saw the $140M raise. Would you have 10 min to tell me how hiring changes now?")
        self.assertEqual(r.stdout.strip().splitlines()[-1], "ok", r.stdout)

    def test_check_strict_makes_unknown_numbers_errors(self):
        r = self.run_cc("check", "--strict", "--kind", "answer", stdin="I served 35+ clients.")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR", r.stdout)
        r = self.run_cc("check", "--strict", "--kind", "answer", stdin="I closed 31 sponsors over 2 years.")
        self.assertEqual(r.returncode, 1)  # 2 is not on the Fact Sheet either
        r = self.run_cc("check", "--strict", "--kind", "answer", stdin="I closed 31 sponsors in 2026.")
        self.assertEqual(r.returncode, 0, r.stdout)

    # companies
    def company(self, **kw):
        base = {"name": "Acme Robotics", "fit": 70, "home_region": True,
                "signals": [{"date": "2026-10-01", "what": "Raised Series A", "url": "https://a.com/1"}],
                "roles": [{"title": "BizOps Associate", "url": "https://a.com/j", "fit": 70}],
                "people": ["Pat Lee"], "why": "Builds robots."}
        base.update(kw)
        return self.run_cc("upsert-company", self.write_json("c.json", base))

    def cpath(self, name="Acme Robotics"):
        return os.path.join(self.v, "Career/Job Search/Companies", name + ".md")

    def ppath(self, name="Pat Lee"):
        return os.path.join(self.v, "People", name + ".md")

    def test_company_create_and_merge_keeps_human_edits(self):
        self.assertEqual(self.company().returncode, 0)
        text = open(self.cpath()).read()
        self.assertIn("status: research", text)
        self.assertIn("home_region: true", text)
        text = text.replace("status: research", "status: talking") + "\nMY OWN NOTE\n"
        open(self.cpath(), "w").write(text)
        r = self.company(fit=81, status="research", people=["Sam Kim"],
                         signals=[{"date": "2026-10-20", "what": "Launched v2", "url": "https://a.com/2"}])
        self.assertEqual(r.returncode, 0, r.stderr)
        text = open(self.cpath()).read()
        self.assertIn("status: talking", text)
        self.assertIn("MY OWN NOTE", text)
        self.assertIn("fit: 81", text)
        self.assertIn("https://a.com/1", text)
        self.assertIn("https://a.com/2", text)
        self.assertIn("signal_date: 2026-10-20", text)
        self.assertIn("[[Pat Lee]]", text)
        self.assertIn("[[Sam Kim]]", text)
        self.assertEqual(text.count("<!-- cc:log -->"), 1)

    def test_company_refuses_unsourced_signal_and_em_dash(self):
        r = self.company(signals=[{"date": "2026-10-01", "what": "x"}])
        self.assertEqual(r.returncode, 2)
        r = self.company(why="Great \u2014 fit")
        self.assertEqual(r.returncode, 2)

    def test_no_roles_message_uses_profile_start(self):
        self.company(roles=[])
        self.assertIn("August 2027 start", open(self.cpath()).read())

    # people
    def test_person_requires_source_and_refuses_guessed_email(self):
        r = self.run_cc("upsert-person", self.write_json("p.json", {"name": "A B", "company": "Acme"}))
        self.assertEqual(r.returncode, 2)
        r = self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "A B", "company": "Acme", "source": "https://x.com", "why": "a.b@acme.example"}))
        self.assertEqual(r.returncode, 2)

    def test_person_opener_checked(self):
        r = self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "A B", "company": "Acme", "source": "https://x.com",
            "opener": {"note": "Hi A, I led a 60-person team. Chat?"}}))
        self.assertEqual(r.returncode, 2)
        self.assertIn("Team size", r.stderr)

    def test_person_create_then_existing_note_untouched(self):
        r = self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "Pat Lee", "company": "Acme Robotics", "source": "https://linkedin.com/in/pat",
            "kind": "founder", "warm": "cold",
            "opener": {"note": "Hi Pat, congrats on the Series A. I closed 31 sponsors for our club. "
                               "Would you have 10 minutes for a quick call?", "allow": ["10"]}}))
        self.assertEqual(r.returncode, 0, r.stderr)
        text = open(self.ppath()).read()
        self.assertIn("outreach: drafted", text)
        self.assertIn("career/research", text)
        r = self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "Riley Mentor", "company": "Castor Labs", "source": "Work/People/Riley Mentor.md",
            "kind": "connector"}))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(self.ppath("Riley Mentor")))
        riley = open(os.path.join(self.v, "Work/People/Riley Mentor.md")).read()
        self.assertIn("work/ops", riley)
        self.assertIn("Knows people at Castor Labs.", riley)
        self.assertIn("<!-- cc:career -->", riley)

    def test_mark_sent_moves_company(self):
        self.company()
        self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "Pat Lee", "company": "Acme Robotics", "source": "https://linkedin.com/in/pat"}))
        r = self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-10-20")
        self.assertEqual(r.returncode, 0, r.stderr)
        p = open(self.ppath()).read()
        self.assertIn("outreach: sent", p)
        self.assertIn("next_touch: 2026-10-23", p)  # note-sent: 3 days, the pair's email
        self.assertIn("status: contacted", open(self.cpath()).read())

    # warm, status, lint
    def test_warm_finds_connections_and_labeled_folders(self):
        open(os.path.join(self.v, "Career/Job Search/Data/Connections.csv"), "w").write(
            "Notes:\n\"When exporting...\"\n\nFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
            "Ana,Ruiz,https://www.linkedin.com/in/example-ana,,Castor Labs Inc,Ops Lead,01 Jan 2026\n")
        out = self.run_cc("warm", "--company", "Castor Labs").stdout
        self.assertIn("[1st-degree] Ana Ruiz", out)
        self.assertIn("[coworker] Riley Mentor", out)

    def test_warm_no_hits_names_alumni(self):
        out = self.run_cc("warm", "--company", "Nobody Corp").stdout
        self.assertIn("State University", out)

    def test_status_and_lint(self):
        self.company()
        out = self.run_cc("status").stdout
        self.assertIn("Illinois share (all active notes) 100% (target 25%+)", out)
        r = self.run_cc("lint")
        self.assertEqual(r.returncode, 0, r.stdout)

    # applied, due, lint enums, import-tracker
    def person(self, name="Pat Lee", company="Acme Robotics"):
        return self.run_cc("upsert-person", self.write_json("p.json", {
            "name": name, "company": company, "source": "https://linkedin.com/in/x"}))

    def test_applied_idempotent(self):
        self.company()
        args = ("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--url", "https://a.com/j",
                "--resume", "Resume_Ops.pdf", "--date", "2026-11-10")
        r = self.run_cc(*args)
        self.assertEqual(r.returncode, 0, r.stderr)
        first = open(self.cpath()).read()
        self.assertIn("status: applied", first)
        self.assertIn("next_date: 2026-11-20", first)
        self.assertIn("| BizOps Associate | 2026-11-10 | Resume_Ops.pdf | - | 2026-11-20 | https://a.com/j |", first)
        self.assertIn("applied: BizOps Associate (Resume_Ops.pdf)", first)
        self.assertLess(first.index("## Applications"), first.index("## Log"))
        r = self.run_cc(*args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("already recorded", r.stdout)
        self.assertEqual(open(self.cpath()).read(), first)

    def test_applied_never_moves_status_backward(self):
        self.company()
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "interviewing", "--next-date", "2026-11-12",
                    "--next-action", "Onsite")
        r = self.run_cc("applied", "--company", "Acme Robotics", "--role", "Program Manager", "--date", "2026-11-10")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("status stays interviewing", r.stdout)
        text = open(self.cpath()).read()
        self.assertIn("status: interviewing", text)
        self.assertIn("next_date: 2026-11-12", text)
        self.assertIn("next_action: Onsite", text)
        self.assertIn("| Program Manager | 2026-11-10 |", text)

    def test_applied_also_url_and_missing_company(self):
        r = self.run_cc("applied", "--company", "Nova Space", "--role", "Business Operations Analyst",
                        "--url", "https://gh.example/1", "--also-url", "https://gh.example/2", "--date", "2026-11-10",
                        "--referral", "Ana Ruiz")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = open(self.cpath("Nova Space")).read()
        self.assertIn("seeded: true", text)
        self.assertIn("status: applied", text)
        self.assertIn("https://gh.example/1 |", text)
        self.assertIn("https://gh.example/2 |", text)
        self.assertEqual(text.count("| Business Operations Analyst | 2026-11-10 |"), 2)
        self.assertIn("2 locations", text)
        self.run_cc("applied", "--company", "Nova Space", "--role", "Business Operations Analyst",
                    "--url", "https://gh.example/2", "--date", "2026-11-11")
        self.assertEqual(open(self.cpath("Nova Space")).read(), text)

    def test_cadence_in_mark(self):
        self.company()
        self.person()
        r = self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--event", "referral-asked",
                        "--date", "2026-11-10")
        self.assertEqual(r.returncode, 2)  # --event takes only interview; a reminder is a date you set
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--next-touch", "2026-11-13",
                    "--date", "2026-11-10")
        self.assertIn("next_touch: 2026-11-13", open(self.ppath()).read())
        self.assertIn("next_touch_by: user", open(self.ppath()).read())

    def test_due_merges_sources_and_respects_days(self):
        self.company()
        self.person()
        self.person("Sam Kim", "Beta Labs")
        today = "2026-11-10"
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "applied", "--next-date", "2026-11-09",
                    "--next-action", "Ping recruiter")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")  # next_touch 11-04
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--date", "2026-10-31",
                    "--next-touch", "2026-11-14")
        out = self.run_cc("due", today=today).stdout
        self.assertIn("2 items", out)  # Pat once, with the loop's step as the text
        self.assertIn("| person | Pat Lee | EMAIL DUE: no accept or reply: send the pair's email naming BizOps Associate", out)
        self.assertNotIn("| loop | Pat Lee", out)
        self.assertLess(out.index("| person | Pat Lee"), out.index("| company | Acme Robotics | Ping recruiter"))
        self.assertNotIn("application", out)
        self.assertNotIn("Sam Kim", out)
        out = self.run_cc("due", "--days", "1", today=today).stdout
        self.assertIn("| application | Acme Robotics | BizOps Associate (applied 2026-11-01)", out)
        self.assertNotIn("Sam Kim", out)
        out = self.run_cc("due", "--days", "4", today=today).stdout
        self.assertIn("4 items", out)
        self.assertIn("Sam Kim", out)
        status = self.run_cc("status", today=today).stdout
        self.assertIn("Pat Lee", status)
        self.assertNotIn("Sam Kim", status)

    def test_due_applied_with_no_named_human(self):
        self.run_cc("applied", "--company", "Nova Space", "--role", "Analyst", "--date", "2026-11-05")
        out = self.run_cc("due", today="2026-11-10").stdout
        self.assertIn("2026-11-09 (1 day overdue) | application | Nova Space | Analyst: applied with no named human", out)

    def test_check_note_target_ask_and_hedges(self):
        cfg = os.path.join(self.tmp.name, "premium.toml")
        write_config(cfg, self.v)
        text = open(cfg).read().replace("premium = false", "premium = true")
        open(cfg, "w").write(text)
        short = "Hi Sam, saw the new test site. Would you have 10 min to tell me how your team hires?"
        out = self.run_cc("check", "--kind", "note", stdin=short, config=cfg).stdout
        self.assertNotIn("aim for", out)  # limits are ceilings, not targets: a short note is fine
        self.assertEqual(out.strip().splitlines()[-1], "ok", out)
        out = self.run_cc("check", "--kind", "note", stdin=short.replace("site.", "site, a smart move."),
                          config=cfg).stdout
        self.assertIn("verdict on their company 'smart move'", out)  # Claude's verdict on their company
        out = self.run_cc("check", "--kind", "note", stdin="Hi Sam, open to connecting.", config=cfg).stdout
        self.assertIn("does not end on a question", out)
        out = self.run_cc("check", stdin="Hi Sam, it seems like the new site is big. Would you have 10 minutes?").stdout
        self.assertIn("hedge 'seems like'", out)
        r = self.run_cc("check", "--kind", "answer", stdin="I like building things.")
        self.assertIn("ok", r.stdout)

    # the apply loop
    def test_mark_loop_fields(self):
        self.company()
        self.person()
        pp = self.ppath()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-10")
        self.run_cc("mark", "--person", "Pat Lee", "--accepted", "--date", "2026-11-11")
        text = open(pp).read()
        for want in ("channel: note", "sent_on: 2026-11-10", "accepted_on: 2026-11-11", "next_touch: 2026-11-12"):
            self.assertIn(want, text)
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-14")
        text = open(pp).read()
        self.assertIn("email_on: 2026-11-14", text)
        self.assertIn("last_contact: 2026-11-14", text)
        self.assertIn("next_touch: 2026-11-23", text)  # accepted, then emailed first: a week later, off Saturday
        self.assertIn("sent_on: 2026-11-10", text)
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "replied", "--replied-via", "email",
                    "--proof", "sponsors-31", "--tier", "1", "--date", "2026-11-15")
        text = open(pp).read()
        for want in ("replied_on: 2026-11-15", "replied_via: email", "proof: sponsors-31", "tier: 1"):
            self.assertIn(want, text)
        r = self.run_cc("mark", "--person", "Pat Lee", "--channel", "pigeon")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("pigeon", open(pp).read())

    def test_loop_email_due_then_cleared(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-10")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate",
                    "--resume", "Resume_Ops.pdf", "--date", "2026-11-11")
        out = self.run_cc("loop", today="2026-11-16").stdout
        self.assertIn("1 emails due", out)
        self.assertIn("| Pat Lee | Acme Robotics | note | 2026-11-10 | BizOps Associate 2026-11-11 (Resume_Ops.pdf)", out)
        self.assertIn("| 2026-11-16 | EMAIL DUE |", out)
        self.assertIn("0 emails due", self.run_cc("loop", today="2026-11-14").stdout)
        pp = self.ppath()
        text = open(pp).read().replace("sent_on: 2026-11-10\n", "")  # an older note without sent_on
        open(pp, "w").write(text)
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-14")
        self.assertIn("sent_on: 2026-11-10", open(pp).read())
        out = self.run_cc("loop", today="2026-11-14").stdout
        self.assertIn("0 emails due", out)
        self.assertIn("2026-11-30", out)  # 14 days on is Sat 11-28: Monday

    def test_loop_note_first_and_applied_cold(self):
        self.company()
        self.person()  # drafted, nobody contacted at Acme yet
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-11")
        self.run_cc("applied", "--company", "Nova Space", "--role", "Analyst", "--date", "2026-11-11")
        out = self.run_cc("loop", today="2026-11-16").stdout
        self.assertIn("1 notes to send first, 1 applied cold", out)
        self.assertIn("| (nobody) | Nova Space |", out)
        self.assertIn("0 applied cold", self.run_cc("loop", today="2026-11-12").stdout)  # not flagged before its date
        rows = json.loads(self.run_cc("loop", "--json", today="2026-11-16").stdout)
        self.assertEqual({r["flag"] for r in rows}, {"NOTE FIRST", "APPLIED COLD"})
        due = self.run_cc("loop", "--due", "--applied-only", today="2026-11-12").stdout
        self.assertIn("NOTE FIRST", due)

    def test_metrics_rates(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        self.person()
        self.person("Sam Kim")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "inmail", "--date", "2026-11-10")
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--channel", "note", "--date", "2026-11-10")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "replied", "--replied-via", "linkedin",
                    "--date", "2026-11-12")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-11")
        out = self.run_cc("metrics", today="2026-11-14").stdout
        self.assertIn("People contacted: 2. Replied: 1/2 (50%).", out)
        self.assertIn("Median days to reply: 2", out)
        self.assertIn("| inmail | 1 | 1/1 (100%) |", out)
        self.assertIn("| note | 1 | 0/1 (0%) |", out)
        self.assertIn("| with a contact or referral | 1 | 0/1 (0%) |", out)
        self.assertIn("Small sample", out)
        out = self.run_cc("metrics", "--since", "2026-11-11", today="2026-11-14").stdout
        self.assertIn("People contacted: 0.", out)  # the application on 11-11 is still in the window

    def test_infer_proof_from_config_and_style(self):
        cc = load_cc()
        cfg = cc.load_config(type("A", (), {"config": self.cfg})())
        cfg["proofs"] = [{"tag": "result-4th", "pattern": r"4th in the"},
                         {"tag": "sponsors-31", "pattern": r"\b31 (corporate )?sponsors"}]
        cc.configure(cfg)
        self.assertEqual(cc.infer_proof("I closed 31 sponsors for our club."), "sponsors-31")
        self.assertEqual(cc.infer_proof("We placed 4th in the nation."), "result-4th")
        self.assertEqual(cc.infer_proof("No proof here."), "none")
        cfg["proofs"] = []
        self.assertEqual(cc.infer_proof("I closed 31 sponsors."), "none")
        self.assertEqual(cc.infer_style("Hi Jo, what I find interesting about X is Y. Would you have 10 min?"),
                         "old-frame")
        self.assertEqual(cc.infer_style("Hi Jo, congrats on the round. Would you have 10 min?"), "observation")

    def test_lint_flags_bad_channel(self):
        self.company()
        self.person()
        text = open(self.ppath()).read()
        open(self.ppath(), "w").write(re.sub(r"^outreach: .*$", "\\g<0>\nchannel: pigeon", text, count=1, flags=re.M))
        r = self.run_cc("lint")
        self.assertEqual(r.returncode, 1)
        self.assertIn("channel 'pigeon'", r.stdout)

    def test_setup_creates_missing_vault_and_resume_dir(self):
        cfg = os.path.join(self.tmp.name, "new.toml")
        fresh = os.path.join(self.tmp.name, "not yet made")
        self.assertEqual(self.run_cc("init", "--vault-path", fresh, config=cfg).returncode, 0)
        r = self.run_cc("setup", config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.isdir(os.path.join(fresh, "Career/Resume/Ready to Send")))
        out = self.run_cc("doctor", config=cfg).stdout
        self.assertNotIn("MISSING", out)
        self.assertIn("Required checks passed.", out)
        self.assertIn("todo items above", out)

    def test_mark_validates_flags(self):
        self.company()
        self.person()
        before = open(self.ppath()).read()
        for args in (("--tier", "0"), ("--replied-via", "fax"), ("--date", "11/14/2026", "--outreach", "sent"),
                     ("--proof", "x\noutreach: replied")):
            r = self.run_cc("mark", "--person", "Pat Lee", *args)
            self.assertEqual(r.returncode, 2, args)
        r = self.run_cc("mark", "--company", "Acme Robotics", "--tier", "2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--person", r.stderr)
        self.assertEqual(self.run_cc("mark", "--company", "Acme Robotics").returncode, 2)
        self.assertEqual(open(self.ppath()).read(), before)

    def test_mark_email_first_touch_and_reply_via(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-10")
        text = open(self.ppath()).read()
        for want in ("outreach: sent", "channel: email", "sent_on: 2026-11-10", "email_on: 2026-11-10"):
            self.assertIn(want, text)
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-09")
        out = self.run_cc("loop", today="2026-11-12").stdout
        self.assertNotIn("NOTE FIRST", out)
        self.assertIn("email sent 2026-11-10", out)
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-12")
        text = open(self.ppath()).read()
        self.assertIn("outreach: replied", text)
        self.assertIn("replied_on: 2026-11-12", text)

    def test_mark_new_round_clears_old_reply(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-10-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "replied", "--date", "2026-10-03")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "dormant", "--date", "2026-10-20")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-10")
        text = open(self.ppath()).read()
        self.assertIn("sent_on: 2026-11-10", text)
        self.assertNotIn("\nreplied_on", text)
        # marking dormant by hand records the date too, and a new round moves it to earlier_rounds
        self.assertIn("earlier_rounds: \"sent_on 2026-10-01, replied_on 2026-10-03, last_reply_on 2026-10-03, "
                      "dormant_on 2026-10-20\"", text)
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-11")
        self.assertIn("1 emails due", self.run_cc("loop", today="2026-11-16").stdout)  # 3 business days after 11-11
        self.assertIn("Replied: 0/1 (0%)", self.run_cc("metrics", today="2026-11-16").stdout)

    def test_loop_people_and_application_edges(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        self.person()
        self.person("Sam Kim")
        self.assertIn("0 rows", self.run_cc("loop", today="2026-11-14").stdout)  # drafted, no application
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--date", "2026-11-10")
        for role, day in (("Ops A1", "2026-11-01"), ("Ops A2", "2026-11-09")):
            self.run_cc("applied", "--company", "Acme Robotics", "--role", role, "--date", day)
        rows = json.loads(self.run_cc("loop", "--json", today="2026-11-14").stdout)
        self.assertEqual([r["person"] for r in rows], ["Sam Kim"])  # Pat is drafted but Sam is live
        self.assertIn("Ops A2", rows[0]["applied"])
        self.run_cc("applied", "--company", "Nova Space", "--role", "Analyst", "--referral", "Jo Ref",
                    "--url", "https://n.example/1", "--also-url", "https://n.example/2", "--date", "2026-11-11")
        rows = json.loads(self.run_cc("loop", "--json", today="2026-11-14").stdout)
        nova = [r for r in rows if r["company"] == "Nova Space"]
        self.assertEqual([(r["person"], r["flag"], r["due"]) for r in nova], [("Jo Ref", "", None)])
        self.assertIn("Applications: 3.", self.run_cc("metrics", today="2026-11-14").stdout)
        self.run_cc("mark", "--company", "Nova Space", "--status", "parked")
        rows = json.loads(self.run_cc("loop", "--json", today="2026-11-14").stdout)
        self.assertFalse([r for r in rows if r["company"] == "Nova Space"])

    def test_metrics_empty_bad_since_and_undated(self):
        out = self.run_cc("metrics", today="2026-11-14").stdout
        self.assertIn("Nothing logged yet", out)
        self.assertEqual(json.loads(self.run_cc("loop", "--json", today="2026-11-14").stdout), [])
        r = self.run_cc("metrics", "--since", "11/10/2026")
        self.assertEqual(r.returncode, 2)
        self.assertIn("YYYY-MM-DD", r.stderr)
        self.company()
        self.person()
        pp = self.ppath()  # a note logged before sent_on existed, already at replied
        text = re.sub(r"^outreach: .*$", "outreach: replied\nlast_contact: 2026-11-12", open(pp).read(), count=1,
                      flags=re.M)
        open(pp, "w").write(text)
        out = self.run_cc("metrics", today="2026-11-14").stdout
        self.assertIn("People contacted: 1. Replied: 1/1 (100%).", out)
        self.assertIn("1 contacted people have no send date", out)
        self.assertNotIn("Median days", out)
        out = self.run_cc("metrics", "--since", "2026-11-01", today="2026-11-14").stdout
        self.assertIn("Nothing logged since 2026-11-01 (1 contacted people have no send date", out)

    def test_sent_text_follows_channel_and_reads_full_draft(self):
        cc = load_cc()
        blk = ("**LinkedIn connection note** (90 chars):\n\n> What I find interesting is A.\n> Second line?\n\n"
               "**LinkedIn message** (9 words):\n\n> Congrats on B?\n\n**Email** (5 words):\n\n> Email text?")
        self.assertEqual(cc.sent_text({"channel": "note", "_career": blk}), "What I find interesting is A.\nSecond line?")
        self.assertEqual(cc.sent_text({"channel": "inmail", "_career": blk}), "Congrats on B?")
        self.assertEqual(cc.sent_text({"channel": "email", "_career": blk}), "Email text?")
        self.assertEqual(cc.sent_text({"_career": ""}), "")
        self.assertEqual(cc.infer_style("Feel free to reach out to me anytime."), "ask-only")

    def test_questions_prints_transcript_flag(self):
        cc = load_cc()
        cc.questions_print = lambda a, emit: [emit("# Analyst"), emit("- [required] Unofficial transcript")]
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cc.cmd_questions(None)
        self.assertIn("- [required] Unofficial transcript\nFLAG transcript required", buf.getvalue())

    def test_lint_flags_bad_enums(self):
        self.company()
        self.person()
        for path, old, new in ((self.ppath(), "outreach: not-contacted", "outreach: dropped"),
                               (self.cpath(), "status: research", "status: maybe")):
            text = open(path).read()
            open(path, "w").write(text.replace(old, new))
        r = self.run_cc("lint")
        self.assertEqual(r.returncode, 1)
        self.assertIn("outreach 'dropped'", r.stdout)
        self.assertIn("status 'maybe'", r.stdout)
        self.assertIn("2 problems", r.stdout)

    def test_import_tracker_dry_run(self):
        self.company()
        tracker = os.path.join(self.v, "Career/Job Search/Application Tracker.md")
        open(tracker, "w").write(TRACKER)
        before = sorted(os.listdir(os.path.join(self.v, "Career/Job Search/Companies")))
        r = self.run_cc("import-tracker", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        self.assertIn("7 rows parsed, 3 applied, 2 could not be parsed", out)
        self.assertIn('--company "Globex Signal" --role "Business Development Representative" --date 2026-11-10 '
                      '--resume "Resume_BD.pdf"', out)
        self.assertIn('--company "Acme Robotics" --role "BizOps Associate" --date 2026-11-08 '
                      '--url "https://a.com/j"', out)
        self.assertIn("(company note exists)", out)
        self.assertIn('--company "Initech Launch" --role "BD Engineer I, Springfield IL" --date 2026-11-09 '
                      '--resume "Resume_BD"', out)
        self.assertNotIn("Northwind", out.split("## Could not parse")[0])
        self.assertIn("applied row with no date: Hooli Forge", out)
        self.assertIn("3 cells, expected 7", out)
        self.assertNotIn("Umbrella", out)
        self.assertEqual(sorted(os.listdir(os.path.join(self.v, "Career/Job Search/Companies"))), before)
        self.assertEqual(self.run_cc("import-tracker").returncode, 2)

    def test_headline_prefers_funding_over_posting(self):
        cc = load_cc()
        sig = [{"date": "2026-10-20", "what": "Posted 3 ops roles", "url": "u1", "kind": "posting"},
               {"date": "2026-10-01", "what": "Raised $600M Series C", "url": "u2", "kind": "funding"}]
        cc.TODAY = cc.dt.date(2026, 11, 1)
        self.assertEqual(cc.headline_signal(sig)[0], "Raised $600M Series C")
        sig[0]["headline"] = True
        self.assertEqual(cc.headline_signal(sig)[0], "Posted 3 ops roles")
        self.assertEqual(cc.headline_signal([{"date": "2026-10-20", "what": "Posted roles", "url": "u"}])[0],
                         "Posted roles")

    def test_signal_kind_survives_merge(self):
        self.company(signals=[{"date": "2026-10-01", "what": "Raised Series A", "url": "https://a.com/1",
                               "kind": "funding"}])
        self.company(signals=[{"date": "2026-10-20", "what": "Posted roles", "url": "https://a.com/3",
                               "kind": "posting"}])
        text = open(self.cpath()).read()
        self.assertIn("| funding |", text)

    def test_min_years(self):
        cc = load_cc()
        self.assertEqual(cc.min_years("You have 5+ years of experience in finance"), 5)
        self.assertEqual(cc.min_years("2-4 years of relevant work experience. 10 years of operations exp"), 2)
        self.assertIsNone(cc.min_years("We were founded 3 years ago."))
        self.assertNotIn("orbit", cc.slug_guesses("Orbit Foundry"))  # never just the first word

    def test_classify_titles_and_home_region(self):
        cc = load_cc()
        cc.configure(cc.load_config(type("A", (), {"config": self.cfg, "vault": None})()))
        self.assertEqual(cc.classify_title("Business Operations Associate")[:2], ("ops", "entry"))
        self.assertEqual(cc.classify_title("Associate Product Manager")[0], "pm")
        self.assertEqual(cc.classify_title("Senior Software Engineer")[0], None)
        self.assertEqual(cc.classify_title("Technical Field Engineer")[0], None)
        self.assertEqual(cc.classify_title("Head of Partnerships")[1], "senior")
        self.assertEqual(cc.classify_title("2027 Early Career Business Operations")[1], "entry")
        self.assertTrue(cc.classify_title("Chief of Staff", "Chicago, IL")[2])
        self.assertFalse(cc.classify_title("Chief of Staff", "Austin, TX")[2])


    # writing rules (Dec 2026): write it like a text
    def premium_cfg(self, extra_replace=None):
        cfg = os.path.join(self.tmp.name, "premium.toml")
        write_config(cfg, self.v)
        text = open(cfg).read().replace("premium = false", "premium = true")
        for old, new in (extra_replace or {}).items():
            text = text.replace(old, new)
        open(cfg, "w").write(text)
        return cfg

    def test_check_old_frames_commas_and_long_sentences(self):
        text = ("Hi Sam, what I find interesting about the new line is that it gets real fast. "
                "We closed sponsors, ran events, built the site, and kept the budget. "
                "This sentence keeps going with one more clause and then another one after that until nobody reading "
                "it on a phone between two meetings would still be following along. "
                "Would you have 10 min to tell me how the line came together?")
        out = self.run_cc("check", stdin=text).stdout
        self.assertIn("old template frame 'what i find interesting about'", out)
        self.assertIn("old template frame 'gets real'", out)
        self.assertIn("3 commas in one sentence", out)
        self.assertIn("29-word sentence", out)
        self.assertNotIn("1 commas", out)
        # the voice rules are for outreach; an essay may open with a first-person take
        out = self.run_cc("check", "--kind", "answer",
                          stdin="What I find interesting about Acme is the second site.").stdout
        self.assertNotIn("old template frame", out)

    def test_check_weak_asks_and_hedges(self):
        for ask, flag in (("Open to a call sometime?", "open to a call"), ("Got 10 min this week?", "got 10 min"),
                          ("Happy to hop on whenever.", "happy to hop on"), ("Any time works for me.", "works for me"),
                          ("Would you have 10 minutes for a call on hiring?", "for a call on")):
            out = self.run_cc("check", stdin="Hi Sam, saw the new line. " + ask).stdout
            self.assertIn(f"weak ask '{flag}'", out)
        out = self.run_cc("check", stdin="Hi Sam, I think the new line must be hard. I was wondering if you could "
                                         "tell me about it?").stdout
        for h in ("i think", "must be", "i was wondering if"):
            self.assertIn(f"hedge '{h}'", out)
        clean = "Hi Sam, saw the new line in Springfield. Would you have 10 min to tell me how you staffed it?"
        self.assertEqual(self.run_cc("check", stdin=clean).stdout.strip().splitlines()[-1], "ok")
        cc = load_cc()
        self.assertFalse(cc.is_hedge("would you tell me what a normal week looks like?", "looks like"))
        self.assertTrue(cc.is_hedge("it looks like the second site is open. what does it look like?", "looks like"))
        self.assertIsNone(cc.has("hi thinkers, welcome", "i think"))
        self.assertIsNotNone(cc.has("so i think it works", "i think"))

    def test_check_capitals_colons_and_who_sent_you(self):
        out = self.run_cc("check", stdin="hi sam, saw the new site. would you have 10 min to tell me how it went?").stdout
        self.assertIn("all lowercase", out)
        out = self.run_cc("check", stdin="Hi Sam, one thing stood out: the second site. Would you have 10 min to tell "
                                         "me why you built it first?").stdout
        self.assertIn("colon setup", out)
        out = self.run_cc("check", stdin="Hi Sam, Jordan suggested I reach out. Would you have 10 min to tell me how "
                                         "the ops team works?").stdout
        self.assertIn("opens with who sent you", out)
        out = self.run_cc("check", stdin="Hi Sam, saw the second site open. Jordan suggested I reach out. Would you "
                                         "have 10 min to tell me how the ops team works?").stdout
        self.assertNotIn("opens with who sent you", out)  # a short credit later on is fine

    def test_check_email_soft_length_and_subject(self):
        body = ("Hi Sam, saw the new line. " + "We built a thing for the club. " * 17 +
                "Would you have 10 min to tell me how it went?")
        r = self.run_cc("check", "--kind", "email", stdin=body)
        self.assertEqual(r.returncode, 0, r.stdout)  # over the soft target, under the 160-word limit
        self.assertIn("aim for 50 to 120 words", r.stdout)
        email = ("Subject: Seeking new grad opportunities at your company this coming spring\n"
                 "Hi Sam, saw the new line. Would you have 10 min to tell me how you staffed it?")
        out = self.run_cc("check", "--kind", "email", stdin=email).stdout
        self.assertIn("email: 18 words", out)  # the subject line is not counted in the body
        self.assertIn("subject is 10 words", out)
        self.assertIn("subject is about you ('seeking')", out)
        out = self.run_cc("check", "--kind", "email", stdin="Subject: Your second site\n" + email.split("\n")[1]).stdout
        self.assertEqual(out.strip().splitlines()[-1], "ok", out)

    def test_check_burned_phrases_from_config(self):
        cfg = self.premium_cfg({"burned_phrases = []": 'burned_phrases = ["the hard way and the fast way"]'})
        out = self.run_cc("check", stdin="Hi Sam, testing first is the hard way and the fast way. Would you have 10 "
                                         "min to tell me why you chose it?", config=cfg).stdout
        self.assertIn("burned phrase 'the hard way and the fast way'", out)
        out = self.run_cc("check", stdin="Hi Sam, testing first is the hard way and the fast way. Would you have 10 "
                                         "min to tell me why you chose it?").stdout
        self.assertNotIn("burned phrase", out)

    BATCH = """=== Jordan Rivera, Acme Robotics
Subject: Quick question
Hi Jordan,
I saw that Acme Robotics just opened a second test site. I ran sponsorships for my school robotics club for two years.
Would you have 10 min to tell me how Acme Robotics hires new grads?
=== Sam Lee, Globex Power
Subject: Quick question
Hi Sam,
I saw that Globex just opened a new battery line. I ran sponsorships for my school robotics club for two years.
Would you have 10 min to tell me how Globex hires new grads?
=== Riley Chen, Initech Freight
Subject: Your Chicago depot
Hey Riley,
Saw Initech moved freight scheduling in house last month.
I built the scheduling sheet my club still uses for build weekends. I'm a State CS senior looking at logistics ops.
Would you have 10 min to tell me what broke first when you switched?
"""

    def test_check_batch_flags_shared_skeleton(self):
        path = os.path.join(self.tmp.name, "wave.md")
        open(path, "w").write(self.BATCH)
        r = self.run_cc("check", "--batch", path, "--kind", "email")
        self.assertEqual(r.returncode, 1, r.stdout)
        out = r.stdout
        self.assertIn("## 1. Jordan Rivera, Acme Robotics", out)
        across = out[out.index("## Across the batch"):]
        self.assertIn("ERROR same ask in drafts 1 (Jordan Rivera, Acme Robotics), 2 (Sam Lee, Globex Power)", across)
        self.assertIn("open with the same words 'i saw that'", across)
        self.assertIn("same subject line", across)
        self.assertIn("STYLE drafts 1 (Jordan Rivera, Acme Robotics), 2 (Sam Lee, Globex Power) share the phrase 'i saw "
                      "that <name> just opened a'", across)
        # a proof line may repeat word for word (each recipient sees only theirs): not flagged
        self.assertNotIn("i ran sponsorships", across)
        self.assertNotIn("Riley", across)
        self.assertIn("Batch: 1 errors, 0 must-fix warnings, 3 style notes.", out)

    def test_check_batch_folder_clean_and_same_first_sentence(self):
        d = os.path.join(self.tmp.name, "drafts")
        os.makedirs(d)
        open(os.path.join(d, "a jordan.md"), "w").write(
            "---\nto: Jordan\n---\nHi Jordan, why test in the field before the plant is done? Most teams wait. "
            "Would you have 10 min to tell me what you learned first?")
        open(os.path.join(d, "b sam.txt"), "w").write(
            "Hi Sam, I'm writing because your battery line runs without a second shift. I ran our club's build "
            "schedule. Would you have 10 min to tell me how you plan the week?")
        open(os.path.join(d, "notes.pdf"), "w").write("ignored")
        r = self.run_cc("check", "--batch", d)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("## 1. a jordan", r.stdout)
        self.assertIn("## 2. b sam", r.stdout)
        self.assertIn("ok: no shared opening, ask, subject or phrase.", r.stdout)
        open(os.path.join(d, "c riley.md"), "w").write(
            "Hi Riley, why test in the field before the plant is done? Your crew \u2014 small. "
            "Would you have 10 min to tell me who runs the schedule?")
        r = self.run_cc("check", "--batch", d)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR same first sentence in drafts 1 (a jordan), 3 (c riley)", r.stdout)
        self.assertIn("ERROR contains an em dash", r.stdout)
        self.assertIn("1 with errors", r.stdout)

    def test_check_batch_masks_names_and_refuses_bad_input(self):
        cc = load_cc()
        self.assertEqual(cc.masked_tokens("Saw Acme Robotics raised"), ["saw", "_", "raised"])
        self.assertEqual(cc.masked_tokens("I'm at State, I think"), ["i'm", "at", "_", "i", "think"])
        path = os.path.join(self.tmp.name, "two.md")
        open(path, "w").write("Hi Jo, saw the plant. Would you have 10 min to tell me how Acme hires?\n===\n"
                              "Hi Al, saw the depot open. Would you have 10 min to tell me how Globex Power hires?\n")
        out = self.run_cc("check", "--batch", path).stdout
        self.assertIn("same ask in drafts 1 (draft 1), 2 (draft 2)", out)
        self.assertEqual(self.run_cc("check", "--batch", path, "--file", path).returncode, 2)
        self.assertEqual(self.run_cc("check", "--batch", os.path.join(self.tmp.name, "nope")).returncode, 2)

    def test_human_touches(self):
        """writing-rules.md, "Human touches": STYLE lines for a hyphenated compound on first use, a capitalized month,
        no lowercase sentence or more than one (or on the hook or the ask), and a funding-round opener. Outreach only."""
        cc = load_cc()
        cc.configure(cc.load_config(type("A", (), {"config": self.cfg})()))

        def style(text, kind="message"):
            errors, warns, _ = cc.lint_text(text, kind, [], allow=("12", "90"))
            return [w for w in warns if cc.is_style(w)]

        def hits(text, part, kind="message"):
            return [w for w in style(text, kind) if part in w]

        ok = "Hi Mira, saw Larkspan open sourced its SDK last month. i'm a State senior. Would you have 10 min to tell me why?"
        self.assertEqual(style(ok, "note"), [])
        # hyphens: first use flagged, a second use after a plain one passes, names and single letters pass
        self.assertTrue(hits(ok.replace("open sourced", "open-sourced"), "hyphen in 'open-sourced'"))
        twice = ("Subject: Ready mix dispatch\n\nHi Tobias,\n\nI didn't know ready-mix sets in about 90 minutes. "
                 "i'm a State senior. Would you have 10 min to tell me why you started with ready mix?")
        self.assertEqual(hits(twice, "hyphen", "email"), [])
        self.assertTrue(hits(twice.replace("Ready mix dispatch", "Dispatch"), "hyphen in 'ready-mix'", "email"))
        for fine in ("Mercedes-Benz", "e-commerce", "X-ray", "Wi-Fi", "ann-lee@acme.com", "https://acme.com/a-b"):
            self.assertEqual(hits(ok.replace("its SDK", f"its SDK for {fine}"), "hyphen"), [], fine)
        # months: lowercase, never at a sentence start or "May I"
        self.assertTrue(hits(ok.replace("last month", "in October"), "capitalized month ('October')"))
        self.assertTrue(hits(ok.replace("i'm a State senior", "i'm graduating in May"), "capitalized month ('May')"))
        self.assertEqual(hits(ok.replace("last month", "in october"), "month"), [])
        self.assertEqual(hits("Hi Ann, saw the launch. October was busy for you. i'm a senior. May I ask how it went?",
                              "month"), [])
        # one lowercase sentence: none, two, on the ask, on the hook; a one-sentence bump and all-lowercase pass
        self.assertTrue(hits(ok.replace("i'm", "I'm"), "no sentence starts lowercase"))
        self.assertTrue(hits(ok.replace("Would", "would"), "2 sentences start lowercase"))
        self.assertTrue(hits(ok.replace("i'm", "I'm").replace("Would", "would"), "lowercase sentence is the ask"))
        hook = "Hi Ann,\n\nsaw the launch last month.\n\nI closed 12 sponsors.\n\nWould you have 10 min to tell me why?"
        self.assertTrue(hits(hook, "lowercase sentence is the hook", "email"))
        self.assertEqual(hits("Hi Jordan, one more thing. Who decides what gets tested first?", "lowercase"), [])
        self.assertEqual(hits(ok.lower(), "lowercase sentence"), [])  # all lowercase has its own line
        # a funding round is the reason to write, not the hook
        cold = "Hi Tobias,\n\n{}\n\ni'm a State senior.\n\nWould you have 10 min to tell me why ready mix?"
        for opener in ("Cobbleworks closed a Series A in october.", "Saw Acme raised its seed round.",
                       "Acme announced a $40M round.", "Congrats on the $42M round.", "Congrats on the round.",
                       "Congrats on the new funding."):
            self.assertTrue(hits(cold.format(opener), "funding round", "email"), opener)
        self.assertEqual(hits(cold.format("I didn't know ready mix sets in about 90 minutes. I raised $12 once."),
                              "funding round", "email"), [])
        self.assertEqual(hits(cold.format("Saw the first round of field tests went well."), "funding round", "email"), [])
        # answers and essays keep normal grammar: none of these apply
        errors, warns, _ = cc.lint_text("I joined in October and built an open-source tool. It worked.", "answer", [])
        self.assertEqual([w for w in warns if "hyphen" in w or "month" in w or "lowercase" in w], [])

    def test_dec7_final_review_fixes(self):
        """The 12/7 final review: correcting a call date keeps the user's check-in; the nudge on the date set for
        them is the nudge; scheduling times are not claims; the modal 'may' is not a month; and the human-touch
        checks leave names, ordinary phrases, digits, abbreviations and short emails alone."""
        self.company()
        self.person("Call Fix")
        self.run_cc("mark", "--person", "Call Fix", "--outreach", "meeting", "--date", "2026-11-25", today="2026-11-25")
        self.run_cc("mark", "--person", "Call Fix", "--event", "interview", "--date", "2026-12-01", today="2026-12-01")
        self.run_cc("mark", "--person", "Call Fix", "--next-touch", "2026-12-15", today="2026-12-01")
        self.run_cc("mark", "--person", "Call Fix", "--event", "interview", "--date", "2026-12-02", today="2026-12-02")
        note = open(self.ppath("Call Fix")).read()
        self.assertIn("next_touch: 2026-12-15", note)
        self.assertIn("met_on: 2026-12-02", note)
        self.assertNotIn("no thank-you logged", note)
        self.person("Waited")
        self.run_cc("mark", "--person", "Waited", "--outreach", "sent", "--date", "2026-11-25", today="2026-11-25")
        self.run_cc("mark", "--person", "Waited", "--replied-via", "email", "--date", "2026-12-02", today="2026-12-02")
        self.run_cc("mark", "--person", "Waited", "--next-touch", "2026-12-14", today="2026-12-02")
        self.run_cc("mark", "--person", "Waited", "--email", "sent", "--date", "2026-12-14", today="2026-12-14")
        loop = self.run_cc("loop", today="2026-12-15").stdout
        self.assertRegex(loop, r"\| Waited \|[^\n]*nudged 2026-12-14[^\n]*\| 2027-01-04")

        cc = load_cc()
        cc.configure(cc.load_config(type("A", (), {"config": self.cfg})()))

        def warns(text, kind="message"):
            return cc.lint_text(text, kind, [])[1]

        for fine in ("Hi Ann, thanks! Could we do Thursday at 2 instead?", "Hi Ann, could we talk at 2 Thursday?",
                     "Hi Ann, does Friday at 10 in the morning work?", "Hi Ann, would 10 to 15 min work?",
                     "Hi Ann, would you have 10 min in 2 weeks to tell me how it went?"):
            self.assertEqual([w for w in warns(fine) if "Fact Sheet" in w], [], fine)
        for claim in ("Hi Ann, we closed at 12 million. Would you have 10 min to tell me why?",
                      "Hi Ann, I spoke at 2 national events. Would you have 10 min to tell me why?",
                      "Hi Ann, our 12 may look small but they renewed. Would you have 10 min to tell me why?"):
            self.assertTrue([w for w in warns(claim) if "Fact Sheet" in w], claim)

        def style(text, kind="message"):
            return [w for w in warns(text, kind) if cc.is_style(w)]

        self.assertEqual(style("Hi April, saw the Dayton plant opened last month. i'm a State senior. Would you have 10 min "
                               "to tell me how you picked it?"), [])
        self.assertEqual(style("Hi Ann, saw April Chen joined last month. i'm a State senior. Would you have 10 min to "
                               "tell me how?"), [])
        self.assertEqual(style("Hi Mira, your post raised a question I keep thinking about. i'm a State senior. Would you "
                               "have 10 min to tell me how you picked the site?"), [])
        self.assertEqual(style("Hi Ann, saw the first U.S. plant opened. i'm a State senior. 31 sponsors said yes to "
                               "me. Would you have 10 min to tell me how you picked it?"), [])
        self.assertEqual(style("Hi Mira,\n\nSaw the Dayton site opened last month. Would you have 10 min to tell me how "
                               "you picked it?\n\nThanks,\nKai", "email"), [])
        hy = [w for w in style("Hi Ann, saw the AI-first co-founder post at acme-robotics.com. i'm a senior. Would "
                               "you have 10 min to tell me why?") if "hyphen" in w]
        self.assertTrue(any("'AI first'" in w for w in hy), hy)
        self.assertTrue(any("'cofounder'" in w for w in hy), hy)
        self.assertFalse(any("robotics" in w for w in hy), hy)

    def test_doc_examples_follow_the_writing_rules(self):
        """Every example draft the docs show as good (a > blockquote with no placeholders) passes check as its own
        kind with no errors and no voice warnings, and each file shows at least its known number of examples."""
        cc = load_cc()
        cc.configure(cc.load_config(type("A", (), {"config": self.cfg})()))
        skill = os.path.dirname(HERE)
        minimum = {"references/openers.md": 5, "references/writing-rules.md": 0,
                   "references/cold-email-diagnosis.md": 2, "references/apply-loop.md": 0,
                   "templates/Person note.md": 2, "templates/Apply Loop Batch.md": 0}
        voice = ("old template frame", "verdict", "weak ask", "hedge", "commas in one sentence", "-word sentence",
                 "colon setup", "all lowercase", "stock phrase", "opens with who sent you", "subject is",
                 "does not end on a question", "no-name greeting", "link in a first", "attachment mention",
                 "hyphen in", "capitalized month", "sentence starts lowercase", "sentences start lowercase",
                 "the lowercase sentence is", "opens on their funding round")
        for rel, least in minimum.items():
            checked, quote, before = 0, [], ""
            for line in open(os.path.join(skill, rel), encoding="utf-8").read().splitlines() + [""]:
                if line.startswith(">"):
                    quote.append(re.sub(r"^> ?", "", line))
                    continue
                raw = "\n".join(quote).strip()
                quote = []
                if not raw:
                    if line.strip():
                        before = line
                    continue
                label = re.match(r"^\*\*([^*]+)\*\*[^:\n]*:\s*", raw)
                text = raw[label.end():] if label else raw
                if re.search(r"[{<\[]", text) or text.startswith("[!"):
                    continue
                hint = (label.group(1) if label else before).lower()
                kind = ("note" if "note" in hint and "email" not in hint else "message" if "message" in hint
                        else "email" if "email" in hint or text.lower().startswith("subject:") else "message")
                errors, warns, _ = cc.lint_text(text, kind, [])
                self.assertEqual(errors, [], f"{rel} ({kind}): {text[:60]}")
                self.assertEqual([w for w in warns if any(v in w for v in voice)], [], f"{rel} ({kind}): {text[:60]}")
                checked += 1
                if line.strip():
                    before = line
            self.assertGreaterEqual(checked, least, rel)

    # brief, stale, reach (ported Dec 2026)
    def test_due_folds_stale_but_keeps_replies_and_live_loops(self):
        self.company()
        self.company(name="Live Co")
        self.run_cc("mark", "--company", "Live Co", "--status", "interviewing", "--next-date", "2026-11-01",
                    "--next-action", "Thank-you note")
        self.person("Cold Person", "Other Co")  # not Acme: a colleague's reply would hold them
        self.person("Warm Person")
        self.run_cc("mark", "--person", "Cold Person", "--outreach", "sent", "--date", "2026-10-20")
        self.run_cc("mark", "--person", "Warm Person", "--outreach", "replied", "--next-touch", "2026-10-30",
                    "--date", "2026-10-25")
        out = self.run_cc("due", today="2026-11-20").stdout
        self.assertIn("Warm Person", out)
        self.assertIn("Live Co", out)
        self.assertNotIn("Cold Person", out)
        self.assertIn("stale: 1 items", out)
        self.assertIn("Cold Person", self.run_cc("due", "--all", today="2026-11-20").stdout)

    def test_due_skips_application_items_once_interviewing(self):
        self.run_cc("applied", "--company", "Nova Space", "--role", "Analyst", "--date", "2026-11-05")
        self.assertIn("Nova Space", self.run_cc("due", today="2026-11-10").stdout)
        self.run_cc("mark", "--company", "Nova Space", "--status", "interviewing")
        self.assertNotIn("applied with no named human", self.run_cc("due", today="2026-11-10").stdout)

    def test_brief_sections_and_ranking(self):
        self.company(name="Live Co")
        self.run_cc("mark", "--company", "Live Co", "--status", "interviewing", "--next-date", "2026-11-19",
                    "--next-action", "Prep round 2")
        self.person("Warm Person")
        self.run_cc("mark", "--person", "Warm Person", "--outreach", "replied", "--next-touch", "2026-11-18",
                    "--date", "2026-11-11")
        r = self.run_cc("brief", today="2026-11-20")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        for h in ("# Brief, 2026-11-20 (phase: relationship)", "## Live loops", "## Replied: keep warm",
                  "## Do next", "## Pipeline"):
            self.assertIn(h, out)
        self.assertIn("Live Co (interviewing): Prep round 2 | 2026-11-19", out)
        do_next = out[out.index("## Do next"):]
        self.assertLess(do_next.index("Live Co"), do_next.index("Warm Person"))
        self.assertIn("interviewing 1 | Illinois 100% of active", out)

    def test_stale_marks_dormant_only_with_apply(self):
        self.company()
        for name in ("Old Contact", "Fresh Contact", "Waiting Contact"):
            self.person(name, "Nowhere Inc")
        self.person("Held Contact", "Acme Robotics")
        for name, day in (("Old Contact", "2026-10-31"), ("Fresh Contact", "2026-11-25"),
                          ("Held Contact", "2026-10-31"), ("Waiting Contact", "2026-10-31")):
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", day)
        self.run_cc("mark", "--person", "Waiting Contact", "--next-touch", "2026-12-07")  # they said "next week"
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "interviewing")
        dry = self.run_cc("stale", today="2026-11-30")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("1 people would mark dormant", dry.stdout)
        self.assertIn("Old Contact | Nowhere Inc | last touch 2026-10-31", dry.stdout)
        for name in ("Fresh Contact", "Held Contact", "Waiting Contact"):
            self.assertNotIn(name, dry.stdout)
        self.assertIn("outreach: sent", open(self.ppath("Old Contact")).read())
        self.run_cc("stale", "--apply", today="2026-11-30")
        text = open(self.ppath("Old Contact")).read()
        self.assertIn("outreach: dormant", text)
        self.assertIn("dormant_on: 2026-11-30", text)
        self.assertIn("outreach: sent", open(self.ppath("Held Contact")).read())
        self.assertEqual(self.run_cc("lint").returncode, 0)

    def test_reach_fills_email_and_degree(self):
        self.company()
        self.person("Pat Lee")
        self.person("Ana Ruiz")
        self.person("Sam Stone", "Other Co")
        data = os.path.join(self.v, "Career/Job Search/Data")
        open(os.path.join(data, "reach.tsv"), "w").write(
            "name\temail\tlinkedin_degree\tsource\nPat Lee\tpat@acme.example\tpending\tPat's email signature\n")
        open(os.path.join(data, "Connections.csv"), "w").write(
            "Notes:\n\nFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
            "Ana,Ruiz,https://www.linkedin.com/in/example-ana,,Acme Robotics,Ops,01 Jan 2026\n"
            "Sam,Stone,https://www.linkedin.com/in/example-sam,,Unrelated Inc,Ops,01 Jan 2026\n")
        dry = self.run_cc("reach")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("would update (dry run", dry.stdout)
        self.assertNotIn("Sam Stone", dry.stdout)  # same name, different company: not a connection
        self.assertNotIn("email:", open(self.ppath("Pat Lee")).read())
        self.run_cc("reach", "--apply")
        pat = open(self.ppath("Pat Lee")).read()
        self.assertIn('email: "pat@acme.example"', pat)
        self.assertIn("email_source: \"reach.tsv: Pat's email signature\"", pat)
        self.assertIn("linkedin_degree: pending", pat)
        self.assertIn("linkedin_degree: 1st", open(self.ppath("Ana Ruiz")).read())
        open(os.path.join(data, "reach.tsv"), "w").write(
            "name\temail\tlinkedin_degree\tsource\nPat Lee\tother@acme.example\t\tlater thread\n")
        again = self.run_cc("reach", "--apply").stdout
        self.assertIn("conflict, left alone", again)
        self.assertIn('email: "pat@acme.example"', open(self.ppath("Pat Lee")).read())

    def test_reach_refuses_unsourced_email_and_bad_degree(self):
        data = os.path.join(self.v, "Career/Job Search/Data")
        open(os.path.join(data, "reach.tsv"), "w").write("name\temail\tlinkedin_degree\tsource\n"
                                                         "Pat Lee\tpat@acme.example\t\t\n")
        r = self.run_cc("reach")
        self.assertEqual(r.returncode, 2)
        self.assertIn("never a guessed address", r.stderr)
        open(os.path.join(data, "reach.tsv"), "w").write("name\temail\tlinkedin_degree\tsource\n"
                                                         "Pat Lee\t\t2nd\tprofile\n")
        self.assertEqual(self.run_cc("reach").returncode, 2)

    def test_mark_variant_and_metrics_by_variant(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        self.person()
        self.person("Sam Kim")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "email", "--variant",
                    "question-open", "--date", "2026-11-10")
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--channel", "email", "--variant",
                    "fact-open", "--date", "2026-11-10")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "replied", "--replied-via", "email",
                    "--date", "2026-11-12")
        self.assertIn("variant: question-open", open(self.ppath()).read())
        out = self.run_cc("metrics", today="2026-11-14").stdout
        self.assertIn("## By variant (change one thing at a time)", out)
        self.assertIn("| question-open | 1 | 1/1 (100%) |", out)
        self.assertIn("| fact-open | 1 | 0/1 (0%) |", out)
        r = self.run_cc("mark", "--variant", "x", "--company", "Acme Robotics", "--status", "talking")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--person", r.stderr)


    # ---------------------------------------------------------------- review fixes (Dec 2026, round 2)
    ODD_FM = ("---\n"
              "created: 2026-09-01\n"
              "updated: 2026-10-01\n"
              "tags:\n"
              "  - career/research\n"
              "  - type/reference\n"
              "company: \"[[Nowhere Inc]]\"\n"
              "title: Ops Lead # work\n"
              "next step: call after the demo\n"
              "Date Met: 2026-09-01\n"
              "summary: |\n"
              "  Met at the fair.\n"
              "  Wants a follow-up in spring.\n"
              "links: [\"[[Acme Robotics]]\", \"[[Globex Power]]\"]\n"
              "meta:\n"
              "  owner: me\n"
              "  rank: 2\n"
              "# work contacts below\n"
              "outreach: sent\n"
              "last_contact: 2026-10-01\n"
              "sent_on: 2026-10-01\n"
              "---\n")
    ODD_BODY = "# Odd Contact\n\nMet at the fair. Liked the café idea.\n\n## Notes\nmine: keep: this\n"

    def sub_file(self, path, old, new):
        text = open(path, encoding="utf-8").read()
        self.assertIn(old, text, path)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new, 1))

    def hand_note(self, name, text, raw=None):
        path = self.ppath(name)
        with open(path, "wb") as f:
            f.write(raw if raw is not None else text.encode("utf-8"))
        return path

    def reach_tsv(self, rows, header="name\temail\tlinkedin_degree\tsource\n", raw=None):
        path = os.path.join(self.v, "Career/Job Search/Data/reach.tsv")
        with open(path, "wb") as f:
            f.write(raw if raw is not None else (header + rows).encode("utf-8"))
        return path

    def assert_only_lines_changed(self, before, after, removed, added):
        """Every line of `before` except `removed` is still there, in order, and the only new lines are `added`."""
        b, a = before.splitlines(keepends=True), after.splitlines(keepends=True)
        self.assertEqual([l for l in b if l.rstrip("\r\n") not in removed],
                         [l for l in a if l.rstrip("\r\n") not in added], after)
        self.assertEqual(sorted(l.rstrip("\r\n") for l in a if l not in b), sorted(added), after)

    def test_bulk_writers_edit_only_their_own_lines(self):
        path = self.hand_note("Odd Contact", self.ODD_FM + self.ODD_BODY)
        crlf = self.hand_note("Crlf Contact", (self.ODD_FM + self.ODD_BODY).replace("\n", "\r\n"))
        before, before_crlf = open(path, "rb").read().decode(), open(crlf, "rb").read().decode()
        r = self.run_cc("stale", "--apply", today="2026-11-30")
        self.assertEqual(r.returncode, 0, r.stderr)
        after = open(path, "rb").read().decode()
        self.assert_only_lines_changed(before, after, {"updated: 2026-10-01", "outreach: sent"},
                                       {"updated: 2026-11-30", "outreach: dormant", "dormant_on: 2026-11-30"})
        self.assertTrue(after.endswith(self.ODD_BODY))
        after_crlf = open(crlf, "rb").read().decode()
        self.assertNotIn("\n", after_crlf.replace("\r\n", ""))  # every line still ends in CRLF
        self.assertIn("outreach: dormant\r\n", after_crlf)
        self.reach_tsv("Odd Contact\todd@nowhere.example\t1st\tthread 2026-11-20\n")
        r = self.run_cc("reach", "--apply", today="2026-12-01")
        self.assertEqual(r.returncode, 0, r.stderr)
        again = open(path, "rb").read().decode()
        self.assert_only_lines_changed(after, again, {"updated: 2026-11-30"}, {
            "updated: 2026-12-01", 'email: "odd@nowhere.example"', 'email_source: "reach.tsv: thread 2026-11-20"',
            "linkedin_degree: 1st", 'degree_source: "reach.tsv: thread 2026-11-20"'})
        leftovers = [f for d, _, fs in os.walk(self.v) for f in fs if f.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_mark_edits_only_its_own_lines(self):
        path = self.hand_note("Odd Contact", self.ODD_FM + self.ODD_BODY)
        before = open(path, "rb").read().decode()
        r = self.run_cc("mark", "--person", "Odd Contact", "--replied-via", "email", "--date", "2026-12-02",
                        today="2026-12-02")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_only_lines_changed(before, open(path, "rb").read().decode(),
                                       {"updated: 2026-10-01", "outreach: sent", "last_contact: 2026-10-01"},
                                       {"updated: 2026-12-02", "outreach: replied", "last_contact: 2026-12-02",
                                        "replied_via: email", "replied_on: 2026-12-02", "next_touch: 2026-12-09",
                                        "next_touch_by: cadence", "last_reply_on: 2026-12-02"})

    def test_frontmatter_editor_unit(self):
        cc = load_cc()
        text = "---\na: 1\nlist:\n  - x\n---\nbody: here\n"
        self.assertEqual(cc.edit_frontmatter(text, {"a": 2, "b": "c"}), "---\na: 2\nlist:\n  - x\nb: c\n---\nbody: here\n")
        self.assertEqual(cc.edit_frontmatter(text, remove=["a"]), "---\nlist:\n  - x\n---\nbody: here\n")
        self.assertIsNone(cc.edit_frontmatter(text, {"list": "y"}))       # a list where one value goes
        self.assertIsNone(cc.edit_frontmatter(text, {"a": ["y"]}))        # never write a list this way
        self.assertIsNone(cc.edit_frontmatter("no frontmatter\n", {"a": 1}))
        self.assertEqual(cc.edit_frontmatter("hi\n", {"a": 1}, create=True), "---\na: 1\n---\nhi\n")
        self.assertEqual(cc.edit_frontmatter("\ufeff---\r\na: 1\r\n---\r\nx", {"a": 2}), "\ufeff---\r\na: 2\r\n---\r\nx")

    def test_bulk_writers_skip_unsafe_notes(self):
        latin = self.hand_note("Latin Contact", "", raw=(self.ODD_FM + "# Latin Contact\n\ncaf").encode() + b"\xe9\n")
        dup = self.hand_note("Dup Contact", self.ODD_FM.replace("outreach: sent\n", "outreach: sent\noutreach: sent\n")
                             + "# Dup\n")
        block = self.hand_note("Block Contact", self.ODD_FM.replace("updated: 2026-10-01\n",
                                                                    "updated:\n  - 2026-10-01\n") + "# Block\n")
        snap = {p: open(p, "rb").read() for p in (latin, dup, block)}
        r = self.run_cc("stale", "--apply", today="2026-11-30")
        self.assertEqual(r.returncode, 1, r.stderr)
        for p, data in snap.items():
            self.assertEqual(open(p, "rb").read(), data, p)
            self.assertIn(f"WARN  skipped {os.path.relpath(p, self.v)}", r.stdout)

    def test_rewriting_commands_refuse_non_utf8_notes(self):
        self.company()
        cp = self.cpath()
        with open(cp, "ab") as f:
            f.write(b"\nNotes from an old export: caf\xe9\n")
        snap = open(cp, "rb").read()
        for args in (("applied", "--company", "Acme Robotics", "--role", "BizOps Associate"),
                     ("mark", "--company", "Acme Robotics", "--status", "talking")):
            r = self.run_cc(*args)
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("not valid UTF-8", r.stderr)
            self.assertEqual(open(cp, "rb").read(), snap)
        self.assertEqual(self.company().returncode, 2)
        self.assertEqual(open(cp, "rb").read(), snap)

    def test_reach_never_crosses_namesakes_or_empty_keys(self):
        self.company()
        self.person("Jane Doe (Acme)", "Acme Robotics")
        self.person("Jane Doe (Globex)", "Globex Power")
        self.person("李明", "Acme Robotics")
        self.person("王伟", "Globex Power")
        self.reach_tsv("Jane Doe (Acme)\tjane@acme.example\t\tsignature\n王伟\twang@globex.example\t\tsignature\n")
        r = self.run_cc("reach", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('email: "jane@acme.example"', open(self.ppath("Jane Doe (Acme)")).read())
        self.assertNotIn("email:", open(self.ppath("Jane Doe (Globex)")).read())
        self.assertIn('email: "wang@globex.example"', open(self.ppath("王伟")).read())
        self.assertNotIn("email:", open(self.ppath("李明")).read())

    def test_reach_ambiguous_rows_and_connections_write_nothing(self):
        self.company()
        self.person("Pat Lee")
        self.person("Ana Ruiz")
        self.reach_tsv("Pat Lee\tpat@acme.example\t\tsignature\npat  lee\tother@acme.example\t\tthread\n")
        open(os.path.join(self.v, "Career/Job Search/Data/Connections.csv"), "w").write(
            "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
            "Ana,Ruiz,https://www.linkedin.com/in/example-ana-1,,Acme Robotics,Ops,01 Jan 2026\n"
            "Ana,Ruiz,https://www.linkedin.com/in/example-ana-2,,Acme Robotics,Sales,01 Feb 2026\n")
        r = self.run_cc("reach", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ambiguous", r.stdout)
        self.assertIn("Pat Lee", r.stdout)
        self.assertIn("Ana Ruiz", r.stdout)
        self.assertNotIn("email:", open(self.ppath("Pat Lee")).read())
        self.assertNotIn("linkedin_degree", open(self.ppath("Ana Ruiz")).read())

    def test_reach_profile_url_match_and_degree_never_drops(self):
        self.company()
        self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "Kim Park", "company": "Acme Robotics", "source": "https://linkedin.com/in/x",
            "linkedin": "https://www.linkedin.com/in/example-kim/"}))
        open(os.path.join(self.v, "Career/Job Search/Data/Connections.csv"), "w").write(
            "First Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
            "Kimberly,Park,https://www.linkedin.com/in/example-kim,,Other Name Inc,Ops,01 Jan 2026\n")
        self.reach_tsv("Kim Park\t\tpending\tinvite sent\nNobody Here\tnobody@x.example\t\tsite\n")
        r = self.run_cc("reach", "--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("linkedin_degree: 1st", open(self.ppath("Kim Park")).read())
        self.assertIn("no People note for 1 names in reach.tsv: Nobody Here", r.stdout)
        self.run_cc("reach", "--apply")
        self.assertIn("linkedin_degree: 1st", open(self.ppath("Kim Park")).read())

    def test_reach_input_rules(self):
        self.person("Pat Lee")
        for rows, msg in (("Pat Lee\tnot-an-email\t\tsite\n", "not an email address"),
                          ("Pat \u2014 Lee\tpat@acme.example\t\tsite\n", "line 2"),
                          ("Pat Lee\tpat@acme.example\t\tsite \u2013 thread\n", "line 2"),
                          ('Pat Lee\tpat@acme.example\t\t"two\nlines"\n', "one line")):
            self.reach_tsv(rows)
            r = self.run_cc("reach")
            self.assertEqual(r.returncode, 2, rows)
            self.assertIn(msg, r.stderr, rows)
        self.reach_tsv("", raw="﻿Name\tEmail\tLinkedIn Degree\tSource\nPat Lee\tpat@acme.example\t\tsite\n"
                       .encode("utf-8"))
        r = self.run_cc("reach")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Pat Lee: email pat@acme.example", r.stdout)
        self.reach_tsv("Pat Lee\tpat@acme.example\n", header="who\temail\n")
        r = self.run_cc("reach")
        self.assertEqual(r.returncode, 2)
        self.assertIn("name column", r.stderr)

    def test_setup_creates_header_only_reach_tsv(self):
        r = self.run_cc("setup")
        self.assertEqual(r.returncode, 0, r.stderr)
        p = os.path.join(self.v, "Career/Job Search/Data/reach.tsv")
        self.assertEqual(open(p).read(), "name\temail\tlinkedin_degree\tsource\n")

    def repo_file(self, name):
        """A file at the top of the repo clone. The installed skill has no README or .gitignore: skip there."""
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), name)
        if not os.path.exists(path):
            self.skipTest(f"{name} exists only in the repo clone")
        return open(path, encoding="utf-8").read()

    def test_gitignore_blocks_personal_data_files(self):
        gi = self.repo_file(".gitignore").splitlines()
        for name in ("config.toml", "Connections.csv", "messaged.tsv", "reach.tsv", "Company Follows.csv"):
            self.assertIn(name, gi)

    def test_reply_after_dormant_comes_back(self):
        self.person("Gone Quiet", "Nowhere Inc")
        self.run_cc("mark", "--person", "Gone Quiet", "--outreach", "sent", "--date", "2026-10-01")
        self.run_cc("stale", "--apply", today="2026-11-30")
        self.assertIn("outreach: dormant", open(self.ppath("Gone Quiet")).read())
        r = self.run_cc("mark", "--person", "Gone Quiet", "--replied-via", "email", "--date", "2026-12-02",
                        today="2026-12-02")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = open(self.ppath("Gone Quiet")).read()
        self.assertIn("outreach: replied", text)
        self.assertIn("last_contact: 2026-12-02", text)
        self.assertNotIn("dormant_on:", text)
        self.assertIn("dormant_on 2026-11-30", text)
        out = self.run_cc("brief", today="2026-12-03").stdout
        self.assertIn("Gone Quiet", out[out.index("## Replied"):out.index("## Do next")])

    def test_replied_on_counts_as_a_reply_everywhere(self):
        self.person("Quiet Reply", "Nowhere Inc")
        self.run_cc("mark", "--person", "Quiet Reply", "--outreach", "sent", "--date", "2026-10-01")
        p = self.ppath("Quiet Reply")
        self.sub_file(p, "outreach: sent", "outreach: sent\nreplied_on: 2026-10-05")
        out = self.run_cc("brief", today="2026-11-30").stdout
        self.assertIn("Quiet Reply", out[out.index("## Replied"):out.index("## Do next")])
        self.assertNotIn("Quiet Reply", self.run_cc("stale", today="2026-11-30").stdout)

    def test_subject_line_is_still_fact_checked(self):
        r = self.run_cc("check", "--kind", "email", stdin="Subject: Led a 60 person team\nHi Sam, saw the plant. "
                                                          "Would you have 10 min to tell me how it runs?")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("Team size", r.stdout)
        out = self.run_cc("check", "--kind", "email", stdin="Subject: I hope this finds you well\nHi Sam, saw the "
                                                            "plant. Would you have 10 min to tell me how it runs?").stdout
        self.assertIn("stock phrase", out)
        r = self.run_cc("check", "--kind", "email", stdin="Subject: Your plant \u2014 two sites\nHi Sam, saw the plant. "
                                                          "Would you have 10 min to tell me how it runs?")
        self.assertEqual(r.returncode, 1)
        out = self.run_cc("check", "--kind", "email", stdin="**Subject:** Your second site\nHi Sam, saw the plant. "
                                                            "Would you have 10 min to tell me how it runs?").stdout
        self.assertIn("email: 16 words", out)
        self.assertNotIn("colon setup", out)

    def test_email_first_touch_is_not_asked_for_again(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "email", "--date", "2026-11-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        text = open(self.ppath()).read()
        self.assertIn("email_on: 2026-11-01", text)
        self.assertIn("next_touch: 2026-11-16", text)
        self.assertNotIn("EMAIL DUE", self.run_cc("loop", today="2026-11-10").stdout)
        self.assertNotIn("EMAIL DUE", self.run_cc("due", "--days", "7", today="2026-11-10").stdout)

    def test_stale_backfills_sent_on_and_validates_flags(self):
        self.person("No Sent On", "Nowhere Inc")
        self.run_cc("mark", "--person", "No Sent On", "--outreach", "sent", "--date", "2026-10-01")
        p = self.ppath("No Sent On")
        self.sub_file(p, "sent_on: 2026-10-01\n", "")
        self.run_cc("stale", "--apply", today="2026-11-30")
        self.assertIn("sent_on: 2026-10-01", open(p).read())
        self.assertEqual(self.run_cc("stale", "--days", "0").returncode, 2)
        self.assertEqual(self.run_cc("brief", "--limit", "0").returncode, 2)

    def test_stale_holds(self):
        self.company(name="Focus Co", focus=True)
        p = self.cpath("Focus Co")
        self.sub_file(p, "---\n", "---\nfocus: true\n")
        self.company(name="Live Co")
        self.run_cc("mark", "--company", "Live Co", "--status", "interviewing")
        for name, co in (("Focus Person", "Focus Co"), ("Linked Person", "Live Co"), ("Due Today", "Nowhere Inc"),
                         ("Recent Person", "Nowhere Inc"), ("Undated Person", "Nowhere Inc"),
                         ("Cold Person", "Nowhere Inc")):
            self.person(name, co)
        for name in ("Focus Person", "Linked Person", "Due Today", "Cold Person"):
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-10-01")
        self.run_cc("mark", "--person", "Recent Person", "--outreach", "sent", "--date", "2026-11-25")
        self.run_cc("mark", "--person", "Due Today", "--next-touch", "2026-11-30")
        lp = self.ppath("Linked Person")
        self.sub_file(lp, 'company: "[[Live Co]]"', 'company: "[[Companies/Live Co Inc]]"')
        up = self.ppath("Undated Person")
        self.sub_file(up, "outreach: not-contacted", "outreach: sent")
        out = self.run_cc("stale", today="2026-11-30").stdout
        self.assertIn("1 people would mark dormant", out)
        self.assertIn("Cold Person", out)
        for held in ("Focus Person", "Linked Person", "Due Today", "Recent Person", "Undated Person"):
            self.assertNotIn(held, out)
        brief = self.run_cc("brief", today="2026-11-30").stdout
        self.assertIn("Focus Co", brief[brief.index("## Live loops"):brief.index("## Replied")])

    def test_due_never_folds_loop_or_application_items(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        out = self.run_cc("due", today="2026-11-25").stdout
        self.assertIn("EMAIL DUE", out)
        self.assertIn("| application | Acme Robotics | BizOps Associate (applied 2026-11-01): no response", out)
        self.assertNotIn("stale:", out)
        self.assertIn("| person | Pat Lee", out)  # held by stale (applied company), so never folded away

    def test_loop_items_skip_interviewing_companies(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "interviewing")
        self.assertNotIn("EMAIL DUE", self.run_cc("due", today="2026-11-10").stdout)

    def test_variant_belongs_to_the_first_touch_of_a_round(self):
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--variant", "a", "--date", "2026-11-01")
        r = self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--variant", "b", "--date", "2026-11-04")
        self.assertIn("variant: a", open(self.ppath()).read())
        self.assertIn("kept", r.stdout)
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "replied", "--date", "2026-11-05")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-12-01")
        text = open(self.ppath()).read()
        self.assertNotIn("variant: a", text)
        self.assertIn("variant a", text)  # kept in earlier_rounds

    def test_lint_regressions_and_gaps(self):
        def out(text, kind="message"):
            return self.run_cc("check", "--kind", kind, stdin=text).stdout
        for word in ("delves", "synergies", "rockstars", "game-changers", "spearheaded", "passionate",
                     "came across", "My name is", "I am confident", "valuable addition", "business acumen"):
            self.assertIn("stock phrase", out(f"Hi Sam, {word} here. Would you have 10 min to tell me more?"), word)
        self.assertIn("hedge 'looks like'",
                      out("Hi Sam, what the team that runs the new plant actually looks like is great. Would you "
                          "have 10 min to tell me how it runs?"))
        self.assertIn("opens with who sent you",
                      out("Hi Sam,\nJordan suggested I reach out. Would you have 10 min to tell me how it runs?"))
        self.assertIn("no-name greeting", out("Dear Hiring Team,\nSaw the plant. Would you have 10 min to tell me?"))
        self.assertIn("no-name greeting", out("To whom it may concern, saw the plant. Would you have 10 min?"))
        for kind in ("email", "note"):
            o = out("Hi Sam, saw the plant at https://example.com/plant. My resume is attached. Would you have "
                    "10 min to tell me how it runs?", kind)
            self.assertIn("link in a first", o)
            self.assertIn("attachment", o)
        self.assertNotIn("link in a first", out("Hi Sam, saw the plant at www.example.com. Would you have 10 min?",
                                                "message"))
        o = out("Hi Sam, we cut setup from 45 to 20 minutes. Would you have 10 min to tell me how?")
        self.assertIn("'45' is not on the Fact Sheet", o)
        self.assertIn("'20' is not on the Fact Sheet", o)
        self.assertNotIn("'10' is not", o)
        r = self.run_cc("check", "--kind", "message", stdin="Hi Sam, I shipped it 6 weeks earlier. Would you have 10 "
                                                            "min to tell me how?")
        self.assertIn("'6' is not on the Fact Sheet", r.stdout)

    def test_answers_skip_outreach_rules_and_dash_message(self):
        o = self.run_cc("check", "--kind", "answer", stdin="I think the plant is great, and the team is strong, "
                                                           "and the work matters, and I want in.").stdout
        self.assertNotIn("hedge", o)
        self.assertNotIn("commas", o)
        o = self.run_cc("check", "--kind", "note", stdin="Hi Sam \u2014 quick one?").stdout
        self.assertIn("comma or a period", o)
        self.assertNotIn("colon", o)

    def test_burned_phrases_accept_one_string(self):
        cfg = self.premium_cfg({"burned_phrases = []": 'burned_phrases = "the hard way"'})
        o = self.run_cc("check", stdin="Hi Sam, testing first is the hard way. Would you have 10 min to tell me why?",
                        config=cfg).stdout
        self.assertIn("burned phrase 'the hard way'", o)
        self.assertNotIn("burned phrase 't'", o)

    def test_batch_reads_the_apply_loop_batch_note(self):
        path = os.path.join(self.tmp.name, "Apply Loop, Batch 2026-11-02.md")
        open(path, "w").write(
            "---\ncreated: 2026-11-02\ntags:\n  - career/application\n---\n# Apply Loop, Batch 2026-11-02\n\n"
            "## Roles\n| # | Company |\n|---|---|\n| 1 | Acme Robotics |\n\n## Follow-up emails (drafts)\n\n"
            "### 1. Jordan Sample, Acme Robotics\n**Subject:** Your second test site\n\nHi Jordan,\n"
            "Following up on my LinkedIn note. I applied for the BizOps role.\n"
            "Would you have 10 min to tell me what the role owns first?\n\n"
            "### 2. Sam Lee, Globex Power\n**Subject:** The Springfield line\n\nHi Sam,\n"
            "Why run one shift on the new line? I ran our club's build schedule.\n"
            "Would you have 10 min to tell me how you plan the week?\n\n"
            "## Review (before handing over)\n| # | Person | Score |\n|---|---|---|\n| 1 | Jordan | 7/7 |\n")
        r = self.run_cc("check", "--batch", path, "--kind", "email")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("2 drafts", r.stdout)
        self.assertIn("## 1. Jordan Sample, Acme Robotics", r.stdout)
        self.assertIn("## 2. Sam Lee, Globex Power", r.stdout)
        self.assertNotIn("Review", r.stdout.split("## Across the batch")[0].split("## 2.")[1])

    def test_batch_edges(self):
        empty = os.path.join(self.tmp.name, "empty.md")
        open(empty, "w").write("\n\n")
        r = self.run_cc("check", "--batch", empty)
        self.assertEqual(r.returncode, 2)
        self.assertIn("no drafts found", r.stderr)
        one = os.path.join(self.tmp.name, "one.md")
        open(one, "w").write("Hi Sam, saw the plant. Would you have 10 min to tell me how it runs?")
        r = self.run_cc("check", "--batch", one)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("one draft: nothing to compare.", r.stdout)
        glued = os.path.join(self.tmp.name, "glued.md")
        open(glued, "w").write(("Hi Sam, saw the plant open last month in the north of the state. " * 6 +
                                "Would you have 10 min to tell me how it runs?\n\n") * 2)
        r = self.run_cc("check", "--batch", glued, "--kind", "email")
        self.assertIn("one draft and it is over the email limit", r.stdout)
        many = os.path.join(self.tmp.name, "many.md")
        drafts = []
        for i in range(2):
            lines = [f"Line {j} has shared words alpha{j} beta{j} gamma{j} delta{j} epsilon{j} here." for j in range(12)]
            drafts.append(f"=== draft {i}\nHi Sam{i},\n" + "\n".join(lines) + f"\nWould you have 10 min to tell me {i}?")
        open(many, "w").write("\n".join(drafts))
        out = self.run_cc("check", "--batch", many, "--kind", "email").stdout
        self.assertEqual(out.count("share the phrase"), 10)
        self.assertIn("...and 2 more shared phrases", out)

    def test_opening_move_style(self):
        cc = load_cc()
        self.assertEqual(cc.infer_style("Hi Jo, why test before the plant is done? Would you have 10 min?"),
                         "question")
        self.assertEqual(cc.infer_style("Hi Jo, what I find interesting about X is Y. Would you have 10 min?"),
                         "old-frame")
        self.assertEqual(cc.infer_style("Hey Jo, we both came through the robotics club. Would you have 10 min?"),
                         "shared-link")
        self.assertEqual(cc.infer_style("Hi Jo, I'm writing because the line runs one shift. Would you have 10 min?"),
                         "reason")
        self.assertEqual(cc.infer_style("Hi Jo, saw the second site open. Would you have 10 min?"), "observation")
        self.assertFalse(hasattr(cc, "TAKE_RE"))

    def test_warm_folder_people_join_the_loop(self):
        self.company(name="Castor Labs")
        r = self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "Riley Mentor", "company": "Castor Labs", "source": "Work/People/Riley Mentor.md",
            "kind": "connector"}))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.run_cc("mark", "--person", "Riley Mentor", "--outreach", "sent", "--channel", "text",
                    "--date", "2026-11-01")
        self.assertIn("Riley Mentor", self.run_cc("loop", today="2026-11-10").stdout)
        self.assertIn("work/ops", open(os.path.join(self.v, "Work/People/Riley Mentor.md")).read())

    def test_docs_match_the_code(self):
        cc = load_cc()
        skill = os.path.dirname(HERE)
        loop = open(os.path.join(skill, "references/apply-loop.md")).read()
        self.assertIn(f"{cc.DORMANT_DAYS} days", loop)
        self.assertNotIn("24 days after the first touch --> dormant", loop)
        readme = self.repo_file("README.md")
        self.assertIsNone(re.search(r"^\s*cc (init|setup|doctor|check|mark|due|loop|metrics|brief|stale|reach)\b",
                                    readme, re.M))
        boards = len(open(os.path.join(skill, "data/ats.tsv")).read().strip().splitlines()) - 1
        self.assertIn(f"{boards} public job boards", readme)


    # ---------------------------------------------------------------- review fixes, round 3
    def to_crlf(self, path):
        data = open(path, "rb").read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        open(path, "wb").write(data)

    def block_counts(self, path):
        import collections
        return collections.Counter(re.findall(r"<!-- cc:([a-z]+) -->", open(path, "rb").read().decode()))

    def test_crlf_notes_keep_one_copy_of_each_block(self):
        self.company()
        cp = self.cpath()
        self.to_crlf(cp)
        for _ in range(2):
            self.assertEqual(self.company().returncode, 0)
            r = self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
            self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_cc("mark", "--company", "Acme Robotics", "--status", "talking", "--date", "2026-11-03")
        self.assertEqual(r.returncode, 0, r.stderr)
        raw = open(cp, "rb").read().decode()
        self.assertEqual(max(self.block_counts(cp).values()), 1, self.block_counts(cp))
        self.assertEqual(raw.count("| BizOps Associate |"), 1)
        self.assertNotIn("\n", raw.replace("\r\n", ""))
        self.assertIn("2026-11-03: status applied -> talking", raw)
        # the CRLF note's Applications block still reads (the company is talking, so its row is the follow-up item)
        self.assertIn("BizOps Associate (applied 2026-11-01)",
                      self.run_cc("due", "--all", "--days", "30", today="2026-11-02").stdout)
        self.person()
        pp = self.ppath()
        self.to_crlf(pp)
        self.person()
        self.assertEqual(self.block_counts(pp)["career"], 1)
        self.assertNotIn("\n", open(pp, "rb").read().decode().replace("\r\n", ""))
        riley = os.path.join(self.v, "Work/People/Riley Mentor.md")
        self.to_crlf(riley)
        for _ in range(2):
            self.run_cc("upsert-person", self.write_json("p.json", {
                "name": "Riley Mentor", "company": "Castor Labs", "source": "Work/People/Riley Mentor.md"}))
        self.assertEqual(self.block_counts(riley)["career"], 1)
        self.assertNotIn("\n", open(riley, "rb").read().decode().replace("\r\n", ""))

    def test_warm_reads_messy_tsv_headers(self):
        data = os.path.join(self.v, "Career/Job Search/Data")
        open(os.path.join(data, "Connections.csv"), "wb").write(
            "\ufeffFirst Name,Last Name,URL,Email Address,Company,Position,Connected On\n"
            "Ana,Ruiz,https://www.linkedin.com/in/example-ana,,Castor Labs,Ops Lead,01 Jan 2026\n".encode())
        open(os.path.join(data, "messaged.tsv"), "wb").write(
            "\ufeffName\tMessages\tLast\tExtra Column\nAna Ruiz\t3\t2026-11-01\tx\n".encode())
        pre = os.path.join(self.tmp.name, "prenamed.tsv")
        open(pre, "wb").write("\ufeffCompany\tName\tTitle\tSource\tWhy\tNotes\n"
                              "Castor Labs\tKim Park\tOps\thttps://example.com/kim\towns ops\tx\n".encode())
        cfg = self.premium_cfg({'prenamed_glob = ""': "prenamed_glob = " + json.dumps(pre)})
        r = self.run_cc("warm", "--company", "Castor Labs", config=cfg)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("you have messaged (3 messages, last 2026-11-01)", r.stdout)
        self.assertIn("[prenamed-cold] Kim Park", r.stdout)

    def test_reach_merges_rows_for_one_person(self):
        self.person("Pat Lee")
        self.reach_tsv("Pat Lee\t\tpending\tinvite sent\nPat Lee\tpat@acme.example\t\tsignature\n")
        r = self.run_cc("reach", "--apply")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = open(self.ppath("Pat Lee")).read()
        self.assertIn('email: "pat@acme.example"', text)
        self.assertIn('email_source: "reach.tsv: signature"', text)
        self.assertIn("linkedin_degree: pending", text)
        self.assertNotIn("ambiguous", r.stdout)

    def test_batch_heading_mode_never_drops_a_draft(self):
        path = os.path.join(self.tmp.name, "batch.md")
        open(path, "w").write("# Apply Loop, Batch\n\n### 1. Jordan Sample, Acme Robotics\n#### Email\n"
                              "Hi Jordan, saw the plant \u2014 big.\n#hiring is hard there.\n"
                              "Would you have 10 min to tell me more?\n\n## Review\n| a |\n")
        r = self.run_cc("check", "--batch", path, "--kind", "email")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("## 1. Jordan Sample, Acme Robotics", r.stdout)
        self.assertIn("ERROR contains an em dash", r.stdout)

    def test_names_match_without_accents_and_keep_other_scripts(self):
        cc = load_cc()
        self.assertEqual(cc.reach_key("Jos\u00e9  Ruiz"), cc.reach_key("Jose Ruiz"))
        self.assertEqual(cc.reach_key("Zo\u00eb"), "zoe")
        self.assertEqual(cc.reach_key("\u674e\u660e"), "\u674e\u660e")
        self.assertTrue(cc.reach_key("\u0939\u093f\u0902\u0926\u0940"))  # never emptied
        self.assertEqual(cc.norm_company("Soci\u00e9t\u00e9 G\u00e9n\u00e9rale"), cc.norm_company("Societe Generale"))
        self.person("Jos\u00e9 Ruiz")
        self.reach_tsv("Jose Ruiz\tjose@acme.example\t\tsite\n")
        self.run_cc("reach", "--apply")
        self.assertIn('email: "jose@acme.example"', open(self.ppath("Jos\u00e9 Ruiz")).read())

    def test_strict_answers_keep_time_units(self):
        r = self.run_cc("check", "--strict", "--kind", "answer", stdin="I am available 3 days a week from January.")
        self.assertEqual(r.returncode, 0, r.stdout)
        o = self.run_cc("check", stdin="Hi Sam, we shipped it 6 weeks early. Would you have 10 min to tell me how?").stdout
        self.assertIn("'6' is not on the Fact Sheet", o)

    def test_writes_follow_symlinks_and_respect_read_only_and_mode(self):
        self.person("Link Person", "Nowhere Inc")
        elsewhere = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(elsewhere)
        target = os.path.join(elsewhere, "Link Person.md")
        os.replace(self.ppath("Link Person"), target)
        os.symlink(target, self.ppath("Link Person"))
        r = self.run_cc("mark", "--person", "Link Person", "--outreach", "sent", "--date", "2026-10-01")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.islink(self.ppath("Link Person")))
        self.assertIn("outreach: sent", open(target).read())
        self.person("Mode Person", "Nowhere Inc")
        os.chmod(self.ppath("Mode Person"), 0o640)
        self.run_cc("mark", "--person", "Mode Person", "--outreach", "sent", "--date", "2026-10-01")
        self.assertEqual(os.stat(self.ppath("Mode Person")).st_mode & 0o777, 0o640)
        self.person("Locked Person", "Nowhere Inc")
        self.run_cc("mark", "--person", "Locked Person", "--outreach", "sent", "--date", "2026-10-01")
        lp = self.ppath("Locked Person")
        os.chmod(lp, 0o444)
        snap = open(lp, "rb").read()
        r = self.run_cc("mark", "--person", "Locked Person", "--outreach", "replied")
        self.assertEqual(r.returncode, 2)
        self.assertIn("read-only", r.stderr)
        r = self.run_cc("stale", "--apply", today="2026-11-30")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("WARN  skipped People/Locked Person.md: it is read-only", r.stdout)
        self.assertEqual(open(lp, "rb").read(), snap)
        os.chmod(lp, 0o644)

    def test_protected_folders_are_never_written(self):
        self.person("Kept Person", "Nowhere Inc")
        self.run_cc("mark", "--person", "Kept Person", "--outreach", "sent", "--date", "2026-10-01")
        snap = open(self.ppath("Kept Person"), "rb").read()
        cfg = self.premium_cfg({'protected = ["Journal"]': 'protected = ["Journal", "People"]'})
        r = self.run_cc("mark", "--person", "Kept Person", "--outreach", "replied", config=cfg)
        self.assertEqual(r.returncode, 2)
        self.assertIn("protected", r.stderr)
        r = self.run_cc("stale", "--apply", today="2026-11-30", config=cfg)
        self.assertEqual(r.returncode, 1)
        self.assertIn("WARN  skipped People/Kept Person.md: it is in a protected folder", r.stdout)
        self.reach_tsv("Kept Person\tkept@acme.example\t\tsite\n")
        r = self.run_cc("reach", "--apply", config=cfg)
        self.assertIn("protected folder", r.stdout)
        self.assertEqual(open(self.ppath("Kept Person"), "rb").read(), snap)
        r = self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "New Person", "company": "Acme Robotics", "source": "https://linkedin.com/in/x"}), config=cfg)
        self.assertEqual(r.returncode, 2)
        self.assertFalse(os.path.exists(self.ppath("New Person")))
        cfg2 = self.premium_cfg({'protected = ["Journal"]': 'protected = ["Journal", "Career/Job Search/Runs"]'})
        body = os.path.join(self.tmp.name, "run.md")
        open(body, "w").write("A run.")
        self.assertEqual(self.run_cc("log-run", "--mode", "scan", "--body-file", body, config=cfg2).returncode, 2)
        self.assertFalse(os.path.isdir(os.path.join(self.v, "Career/Job Search/Runs")) and
                         os.listdir(os.path.join(self.v, "Career/Job Search/Runs")))

    def test_loop_due_skips_interviewing_companies(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.assertIn("EMAIL DUE", self.run_cc("loop", "--due", "--days", "30", today="2026-11-10").stdout)
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "offer")
        self.assertNotIn("EMAIL DUE", self.run_cc("loop", "--due", "--days", "30", today="2026-11-10").stdout)
        self.assertNotIn("EMAIL DUE", self.run_cc("loop", today="2026-11-10").stdout)

    def test_readme_update_sets_up_jsk(self):
        readme = self.repo_file("README.md")
        update = readme[readme.index("### Updating an existing install"):readme.index("### Using the review step")]
        self.assertIn("alias jsk=", update)
        self.assertIn("alias cc=", update)  # tells the user to remove the old line
        self.assertIn("--email sent", update)

    def test_mark_refuses_namesakes(self):
        self.person("Jane Doe (Acme)", "Acme Robotics")
        self.person("Jane Doe (Globex)", "Globex Power")
        r = self.run_cc("mark", "--person", "Jane Doe", "--outreach", "sent")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Jane Doe (Acme)", r.stderr)
        self.assertIn("Jane Doe (Globex)", r.stderr)
        self.assertEqual(self.run_cc("mark", "--person", "Jane Doe (Acme)", "--outreach", "sent").returncode, 0)

    def test_one_line_checks_cover_unicode_line_breaks(self):
        self.company()
        r = self.run_cc("mark", "--company", "Acme Robotics", "--status", "talking", "--next-action", "call\u2028later")
        self.assertEqual(r.returncode, 2)
        self.person()
        self.reach_tsv("Pat Lee\tpat@acme.example\t\tsite\u2029thread\n")
        self.assertEqual(self.run_cc("reach").returncode, 2)

    def test_reach_and_stale_report_written_and_skipped(self):
        club = os.path.join(self.v, "Work/People/Sam Club.md")
        open(club, "w").write("# Sam Club\n\n## Career outreach\n<!-- cc:career -->\n**Company:** [[Acme Robotics]]\n"
                              "**Source:** https://example.com/sam\n<!-- /cc:career -->\n")
        self.person("Pat Lee")
        self.reach_tsv("Sam Club\tsam@acme.example\t\tsite\nPat Lee\tpat@acme.example\t\tsite\n")
        r = self.run_cc("reach", "--apply")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("WARN  skipped Work/People/Sam Club.md: it has no frontmatter", r.stdout)
        self.assertIn("wrote 1, skipped 1", r.stdout)
        self.assertIn('email: "pat@acme.example"', open(self.ppath()).read())
        # a write error midway names the notes already written
        self.person("Ann Early", "Nowhere Inc")
        open(os.path.join(self.v, "Work/People/Zed Late.md"), "w").write(
            "---\ntags:\n  - career/research\ncompany: \"[[Nowhere Inc]]\"\noutreach: sent\nlast_contact: 2026-10-01\n---\n# Z\n")
        self.run_cc("mark", "--person", "Ann Early", "--outreach", "sent", "--date", "2026-10-01")
        os.chmod(os.path.join(self.v, "Work/People"), 0o555)
        try:
            r = self.run_cc("stale", "--apply", today="2026-11-30")
        finally:
            os.chmod(os.path.join(self.v, "Work/People"), 0o755)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already written: People/Ann Early.md", r.stdout + r.stderr)

    def test_people_dirs_dedupe_by_real_path(self):
        cfg = self.premium_cfg({'club = "Clubs/People"': 'club = "./People"'})
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-10")
        self.assertIn("People contacted: 1.", self.run_cc("metrics", today="2026-11-14", config=cfg).stdout)

    def test_quoted_values_round_trip(self):
        cc = load_cc()
        for v in ("C:\\new\\path: here", 'say "hi": now', 'a\\"b', "plain"):
            self.assertEqual(cc.parse_scalar(cc.yaml_value(v)), v)
        self.company()
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "talking", "--next-action", "C:\\deck: v2")
        for _ in range(2):
            self.company()  # upsert-company parses and rewrites the whole frontmatter
            self.run_cc("mark", "--company", "Acme Robotics", "--status", "talking")
        self.assertIn('next_action: "C:\\\\deck: v2"', open(self.cpath()).read())

    def test_negative_days_are_refused(self):
        self.assertEqual(self.run_cc("due", "--days", "-1").returncode, 2)
        self.assertEqual(self.run_cc("brief", "--days", "-1").returncode, 2)

    def test_company_key_collisions_fall_back_to_exact_names(self):
        self.company(name="Nova Systems")
        self.company(name="Nova Technologies")
        self.run_cc("mark", "--company", "Nova Systems", "--status", "interviewing")
        self.person("Sys Person", "Nova Systems")
        self.person("Tech Person", "Nova Technologies")
        for name in ("Sys Person", "Tech Person"):
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-10-01")
        out = self.run_cc("stale", today="2026-11-30").stdout
        self.assertIn("Tech Person", out)
        self.assertNotIn("Sys Person", out)
        self.assertIn("share a matching name", self.run_cc("doctor").stdout)

    def test_median_reply_time_is_the_true_median(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        self.person()
        self.person("Sam Kim")
        for name, replied in (("Pat Lee", "2026-11-12"), ("Sam Kim", "2026-11-13")):
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-10")
            self.run_cc("mark", "--person", name, "--outreach", "replied", "--date", replied)
        self.assertIn("Median days to reply: 2.5 (n=2)", self.run_cc("metrics", today="2026-11-14").stdout)

    def test_editor_refuses_flow_lists_and_commented_lists(self):
        cc = load_cc()
        self.assertIsNone(cc.edit_frontmatter("---\ntags: [a, b]\n---\n", {"tags": "x"}))
        self.assertIsNone(cc.edit_frontmatter("---\ntags:\n# my tags\n  - a\n---\n", {"tags": "x"}))
        self.assertIsNotNone(cc.edit_frontmatter("---\nok: 1\n# note\nother: 2\n---\n", {"ok": 3}))

    # ---------------------------------------------------------------- Dec 6 fixes: message shape, asks, replies
    GENERIC = """=== A
Subject: Your soft gripper launch
Hi Avery,
Kestrel's soft gripper launch caught my eye. Fingers over suction is a smart bet for produce. Huge milestone for the team.
I led suspension design for my Formula SAE team.
Would you have 10 min to tell me how your team approaches grip testing?
=== B
Subject: Your Series A
Hi Priya,
Congrats on the Series A! Your approach to autonomous mowing really resonated with me. Innovative work.
I'd love to learn more. I led suspension on our Formula SAE car.
Would you have 10 min to tell me how your hardware team is growing?
=== C
Subject: Your Dayton pilot line
Hi Quinn,
Curious how you think about scaling from pilot to volume. It's a fascinating problem and one I keep coming back to.
I built a changeover fixture at my internship.
Would you have 10 min to tell me how your team approaches scaling?
"""

    def batch(self, text, kind="email"):
        path = os.path.join(self.tmp.name, "batch.md")
        open(path, "w").write(text)
        return self.run_cc("check", "--batch", path, "--kind", kind)

    def test_generic_emails_now_warn(self):
        """Three generic emails from the Dec 6 review passed clean before; each now draws a warning."""
        out = self.batch(self.GENERIC).stdout
        one, two, three = out.split("## 1. A")[1].split("## 2. B")[0], out.split("## 2. B")[1].split("## 3. C")[0], \
            out.split("## 3. C")[1].split("## Across the batch")[0]
        self.assertIn("stock phrase 'caught my eye'", one)
        self.assertIn("verdict on their company 'smart bet'", one)
        for label in ("resonated with", "I'd love to learn more"):
            self.assertIn(f"stock phrase '{label}'", two)
        self.assertNotIn("congrats", two)  # congrats is fine now; a congrats on its own is a writing rule, not a lint
        self.assertEqual(three.strip().splitlines()[-1], "ok", three)
        across = out[out.index("## Across the batch"):]
        # 3 drafts is under BATCH_MIN: "most of the batch" warnings need 4 or more
        self.assertNotIn("asks start with", across)
        self.assertNotIn("subjects start with", across)

    def test_new_stock_phrases_and_verdicts(self):
        def out(text):
            return self.run_cc("check", stdin=text).stdout
        for phrase, label in (("Your launch caught my eye.", "caught my eye"),
                              ("It resonates with me.", "resonated with"), ("Great news on the round.", "great news on"),
                              ("I love the momentum.", "love the momentum"),
                              ("I would love to learn more.", "I'd love to learn more")):
            self.assertIn(f"stock phrase '{label}'", out(f"Hi Sam, {phrase} Would you have 10 min to tell me how?"))
        for verdict in ("bold call", "my bet is", "the right call", "smart move"):
            o = out(f"Hi Sam, the second site is {verdict}. Would you have 10 min to tell me how it runs?")
            self.assertIn(f"verdict on their company '{verdict}'", o)
        self.assertNotIn("verdict", out("Hi Sam, who made the call to open the second site first? Would you have "
                                        "10 min to tell me how it runs?"))
        self.assertNotIn("stock phrase", out("Hi Sam, the plant design resonates. Would you have 10 min to tell me "
                                             "how it runs?"))
        for congrats in ("Congrats on the round.", "Congratulations on the launch."):
            self.assertNotIn("stock phrase", out(f"Hi Sam, {congrats} Would you have 10 min to tell me how it runs?"))
        o = self.run_cc("check", "--kind", "email", stdin="Subject: A bold call on the second site\nHi Sam, saw the "
                                                          "site. Would you have 10 min to tell me how it runs?").stdout
        self.assertIn("verdict on their company 'bold call'", o)  # the subject is checked too

    def test_cold_question_ask_and_new_weak_asks(self):
        cold = "Hi Jordan, saw Acme opened a second test site in October. Who decides what gets tested there first?"
        for kind in ("note", "email", "message"):
            o = self.run_cc("check", "--kind", kind, stdin=cold).stdout
            self.assertEqual(o.strip().splitlines()[-1], "ok", kind + o)
        for ask, flag in (("Any advice for a new grad?", "any advice"), ("Do you have time this week?",
                          "do you have time"), ("Could we chat sometime?", "could we chat")):
            o = self.run_cc("check", stdin="Hi Sam, saw the new line. " + ask).stdout
            self.assertIn(f"weak ask '{flag}'", o)
            self.assertIn("one question about their thing", o)

    def test_batch_leaves_the_self_intro_out_of_shared_phrases(self):
        cc = load_cc()
        cc.configure(cc.load_config(type("A", (), {"config": self.cfg})()))
        for s in ("I'm a State CS and Econ senior looking at ops roles at hardware startups.",
                  "I finish CS and Economics at State University in May and want to do ops.",
                  "I graduate in May.", "Senior at State University, looking at ops."):
            self.assertTrue(cc.is_self_intro(s), s)
        for s in ("I closed 12 sponsors for our robotics club.", "Saw the senior team grew to 40.",
                  "We graduated the pilot line to volume."):
            self.assertFalse(cc.is_self_intro(s), s)
        intro = "I'm a State CS and Econ senior looking at ops roles at hardware startups."
        text = (f"=== Jordan, Acme\nHi Jordan, saw Acme opened a second test site. At my internship I built the parts "
                f"tracker for our two shops. {intro} Would you have 10 min to tell me how you track parts there?\n"
                f"=== Sam, Globex\nHi Sam, why add a second shift on the Springfield line now? {intro} Would you have "
                f"10 min to tell me who plans the week?\n")
        out = self.batch(text, "message").stdout
        self.assertNotIn("share the phrase", out)
        # the proof line may repeat too (one first-person proof sentence per draft)
        out = self.batch(text.replace("now?", "now? At my internship I built the parts tracker for our two shops."),
                         "message").stdout
        self.assertNotIn("share the phrase", out)
        self.assertNotIn("senior", out[out.index("## Across the batch"):])
        # a take is compared: the same take in two drafts is a shared line
        take = "Two sites means two sets of parts to lose."
        out = self.batch(text.replace("test site.", f"test site. {take}").replace("now?", f"now? {take}"),
                         "message").stdout
        self.assertIn("share the phrase 'two sites means two sets of parts to lose'", out)

    def test_batch_asks_and_subjects_that_start_alike(self):
        # every 10-minute ask shares "would you have 10 min to tell me": that alone is not a warning
        varied = ("=== a\nSubject: Your second site\nHi Jo, saw the site. Would you have 10 min to tell me how you "
                  "staff it?\n=== b\nSubject: Two shifts on one line\nHi Al, saw the line. Would you have 10 min to "
                  "tell me what broke first?\n=== c\nSubject: The depot move\nHi Bo, saw the depot. Would you have 10 "
                  "min to tell me who runs dispatch?\n")
        out = self.batch(varied).stdout
        self.assertIn("ok: no shared opening, ask, subject or phrase.", out)
        # under BATCH_MIN (4) drafts, "most of the batch" says nothing: no warning
        small = (varied.replace("what broke first", "how you staff the line").replace("Two shifts", "Second shift")
                 .replace("Your second site", "Second site"))
        out = self.batch(small).stdout
        self.assertNotIn("asks start with", out)
        self.assertNotIn("subjects start with", out)
        fourth = ("=== d\nSubject: Field crews in winter\nHi Cy, saw the crews. Would you have 10 min to tell me what "
                  "gear they carry?\n")
        alike = (small.replace("how you staff it", "how you staff the site").replace("who runs dispatch",
                 "how you staff the depot").replace("The depot move", "Second depot") + fourth)
        out = self.batch(alike).stdout
        self.assertIn("STYLE 3 of 4 asks start with 'how you staff the' (drafts 1 (a), 2 (b), 3 (c))", out)
        self.assertIn("STYLE 3 of 4 subjects start with 'second' (drafts 1 (a), 2 (b), 3 (c))", out)
        # 'The', 'Your', 'A' are skipped: the next word is compared
        out = self.batch(varied.replace("Two shifts", "Your two shifts") + fourth.replace("Field", "The field")).stdout
        self.assertNotIn("subjects start with", out)
        # half is not more than half
        out = self.batch(varied.replace("The depot", "Second depot").replace("Your second site", "Second site")
                         + fourth).stdout
        self.assertNotIn("subjects start with", out)
        # a group already flagged as identical is not reported twice
        same = (varied.replace("Two shifts on one line", "Your second site").replace("The depot move", "Your second "
                "site").replace("what broke first", "how you staff it").replace("who runs dispatch", "how you staff it")
                + fourth)
        out = self.batch(same).stdout
        self.assertIn("same subject line", out)
        self.assertIn("ERROR same ask", out)
        self.assertNotIn("subjects start with", out)
        self.assertNotIn("asks start with", out)

    def test_after_the_one_nudge_set_a_date_or_close(self):
        """rules.md 2.4: after a reply, an answer before the check day is not a nudge; the one nudge (a touch on or
        after the check day) gets 14 days, then set a date or close the thread. No second nudge."""
        self.company()
        for name in ("Answered", "Nudged"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-12-01", today="2026-12-01")
            self.run_cc("mark", "--person", name, "--replied-via", "email", "--date", "2026-12-02", today="2026-12-02")
        self.run_cc("mark", "--person", "Answered", "--message", "sent", "--date", "2026-12-03", today="2026-12-03")
        self.run_cc("mark", "--person", "Nudged", "--message", "sent", "--date", "2026-12-09", today="2026-12-09")
        loop = self.run_cc("loop", today="2026-12-10").stdout
        self.assertRegex(loop, r"\| Answered \|[^\n]*check a call got booked[^\n]*\| 2026-12-09")
        self.assertRegex(loop, r"\| Nudged \|[^\n]*nudged 2026-12-09, no answer yet; on 2026-12-23[^\n]*"
                               r"\| 2026-12-23")
        self.assertNotIn("Nudged", self.run_cc("due", today="2026-12-22").stdout)
        self.assertIn("close the thread", self.run_cc("due", today="2026-12-23").stdout)
        self.assertIn("next_touch: 2026-12-23", open(self.ppath("Nudged")).read())  # mark writes loop's date

    def test_reply_sets_next_touch_and_due_skips_spent_dates(self):
        self.company()
        for name in ("Via Only", "Meeting", "Given Date", "Old Note"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Via Only", "--replied-via", "email", "--date", "2026-11-05")
        self.assertIn("next_touch: 2026-11-12", open(self.ppath("Via Only")).read())
        self.run_cc("mark", "--person", "Meeting", "--outreach", "meeting", "--date", "2026-11-06")
        # 11-04 was the cadence's note-sent date, not one the user set: the call with no date gets its weekly check
        self.assertIn("next_touch: 2026-11-13", open(self.ppath("Meeting")).read())
        self.assertIn("next_touch_by: cadence", open(self.ppath("Meeting")).read())
        self.run_cc("mark", "--person", "Given Date", "--outreach", "replied", "--next-touch", "2026-11-20",
                    "--date", "2026-11-05")
        self.assertIn("next_touch: 2026-11-20", open(self.ppath("Given Date")).read())
        # a note marked replied before the `replied` cadence row kept its old follow-up date
        self.sub_file(self.ppath("Old Note"), "outreach: sent", "outreach: replied\nreplied_on: 2026-11-09")
        self.assertIn("next_touch: 2026-11-04", open(self.ppath("Old Note")).read())
        out = self.run_cc("due", "--all", today="2026-11-10").stdout
        self.assertNotIn("Old Note", out)
        self.assertNotIn("Via Only", out)
        self.assertIn("Via Only", self.run_cc("due", today="2026-11-12").stdout)
        loop = self.run_cc("loop", today="2026-11-10").stdout
        self.assertIn("| Via Only |", loop)
        self.assertIn("replied 2026-11-05: answer now if you have not; on 2026-11-12 check a call got booked | 2026-11-12", loop)
        # Old Note: its pre-reply date is spent, so the check moves to 7 days after the reply
        self.assertRegex(loop, r"\| Old Note \|[^\n]*check a call got booked \| 2026-11-16")
        # Meeting: 11-04 was the note-sent nudge, spent by the reply on 11-06
        cc = load_cc()
        self.assertIn(f"{cc.MEETING_STEP} | 2026-11-13", loop)
        brief = self.run_cc("brief", today="2026-11-10").stdout
        self.assertNotIn("next touch 2026-11-04", brief)
        self.assertIn("Old Note (Acme Robotics), replied, last contact 2026-11-01, next touch 2026-11-16", brief)
        out = self.run_cc("due", today="2026-11-16").stdout
        # on the check date the step says what to check, not "answer right away"
        self.assertIn("| person | Old Note | replied 2026-11-09: check a call got booked; if not, one nudge in the thread",
                      out)
        self.assertIn(f"| person | Meeting | {cc.MEETING_STEP}", out)
        self.assertNotIn("follow up (outreach replied", out)
        # Given Date asked to wait until 11-20: the step says so, not "answer now"
        self.assertIn("replied 2026-11-05: check back on 2026-11-20, the date set for them", loop)

    def test_later_follow_up_date_survives_a_logged_reply(self):
        # a date the user set ("after the holidays") is never moved earlier by logging a reply or a meeting
        self.company(); self.person("Chris")
        self.run_cc("mark", "--person", "Chris", "--outreach", "sent", "--date", "2026-11-12")
        self.run_cc("mark", "--person", "Chris", "--outreach", "replied", "--next-touch", "2027-01-04",
                    "--date", "2026-11-23")
        self.run_cc("mark", "--person", "Chris", "--replied-via", "email", "--date", "2026-12-07")
        self.assertIn("next_touch: 2027-01-04", open(self.ppath("Chris")).read())
        self.run_cc("mark", "--person", "Chris", "--outreach", "meeting", "--date", "2026-12-08")
        self.assertIn("next_touch: 2027-01-04", open(self.ppath("Chris")).read())

    def test_doctor_flags_values_left_from_the_example(self):
        out = self.run_cc("doctor", today="2026-11-10").stdout
        self.assertIn("todo profile", out)
        for what in ("[profile] first_name", "[profile] school", "[profile] school_short", "[profile] voice_samples",
                     "[warm] alumni", "[[proofs]]", "[[lanes]]", "[profile] home_city", "[search] home_region",
                     "[search] home_region_pattern"):
            self.assertIn(f"todo example value: {what} is still the one from config.example.toml", out)
        self.assertNotIn("phases", out)
        self.assertNotIn("ok  home region", out)
        cfg = self.premium_cfg({'name = "Alex Example"': 'name = "Dana Real"', 'first_name = "Alex"':
                                'first_name = "Dana"', 'school = "State University"': 'school = "Lakeside College"',
                                'school_short = "State"': 'school_short = "Lakeside"', "Hi Sam, hope": "Hey Sam, hope",
                                'alumni = ["State University", "State Robotics Club"]': 'alumni = ["Lakeside College"]',
                                'tag = "sponsors-12"': 'tag = "sponsors-9"', 'id = "A"': 'id = "X"',
                                'home_city = "Springfield, IL"': 'home_city = "Columbus, OH"',
                                'home_region = "Illinois"': 'home_region = "Ohio"',
                                'illinois|chicago|springfield|evanston|naperville': 'ohio|columbus|toledo'})
        out = self.run_cc("doctor", config=cfg, today="2026-11-10").stdout
        self.assertNotIn("todo example value", out)
        self.assertIn("ok  profile: Dana Real, Lakeside College", out)
        self.assertIn("ok  home region: Ohio", out)

    def test_doctor_without_a_readable_example_keeps_the_name_check(self):
        skill = os.path.join(self.tmp.name, "skill")
        os.makedirs(os.path.join(skill, "scripts"))
        cc_copy = os.path.join(skill, "scripts", "cc.py")
        open(cc_copy, "w", encoding="utf-8").write(open(CC, encoding="utf-8").read())
        env = dict(os.environ, JOB_KIT_CONFIG=self.cfg)
        for example in (None, "this is = not toml [[["):
            if example is not None:
                open(os.path.join(skill, "config.example.toml"), "w").write(example)
            r = subprocess.run([sys.executable, "-I", cc_copy, "doctor"], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertIn("todo profile", r.stdout)  # the old "Alex Example" guard
            self.assertNotIn("todo example value", r.stdout)
            self.assertIn("ok  home region: Illinois", r.stdout)

    def test_reply_never_moves_next_touch_earlier_and_warns_on_odd_dates(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01",
                    "--next-touch", "2026-11-30", today="2026-11-01")  # they said "after the holidays"
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-05", today="2026-11-05")
        self.assertIn("next_touch: 2026-11-30", open(self.ppath()).read())
        r = self.run_cc("mark", "--person", "Pat Lee", "--next-touch", "2026-11-03")
        self.assertIn("next touch is before the reply date (2026-11-05); pass --date <reply day>", r.stdout)
        self.assertIn("next_touch: 2026-11-03", open(self.ppath()).read())

    def test_touch_override_reads_old_and_new_notes(self):
        cc = load_cc()
        # an older note (no next_touch_by): a date the old cadence wrote is the cadence's, any other is the user's
        rep = {"replied_on": "2026-11-03", "sent_on": "2026-11-01"}
        ov = lambda d, **kw: cc.touch_override(dict(rep, next_touch=d, **kw))[0]
        self.assertIsNone(ov("2026-11-02"))                                   # before the reply: spent
        self.assertIsNone(ov("2026-11-04"))                                   # the note-sent nudge
        self.assertIsNone(ov("2026-11-10", email_on="2026-11-03"))            # the replied check
        self.assertIsNone(ov("2026-11-17", email_on="2026-11-03"))            # the email-sent nudge
        self.assertIsNone(ov("2026-11-08"))                                   # the old 7-day note date
        self.assertIsNone(ov("2026-11-13", last_contact="2026-11-06"))        # the old check after a later reply
        self.assertEqual(ov("2026-11-20").isoformat(), "2026-11-20")          # a date the user chose
        self.assertEqual(ov("2026-11-03").isoformat(), "2026-11-03")          # on the reply day
        self.assertEqual(cc.touch_override({"next_touch": "2026-11-03"}), (cc.dt.date(2026, 11, 3), "user"))
        self.assertEqual(cc.touch_override({"replied_on": "2026-11-05"}), (None, ""))
        # a newer note says who set it, and that beats any guess
        self.assertEqual(ov("2026-11-04", next_touch_by="user").isoformat(), "2026-11-04")
        self.assertIsNone(ov("2026-11-20", next_touch_by="cadence"))
        self.assertEqual(cc.touch_override(dict(rep, next_touch="2026-11-30", next_touch_by="event:second-touch"))[1],
                         "user")
        self.assertEqual(cc.touch_override(dict(rep, next_touch="2026-11-30", next_touch_by="event:second-touch")),
                         (cc.dt.date(2026, 11, 30), "user"))

    def test_self_intro_shapes_and_one_per_draft(self):
        cc = load_cc()
        cc.configure(cc.load_config(type("A", (), {"config": self.cfg})()))
        for s in ("I'm majoring in CS at State.", "I am a new grad looking at ops.", "I'm graduating in the spring.",
                  "State class of 2027, looking at ops."):
            self.assertTrue(cc.is_self_intro(s), s)
        for s in ("I led a team of 40 student engineers that built our pod.",
                  "I was the student lead who closed corporate sponsors for the robotics club.",
                  "I closed a major sponsor.", "I'm a senior who ran sponsorships for the club.",
                  "A major sponsor at State signed on."):
            self.assertFalse(cc.is_self_intro(s), s)
        intro = "I'm a State CS and Econ senior looking at ops roles at hardware startups."
        second = "I'm also a student who finishes at State University in May with two degrees."
        text = (f"=== a\nHi Jo, saw the second site open. {intro} {second} Would you have 10 min to tell me who "
                f"runs it?\n=== b\nHi Al, why one shift on the line? {intro} {second} Would you have 10 min to tell "
                f"me how you plan the week?\n")
        out = self.batch(text, "message").stdout
        across = out[out.index("## Across the batch"):]
        self.assertNotIn("looking at ops roles at hardware", across)  # the first intro is exempt
        self.assertIn("who finishes at", across)                      # a second one is compared

    LONG_HOOK = ("Hi Pat, saw Acme opened a second test site in October and the team moved the whole night shift "
                 "over to run the new line for the winter. Would you have 10 min to tell me how you staff it?")

    def test_two_tiers_style_is_a_judgment_call(self):
        cc = load_cc()
        self.assertTrue(cc.is_style(cc.Style("a 31-word sentence ('Hi Sam...'). Split it.")))
        for must in ("weak ask 'any advice'. Use one clean sentence.", "'42' is not on the Fact Sheet. Fine only if.",
                     "hedge 'i think'. State the observation plainly.", "opens with who sent you. Lead with your own.",
                     "no-name greeting. Use their first name: 'Hi Jordan,'.", "link in a first email or note."):
            self.assertFalse(cc.is_style(must), must)
        r = self.run_cc("check", stdin=self.LONG_HOOK)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("STYLE a 28-word sentence", r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "ok")  # only STYLE lines: still ok
        r = self.run_cc("check", stdin="Hi Sam, saw the second site. Any advice?")
        self.assertIn("WARN  weak ask 'any advice'", r.stdout)
        self.assertNotEqual(r.stdout.strip().splitlines()[-1], "ok")

    def test_upsert_writes_only_must_fix_lines(self):
        r = self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "Pat Lee", "company": "Acme Robotics", "source": "https://linkedin.com/in/pat",
            "opener": {"message": self.LONG_HOOK.replace("Would you have 10 min to tell me how you staff it?",
                                                         "Any advice?")}}))
        self.assertEqual(r.returncode, 0, r.stderr)
        text = open(self.ppath()).read()
        self.assertIn("- check: weak ask 'any advice'", text)
        self.assertNotIn("word sentence", text)

    def test_applied_line_may_repeat(self):
        applied = "I sent you a note on LinkedIn and applied for the Business Operations Associate role last week."
        text = (f"=== A\nSubject: The first utility deal\nHi Avery,\n{applied}\nSaw Globex signed its first "
                f"utility customer in November.\nWould you have 10 min to tell me how the team runs a utility deal?\n"
                f"=== B\nSubject: Two test sites\nHi Jordan,\n{applied}\nSaw Acme started field tests at the "
                f"second site in October.\nWould you have 10 min to tell me how your team tracks work across both "
                f"sites?\n")
        out = self.batch(text).stdout
        across = out[out.index("## Across the batch"):]
        self.assertNotIn("same first sentence", across)
        self.assertNotIn("share the phrase", across)
        self.assertNotIn("open with the same words", across)
        # the hook after it is still compared
        same_hook = text.replace("Saw Acme started field tests at the second site in October.",
                                 "Saw Globex signed its first utility customer in November.")
        self.assertIn("ERROR same first sentence", self.batch(same_hook).stdout)

    def test_only_one_first_person_proof_line_is_skipped(self):
        cc = load_cc()
        self.assertTrue(cc.is_claim("At my internship I built a tracking tool that 150 people used."))
        self.assertFalse(cc.is_claim("Saw Acme raised its Series B."))  # not first person: a hook, compared
        # a first-person line that opens the message is the hook, and is compared
        hook = "I saw Acme launched a second site."
        text = (f"=== A\nHi Jo, {hook} Would you have 10 min to tell me how you staff it?\n"
                f"=== B\nHi Al, {hook} Would you have 10 min to tell me what broke first?\n")
        self.assertIn("ERROR same first sentence", self.batch(text, "message").stdout)
        # one proof line per draft is skipped; a second one is compared
        two = ("At my internship I built the parts tracker for our shops. I also ran the build schedule for our "
               "robotics club.")
        text = (f"=== A\nHi Jo, saw the second site. {two} Would you have 10 min to tell me how you staff it?\n"
                f"=== B\nHi Al, saw the new line. {two} Would you have 10 min to tell me what broke first?\n")
        across = self.batch(text, "message").stdout.split("## Across the batch")[1]
        self.assertIn("share the phrase 'i also ran the build schedule for our robotics club'", across)
        self.assertNotIn("parts tracker", across)

    def test_cold_ask_setting(self):
        self.assertIn("ok  cold ask: call", self.run_cc("doctor").stdout)
        for value, want in (('"question"', "ok  cold ask: question"),
                            ('"maybe"   # a typo', "todo cold ask: [writing] cold_ask is 'maybe'")):
            cfg = os.path.join(self.tmp.name, "ask.toml")
            text = open(self.cfg).read()
            text = re.sub(r'^cold_ask = .*$', "cold_ask = " + value, text, count=1, flags=re.M)
            open(cfg, "w").write(text)
            self.assertIn(want, self.run_cc("doctor", config=cfg).stdout)

    def test_looks_like_after_what_is_not_a_hedge(self):
        out = self.run_cc("check", stdin="Hi Sam, saw the SDK launch. Would you have 10 min to tell me what a normal "
                                         "week on the backend team looks like?").stdout
        self.assertNotIn("hedge", out)
        out = self.run_cc("check", stdin="Hi Sam, it looks like the second site is open. Would you have 10 min to "
                                         "tell me how you staff it?").stdout
        self.assertIn("hedge 'looks like'", out)

    def test_numbers_inside_names_are_not_claims(self):
        out = self.run_cc("check", stdin="Hi Sam, saw the SDK launch. At my internship I cut p95 latency on our "
                                         "EC2 quotes API. Would you have 10 min to tell me how you test it?").stdout
        self.assertNotIn("not on the Fact Sheet", out)
        self.assertIn("'42' is not on the Fact Sheet", self.run_cc("check", stdin="Hi Sam, I led 42 people. Would you "
                                                                               "have 10 min to tell me how?").stdout)

    def test_hiring_ask_is_a_style_note(self):
        out = self.run_cc("check", stdin="Hi Sam, saw the Columbus office open. Would you have 10 min to tell me how "
                                         "you plan to staff the Columbus team?").stdout
        self.assertIn("STYLE ask about hiring or staffing", out)
        self.assertEqual(out.strip().splitlines()[-1], "ok")  # a judgment call: fine for a recruiter
        out = self.run_cc("check", stdin="Hi Sam, saw the Columbus office open. Would you have 10 min to tell me how "
                                         "you picked Columbus?").stdout
        self.assertNotIn("hiring", out)
        out = self.run_cc("check", stdin="Hi Sam, I applied for the BDR role. Would you be OK referring me for the "
                                         "role your team is hiring for?").stdout
        self.assertNotIn("ask about hiring", out)  # a referral ask names the req plainly

    def test_person_pipeline_accept_message_email_followup(self):
        """D6: note day 0; accepted means the message first; the email a week after the message; one follow-up
        two weeks after the email; then a second person or let it go."""
        self.company()
        self.person()
        cc = load_cc()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
        self.assertIn("next_touch: 2026-11-04", open(self.ppath()).read())  # the pair's email on day 3
        loop = self.run_cc("loop", today="2026-11-04").stdout
        self.assertIn("no accept or reply: send the pair's email once you have a sourced address", loop)
        self.run_cc("mark", "--person", "Pat Lee", "--accepted", "--date", "2026-11-02")
        loop = self.run_cc("loop", today="2026-11-04").stdout
        self.assertIn("accepted 2026-11-02: send the LinkedIn message; the email waits a week", loop)
        self.assertIn("| 2026-11-03 | MESSAGE DUE |", loop)
        self.assertIn("1 messages due", loop)
        due = self.run_cc("due", today="2026-11-04").stdout
        self.assertIn("| person | Pat Lee | MESSAGE DUE: accepted 2026-11-02: send the LinkedIn message", due)
        self.assertEqual(due.count("Pat Lee"), 1)
        r = self.run_cc("mark", "--person", "Pat Lee", "--message", "sent", "--date", "2026-11-03")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = open(self.ppath()).read()
        for want in ("message_on: 2026-11-03", "last_contact: 2026-11-03", "next_touch: 2026-11-10"):
            self.assertIn(want, text)
        loop = self.run_cc("loop", today="2026-11-10").stdout
        self.assertIn(f"message sent 2026-11-03: {cc.CADENCE['message-sent'][1]}", loop)
        self.assertIn("| 2026-11-10 | EMAIL DUE |", loop)
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-10")
        self.assertIn("next_touch: 2026-11-24", open(self.ppath()).read())  # one follow-up after 2 weeks
        loop = self.run_cc("loop", today="2026-11-24").stdout
        self.assertIn("| 2026-11-24 | FOLLOW-UP DUE |", loop)
        self.assertIn("1 follow-ups due", loop)
        self.run_cc("mark", "--person", "Pat Lee", "--email", "followup", "--date", "2026-11-24")
        text = open(self.ppath()).read()
        for want in ("email_followup_on: 2026-11-24", "last_contact: 2026-11-24", "next_touch: 2026-12-01"):
            self.assertIn(want, text)
        loop = self.run_cc("loop", today="2026-12-01").stdout
        self.assertIn(f"follow-up sent 2026-11-24: {cc.CADENCE['email-followup'][1]}", loop)
        # a new round clears the old round's message and follow-up dates
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "replied", "--date", "2026-12-02")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2027-01-05")
        text = open(self.ppath()).read()
        self.assertNotRegex(text, r"(?m)^message_on:")
        self.assertNotRegex(text, r"(?m)^email_followup_on:")
        self.assertIn("message_on 2026-11-03", text)  # moved to earlier_rounds, not lost

    def test_pipeline_end_of_thread(self):
        """The end of every thread can be closed: the call's thank-you, a finished thread at an applied company,
        email-first after an accept, a colleague's wait date, the year-end window."""
        cc = load_cc()
        self.company(people=["Pat Lee", "Sam Kim", "Ann Fox"])
        for name in ("Pat Lee", "Sam Kim", "Ann Fox"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--channel", "note", "--date", "2026-11-02")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-02")
        # Pat: accepted, the email went first: the LinkedIn message is next, a week after the email
        self.run_cc("mark", "--person", "Pat Lee", "--accepted", "--date", "2026-11-03")
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-04")
        self.assertIn("next_touch: 2026-11-11", open(self.ppath()).read())
        loop = self.run_cc("loop", today="2026-11-11").stdout
        self.assertRegex(loop, r"\| Pat Lee \|[^\n]*email sent 2026-11-04, accepted 2026-11-03: send the LinkedIn "
                               r"message if there is still no reply \| 2026-11-11 \| MESSAGE DUE \|")
        self.run_cc("mark", "--person", "Pat Lee", "--message", "sent", "--date", "2026-11-11")
        self.assertIn("next_touch: 2026-11-18", open(self.ppath()).read())  # the email's one follow-up
        loop = self.run_cc("loop", today="2026-11-18").stdout
        self.assertRegex(loop, r"\| Pat Lee \|[^\n]*\| 2026-11-18 \| FOLLOW-UP DUE \|")
        # the automatic "follow up on the application" date is covered by Pat's own steps: not listed twice
        due = self.run_cc("due", today="2026-11-18").stdout
        self.assertNotIn("| company | Acme Robotics | Follow up on the BizOps Associate application", due)
        self.assertNotIn("| application | Acme Robotics", due)
        # Sam: a finished thread at an applied company can go dormant; the application stays on the company
        self.run_cc("mark", "--person", "Sam Kim", "--email", "sent", "--date", "2026-11-05")
        self.run_cc("mark", "--person", "Sam Kim", "--email", "followup", "--date", "2026-11-19")
        out = self.run_cc("stale", today="2026-12-11").stdout
        self.assertIn("- Sam Kim | Acme Robotics | last touch 2026-11-19", out)
        out = self.run_cc("stale", "--person", "Ann Fox", today="2026-12-11").stdout
        self.assertNotIn("Sam Kim", out)
        # Ann replies and books a call: the company becomes a live loop and holds Sam and Pat
        self.run_cc("mark", "--person", "Ann Fox", "--replied-via", "linkedin", "--date", "2026-11-20")
        brief = self.run_cc("brief", today="2026-11-20").stdout
        self.assertIn("| reply | Ann Fox | Acme Robotics replied: answer now", brief)
        self.run_cc("mark", "--person", "Ann Fox", "--outreach", "meeting", "--next-touch", "2026-11-24",
                    "--date", "2026-11-21")
        company = open(self.cpath()).read()
        self.assertIn("status: talking", company)
        self.assertIn("next_action: Call with Ann Fox", company)  # replaces the automatic application follow-up
        self.assertIn("next_date: 2026-11-24", company)
        self.assertIn("0 people", self.run_cc("stale", today="2026-12-11").stdout)  # a live loop holds everyone
        loop = self.run_cc("loop", today="2026-11-22").stdout
        self.assertIn(f"{cc.MEETING_STEP} | 2026-11-24", loop)
        self.assertRegex(loop, r"\| Pat Lee \|[^\n]*hold: Ann Fox at this company is talking to you")
        self.assertNotIn("Pat Lee", self.run_cc("due", "--all", today="2026-12-05").stdout)  # a hold is not overdue
        # the call happens: the thank-you is due that day, then a check-in once a date is set
        self.run_cc("mark", "--person", "Ann Fox", "--event", "interview", "--date", "2026-11-24")
        self.assertIn("last_contact: 2026-11-24", open(self.ppath("Ann Fox")).read())
        loop = self.run_cc("loop", today="2026-11-24").stdout
        self.assertRegex(loop, r"\| Ann Fox \|[^\n]*call held 2026-11-24: send the thank-you today[^\n]*THANK-YOU DUE")
        self.assertIn("THANK-YOU DUE", self.run_cc("due", today="2026-11-24").stdout)
        self.run_cc("mark", "--person", "Ann Fox", "--email", "sent", "--date", "2026-11-24")  # the thank-you
        self.assertIn("thanked_on: 2026-11-24", open(self.ppath("Ann Fox")).read())
        self.run_cc("mark", "--person", "Ann Fox", "--next-touch", "2026-12-08", "--date", "2026-11-24")
        loop = self.run_cc("loop", today="2026-11-25").stdout
        self.assertIn("after the call on 2026-11-24: check in | 2026-12-08", loop)
        # a check-in the user set after the call is not a "wait" date: colleagues stay held, with no date
        self.assertRegex(loop, r"\| Pat Lee \|[^\n]*hold: Ann Fox at this company is talking to you")

    def test_colleague_wait_and_year_end(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        for name in ("Pat Lee", "Sam Kim"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--channel", "note", "--date", "2026-12-01")
        # Pat says "check back after the holidays, Jan 6": Sam's cold follow-up waits for that date too
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--next-touch", "2027-01-06",
                    "--date", "2026-12-03")
        loop = self.run_cc("loop", today="2026-12-05").stdout
        self.assertIn("replied 2026-12-03: check back on 2027-01-06, the date set for them", loop)
        self.assertRegex(loop, r"\| Sam Kim \|[^\n]*hold until 2027-01-06: Pat Lee at this company is talking to you[^\n]*"
                               r"\| 2027-01-06 \|")
        brief = self.run_cc("brief", today="2026-12-03").stdout
        self.assertIn("answer now in one or two short lines, then check back on 2027-01-06", brief)
        self.assertNotIn("Sam Kim", self.run_cc("due", today="2026-12-20").stdout)
        # a follow-up that would land from Dec 24 to Jan 1 moves to the first weekday after (Jan 4, 2027)
        cc = load_cc()
        self.assertEqual(cc.cadence_date("email-sent", "2026-12-10"), "2027-01-04")
        self.assertEqual(cc.cadence_date("email-sent", "2026-12-01"), "2026-12-15")
        self.assertEqual(cc.cadence_date("interview", "2026-12-24"), "2026-12-24")  # the thank-you never moves
        self.assertEqual(cc.format_due({"date": cc.TODAY - cc.dt.timedelta(days=1), "kind": "person", "name": "A",
                                        "what": "x"}).split("(")[1].split(")")[0], "1 day overdue")

    def test_reusable_lines_and_folder_kinds(self):
        cc = load_cc()
        for line in ("I sent you a note on LinkedIn a few days ago.", "I left you a short note on LinkedIn this week.",
                     "I messaged you on LinkedIn last week."):
            self.assertTrue(cc.is_applied_line(line), line)
        self.assertTrue(cc.is_claim("At Fernwick our scanner fleet's logs went through a shipper that broke."))
        self.assertEqual(cc.draft_kind("5-desmond-message.txt", "Hi Desmond, how?", "note")[1], "message")
        self.assertEqual(cc.draft_kind("1-mira-note", "Hi Mira, how?", "email")[1], "note")
        self.assertEqual(cc.draft_kind("3-hana", "Subject: Hi\nHi Hana, how?", "note")[1], "email")
        note = "I sent you a note on LinkedIn a few days ago."
        text = (f"=== A\nSubject: Your open SDK\nHi Mira,\n{note}\nSaw Larkspan open-sourced its agent SDK in "
                f"November.\nWould you have 10 min to tell me why you made it open source?\n"
                f"=== B\nSubject: Dispatch from Columbus\nHi Felix,\n{note}\nSaw Cobbleworks opened a Columbus "
                f"office.\nWould you have 10 min to tell me what makes dispatch hard?\n")
        across = self.batch(text).stdout.split("## Across the batch")[1]
        self.assertNotIn("same first sentence", across)
        self.assertNotIn("share the phrase", across)

    def test_form_letter_opener_is_a_style_note(self):
        out = self.run_cc("check", stdin="Hi Sam, I'm writing because Acme opened a second site. Would you have 10 "
                                         "min to tell me why you opened it first?").stdout
        self.assertIn("STYLE form-letter opener", out)
        self.assertEqual(out.strip().splitlines()[-1], "ok")

    # ---- /review regressions (12/6): each failed before its fix
    def test_review_app_followup_listed_without_company_next_date(self):
        self.company()
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "talking", "--date", "2026-11-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-02")
        out = self.run_cc("due", "--all", today="2026-11-20").stdout
        self.assertIn("| application | Acme Robotics | BizOps Associate", out)

    def test_review_flagged_steps_keep_their_place(self):
        self.company(name="Other Co", people=["Pat Lee"])
        self.person("Pat Lee", "Other Co")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--accepted", "--date", "2026-11-02")  # MESSAGE DUE 11-03
        brief = self.run_cc("brief", today="2026-11-20").stdout
        self.assertIn("MESSAGE DUE", brief[brief.index("## Do next"):])
        # an EMAIL DUE about a role the user applied to keeps its place; a plain cold one folds (set on the row)
        self.company(name="Acme Robotics", people=["Sam Kim"])
        self.person("Sam Kim", "Acme Robotics")
        self.person("Bo Chen", "Beta Labs")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "Ops Associate", "--date", "2026-11-01")
        for n in ("Sam Kim", "Bo Chen"):
            self.run_cc("mark", "--person", n, "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
        rows = {r["person"]: r for r in json.loads(self.run_cc("loop", "--json", today="2026-11-20").stdout)}
        self.assertTrue(rows["Sam Kim"]["keep"], rows["Sam Kim"])
        self.assertFalse(rows["Bo Chen"]["keep"], rows["Bo Chen"])

    def test_review_flag_listed_when_next_touch_is_later(self):
        self.company(name="Other Co", people=["Pat Lee"])
        self.person("Pat Lee", "Other Co")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-02")
        # an old 7-day date in a note from before next_touch_by: the cadence's, so the flag shows on time
        self.sub_file(self.ppath("Pat Lee"), "next_touch_by: cadence\n", "")
        self.sub_file(self.ppath("Pat Lee"), "next_touch: 2026-11-05", "next_touch: 2026-11-09")
        self.assertIn("EMAIL DUE", self.run_cc("loop", today="2026-11-06").stdout)
        self.assertIn("EMAIL DUE", self.run_cc("due", today="2026-11-06").stdout)

    def test_review_holds_do_not_merge_companies(self):
        for name, co in (("Lana Labs", "Nova Labs"), ("Sam Sys", "Nova Systems"), ("Ann None", ""), ("Bo None", "")):
            self.run_cc("upsert-person", self.write_json("p.json", {"name": name, "company": co or "",
                                                                     "source": "https://linkedin.com/in/x"}))
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Lana Labs", "--replied-via", "email", "--date", "2026-11-03")
        self.run_cc("mark", "--person", "Ann None", "--replied-via", "email", "--date", "2026-11-03")
        loop = self.run_cc("loop", today="2026-11-05").stdout
        self.assertNotRegex(loop, r"\| Sam Sys \|[^\n]*hold")
        self.assertNotRegex(loop, r"\| Bo None \|[^\n]*hold")

    def test_review_call_date_on_a_nudge_day_survives(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")  # nudge 11-04
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-02")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-04",
                    "--date", "2026-11-02")
        cc = load_cc()
        self.assertIn(f"{cc.MEETING_STEP} | 2026-11-04", self.run_cc("loop", today="2026-11-03").stdout)
        # the call, then the thank-you logged as an email: THANK-YOU DUE clears
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-04")
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-04")
        loop = self.run_cc("loop", today="2026-11-05").stdout
        self.assertNotIn("THANK-YOU DUE", loop)
        self.assertIn("after the call on 2026-11-04", loop)

    def test_review_reply_date_survives_later_marks(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-12-01")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--next-touch", "2027-01-11",
                    "--date", "2026-12-03")
        for flags in (("--accepted",), ("--message", "sent"), ("--email", "sent")):
            self.run_cc("mark", "--person", "Pat Lee", *flags, "--date", "2026-12-04")
            self.assertIn("next_touch: 2027-01-11", open(self.ppath()).read(), flags)

    def test_review_stale_skips_held_people(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        for name in ("Pat Lee", "Sam Kim"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--next-touch", "2027-01-06",
                    "--date", "2026-11-03")
        self.assertNotIn("Sam Kim", self.run_cc("stale", today="2026-12-10").stdout)

    def test_review_met_on_moves_to_earlier_rounds(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-10-01")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-10-10")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-10")
        text = open(self.ppath()).read()
        self.assertNotIn("\nmet_on", text)
        self.assertIn("met_on 2026-10-10", text)

    def test_review_first_message_counts_as_a_touch(self):
        self.company()
        self.person()  # drafted
        self.run_cc("mark", "--person", "Pat Lee", "--message", "sent", "--date", "2026-11-01")
        text = open(self.ppath()).read()
        self.assertIn("outreach: sent", text)
        self.assertIn("sent_on: 2026-11-01", text)
        self.assertIn("| Pat Lee |", self.run_cc("loop", today="2026-11-02").stdout)

    def test_review_informational_fixes(self):
        cc = load_cc()
        import time
        t0 = time.time()
        self.assertTrue(cc.is_hedge("what " + "'" * 40 + ". it looks like rain", "looks like"))
        self.assertLess(time.time() - t0, 1.0)  # no catastrophic backtracking on a run of apostrophes
        self.assertEqual([m.group(0) for m in cc.NUM_RE.finditer("raised US$5M, p95 down")], ["$5M"])
        out = self.run_cc("check", stdin="Hi Sam, saw the SDK went public on Nov 18 and the 12/8 demo. Would you have 10 "
                                         "min to tell me why you opened it?").stdout
        self.assertNotIn("not on the Fact Sheet", out)  # dates are not claims
        self.assertIn("STYLE exact date ('Nov 18')", out)
        out = self.run_cc("check", stdin="Hi Sam, the Columbus office is why I'm reaching out. Would you have 10 min to "
                                         "tell me why Columbus?").stdout
        self.assertIn("STYLE form-letter opener", out)
        line = "I'm a State CS and Econ senior looking at ops roles at hardware startups."
        text = (f"=== Jo, Acme\nHi Jo, saw the second site. {line} Would you have 10 min to tell me how you staff it?\n"
                f"=== Al, Acme\nHi Al, saw the new line. {line} Would you have 10 min to tell me what broke first?\n"
                f"=== Bo, Globex\nHi Bo, saw the depot. {line} Would you have 10 min to tell me who runs dispatch?\n")
        across = self.batch(text, "message").stdout.split("## Across the batch")[1]
        self.assertIn("WARN  drafts 1 (Jo, Acme), 2 (Al, Acme) go to two people at Acme and share the line", across)
        self.assertEqual(across.count("go to two people"), 1)  # Globex is a different company
        pair = (f"=== Jo, Acme [note]\nHi Jo, saw the second site. {line} Would you have 10 min to tell me why?\n"
                f"=== Jo, Acme [email]\nSubject: Two sites\nHi Jo,\nSaw the new line. {line}\nWould you have 10 min "
                f"to tell me who runs dispatch?\n")
        self.assertNotIn("go to two people", self.batch(pair, "message").stdout)  # one person's note and email
        for d, want in (("2026-12-23", "2026-12-23"), ("2026-12-31", "2027-01-04"), ("2027-01-01", "2027-01-04"),
                        ("2027-01-02", "2027-01-04"), ("2027-12-31", "2028-01-03"), ("2029-12-22", "2030-01-02"),
                        ("2026-11-14", "2026-11-16")):
            self.assertEqual(cc.send_day(cc.dt.date.fromisoformat(d)).isoformat(), want, d)

    def test_review_status_order_and_call_flow(self):
        self.company()
        self.person()
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "talking", "--date", "2026-11-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-02")
        self.assertIn("status: talking", open(self.cpath()).read())  # applying never steps a live loop back
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "interviewing", "--date", "2026-11-03")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-10",
                    "--date", "2026-11-04")
        self.assertIn("status: interviewing", open(self.cpath()).read())  # a booked call never downgrades it

    def test_review_call_clears_the_company_call_date(self):
        self.company()
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-06",
                    "--date", "2026-11-03")
        self.assertIn("next_action: Call with Pat Lee", open(self.cpath()).read())
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-06")
        company = open(self.cpath()).read()
        self.assertNotIn("Call with Pat Lee", company)
        self.assertNotIn("Call with Pat Lee", self.run_cc("due", today="2026-11-20").stdout)

    def test_review_dormant_person_with_a_call(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-10-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "dormant", "--date", "2026-10-25")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-05")
        text = open(self.ppath()).read()
        self.assertIn("outreach: meeting", text)
        self.assertNotIn("\ndormant_on", text)
        self.assertIn("dormant_on 2026-10-25", text)
        self.assertIn("status: talking", open(self.cpath()).read())

    def test_review_accept_after_the_email(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-04")
        self.run_cc("mark", "--person", "Pat Lee", "--accepted", "--date", "2026-11-07")
        self.assertIn("next_touch: 2026-11-11", open(self.ppath()).read())  # a week after the email
        self.assertIn("| 2026-11-11 | MESSAGE DUE |", self.run_cc("loop", today="2026-11-11").stdout)

    def test_review_doctor_flags_old_phase_advice(self):
        cfg = os.path.join(self.tmp.name, "old.toml")
        text = open(self.cfg).read()
        text = re.sub(r'(?m)^advice = "Build relationships\..*"$',
                      'advice = "Build relationships. Ask for a short call to learn how the team hires."', text, count=1)
        open(cfg, "w").write(text)
        self.assertIn("todo phase advice", self.run_cc("doctor", config=cfg).stdout)
        self.assertNotIn("todo phase advice", self.run_cc("doctor").stdout)

    def test_review_metrics_reads_the_email_that_worked(self):
        self.company()
        note = "Hi Pat, saw the second site. Who decides what gets tested there first?"
        email = ("Subject: Two sites\nHi Pat,\nSaw the second site. I ran sponsorships for our robotics club.\n"
                 "Would you have 10 min to tell me how you staff it?")
        for name, via in (("Pat Lee", "email"), ("Sam Kim", "linkedin")):
            self.run_cc("upsert-person", self.write_json("p.json", {
                "name": name, "company": "Acme Robotics", "source": "https://linkedin.com/in/x",
                "opener": {"note": note.replace("Pat", name.split()[0]), "email": email.replace("Pat", name.split()[0])}}))
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--channel", "note", "--date", "2026-11-01")
            self.run_cc("mark", "--person", name, "--replied-via", via, "--date", "2026-11-05")
        out = self.run_cc("metrics", today="2026-11-10").stdout
        asks = out.split("## By ask type")[1].split("##")[0]
        self.assertIn("| call | 1 | 1/1", asks)       # Pat replied to the email: its ask counts
        self.assertIn("| question | 1 | 1/1", asks)   # Sam replied on LinkedIn: the note's ask counts
        proofs = out.split("## By proof point")[1].split("##")[0]
        self.assertIn("| sponsors-12 | 1 | 1/1", proofs)  # Pat answered the email: its proof counts
        self.assertIn("| none | 1 | 1/1", proofs)  # Sam's email never went out: the note had no proof

    def test_review_coverage_rules(self):
        self.company(people=["Pat Lee"])
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-04")
        due = self.run_cc("due", "--all", today="2026-11-20").stdout
        self.assertNotIn("BizOps Associate (applied", due)  # Pat's email covers it
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "dormant", "--date", "2026-11-25")
        due = self.run_cc("due", "--all", today="2026-11-26").stdout
        self.assertIn("BizOps Associate (applied 2026-11-01): no response", due)  # nobody is on it: it is back
        self.assertEqual(due.count("BizOps Associate (applied"), 1)

    def write_person(self, name, company, **fm):
        lines = ["---", "tags:", "  - career/research", "  - type/reference"]
        if company is not None:
            lines.append(f'company: "[[{company}]]"' if company else 'company: ""')
        lines += [f"{k}: {v}" for k, v in fm.items()] + ["---", f"# {name}", "", "<!-- cc:career -->",
                                                         "<!-- /cc:career -->", ""]
        open(self.ppath(name), "w").write("\n".join(lines))

    def test_review2_month_words_do_not_hide_numbers(self):
        for text in ("I decreased errors 20% in a month.", "I raised gross margin 18%.", "I marketed 3 launches.",
                     "I closed 20/25 sponsors.", "Our junior 7 team grew."):
            out = self.run_cc("check", "--strict", "--kind", "answer", stdin=text).stdout
            self.assertIn("not on the Fact Sheet", out, text)
        out = self.run_cc("check", stdin="Hi Sam, saw the March 4 launch and the 12/8 demo. Would you have 10 min to "
                                         "tell me why you opened it?").stdout
        self.assertNotIn("not on the Fact Sheet", out)

    def test_review2_second_reply_is_not_a_wait_date(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        for name in ("Pat Lee", "Sam Kim"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-02")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-12")
        loop = self.run_cc("loop", today="2026-11-13").stdout
        self.assertNotIn("the date set for them", loop)
        self.assertNotIn("hold until", loop)
        self.assertIn("| reply | Pat Lee", self.run_cc("brief", today="2026-11-12").stdout)

    def test_review2_dormant_person_who_replies_again(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-09-01")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-09-03")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "dormant", "--date", "2026-10-01")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-05")
        text = open(self.ppath()).read()
        self.assertIn("replied_on: 2026-11-05", text)
        self.assertIn("replied_on 2026-09-03", text)

    def test_review2_accept_after_a_cold_email(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "email", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--accepted", "--date", "2026-11-03")
        self.assertIn("next_touch: 2026-11-16", open(self.ppath()).read())  # the email's 14-day follow-up, off Sunday
        self.assertIn("| 2026-11-16 | FOLLOW-UP DUE |", self.run_cc("loop", today="2026-11-16").stdout)

    def test_review2_legacy_email_date_yields_to_the_loop(self):
        self.company(name="Other Co", people=["Pat Lee"])
        self.person("Pat Lee", "Other Co")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-04")
        # a note from before next_touch_by, with what the old 7-day email rule wrote
        self.sub_file(self.ppath("Pat Lee"), "next_touch_by: cadence\n", "")
        self.sub_file(self.ppath("Pat Lee"), "next_touch: 2026-11-18", "next_touch: 2026-11-11")
        self.assertNotIn("Pat Lee", self.run_cc("due", today="2026-11-12").stdout)
        self.assertIn("FOLLOW-UP DUE", self.run_cc("due", today="2026-11-18").stdout)
        # the same date set with --next-touch is the user's own: it stands
        self.run_cc("mark", "--person", "Pat Lee", "--next-touch", "2026-11-11", "--date", "2026-11-04")
        self.assertIn("next_touch_by: user", open(self.ppath("Pat Lee")).read())
        self.assertIn("Pat Lee", self.run_cc("due", today="2026-11-11").stdout)

    def test_review2_hold_transitions(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        def setup(wait=None):
            for name in ("Pat Lee", "Sam Kim"):
                self.person(name)
                self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-01")
            args = ["--next-touch", wait] if wait else []
            self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", *args, "--date", "2026-11-02")
        def sam_row(today):
            return [l for l in self.run_cc("loop", today=today).stdout.splitlines() if l.startswith("| Sam Kim |")][0]
        setup()
        self.assertIn("hold:", sam_row("2026-11-05"))
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "closed", "--date", "2026-11-06")
        self.assertNotIn("hold", sam_row("2026-11-06"))  # the talker is done: Sam's own step is back
        setup()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "dormant", "--date", "2026-11-06")
        self.assertNotIn("hold", sam_row("2026-11-06"))
        setup()
        self.run_cc("mark", "--person", "Sam Kim", "--replied-via", "linkedin", "--date", "2026-11-06")
        self.assertNotIn("hold", sam_row("2026-11-07"))
        setup()
        self.assertNotIn("hold", sam_row("2026-12-20"))  # an open hold ends once the talker's thread goes quiet
        setup("2026-11-20")
        self.assertIn("hold until 2026-11-20", sam_row("2026-11-10"))
        self.assertNotIn("hold", sam_row("2026-11-20"))  # on the date they named, the hold lifts
        self.assertIn("Sam Kim", self.run_cc("due", "--all", today="2026-11-20").stdout)

    def test_review2_no_company_and_spacing(self):
        self.write_person("Ann None", "", outreach="replied", sent_on="2026-11-01", replied_on="2026-11-03",
                          next_touch="2026-11-10")
        self.write_person("Bo None", "", outreach="sent", sent_on="2026-11-01", next_touch="2026-11-04")
        self.write_person("Lana Labs", "Nova Labs", outreach="replied", sent_on="2026-11-01",
                          replied_on="2026-11-03", next_touch="2026-11-10")
        self.write_person("Nia Labs", "nova  labs", outreach="sent", sent_on="2026-11-01", next_touch="2026-11-04")
        loop = self.run_cc("loop", today="2026-11-05").stdout
        self.assertRegex(loop, r"\| Bo None \|")
        self.assertNotRegex(loop, r"\| Bo None \|[^\n]*hold")
        self.assertRegex(loop, r"\| Nia Labs \|[^\n]*hold: Lana Labs")  # same company, spacing aside

    def test_review2_interviewing_company_has_no_cold_steps(self):
        self.company(people=["Pat Lee", "Sam Kim"])
        self.person("Pat Lee")
        self.person("Sam Kim")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "interviewing", "--date", "2026-11-02")
        due = self.run_cc("due", "--all", today="2026-11-30").stdout
        self.assertNotIn("NOTE FIRST", due)
        self.assertNotIn("Sam Kim", due)

    def test_review2_application_reminders_once_per_role(self):
        self.company()
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "talking", "--date", "2026-11-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-02",
                    "--url", "https://a.com/1", "--also-url", "https://a.com/2", "--also-url", "https://a.com/3")
        due = self.run_cc("due", "--all", today="2026-11-20").stdout
        self.assertEqual(due.count("| application | Acme Robotics | BizOps Associate"), 1)

    def test_review2_call_flow_edges(self):
        self.company()
        self.person()
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "applied", "--next-action", "My own plan",
                    "--next-date", "2026-11-30", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-06",
                    "--date", "2026-11-03")
        self.assertIn("next_action: My own plan", open(self.cpath()).read())  # a hand-set action stays
        # the call and a check-in logged together still ask for the thank-you
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--next-touch", "2026-11-20",
                    "--date", "2026-11-06")
        self.assertIn("THANK-YOU DUE", self.run_cc("loop", today="2026-11-06").stdout)
        email_before = "email_on" in open(self.ppath()).read()
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-06")
        text = open(self.ppath()).read()
        self.assertIn("thanked_on: 2026-11-06", text)
        self.assertEqual("email_on" in text, email_before)  # the thank-you never overwrites the cold email date
        self.assertNotIn("THANK-YOU DUE", self.run_cc("loop", today="2026-11-07").stdout)
        # logging the call again with a corrected date keeps its thank-you (rules.md 2.3)
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-05")
        text = open(self.ppath()).read()
        self.assertIn("met_on: 2026-11-05", text)
        self.assertIn("thanked_on: 2026-11-06", text)
        # a second call is booked first: the first call date moves to earlier_rounds, and it needs its own thank-you
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-25",
                    "--date", "2026-11-20")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-25")
        text = open(self.ppath()).read()
        self.assertIn("met_on: 2026-11-25", text)
        self.assertIn("met_on 2026-11-05", text)
        self.assertIn("THANK-YOU DUE", self.run_cc("loop", today="2026-11-25").stdout)

    def test_review2_call_with_x_follows_the_call(self):
        self.company()
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-06",
                    "--date", "2026-11-03")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-10",
                    "--date", "2026-11-04")  # rescheduled
        self.assertIn("next_date: 2026-11-10", open(self.cpath()).read())
        self.run_cc("mark", "--person", "pat lee", "--event", "interview", "--date", "2026-11-10")
        self.assertNotIn("Call with", open(self.cpath()).read())

    def test_review2_old_email_does_not_cover_a_new_application(self):
        self.company(people=["Pat Lee"])
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--channel", "email", "--date", "2026-10-01")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.assertIn("BizOps Associate", self.run_cc("due", "--all", today="2026-11-20").stdout)

    def test_infer_ask(self):
        cc = load_cc()
        self.assertEqual(cc.infer_ask("Hi Sam, saw the site. Would you have 10 min to tell me how you staff it?"),
                         "call")
        self.assertEqual(cc.infer_ask("Hi Sam, saw the site. Who decides what gets tested there first?"), "question")
        self.assertEqual(cc.infer_ask("Hi Sam, saw the site. Thanks."), "none")
        self.assertEqual(cc.infer_ask(""), "unknown")

    def test_ask_variety_strips_any_time_ask(self):
        cc = load_cc()
        for ask in ("Would you have 10 minutes to tell me how you staff it?",
                    "Would you have ten minutes to tell me how you staff it?",
                    "Would you have 10 min this week to tell me how you staff it?"):
            self.assertEqual(cc.ask_key(ask), "how you staff it", ask)
        drafts = "".join(f"=== {n}\nHi {n}, saw the {t}. Would you have 10 min to tell me {a}?\n" for n, t, a in (
            ("Jo", "site", "how you staff it"), ("Al", "line", "how you plan shifts"), ("Bo", "depot",
                                                                                        "who runs dispatch"),
            ("Cy", "crews", "what gear they carry")))
        out = self.batch(drafts, "message").stdout
        self.assertNotIn("asks start with", out)  # 2 of 4 is not more than half

    def test_weak_asks_round_two(self):
        def out(text, kind="message"):
            return self.run_cc("check", "--kind", kind, stdin=text).stdout
        for ask in ("Would you have 10 min?", "Would you have 10 minutes this week?", "Got a few minutes?"):
            self.assertIn("the ask stops at the time", out(f"Hi Sam, saw the new line. {ask}"), ask)
        for ask, verb in (("Would you have 10 min to chat?", "chat"),
                          ("Would you have 15 minutes this week to catch up?", "catch up"),
                          ("Would you have 10 min to connect?", "connect")):
            self.assertIn(f"weak ask '... to {verb}'", out(f"Hi Sam, saw the new line. {ask}"), ask)
        ok = out("Hi Sam, saw the new line. Would you have 10 min to talk me through how you staffed it?")
        self.assertNotIn("weak ask", ok)
        self.assertNotIn("stops at the time", ok)
        for ask, flag in (("Would I be a fit for the ops team?", "would i be a fit"),
                          ("Am I a good fit for it?", "am i a good fit")):
            self.assertIn(f"weak ask '{flag}'", out(f"Hi Sam, saw the new line. {ask}"))
        hiring = "Hi Sam, saw the new line. Are you hiring new grads?"
        self.assertIn("No job ask in a cold note or email", out(hiring, "note"))
        self.assertIn("No job ask in a cold note or email", out(hiring, "email"))
        self.assertIn("No job ask before the application phase unless there is an open req", out(hiring))
        self.assertIn("weak ask 'do you have time'", out("Hi Sam, do you have time this week?"))
        self.assertIn("weak ask 'do you have time'", out("Hi Sam, saw the line. Do you have time to talk soon?"))
        self.assertNotIn("do you have time", out("Hi Sam, saw the second site. How do you have time to run two "
                                                 "sites?"))

    def test_note_limit_is_the_account_limit(self):
        # no 200-character aim on Premium: the account's limit is the only length rule for a note
        cfg = self.premium_cfg()
        note = "Hi Sam, saw the second site open. " + "x" * 190 + " Who runs it?"
        r = self.run_cc("check", "--kind", "note", stdin=note, config=cfg)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "ok")
        self.assertNotRegex(r.stdout, r"(?m)^(WARN|STYLE).*(note is|chars)")
        r = self.run_cc("check", "--kind", "note", stdin=note)
        self.assertEqual(r.returncode, 1)  # over the free 200 limit: an error, not the soft warning
        self.assertNotIn("aim for under 200", r.stdout)

    def test_batch_kind_per_draft(self):
        text = ("=== Ines, Quillmoor [note]\nHi Ines, saw Quillmoor opened a depot. I'm a State CS senior. Who runs "
                "it?\n=== Bo, Globex\nSubject: The depot move\nHi Bo, saw the depot. Would you have 10 min to tell "
                "me who runs dispatch?\n=== Cy, Initech\nHi Cy, saw the crews. Would you have 10 min to tell me what "
                "gear they carry?\n")
        out = self.batch(text, "message").stdout
        self.assertIn("## 1. Ines, Quillmoor\nnote: ", out)
        self.assertIn(" chars", out.split("## 1.")[1].split("## 2.")[0])
        self.assertIn("## 2. Bo, Globex\nemail: ", out)
        self.assertIn("## 3. Cy, Initech\nmessage: ", out)
        self.assertNotIn("[note]", out)

    # ---- review pass 3: one rule for every date (person_step), and the checker's dates
    def loop_due(self, name, today):
        """(step, due) from the loop row for one person, or None."""
        for line in self.run_cc("loop", today=today).stdout.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 10 and cells[0] == name:
                return cells[7], cells[8]
        return None

    def due_date(self, name, today):
        """The date `due --all --days 400` lists one person on, or None."""
        out = self.run_cc("due", "--all", "--days", "400", today=today).stdout
        m = re.search(r"^- (\d{4}-\d{2}-\d{2})[^|]*\| person \| " + re.escape(name) + r" \|", out, re.M)
        return m.group(1) if m else None

    def written(self, name):
        m = re.search(r"^next_touch: (\S+)", open(self.ppath(name)).read(), re.M)
        return m.group(1) if m else None

    def test_review3_mark_loop_and_due_agree_on_every_step(self):
        scenarios = {
            "Pat Lee": [("--outreach", "sent", "--channel", "note", "--date", "2026-11-01"),
                        ("--accepted", "--date", "2026-11-03"), ("--message", "sent", "--date", "2026-11-04"),
                        ("--email", "sent", "--date", "2026-11-11"), ("--email", "followup", "--date", "2026-11-25")],
            "Sam Kim": [("--outreach", "sent", "--channel", "note", "--date", "2026-11-01"),
                        ("--email", "sent", "--date", "2026-11-05"), ("--accepted", "--date", "2026-11-25"),
                        ("--message", "sent", "--date", "2026-11-26")],
            "Ann Ray": [("--outreach", "sent", "--date", "2026-11-01"), ("--replied-via", "email", "--date", "2026-11-05"),
                        ("--outreach", "meeting", "--next-touch", "2026-11-12", "--date", "2026-11-06"),
                        ("--replied-via", "email", "--date", "2026-11-08"), ("--event", "interview", "--date", "2026-11-12"),
                        ("--email", "sent", "--date", "2026-11-12"), ("--event", "interview", "--date", "2026-11-12")],
            "Bo Chen": [("--outreach", "sent", "--date", "2026-11-01"),
                        ("--outreach", "replied", "--next-touch", "2027-01-06", "--date", "2026-12-03"),
                        ("--replied-via", "email", "--date", "2027-01-08")],
        }
        for i, (name, steps) in enumerate(scenarios.items()):
            co = f"Co {i}"
            self.company(name=co, people=[name])
            self.person(name, co)
            for step in steps:
                day = step[step.index("--date") + 1]
                r = self.run_cc("mark", "--person", name, *step, today=day)
                self.assertEqual(r.returncode, 0, r.stderr)
                row = self.loop_due(name, day)
                self.assertIsNotNone(row, (name, step))
                loop_date = row[1] if row[1] != "-" else None
                self.assertEqual(self.written(name), loop_date, (name, step, row))
                self.assertEqual(self.due_date(name, day), loop_date, (name, step, row))
                if loop_date:
                    self.assertGreaterEqual(loop_date, day if "--outreach" not in step or "meeting" in step
                                            else loop_date, (name, step))
        # the dates each path lands on
        self.assertEqual(self.written("Sam Kim"), "2026-12-03")  # the message's week, not the email's spent date
        self.assertEqual(self.written("Ann Ray"), "2026-11-19")  # a week after the thank-you: set a check-in
        self.assertIn("thanked_on: 2026-11-12", open(self.ppath("Ann Ray")).read())  # logging the call again keeps it
        self.assertEqual(self.written("Bo Chen"), "2027-01-15")  # their date passed; the new reply restarts the check

    def test_review3_reply_keeps_a_booked_call_date(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-20", "--date", "2026-11-06",
                    today="2026-11-06")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-08", today="2026-11-08")
        text = open(self.ppath()).read()
        self.assertIn("next_touch: 2026-11-20", text)
        self.assertIn("next_touch_by: user", text)
        self.assertIn("last_contact: 2026-11-08", text)  # every reply is a touch
        self.assertEqual(self.loop_due("Pat Lee", "2026-11-09")[1], "2026-11-20")

    def test_review3_same_call_logged_twice_asks_one_thank_you(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-10", "--date", "2026-11-06")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-10")
        self.run_cc("mark", "--person", "Pat Lee", "--next-touch", "2026-11-30", "--date", "2026-11-10")
        # a check-in set before the thank-you: the thank-you still shows in due, on the call day
        self.assertIn("THANK-YOU DUE", self.run_cc("due", today="2026-11-11").stdout)
        # the marks happen on the call day (a date that has passed by the day of a mark is cleared, rules.md 4)
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-10", today="2026-11-10")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-10", today="2026-11-10")
        self.assertIn("thanked_on: 2026-11-10", open(self.ppath()).read())
        self.assertNotIn("THANK-YOU DUE", self.run_cc("loop", today="2026-11-12").stdout)
        step, due = self.loop_due("Pat Lee", "2026-11-12")
        self.assertEqual((step, due), ("after the call on 2026-11-10: check in", "2026-11-30"))
        # a second call booked later: the first call's date moves to earlier_rounds
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-12-15", "--date", "2026-12-01")
        text = open(self.ppath()).read()
        self.assertIn("met_on 2026-11-10", text)
        cc = load_cc()
        self.assertEqual(self.loop_due("Pat Lee", "2026-12-02"), (cc.MEETING_STEP, "2026-12-15"))

    def test_review3_after_call_reminder_is_a_week_on(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-11-10")
        self.run_cc("mark", "--person", "Pat Lee", "--message", "sent", "--date", "2026-11-10")
        step, due = self.loop_due("Pat Lee", "2026-11-12")
        self.assertEqual(step, "after the call on 2026-11-10: thank-you sent; set a check-in (--next-touch) or close it")
        self.assertEqual(due, "2026-11-17")
        self.assertNotIn("Pat Lee", self.run_cc("due", today="2026-11-12").stdout)  # not overdue before then

    def test_dec7_blank_accept_and_upsert_email(self):
        """From the Dec 7 sample run: an accepted blank request shows the message as due, and an address saved
        with its source through upsert-person counts as sourced."""
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--accepted", "--date", "2026-12-03")
        text = open(self.ppath()).read()
        self.assertIn("outreach: sent", text)
        self.assertIn("channel: note", text)
        self.assertIn("MESSAGE DUE", self.run_cc("loop", today="2026-12-04").stdout)
        self.run_cc("upsert-person", self.write_json("p.json", {
            "name": "Sam Kim", "company": "Acme Robotics", "source": "https://acme.example/team",
            "email": "sam@acme.example", "email_source": "https://acme.example/team"}))
        text = open(self.ppath("Sam Kim")).read()
        self.assertIn("email: \"sam@acme.example\"", text)
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--channel", "note", "--date", "2026-12-01")
        step, _ = self.loop_due("Sam Kim", "2026-12-04")
        self.assertNotIn("once you have a sourced address", step)

    def test_dec7_final_review_edges(self):
        """The final Dec 7 review's findings, each a whole scenario (rules.md 2.3, 2.7, 4)."""
        self.company(people=["Pat Lee", "Sam Kim"])
        for n in ("Pat Lee", "Sam Kim"):
            self.person(n)
            self.run_cc("mark", "--person", n, "--outreach", "sent", "--date", "2026-11-02")
        # a closed person who replies again is talking again, and holds Sam
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "closed", "--date", "2026-11-03")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-04")
        self.assertIn("outreach: replied", open(self.ppath()).read())
        self.assertTrue(self.loop_due("Sam Kim", "2026-11-05")[0].startswith("hold"))
        # a booked call ahead keeps the hold on past 21 quiet days
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-12-15", "--date", "2026-11-05")
        self.assertTrue(self.loop_due("Sam Kim", "2026-11-30")[0].startswith("hold"))
        # booking the next call before the thank-you keeps the thank-you due
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-12-15")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-12-28", "--date", "2026-12-15")
        self.assertIn("THANK-YOU DUE", self.run_cc("loop", today="2026-12-15").stdout)
        # thanked, then booked: logging the old call again changes nothing
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-12-15")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2027-01-12", "--date", "2026-12-16")
        before = open(self.ppath()).read()
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-12-15")
        after = open(self.ppath()).read()
        self.assertIn("next_touch: 2027-01-12", after)
        self.assertIn("thanked_on: 2026-12-15", after)
        self.assertEqual(re.sub(r"updated: \S+", "", before), re.sub(r"updated: \S+", "", after))
        # a drafted person's own date stands, and NOTE FIRST moves off a weekend
        self.company(name="Bolt Labs", people=["Bo Chen"])
        self.person("Bo Chen", "Bolt Labs")
        self.run_cc("applied", "--company", "Bolt Labs", "--role", "Ops", "--date", "2026-12-05")  # a Saturday
        self.assertEqual(self.loop_due("Bo Chen", "2026-12-06")[1], "2026-12-07")
        self.run_cc("mark", "--person", "Bo Chen", "--next-touch", "2026-12-20", "--date", "2026-12-06")
        self.assertEqual(self.loop_due("Bo Chen", "2026-12-06")[1], "2026-12-20")
        r = self.run_cc("check", "--strict", "--kind", "answer", stdin="I can start with 2 weeks\u2019 notice.")
        self.assertEqual(r.returncode, 0, r.stdout)

    # ---- the fresh Dec 7 review: one test per finding (rules.md section in each docstring)
    def test_dec7_fresh_user_date_stands_at_an_interviewing_company(self):
        """rules.md 2.6: a live loop suppresses the cadence's dates only, never a date the user set."""
        self.company(people=["Pat Lee", "Sam Kim"])
        self.person()
        self.person("Sam Kim")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-20")
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "interviewing", "--date", "2026-11-30")
        self.run_cc("mark", "--person", "Pat Lee", "--next-touch", "2026-12-10", today="2026-12-07")
        step, due = self.loop_due("Pat Lee", "2026-12-07")
        self.assertEqual(due, "2026-12-10", step)
        self.assertTrue(step.startswith("interviewing: the loop is live"), step)
        self.assertEqual(self.due_date("Pat Lee", "2026-12-07"), "2026-12-10")
        # a sent person there with a date of their own: the date shows, with no cold flag
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--date", "2026-12-01", today="2026-12-01")
        self.run_cc("mark", "--person", "Sam Kim", "--next-touch", "2026-12-09", today="2026-12-02")
        self.assertEqual(self.loop_due("Sam Kim", "2026-12-09")[1], "2026-12-09")
        due = self.run_cc("due", today="2026-12-09").stdout
        self.assertIn("| person | Sam Kim | interviewing", due)
        self.assertNotIn("EMAIL DUE", due)

    def test_dec7_fresh_old_reply_check_is_the_cadences(self):
        """rules.md 2.7 and 4: an old note's reply check (last_contact + 7, written by the Dec 6 mark after a second
        reply) is the cadence's date, so it never ends a colleague's hold early."""
        self.company(people=["Ann Ray", "Bob Fox"])
        people = os.path.join(self.v, "People")
        open(os.path.join(people, "Ann Ray.md"), "w").write(
            '---\ntags:\n  - career/research\ncompany: "[[Acme Robotics]]"\noutreach: replied\nsent_on: 2026-11-02\n'
            'replied_on: 2026-11-03\nlast_contact: 2026-11-06\nnext_touch: 2026-11-13\n---\n# Ann Ray\n')
        open(os.path.join(people, "Bob Fox.md"), "w").write(
            '---\ntags:\n  - career/research\ncompany: "[[Acme Robotics]]"\noutreach: sent\nsent_on: 2026-11-02\n'
            'last_contact: 2026-11-02\nnext_touch: 2026-11-09\n---\n# Bob Fox\n')
        step, due = self.loop_due("Bob Fox", "2026-11-13")
        self.assertTrue(step.startswith("hold: Ann Ray"), step)
        self.assertNotIn("EMAIL DUE", self.run_cc("due", today="2026-11-13").stdout)
        # 21 quiet days after Ann's last touch the hold lifts, and Bob's email comes due that day
        self.assertEqual(self.loop_due("Bob Fox", "2026-11-27")[1], "2026-11-27")

    def test_dec7_fresh_checker_times_spans_and_dates(self):
        """rules.md 6: 'at 11' is a time and 'at 12 million' a claim; only the ask's own time or a 'first 90 days'
        span is exempt; dates and the ask's time never error on a blocked row; day-first and full slash dates are
        dates."""
        def check(text):
            return self.run_cc("check", "--kind", "message", stdin=text).stdout
        ask = " Would you have 10 min to tell me how you pick sites?"
        for text, num in (("Hi Ann, I closed the round at 12 million." + ask, "12"),
                          ("Hi Ann, I spoke at 2 national events." + ask, "2"),
                          ("Hi Ann, we sold at 3 of your competitors." + ask, "3"),
                          ("Hi Ann, would you have 10 min to tell me how you cut onboarding from 12 days to 5 days?", "12"),
                          ("Hi Ann, would you have 10 min to tell me how you cut calls from 45 to 20 minutes?", "20")):
            self.assertIn(f"'{num}' is not on the Fact Sheet", check(text), text)
        for text in ("Hi Ann, I'm free Tue at 11 or at 2:30 MT." + ask,
                     "Hi Ann, I can talk at 11 tomorrow. Would you have 15 minutes to tell me how you pick sites?",
                     "Hi Ann, see you 12/8." + ask, "Hi Ann, we met on 12/3/2026." + ask,
                     "Hi Ann, saw the 3 Dec launch." + ask):
            self.assertNotIn("is not on the Fact Sheet", check(text), text)
        self.assertIn("exact date ('12/3/2026')", check("Hi Ann, we met on 12/3/2026." + ask))
        # 4 and 60 sit only in conflict rows: a date and an ask span are still not claims
        out = check("Hi Ann, saw the Nov 4 launch. Would you have 10 min to tell me what the team owns in its "
                    "first 60 days?")
        self.assertNotIn("ERROR", out)
        self.assertIn("exact date ('Nov 4')", out)

    def test_dec7_fresh_call_with_carries_the_call_date(self):
        """rules.md 3: the company's "Call with X" is the call, dated when the user logs the call date."""
        self.company()
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-20")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--date", "2026-12-01", today="2026-12-01")
        text = open(self.cpath()).read()
        self.assertIn("next_action: Call with Pat Lee", text)
        self.assertNotIn("next_date: 2026-12-08", text)  # never the 7-day check
        self.run_cc("mark", "--person", "Pat Lee", "--next-touch", "2026-12-10", today="2026-12-03")
        self.assertIn("next_date: 2026-12-10", open(self.cpath()).read())
        self.assertNotIn("Call with Pat Lee", self.run_cc("due", today="2026-12-09").stdout)

    def test_dec7_fresh_backfilled_date_clears_a_passed_user_date(self):
        """rules.md 4: a date the user set stands until it passes; a mark on a later day clears it, whatever
        --date says."""
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-20", today="2026-11-20")
        self.run_cc("mark", "--person", "Pat Lee", "--next-touch", "2026-12-01", today="2026-11-21")
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-28", today="2026-12-07")
        text = open(self.ppath()).read()
        self.assertIn("next_touch: 2026-12-14", text)
        self.assertIn("next_touch_by: cadence", text)
        self.assertEqual(self.due_date("Pat Lee", "2026-12-07"), "2026-12-14")

    def test_dec7_fresh_call_on_a_closed_person_asks_the_thank_you(self):
        """rules.md 2.3: a call held asks for the thank-you, on a closed thread too; the same call logged again on
        a closed thread changes nothing."""
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-02", today="2026-11-02")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-03", today="2026-11-03")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "closed", "--date", "2026-11-10", today="2026-11-10")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-12-01", today="2026-12-01")
        text = open(self.ppath()).read()
        self.assertIn("outreach: meeting", text)
        self.assertIn("closed_on 2026-11-10", text)  # the close belongs to the old round
        self.assertEqual(self.loop_due("Pat Lee", "2026-12-01")[1], "2026-12-01")
        self.assertIn("THANK-YOU DUE", self.run_cc("due", today="2026-12-01").stdout)
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-12-01", today="2026-12-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "closed", "--date", "2026-12-02", today="2026-12-02")
        before = open(self.ppath()).read()
        r = self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-12-01", today="2026-12-03")
        self.assertIn("already recorded", r.stdout)
        self.assertEqual(re.sub(r"updated: \S+", "", before), re.sub(r"updated: \S+", "", open(self.ppath()).read()))

    def test_dec7_fresh_no_note_first_after_a_colleague_went_dormant(self):
        """rules.md 2.5: NOTE FIRST only when nobody at the company was contacted; an ended thread was contacted."""
        self.company(people=["Pat Lee", "Sam Kim"])
        self.person()
        self.person("Sam Kim")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-10-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-10-02", today="2026-10-02")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "dormant", "--date", "2026-11-20", today="2026-11-20")
        self.assertNotIn("NOTE FIRST", self.run_cc("loop", today="2026-12-07").stdout)
        self.assertNotIn("NOTE FIRST", self.run_cc("due", "--all", today="2026-12-07").stdout)
        # Sam's open note still counts as staged: no "find a person" for the company
        self.assertNotIn("find and stage one person", self.run_cc("due", "--all", today="2026-12-07").stdout)

    def test_dec7_fresh_near_identical_asks_at_one_company(self):
        """rules.md 6: between two people at one company any shared 5-word run is a WARN, the ask included."""
        path = os.path.join(self.tmp.name, "pair.md")
        open(path, "w").write(
            "=== Ann Lee, Acme\nHi Ann, saw the Dayton pilot went live. Would you have 10 min to tell me how the Dayton "
            "pilot handles cold starts in winter?\n=== Bo Ray, Acme\nHi Bo, congrats on the new hire class. Would you "
            "have 10 min to tell me how the Dayton pilot handles cold starts at night?\n")
        out = self.run_cc("check", "--batch", path, "--kind", "message").stdout
        self.assertIn("go to two people at Acme and share the line 'how the <name> pilot handles cold starts", out)
        # the default ask's opening words alone are not a shared line
        open(path, "w").write(
            "=== Ann Lee, Acme\nHi Ann, saw the Dayton pilot went live. Would you have 10 min to tell me how you pick "
            "sites?\n=== Bo Ray, Acme\nHi Bo, congrats on the new hire class. Would you have 10 min to tell me what "
            "the night shift owns?\n")
        self.assertNotIn("share the line", self.run_cc("check", "--batch", path, "--kind", "message").stdout)

    def test_dec7_fresh_a_later_call_after_booking_keeps_the_first_in_history(self):
        """rules.md 2.3: booking the next call keeps the first call's thank-you due; once the next call is held,
        the first call moves to earlier_rounds and the new call asks for the thank-you."""
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-12-01",
                    "--date", "2026-11-25", today="2026-11-25")
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-12-01", today="2026-12-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-12-10",
                    "--date", "2026-12-01", today="2026-12-01")
        self.assertIn("THANK-YOU DUE", self.run_cc("loop", today="2026-12-01").stdout)
        self.run_cc("mark", "--person", "Pat Lee", "--event", "interview", "--date", "2026-12-10", today="2026-12-10")
        text = open(self.ppath()).read()
        self.assertIn("met_on: 2026-12-10", text)
        self.assertIn("met_on 2026-12-01", text)
        self.assertEqual(self.loop_due("Pat Lee", "2026-12-10")[1], "2026-12-10")
        self.assertIn("THANK-YOU DUE", self.run_cc("loop", today="2026-12-10").stdout)

    def test_review3_holds(self):
        self.company(people=["Pat Lee", "Ann Ray", "Bob Fox"])
        for name in ("Pat Lee", "Ann Ray", "Bob Fox"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-18")
        self.run_cc("mark", "--person", "Ann Ray", "--outreach", "replied", "--next-touch", "2027-01-15",
                    "--date", "2026-11-21")
        self.assertTrue(self.loop_due("Bob Fox", "2026-11-25")[0].startswith("hold until 2027-01-15: Ann Ray"))
        # a second talker with no date: the open hold wins over Ann's date
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-26")
        step, due = self.loop_due("Bob Fox", "2026-11-27")
        self.assertTrue(step.startswith("hold: Pat Lee"), step)
        self.assertEqual(due, "-")
        # Pat goes quiet (no touch in 21 days): on Ann's date the hold lifts and Bob's step comes due that day
        step, due = self.loop_due("Bob Fox", "2027-01-15")
        self.assertEqual(due, "2027-01-15", step)
        self.assertIn("EMAIL DUE", self.run_cc("due", today="2027-01-15").stdout)
        self.assertNotIn("Bob Fox", self.run_cc("stale", today="2027-01-15").stdout)

    def test_review3_closing_a_booked_call_clears_call_with(self):
        self.company()
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-06", "--date", "2026-11-03")
        self.assertIn("next_action: Call with Pat Lee", open(self.cpath()).read())
        r = self.run_cc("mark", "--person", "Pat Lee", "--outreach", "closed", "--date", "2026-11-05")
        self.assertIn("cleared 'Call with Pat Lee'", r.stdout)
        self.assertNotIn("Call with Pat Lee", self.run_cc("due", "--all", today="2026-11-20").stdout)
        self.assertIn("status: talking", open(self.cpath()).read())  # closing a thread never moves the company

    def test_review3_closed_company_gets_no_note_first(self):
        self.company()
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.assertIn("NOTE FIRST", self.run_cc("loop", today="2026-11-02").stdout)
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "closed", "--date", "2026-11-02")
        self.assertNotIn("NOTE FIRST", self.run_cc("loop", today="2026-11-03").stdout)
        self.assertNotIn("NOTE FIRST", self.run_cc("due", "--all", today="2026-11-03").stdout)

    def test_review3_company_descriptors(self):
        cc = load_cc()
        by_key = cc.companies_by_key([{"_name": "Nova Systems"}])
        self.assertIsNone(cc.company_for("Nova Labs", by_key))
        for name in ("Nova Systems", "Nova Systems Inc", "Nova", "[[Companies/Nova Systems]]"):
            self.assertEqual((cc.company_for(name, by_key) or {}).get("_name"), "Nova Systems", name)

    def test_review3_one_reminder_per_role(self):
        self.company()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "Ops Associate", "--url", "https://a.com/1",
                    "--date", "2026-11-20")
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "Ops Associate", "--url", "https://a.com/2",
                    "--date", "2026-11-22")
        out = self.run_cc("due", "--all", "--days", "60", today="2026-11-23").stdout
        self.assertEqual(out.count("Ops Associate (applied"), 1, out)
        self.assertIn("2026-12-02", out)  # from the latest filing

    def test_review3_reply_covers_the_application(self):
        self.company()
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-02")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "linkedin", "--date", "2026-11-05")
        out = self.run_cc("due", "--all", today="2026-11-20").stdout
        self.assertNotIn("Follow up on the BizOps Associate", out)
        brief = self.run_cc("brief", today="2026-11-05").stdout
        self.assertIn("Pat Lee | Acme Robotics replied: answer now in one or two short lines, then book the call", brief)

    def test_review3_brief_lists_a_reply_after_a_call(self):
        self.company()
        self.person()
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-20", "--date", "2026-11-06")
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-10")
        self.assertIn("| reply | Pat Lee |", self.run_cc("brief", today="2026-11-10").stdout)

    def test_review3_stale_person_takes_short_names(self):
        self.company()
        self.write_person("Jane Doe (Acme Robotics)", "Acme Robotics", outreach="sent", sent_on="2026-10-01",
                          last_contact="2026-10-01")
        self.write_person("Kim Lo", "Acme Robotics", outreach="replied", replied_on="2026-10-02")
        out = self.run_cc("stale", "--person", "Jane Doe", "--person", "Kim Lo", today="2026-11-30").stdout
        self.assertIn("Jane Doe (Acme Robotics)", out)
        self.assertIn("- Kim Lo: not stale", out)

    def test_review3_kept_status_writes_no_status_log(self):
        self.company()
        self.person()
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "interviewing", "--date", "2026-11-03")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-11-10", "--date", "2026-11-04")
        text = open(self.cpath()).read()
        self.assertIn("status: interviewing", text)
        self.assertNotIn("-> talking", text)

    def test_review3_checker_dates_counts_and_times(self):
        def nums(text, kind="message"):
            return re.findall(r"'([^']+)' is not on the Fact Sheet", self.run_cc("check", "--kind", kind, stdin=text).stdout)
        ask = " Would you have 10 min to tell me how you pick sites?"
        self.assertEqual(nums("Hi Ann, 9/10 sponsors renewed with me." + ask), ["9", "10"])
        self.assertEqual(nums("Hi Ann, 7/9 of our sponsors renewed after I took over." + ask), ["7", "9"])
        self.assertEqual(nums("Hi Ann, the 7/9 sponsors who renewed stayed." + ask), ["7", "9"])
        self.assertEqual(nums("Hi Ann, saw the 12/8 demo." + ask), [])
        self.assertEqual(nums("Hi Ann, since March 25 people joined my club." + ask), ["25"])
        self.assertEqual(nums("Hi Ann, I ran sponsorship at 11 schools." + ask), ["11"])
        for text in ("Hi Ann, saw the Nov 18th launch.", "Hi Ann, are you free Tue 12/8 at 11?",
                     "Hi Ann, would 12/8 or 12/9 work?", "Hi Ann, Dec 3rd works.", "Hi Ann, I'm free on 12/8 at 11:30 am."):
            self.assertEqual(nums(text + ask), [], text)
        self.assertEqual(nums("Hi Ann, I'm a State senior. Would you have 10 min to tell me what the role owns in its "
                              "first 90 days?"), [])
        self.assertEqual(nums("Hi Ann, we cut it to 90 days." + ask), ["90"])
        big = "1" + "0" * 320
        r = self.run_cc("check", "--kind", "message", stdin=f"Hi Ann, it grew by {big} dollars." + ask)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("is not on the Fact Sheet", r.stdout)

    def test_review3_same_company_shares_nothing(self):
        batch = os.path.join(self.tmp.name, "b.md")
        open(batch, "w").write(
            "=== Ann Lee, Acme\nHi Ann, saw the second site open. A second site means parts move between buildings now. "
            "I'm a State CS senior. Would you have 10 min to tell me why you opened it first?\n"
            "=== Bo Ray, Acme Inc\nHi Bo, how is the new site going? A second site means parts move between buildings "
            "now. I'm a State CS senior. Would you have 10 min to tell me what a normal week looks like?\n"
            "=== Cy Wu, Nova Labs\nHi Cy, saw the pilot. I'm a State CS senior. Would you have 10 min to tell me "
            "who it is for?\n"
            "=== Di Po, Nova Systems\nHi Di, saw the order. I'm a State CS senior. Would you have 10 min to tell me "
            "how it came together?\n")
        out = self.run_cc("check", "--batch", batch, "--kind", "message").stdout
        self.assertRegex(out, r"WARN  drafts 1 \(Ann Lee, Acme\), 2 \(Bo Ray, Acme Inc\) go to two people at Acme and "
                              r"share the line 'a second site means")
        self.assertNotIn("share the phrase 'a second site", out)  # the WARN covers it: no STYLE line for the same text
        self.assertNotIn("go to two people at Nova", out)  # Nova Labs and Nova Systems are two companies
        self.assertIn("4 drafts: 0 with errors, 0 with must-fix warnings", out)

    def test_review3_style_lines_never_block(self):
        cc = load_cc()
        cc.configure(cc.load_config(type("A", (), {"config": self.cfg})()))
        styled = ("commas in one sentence", "-word sentence", "colon setup", "words; aim",
                  "subject is 9 words", "ask about hiring", "form-letter opener", "exact date")
        texts = ["Subject: one two three four five six seven eight nine\nhi sam, saw it, liked it, built one, "
                 "and the Nov 18 note: I'm reaching out about it " + "word " * 100 + "how does your team hire?"]
        _, warns, _ = cc.lint_text(texts[0], "email", [])
        for part in styled:
            hits = [w for w in warns if part in w]
            self.assertTrue(hits, (part, warns))
            self.assertTrue(all(cc.is_style(w) for w in hits), hits)
            self.assertEqual(cc.must_fix(hits), [], hits)
        _, warns, _ = cc.lint_text("hi sam, saw the new site. would you have 10 min to tell me what broke?", "note", [])
        self.assertTrue([w for w in warns if "all lowercase" in w and cc.is_style(w)], warns)
        self.assertFalse(cc.is_style("weak ask 'any advice'"))  # a plain string is never STYLE: no wording match

    def test_review3_due_has_no_repeats(self):
        self.company()
        self.person()
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-30")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-30")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "meeting", "--next-touch", "2026-12-09", "--date", "2026-12-04")
        out = self.run_cc("due", "--all", "--days", "5", today="2026-12-06").stdout
        self.assertNotIn("applied with no named human", out)  # Pat is the named human
        self.assertEqual(out.count("2026-12-09"), 1, out)       # the call once, on Pat's row, not again as "Call with"
        self.assertIn("| person | Pat Lee |", out)

    def test_review3_doctor_reads_old_configs(self):
        cfg = os.path.join(self.tmp.name, "old.toml")
        text = re.sub(r"^cold_ask = .*\n", "", open(self.cfg).read(), flags=re.M)
        text = text.replace("Name the role you applied to", "Name the open req")
        open(cfg, "w").write(text)
        out = self.run_cc("doctor", config=cfg).stdout
        self.assertIn("ok  cold ask: call", out)
        self.assertIn("todo phase advice: a [[phases]] advice line still says 'Name the open req'", out)
        self.assertNotIn("todo phase advice", self.run_cc("doctor").stdout)


class PipelineInvariants(unittest.TestCase):
    """references/rules.md: every list reads one rule. Seeded random pipelines (several people at two companies,
    applications, holds, calls, closes, stale, across the year-end window) check, after every step, the invariants
    that last session's bugs broke. In process, so hundreds of steps run in seconds."""
    SEEDS = range(60)
    STEPS = 14

    def setUp(self):
        import contextlib, datetime, io, random  # noqa: F401
        self.dt, self.io, self.contextlib, self.random = datetime, io, contextlib, random
        self.tmp = tempfile.TemporaryDirectory()
        self.v = os.path.join(self.tmp.name, "vault")
        self.cfg = os.path.join(self.tmp.name, "config.toml")
        write_config(self.cfg, self.v)
        for d in ("Career/Resume", "People", "Career/Job Search/Data"):
            os.makedirs(os.path.join(self.v, d))
        open(os.path.join(self.v, "Career/Resume/Fact Sheet.md"), "w").write(FACT_SHEET)
        self.saved_env = {k: os.environ.pop(k) for k in ("CAREER_TODAY", "CAREER_VAULT", "CAREER_PRENAMED_GLOB",
                                                         "CAREER_FACT_SHEET", "JOB_KIT_CONFIG") if k in os.environ}
        self.cc = load_cc()

    def tearDown(self):
        os.environ.update(self.saved_env)
        self.tmp.cleanup()

    def cc_run(self, today, *argv):
        self.cc.TODAY = self.dt.date.fromisoformat(today)
        out, old = self.io.StringIO(), sys.argv
        sys.argv = ["cc.py", "--config", self.cfg, *argv]
        try:
            with self.contextlib.redirect_stdout(out), self.contextlib.redirect_stderr(self.io.StringIO()):
                try:
                    self.cc.main()
                except SystemExit:
                    pass
        finally:
            sys.argv = old
        return out.getvalue()

    def note(self, name):
        fm, _ = self.cc.read_note(os.path.join(self.v, "People", name + ".md"))
        return fm

    def build(self, rnd):
        cos = {"Acme Robotics": ["Pat Lee", "Sam Kim", "Ann Ray"], "Bolt Labs": ["Bo Chen", "Cy Diaz"]}
        for co, names in cos.items():
            spec = {"name": co, "fit": 70, "signals": [], "roles": [{"title": "Ops Analyst", "url": "https://x.co/j",
                                                                     "fit": 70}], "people": [], "why": "Builds things."}
            path = os.path.join(self.tmp.name, "c.json")
            json.dump(spec, open(path, "w"))
            self.cc_run("2026-11-01", "upsert-company", path)
            for n in names:
                json.dump({"name": n, "company": co, "source": "https://linkedin.com/in/x"}, open(path, "w"))
                self.cc_run("2026-11-01", "upsert-person", path)
        return cos

    def actions(self, rnd, cos, day):
        """The moves that make sense now, as (label, argv) pairs."""
        d = self.dt.date.fromisoformat(day)
        later = lambda a, b: (d + self.dt.timedelta(days=rnd.randint(a, b))).isoformat()
        out = []

        def back(fm):
            """A backfilled --date: up to 6 days ago, never before the latest date already on the note."""
            floor = max([self.dt.date.fromisoformat(str(v)) for k, v in fm.items()
                         if k.endswith("_on") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v or ""))] or [d])
            return max(floor, d - self.dt.timedelta(days=rnd.randint(1, 6))).isoformat()
        for co, names in cos.items():
            out.append(("applied", ["applied", "--company", co, "--role", rnd.choice(["Ops Analyst", "BD Associate"]),
                                    "--date", day]))
            if rnd.random() < 0.25:
                out.append(("status", ["mark", "--company", co, "--status", rnd.choice(["interviewing", "talking"]),
                                       "--date", day]))
            for n in names:
                fm, o = self.note(n), self.note(n).get("outreach") or "not-contacted"
                P = ["mark", "--person", n, "--date", day]
                if o in ("not-contacted", "drafted"):
                    if rnd.random() < 0.6:  # some people stay unsent a while (NOTE FIRST, dates on unsent people)
                        out.append(("send", P + ["--outreach", "sent", "--channel", rnd.choice(["note", "note", "email"])]))
                    if rnd.random() < 0.4:
                        out.append(("own-date", P + ["--next-touch", later(2, 20)]))
                elif o == "sent":
                    if rnd.random() < 0.3:
                        out.append(("own-date", P + ["--next-touch", later(1, 6)]))
                    # logged late: the email (or its follow-up) went out a few days ago; twice as likely once a date
                    # the user set has passed, the case a backfilled --date once got wrong
                    late = ["--email", "followup" if fm.get("email_on") else "sent"]
                    passed = fm.get("next_touch_by") == "user" and str(fm.get("next_touch") or "") < day
                    if not fm.get("email_followup_on"):
                        out += [("backfill", ["mark", "--person", n, "--date", back(fm), *late])] * (2 if passed else 1)
                    if not fm.get("accepted_on") and fm.get("channel") == "note":
                        out.append(("accept", P + ["--accepted"]))
                    if fm.get("accepted_on") and not fm.get("message_on"):
                        out.append(("message", P + ["--message", "sent"]))
                    if not fm.get("email_on"):
                        out.append(("email", P + ["--email", "sent"]))
                    elif not fm.get("email_followup_on"):
                        out.append(("followup", P + ["--email", "followup"]))
                    out.append(("reply", P + ["--replied-via", "email"]))
                    if rnd.random() < 0.2:
                        out.append(("close", P + ["--outreach", "closed"]))
                elif o == "replied":
                    out += [("book", P + ["--outreach", "meeting", "--next-touch", later(2, 40)]),
                            ("wait", P + ["--next-touch", later(3, 30)]), ("reply", P + ["--replied-via", "email"])]
                    if rnd.random() < 0.3:
                        out.append(("close", P + ["--outreach", "closed"]))
                elif o == "meeting":
                    out += [("call", P + ["--event", "interview"]), ("thanks", P + ["--email", "sent"]),
                            ("reply", P + ["--replied-via", "email"]), ("checkin", P + ["--next-touch", later(5, 40)]),
                            ("book", P + ["--outreach", "meeting", "--next-touch", later(5, 40)])]  # some weeks out
                    if rnd.random() < 0.3:
                        out.append(("close", P + ["--outreach", "closed"]))
                else:
                    if rnd.random() < 0.3:
                        out.append(("new-round", P + ["--outreach", "sent", "--channel", "note"]))
                    if rnd.random() < 0.3:
                        out.append(("reply", P + ["--replied-via", "email"]))
                    if rnd.random() < 0.3:
                        out.append(("call", P + ["--event", "interview"]))  # a call on a closed or dormant thread
        if rnd.random() < 0.1:
            out.append(("stale", ["stale", "--apply"]))
        return out

    def check(self, day, prev, label, marked, before):
        cc, T = self.cc, self.dt.date.fromisoformat(day)
        cc.TODAY = T
        root = self.v
        comps, people = cc.load_companies(root), cc.load_people(root)
        rows = cc.loop_rows(comps, people)
        items = cc.collect_due(comps, people, 400)
        by_person = {r["person"]: r for r in rows if r.get("path")}
        why = f"{label} on {day}"
        for p in people:
            n, r = p["_name"], by_person.get(p["_name"])
            dates = sorted(i["date"] for i in items if i["kind"] == "person" and i["name"] == n)
            ov, _ = cc.touch_override(p)
            # I2: due lists each person once, on loop's date (or the date set for someone with no step)
            if r and r["due"] and r["step"] not in cc.ENDED:
                self.assertEqual(dates, [r["due"]], (why, n, r["step"]))
            elif r:
                self.assertEqual(dates, [], (why, n, r["step"]))
            else:
                self.assertEqual(dates, [ov] if ov and (p.get("outreach") or "") not in cc.ENDED else [], (why, n))
            if not r:
                continue
            # I1: the date mark wrote is loop's date (for the person just marked, when the cadence set it)
            if n == marked and p.get("next_touch_by") == "cadence":
                self.assertEqual(cc.as_date(p.get("next_touch")), r["due"], (why, n, r["step"]))
            # I3: a held person never shows a date before it lifts; a lifted hold never sends the step back
            if r["step"].startswith("hold"):
                self.assertTrue(r["due"] is None or r["due"] > T, (why, n, r))
            elif prev.get(n, ("", None, ""))[0].startswith("hold") and r["due"] and r["step"] not in cc.ENDED \
                    and not cc.is_replied(p):
                self.assertGreaterEqual(r["due"], prev[n][2], (why, n, r["step"], prev[n]))
            # I5: every cadence date is a weekday outside Dec 24 to Jan 1 (thank-yous and dates set by hand exempt)
            if r["due"] and not ov and r["flag"] != "THANK-YOU DUE" and r["flag"] != "NOTE FIRST" \
                    and "NOTE FIRST" not in r["step"] and not r["step"].startswith("applied "):
                self.assertTrue(r["due"].weekday() < 5 and not cc.in_year_end(r["due"]), (why, n, r))
            # I6: an interviewing or offer company shows no cold step
            c = cc.company_for(cc.person_company(p), cc.companies_by_key(comps))
            if c and c.get("status") in ("interviewing", "offer") and not cc.is_replied(p):
                self.assertNotIn(r["flag"], ("EMAIL DUE", "MESSAGE DUE", "FOLLOW-UP DUE", "NOTE FIRST"), (why, n))
            # I8: the same call logged again never asks for a second thank-you
            met, thanked = cc.as_date(p.get("met_on")), cc.as_date(p.get("thanked_on"))
            if met and thanked and thanked >= met:
                self.assertNotEqual(r["flag"], "THANK-YOU DUE", (why, n))
            # I12: a date the user set shows on its day, at a live loop and through a hold too (rules.md 2.6), unless
            # a held call's thank-you comes first or the call already passed it
            if ov and (p.get("outreach") or "") not in cc.ENDED and not (p.get("outreach") == "meeting" and met):
                self.assertEqual(r["due"], ov, (why, n, r["step"]))
        by_key = cc.companies_by_key(comps)
        for p in people:
            ov, _ = cc.touch_override(p)
            # I11 (a date strictly ahead: a wait date lifts the hold on the day itself, rules.md 2.7)
            if not (cc.is_replied(p) and (p.get("outreach") or "") not in cc.ENDED and ov and ov > T):
                continue
            k = cc.company_identity(p, by_key)
            for q in people:
                r = by_person.get(q["_name"])
                c = cc.company_for(cc.person_company(q), by_key)
                if q is p or not r or cc.company_identity(q, by_key) != k or cc.is_replied(q) or \
                        (q.get("outreach") or "") in cc.ENDED + ("not-contacted", "drafted") or cc.touch_override(q)[0] \
                        or (c and c.get("status") in ("interviewing", "offer")):
                    continue
                self.assertTrue(r["step"].startswith("hold"), (why, q["_name"], "held by", p["_name"], r["step"]))
        for c in comps:
            if c.get("status") in ("interviewing", "offer"):
                # I6: no application item or APPLIED COLD row there either
                self.assertFalse([i for i in items if i["kind"] == "application" and i["company"] == c["_name"]], why)
                self.assertFalse([r for r in rows if r["flag"] == "APPLIED COLD" and r["company"] == c["_name"]], why)
        for i in items:  # I5 for application items
            if i["kind"] == "application":
                self.assertTrue(i["date"].weekday() < 5 and not cc.in_year_end(i["date"]), (why, i))
        # I4: stale never lists someone who replied, is held, is at a live company, or has a step ahead
        for p, _ in cc.stale_people(comps, people):
            r = by_person.get(p["_name"])
            self.assertFalse(cc.is_replied(p), (why, p["_name"]))
            self.assertFalse(r and (r["step"].startswith("hold") or (r["due"] and r["due"] >= T)), (why, p["_name"], r))
        if marked:
            fm = self.note(marked)
            # I13: a date the user set that has passed by the day of a mark is gone after it, whatever --date said
            if fm.get("next_touch_by") == "user":
                self.assertGreaterEqual(cc.as_date(fm.get("next_touch")), T, (why, marked))
            # I14: a new call logged (any state but the same call on an ended thread) is a meeting that asks for the
            # thank-you until one is sent on or after it
            if label == "call" and str(before.get("met_on") or "") != day and str(fm.get("met_on") or "") == day:
                self.assertEqual(fm.get("outreach"), "meeting", (why, marked))
                met = cc.as_date(day)
                if not any(x and x >= met for x in (cc.as_date(fm.get(k)) for k in ("thanked_on", "email_on",
                                                                                   "message_on"))):
                    self.assertEqual(by_person[marked]["flag"], "THANK-YOU DUE", (why, marked))
            elif label == "call" and before.get("outreach") in cc.ENDED and str(before.get("met_on") or "") != day:
                self.assertTrue(f"met_on {day}" in str(before.get("earlier_rounds") or ""), (why, marked, fm))
        # I9: a date the user set that is still ahead survives every mark but the ones that change it (a reply
        # never overwrites a booked call; a thank-you never drops a check-in)
        if marked and before.get("next_touch_by") == "user" and cc.as_date(before.get("next_touch")) and \
                cc.as_date(before.get("next_touch")) > T and label not in ("wait", "checkin", "book", "close",
                                                                           "new-round", "call", "look ahead",
                                                                           "own-date"):
            self.assertEqual(str(self.note(marked).get("next_touch")), str(before.get("next_touch")), why)
        return {r["person"]: (r["step"], r["due"], T) for r in rows if r.get("path")}

    def test_invariants_hold_on_random_pipelines(self):
        for seed in self.SEEDS:
            with self.subTest(seed=seed):
                self.tearDown()
                self.setUp()
                rnd = self.random.Random(seed)
                cos = self.build(rnd)
                # Dec 24 falls on a Thursday (2026), Sunday (2028), Monday (2029) and Saturday (2033)
                year = (2026, 2028, 2029, 2033)[seed % 4]
                day = (self.dt.date(year, 11, 2) + self.dt.timedelta(days=rnd.randint(0, 48))).isoformat()
                prev = {}
                for _ in range(self.STEPS):
                    label, argv = rnd.choice(self.actions(rnd, cos, day))
                    marked = argv[2] if argv[:2] == ["mark", "--person"] else None
                    before = dict(self.note(marked)) if marked else {}
                    self.cc_run(day, *argv)
                    if marked:  # I10: logging the same thing twice changes nothing
                        once = {k: v for k, v in self.note(marked).items() if k != "updated"}
                        self.cc_run(day, *argv)
                        twice = {k: v for k, v in self.note(marked).items() if k != "updated"}
                        self.assertEqual(once, twice, (label, day, marked))
                    prev = self.check(day, prev, label, marked, before)
                    for ahead in (4, 24):  # a few days on, and past the 21 quiet days that lift a hold
                        later = (self.dt.date.fromisoformat(day) + self.dt.timedelta(days=ahead)).isoformat()
                        self.check(later, prev, "look ahead", None, {})
                    day = (self.dt.date.fromisoformat(day) + self.dt.timedelta(days=rnd.randint(0, 6))).isoformat()


class SweepFilters(unittest.TestCase):
    def test_non_us_and_noise(self):
        cc = load_cc()
        self.assertTrue(re.search(cc.NON_US_RE, "remote - netherlands"))
        self.assertFalse(re.search(cc.NON_US_RE, "austin, tx"))
        self.assertTrue(re.search(cc.SWEEP_NOISE_RE, "talent operations specialist"))
        self.assertFalse(re.search(cc.SWEEP_NOISE_RE, "business operations analyst"))

    def test_bamboo_and_ashby_parsers(self):
        cc = load_cc()
        j = cc.bamboo_job("acme", {"id": "7", "jobOpeningName": "BD Engineer",
                                   "location": {"city": "Springfield", "state": "Illinois"}},
                          {"jobOpeningName": "BD Engineer", "datePosted": "2026-09-11", "compensation": "$90,000 to $115,000",
                           "minimumExperience": "Entry-level", "description": "<p>4+ years of experience in DoD BD</p>"})
        self.assertEqual(j["url"], "https://acme.bamboohr.com/careers/7")
        self.assertEqual(j["location"], "Springfield, Illinois")
        self.assertEqual(str(j["posted"]), "2026-09-11")
        self.assertEqual(cc.min_years(j["text"]), 4)
        lines = cc.bamboo_form_lines({"email": {"isRequired": True, "label": "Email"},
                                      "desiredPay": {"isRequired": True, "label": "Desired Pay"},
                                      "customQuestions": [{"isRequired": True, "question": "Why us?", "options": []}]})
        self.assertEqual(lines, ["- [required] Desired Pay", "- [required] Why us?"])
        jp = {"applicationForm": {"sections": [{"fieldEntries": [
            {"isRequired": True, "field": {"path": "_systemfield_name", "title": "Name"}},
            {"isRequired": False, "field": {"path": "x", "title": "Portfolio", "selectableValues": []}}]}]}}
        self.assertEqual(cc.ashby_form_lines(jp), ["- [optional] Portfolio"])

    def test_transcript_flag(self):
        cc = load_cc()
        self.assertEqual(cc.transcript_flag("- [required] Why us?\n- [optional] Portfolio"), "")
        self.assertIn("required: skip", cc.transcript_flag("- [required] Unofficial transcript"))
        self.assertIn("optional", cc.transcript_flag("- [optional] Transcript (PDF)"))
        self.assertIn("required", cc.transcript_flag("- Upload your transcript"))  # no marker reads as required
        self.assertEqual(cc.transcript_flag("# Speech Transcription Lead\n- [required] Why us?"), "")
        self.assertEqual(cc.transcript_flag("- [required] Tools  (options: Otter transcripts, Notion)"), "")
        self.assertIn("optional", cc.transcript_flag("- Unofficial transcript (optional)"))

    def test_seed_boards_are_well_formed(self):
        seed = os.path.join(os.path.dirname(HERE), "data", "ats.tsv")
        rows = [l.split("\t") for l in open(seed, encoding="utf-8").read().splitlines()]
        self.assertEqual(rows[0][:3], ["company", "ats", "slug"])
        names = [r[0].lower() for r in rows[1:]]
        self.assertEqual(len(names), len(set(names)), "duplicate company in seed ats.tsv")
        for r in rows[1:]:
            self.assertIn(r[1], ("greenhouse", "lever", "ashby", "bamboohr"), r)
            self.assertRegex(r[2], r"^[A-Za-z0-9_.-]+$")


if __name__ == "__main__":
    unittest.main(verbosity=1, warnings="ignore")
