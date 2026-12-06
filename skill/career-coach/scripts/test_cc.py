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
| Phishing simulation | site + 60 USB keys | verified (offer letter) | |
| Savings | estimated $90K per year | self-reported, not independently verified | |
| Assets tracked | 25,000+ | blocked | retired, same set as another row |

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
        self.assertNotIn("Savings", out)
        self.assertNotIn("Assets tracked", out)
        self.assertIn("4 usable facts", out)
        self.assertIn("[BLOCKED: blocked]", self.run_cc("facts", "--all").stdout)

    def test_check_blocks_conflict_number_in_context(self):
        r = self.run_cc("check", "--kind", "message", stdin="I led a 60-person team at the robotics club.")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Team size", r.stdout)

    def test_check_allows_same_number_in_other_context(self):
        r = self.run_cc("check", stdin="I ran a phishing test with 60 USB keys.")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_check_blocks_note_only_numbers_and_estimates(self):
        for text in ("We grew the budget 4x.", "Sponsors covered 70%+ of the build.", "Led a team of 48 engineers.",
                     "Tracked 25,000+ assets."):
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
        self.assertIn("next_touch: 2026-10-27", p)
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
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--event", "referral-asked",
                    "--date", "2026-11-10")
        self.assertIn("next_touch: 2026-11-13", open(self.ppath()).read())

    def test_due_merges_sources_and_respects_days(self):
        self.company()
        self.person()
        self.person("Sam Kim", "Beta Labs")
        today = "2026-11-10"
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-01")
        self.run_cc("mark", "--company", "Acme Robotics", "--status", "applied", "--next-date", "2026-11-09",
                    "--next-action", "Ping recruiter")
        self.run_cc("mark", "--person", "Pat Lee", "--outreach", "sent", "--date", "2026-11-01")  # next_touch 11-08
        self.run_cc("mark", "--person", "Sam Kim", "--outreach", "sent", "--date", "2026-10-31",
                    "--next-touch", "2026-11-14")
        out = self.run_cc("due", today=today).stdout
        self.assertIn("3 items", out)
        self.assertIn("| loop | Pat Lee | EMAIL DUE: email naming BizOps Associate", out)
        self.assertLess(out.index("| person | Pat Lee"), out.index("| company | Acme Robotics | Ping recruiter"))
        self.assertNotIn("application", out)
        self.assertNotIn("Sam Kim", out)
        out = self.run_cc("due", "--days", "1", today=today).stdout
        self.assertIn("| application | Acme Robotics | BizOps Associate (applied 2026-11-01)", out)
        self.assertNotIn("Sam Kim", out)
        out = self.run_cc("due", "--days", "4", today=today).stdout
        self.assertIn("5 items", out)
        self.assertIn("Sam Kim", out)
        status = self.run_cc("status", today=today).stdout
        self.assertIn("Pat Lee", status)
        self.assertNotIn("Sam Kim", status)

    def test_due_applied_with_no_named_human(self):
        self.run_cc("applied", "--company", "Nova Space", "--role", "Analyst", "--date", "2026-11-05")
        out = self.run_cc("due", today="2026-11-10").stdout
        self.assertIn("2026-11-08 (2 days overdue) | application | Nova Space | Analyst: applied with no named human", out)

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
        self.assertIn("next_touch: 2026-11-21", text)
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
        out = self.run_cc("loop", today="2026-11-14").stdout
        self.assertIn("1 emails due", out)
        self.assertIn("| Pat Lee | Acme Robotics | note | 2026-11-10 | BizOps Associate 2026-11-11 (Resume_Ops.pdf)", out)
        self.assertIn("| 2026-11-14 | EMAIL DUE |", out)
        self.assertIn("0 emails due", self.run_cc("loop", today="2026-11-13").stdout)
        pp = self.ppath()
        text = open(pp).read().replace("sent_on: 2026-11-10\n", "")  # an older note without sent_on
        open(pp, "w").write(text)
        self.run_cc("mark", "--person", "Pat Lee", "--email", "sent", "--date", "2026-11-14")
        self.assertIn("sent_on: 2026-11-10", open(pp).read())
        out = self.run_cc("loop", today="2026-11-14").stdout
        self.assertIn("0 emails due", out)
        self.assertIn("2026-11-21", out)

    def test_loop_note_first_and_applied_cold(self):
        self.company()
        self.person()  # drafted, nobody contacted at Acme yet
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-11")
        self.run_cc("applied", "--company", "Nova Space", "--role", "Analyst", "--date", "2026-11-11")
        out = self.run_cc("loop", today="2026-11-12").stdout
        self.assertIn("1 notes to send first, 1 applied cold", out)
        self.assertIn("| (nobody) | Nova Space |", out)
        rows = json.loads(self.run_cc("loop", "--json", today="2026-11-12").stdout)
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
        self.assertIn("earlier_rounds: \"sent_on 2026-10-01, replied_on 2026-10-03\"", text)
        self.run_cc("applied", "--company", "Acme Robotics", "--role", "BizOps Associate", "--date", "2026-11-11")
        self.assertIn("1 emails due", self.run_cc("loop", today="2026-11-14").stdout)
        self.assertIn("Replied: 0/1 (0%)", self.run_cc("metrics", today="2026-11-14").stdout)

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
        self.assertTrue(cc.is_hedge("it looks like the plant is late. what does it look like?", "looks like"))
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
        self.assertIn("share the phrase 'i ran sponsorships for my school robotics club for two years'", across)
        self.assertNotIn("Riley", across)
        self.assertIn("Batch: 1 errors, 4 warnings.", out)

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
                 "does not end on a question", "no-name greeting", "link in a first", "attachment mention")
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
        self.person("Cold Person")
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
                                        "replied_via: email", "replied_on: 2026-12-02", "next_touch: 2026-12-09"})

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
        self.assertIn("next_touch: 2026-11-08", text)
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
        self.assertIn("| company | Acme Robotics | Follow up on the BizOps Associate application", out)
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
        self.assertIn("BizOps Associate 2026-11-01", self.run_cc("loop", today="2026-11-02").stdout)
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
        for label in ("resonated with", "congrats on the", "I'd love to learn more"):
            self.assertIn(f"stock phrase '{label}'", two)
        self.assertEqual(three.strip().splitlines()[-1], "ok", three)
        across = out[out.index("## Across the batch"):]
        self.assertIn("3 of 3 asks start with 'tell me how your' (drafts 1 (A), 2 (B), 3 (C))", across)
        self.assertIn("3 of 3 subjects start with 'your' (drafts 1 (A), 2 (B), 3 (C))", across)

    def test_new_stock_phrases_and_verdicts(self):
        def out(text):
            return self.run_cc("check", stdin=text).stdout
        for phrase, label in (("Your launch caught my eye.", "caught my eye"),
                              ("It resonates with me.", "resonated with"), ("Great news on the round.", "great news on"),
                              ("I love the momentum.", "love the momentum"),
                              ("Congrats on the round.", "congrats on the"),
                              ("Congratulations on the launch.", "congratulations on"),
                              ("I would love to learn more.", "I'd love to learn more")):
            self.assertIn(f"stock phrase '{label}'", out(f"Hi Sam, {phrase} Would you have 10 min to tell me how?"))
        for verdict in ("bold call", "my bet is", "the right call", "smart move"):
            o = out(f"Hi Sam, the second site is {verdict}. Would you have 10 min to tell me how it runs?")
            self.assertIn(f"verdict on their company '{verdict}'", o)
        self.assertNotIn("verdict", out("Hi Sam, who made the call to open the second site first? Would you have "
                                        "10 min to tell me how it runs?"))
        self.assertNotIn("stock phrase", out("Hi Sam, the plant design resonates. Would you have 10 min to tell me "
                                             "how it runs?"))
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
        out = self.batch(text.replace("now?", "now? At my internship I built the parts tracker for our two shops."),
                         "message").stdout
        self.assertIn("share the phrase 'at my internship i built the parts tracker for our two shops'", out)
        self.assertNotIn("senior", out[out.index("## Across the batch"):])

    def test_batch_asks_and_subjects_that_start_alike(self):
        # every 10-minute ask shares "would you have 10 min to": that alone is not a warning
        varied = ("=== a\nSubject: Your second site\nHi Jo, saw the site. Would you have 10 min to tell me how you "
                  "staff it?\n=== b\nSubject: Two shifts on one line\nHi Al, saw the line. Would you have 10 min to "
                  "tell me what broke first?\n=== c\nSubject: The depot move\nHi Bo, saw the depot. Would you have 10 "
                  "min to tell me who runs dispatch?\n")
        out = self.batch(varied).stdout
        self.assertIn("ok: no shared opening, ask, subject or phrase.", out)
        alike = varied.replace("what broke first", "how you staff the line").replace("Two shifts", "Your two shifts")
        out = self.batch(alike).stdout
        self.assertIn("2 of 3 asks start with 'tell me how you' (drafts 1 (a), 2 (b))", out)
        self.assertIn("2 of 3 subjects start with 'your' (drafts 1 (a), 2 (b))", out)
        # half is not more than half
        fourth = ("=== d\nSubject: Field crews in winter\nHi Cy, saw the crews. Would you have 10 min to tell me what "
                  "gear they carry?\n")
        out = self.batch(varied.replace("The depot", "Your depot") + fourth).stdout
        self.assertNotIn("subjects start with", out)
        # a group already flagged as identical is not reported twice
        same = varied.replace("Two shifts on one line", "Your second site").replace("what broke first", "how you "
                                                                                       "staff it")
        out = self.batch(same).stdout
        self.assertIn("same subject line", out)
        self.assertIn("ERROR same ask", out)
        self.assertNotIn("subjects start with", out)
        self.assertNotIn("asks start with", out)

    def test_reply_sets_next_touch_and_due_skips_spent_dates(self):
        self.company()
        for name in ("Via Only", "Meeting", "Given Date", "Old Note"):
            self.person(name)
            self.run_cc("mark", "--person", name, "--outreach", "sent", "--date", "2026-11-01")
        self.run_cc("mark", "--person", "Via Only", "--replied-via", "email", "--date", "2026-11-05")
        self.assertIn("next_touch: 2026-11-12", open(self.ppath("Via Only")).read())
        self.run_cc("mark", "--person", "Meeting", "--outreach", "meeting", "--date", "2026-11-06")
        self.assertIn("next_touch: 2026-11-08", open(self.ppath("Meeting")).read())  # a meeting keeps its date
        self.run_cc("mark", "--person", "Given Date", "--outreach", "replied", "--next-touch", "2026-11-20",
                    "--date", "2026-11-05")
        self.assertIn("next_touch: 2026-11-20", open(self.ppath("Given Date")).read())
        # a note marked replied before the `replied` cadence row kept its old follow-up date
        self.sub_file(self.ppath("Old Note"), "outreach: sent", "outreach: replied\nreplied_on: 2026-11-09")
        self.assertIn("next_touch: 2026-11-08", open(self.ppath("Old Note")).read())
        out = self.run_cc("due", "--all", today="2026-11-10").stdout
        self.assertNotIn("Old Note", out)
        self.assertNotIn("Via Only", out)
        self.assertIn("Via Only", self.run_cc("due", today="2026-11-12").stdout)
        loop = self.run_cc("loop", today="2026-11-10").stdout
        self.assertIn("| Via Only |", loop)
        self.assertIn("replied: answer now; on the due date, check a call got booked | 2026-11-12", loop)
        # Old Note: its pre-reply date is spent, so the check moves to 7 days after the reply
        self.assertRegex(loop, r"\| Old Note \|[^\n]*check a call got booked \| 2026-11-16")
        # Meeting: 11-08 was the note-sent nudge, spent by the reply on 11-06
        self.assertIn("meeting booked: prep, then the thank-you the same day (log --event interview) | 2026-11-13", loop)
        brief = self.run_cc("brief", today="2026-11-10").stdout
        self.assertNotIn("next touch 2026-11-08", brief)
        self.assertIn("Old Note (Acme Robotics), replied, last contact 2026-11-01, next touch 2026-11-16", brief)
        out = self.run_cc("due", today="2026-11-16").stdout
        cc = load_cc()
        self.assertIn(f"| person | Old Note | {cc.CADENCE['replied'][1]}", out)
        self.assertIn(f"| person | Meeting | {cc.MEETING_STEP}", out)
        self.assertNotIn("follow up (outreach replied", out)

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
                    "--next-touch", "2026-11-30")  # they said "after the holidays"
        self.run_cc("mark", "--person", "Pat Lee", "--replied-via", "email", "--date", "2026-11-05")
        self.assertIn("next_touch: 2026-11-30", open(self.ppath()).read())
        r = self.run_cc("mark", "--person", "Pat Lee", "--next-touch", "2026-11-03")
        self.assertIn("next touch is before the reply date (2026-11-05); pass --date <reply day>", r.stdout)
        self.assertIn("next_touch: 2026-11-03", open(self.ppath()).read())

    def test_next_touch_after_a_reply(self):
        cc = load_cc()
        rep = {"replied_on": "2026-11-05", "sent_on": "2026-11-01"}
        nt = lambda d, **kw: cc.next_touch(dict(rep, next_touch=d, **kw))
        self.assertEqual(nt("2026-11-03").isoformat(), "2026-11-12")          # before the reply: stays visible
        self.assertEqual(nt("2026-11-08").isoformat(), "2026-11-12")          # the spent note-sent nudge
        self.assertEqual(nt("2026-11-12", email_on="2026-11-05").isoformat(), "2026-11-12")
        self.assertEqual(nt("2026-11-09", email_on="2026-11-02").isoformat(), "2026-11-12")  # spent email nudge
        self.assertEqual(nt("2026-11-20").isoformat(), "2026-11-20")          # a date the user chose
        self.assertEqual(nt("2026-11-05").isoformat(), "2026-11-05")          # on the reply day, not a nudge
        same_day = {"replied_on": "2026-11-08", "sent_on": "2026-11-01", "next_touch": "2026-11-08"}
        self.assertEqual(cc.next_touch(same_day).isoformat(), "2026-11-15")   # on the reply day, and the nudge
        self.assertEqual(cc.next_touch({"next_touch": "2026-11-03"}).isoformat(), "2026-11-03")  # no reply yet
        self.assertIsNone(cc.next_touch({"replied_on": "2026-11-05"}))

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

    def test_ask_variety_strips_any_time_ask(self):
        cc = load_cc()
        for ask in ("Would you have 10 minutes to tell me how you staff it?",
                    "Would you have ten minutes to tell me how you staff it?",
                    "Would you have 10 min this week to tell me how you staff it?"):
            self.assertEqual(cc.ask_key(ask), "tell me how you", ask)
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

    def test_note_soft_limit_above_200(self):
        cfg = self.premium_cfg()
        note = "Hi Sam, saw the second site open. " + "x" * 190 + " Who runs it?"
        r = self.run_cc("check", "--kind", "note", stdin=note, config=cfg)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("aim for under 200", r.stdout)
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
