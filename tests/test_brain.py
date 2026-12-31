"""Tests for brain.py. No sub-agents needed: the cells, collisions and judges are faked.

    python -m unittest discover -s tests -v
"""
import importlib.util
import io
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "braincells" / "scripts" / "brain.py"
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("brain", SCRIPT)
brain = importlib.util.module_from_spec(spec)
spec.loader.exec_module(brain)

BRIEF = "Ideas for a co-op survival game on the moon, for ten to fifteen year olds. Free, offline, one developer."
BORING = "\n".join(["1. crafting system", "2. oxygen meter that runs out", "- alien enemies at night",
                    "* daily quests with rewards", "leaderboard of days survived", "skins for the suit"])
MECHANISMS = ["scarcity", "hidden information", "shared risk", "slow reveal", "role swap", "sound cues",
              "one-way doors", "borrowed time", "ritual", "delayed payoff"]


class Sandbox(unittest.TestCase):
    """A throwaway brain and a throwaway project, in folders with a space in the name."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.home, self.work = base / "my brain", base / "my project"
        self.work.mkdir()
        self.old_cwd = os.getcwd()
        os.chdir(self.work)
        self.clock = 1_800_000_000
        os.environ["BRAINCELLS_HOME"] = str(self.home)
        os.environ["BRAINCELLS_NOW"] = str(self.clock)
        (self.work / "brief.md").write_text(BRIEF, encoding="utf-8")
        (self.work / "boring.txt").write_text(BORING, encoding="utf-8")

    def tearDown(self):
        os.chdir(self.old_cwd)
        for k in ("BRAINCELLS_HOME", "BRAINCELLS_NOW"):
            os.environ.pop(k, None)
        self.tmp.cleanup()

    def days_later(self, n):
        self.clock += int(n * 86400)
        os.environ["BRAINCELLS_NOW"] = str(self.clock)

    def run_cli(self, *argv, ok=True):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = brain.main([str(a) for a in argv])
        text = out.getvalue() + err.getvalue()
        if ok is not None:
            self.assertEqual(code == 0, ok, text)
        return text

    def folder(self):
        return brain.open_run(type("A", (), {"run": None})())["_dir"]

    def state(self):
        return json.loads((self.folder() / "run.json").read_text(encoding="utf-8"))

    def fake_ideas(self, job, n, rng, tag=""):
        ideas = []
        for i in range(n):
            word = "%s%s%d" % (tag, job.replace("-", ""), i)
            ideas.append({"name": "Idea " + word, "pitch": "A thing about %s nobody else has %s." % (word, word * 2),
                          "how": "Someone does %s." % word, "breaks": "that it cannot", "test": "try it",
                          "concepts": rng.sample(MECHANISMS, 3)})
        (self.folder() / "out" / (job + ".json")).write_text(json.dumps(ideas), encoding="utf-8")

    def full_run(self, seed=1, size="quick", votes=None):
        rng = random.Random(seed)
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--size", size, "--seed", seed)
        for c in self.state()["cells"]:
            self.fake_ideas(c["id"], 3, rng, "r%d" % seed)
        self.run_cli("gather")
        codes = sorted(self.state()["ideas"])
        self.run_cli("collide", *codes[:max(4, 2 * self.state()["hits"])])
        for c in self.state()["collisions"]:
            self.fake_ideas(c["id"], 2, rng, "r%d" % seed)
        self.run_cli("judge")
        for j in self.state()["judges"]:
            sheet = {i: (votes or (lambda *_: {"score": rng.randint(1, 9), "fresh": rng.randint(1, 9)}))(i, j)
                     for i in self.state()["finalists"]}
            (self.folder() / "out" / (j + ".json")).write_text(json.dumps(sheet), encoding="utf-8")
        return self.run_cli("tally")


class Words(unittest.TestCase):
    def test_same_word_in_different_forms(self):
        for a, b in (("game", "games"), ("house", "houses"), ("box", "boxes"), ("run", "running"),
                     ("play", "player"), ("glass", "glasses"), ("story", "stories"), ("tell", "telling")):
            self.assertEqual(brain.stem(a), brain.stem(b), (a, b))

    def test_digs_json_out_of_whatever_an_agent_wrote(self):
        want = [{"name": "a", "pitch": "b"}]
        for text in ('[{"name":"a","pitch":"b"}]', '\ufeff[{"name":"a","pitch":"b"},]',
                     'Here you go:\n```json\n[{"name":"a","pitch":"b"}]\n```\nDone!',
                     'Sure. [{"name":"a","pitch":"b"}] Hope it helps.'):
            self.assertEqual(brain.loose_json(text), want)
        with self.assertRaises(brain.BrainError):
            brain.loose_json("I could not think of anything.")

    def test_braces_inside_values_survive_the_template(self):
        text = brain.render("collider.md", n=1, brief="uses {{ handlebars }} and {{brief}}", a="A", b="B", room="",
                            memory="", out="o", id="x", vocabulary="", language="")
        self.assertIn("uses {{ handlebars }} and {{brief}}", text)


class Data(unittest.TestCase):
    def test_cards_are_complete_and_unique(self):
        for file, key, need in (("regions.json", "regions", ("id", "name", "nick", "how")),
                                ("sparks.json", "sparks", ("d", "s", "m")),
                                ("judges.json", "judges", ("id", "name", "question", "how"))):
            cards = brain.read_data(file)[key]
            for card in cards:
                for field in need:
                    self.assertTrue(card.get(field), (file, card))
            self.assertEqual(len({c[need[0] if key != "sparks" else "s"] for c in cards}), len(cards), file)


class Learning(unittest.TestCase):
    def setUp(self):
        os.environ["BRAINCELLS_NOW"] = "1800000000"
        self.b = brain.newborn()

    def tearDown(self):
        os.environ.pop("BRAINCELLS_NOW", None)

    def test_surprise_shrinks_as_it_learns(self):
        cues = {"context": 1.0, "region:insula": 1.0, "concept:scarcity": 0.7}
        misses = []
        for _ in range(12):
            misses.append(abs(9 - brain.predict(self.b, cues)))
            brain.reinforce(self.b, cues, 9)
        self.assertEqual(misses, sorted(misses, reverse=True))
        self.assertLess(misses[-1], 0.2)

    def test_big_surprises_teach_more_than_small_ones(self):
        def moved(got):
            b = brain.newborn()
            brain.reinforce(b, {"context": 1.0}, got)
            return abs(b["cues"]["context"]["v"] - 5) / abs(got - 5)
        self.assertGreater(moved(10), moved(6))

    def test_it_never_blows_up(self):
        rng = random.Random(3)
        keys = ["region:%d" % i for i in range(5)] + ["concept:%d" % i for i in range(20)]
        for _ in range(3000):
            cues = {"context": 1.0}
            cues.update({k: 1.0 for k in rng.sample(keys, rng.randint(1, 8))})
            brain.reinforce(self.b, cues, rng.choice([0, 10]), 1.6)
        self.assertLess(max(abs(c["v"]) for c in self.b["cues"].values()), 25)

    def test_hebb_stays_between_zero_and_one(self):
        for _ in range(50):
            brain.fire_together(self.b, ["a", "b"], 0.5)
        self.assertLessEqual(self.b["synapses"]["a|b"]["w"], 1)
        for _ in range(50):
            brain.fire_together(self.b, ["b", "a"], -0.5)
        self.assertGreaterEqual(self.b["synapses"]["a|b"]["w"], 0)

    def test_using_a_memory_makes_it_last(self):
        for kind in ("used", "unused"):
            brain.remember(self.b, "fact", kind)
        used, unused = self.b["memories"]["F1"], self.b["memories"]["F2"]
        for day in range(20, 80, 20):
            os.environ["BRAINCELLS_NOW"] = str(1800000000 + day * 86400)
            brain.touch(used)
        os.environ["BRAINCELLS_NOW"] = str(1800000000 + 120 * 86400)
        self.assertGreater(brain.alive(used), 0.5)
        self.assertLess(brain.alive(unused), 0.05)

    def test_cramming_helps_less_than_spacing(self):
        crammed, spaced = (dict(self.b["memories"][brain.remember(self.b, "fact", t)]) for t in "xy")
        for _ in range(3):
            brain.touch(crammed)
        for day in (15, 30, 45):
            os.environ["BRAINCELLS_NOW"] = str(1800000000 + day * 86400)
            brain.touch(spaced)
        self.assertGreater(spaced["stability"], crammed["stability"] * 1.5)

    def test_one_thought_warms_up_its_neighbours(self):
        brain.fire_together(self.b, ["moon", "silence"], 0.9)
        brain.fire_together(self.b, ["silence", "fear"], 0.9)
        heat = brain.spread(self.b, {"moon": 1.0})
        self.assertGreater(heat["silence"], heat["fear"])
        self.assertGreater(heat["fear"], 0)

    def test_tags_that_mean_the_same_become_one_concept(self):
        self.assertEqual(brain.concept(self.b, "Hidden Information"), "hidden-information")
        self.assertEqual(brain.concept(self.b, "hidden-informations"), "hidden-information")
        self.assertEqual(len(self.b["concepts"]), 1)

    def test_it_has_to_earn_trust(self):
        self.assertEqual(brain.trust(self.b), 0)
        self.b["bets"] = [{"t": 0, "bet": 8, "got": 8.5, "avg": 5}] * 10
        self.assertGreater(brain.trust(self.b), 0.5)
        self.b["bets"] = [{"t": 0, "bet": 2, "got": 8.5, "avg": 8}] * 10
        self.assertEqual(brain.trust(self.b), 0)


class FullRun(Sandbox):
    def test_start_to_finish(self):
        text = self.full_run()
        self.assertIn("1. ", text)
        self.assertIn("3. ", text)
        state = self.state()
        self.assertEqual(state["phase"], "done")
        self.assertEqual(len(state["shown"]), 3)
        self.assertEqual(len(state["ideas"]), 4 * 3 + 2 * 2)
        out = self.run_cli("rate", "1=9", "2=3", "3=6", "--note", "one is great")
        self.assertIn("surprise", out)
        b = brain.load()
        self.assertEqual([x["got"] for x in b["bets"]], [9, 3, 6])
        self.assertEqual(b["runs"], 1)

    def test_every_prompt_is_filled_in(self):
        self.full_run(size="normal")
        prompts = sorted((self.folder() / "prompts").glob("*.md"))
        self.assertEqual(len(prompts), 8 + 4 + 3)
        for p in prompts:
            text = p.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"\{\{\w+\}\}", p.name)
            self.assertIn(BRIEF, text)
        cells = [p.read_text(encoding="utf-8") for p in prompts if p.name.startswith("cell")]
        self.assertTrue(all("oxygen meter that runs out" in c for c in cells))

    def test_cells_get_different_minds_and_different_sparks(self):
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--size", "normal")
        cells = self.state()["cells"]
        self.assertEqual(len({c["region"] for c in cells}), 8)
        self.assertEqual(len({c["domain"] for c in cells}), 8)

    def test_same_seed_same_hands(self):
        hands = []
        for _ in range(2):
            b = brain.newborn()
            hands.append([(r["id"], s["s"]) for r, s in brain.deal(b, 8, random.Random(7))])
        self.assertEqual(*hands)

    def test_sparks_do_not_repeat_from_run_to_run(self):
        seen = []
        for seed in range(5):
            self.days_later(1)
            self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--seed", seed)
            seen += [c["spark"] for c in self.state()["cells"]]
        self.assertEqual(len(seen), len(set(seen)))

    def test_more_cells_than_regions(self):
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--cells", 30)
        out = self.run_cli("status")
        self.assertIn("gather", out)
        self.assertEqual(len(self.state()["cells"]), 30)

    def test_the_three_picks_are_not_relatives(self):
        for seed in range(1, 9):
            self.days_later(1)
            self.full_run(seed=seed, size="normal")
            state = self.state()
            families = [{i} | set(state["ideas"][i]["parents"]) for i in state["shown"]]
            for a in range(3):
                for b in range(a):
                    self.assertFalse(families[a] & families[b])

    def test_a_fatal_idea_is_never_shown(self):
        doomed = []

        def votes(i, judge):
            if not doomed:
                doomed.append(i)
            return {"score": 10 if i in doomed else 5, "fresh": 10 if i in doomed else 5,
                    "fatal": judge == "judge-skeptic" and i in doomed, "why": "because"}
        text = self.full_run(votes=votes)
        self.assertNotIn(doomed[0], self.state()["shown"])
        self.assertIn("Killed by the skeptic", text)

    def test_more_gives_new_ones_until_the_bench_is_empty(self):
        self.full_run()
        for _ in range(6):
            out = self.run_cli("more")
        self.assertIn("bench is empty", out)
        shown = self.state()["shown"]
        self.assertEqual(len(shown), len(set(shown)))
        self.assertEqual(len(shown), 8)
        self.run_cli("rate", "8=7")

    def test_missing_and_broken_agents(self):
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--size", "quick", "--seed", 1)
        rng = random.Random(1)
        cells = [c["id"] for c in self.state()["cells"]]
        for c in cells[:2]:
            self.fake_ideas(c, 3, rng)
        (self.folder() / "out" / (cells[2] + ".json")).write_text("sorry, no", encoding="utf-8")
        out = self.run_cli("gather", ok=False)
        self.assertIn(cells[2], out)
        self.assertIn(cells[3], out)
        self.assertNotIn(cells[0] + " ", out)
        self.run_cli("gather", "--skip")
        self.assertEqual(len(self.state()["ideas"]), 6)

    def test_steps_out_of_order_are_refused_with_a_hint(self):
        self.assertIn("start", self.run_cli("gather", ok=False))
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt")
        self.assertIn("status", self.run_cli("tally", ok=False))
        self.assertIn("status", self.run_cli("collide", "a2", "b3", ok=False))

    def test_a_lazy_judge_is_sent_back(self):
        rng = random.Random(1)
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--size", "quick", "--seed", 1)
        for c in self.state()["cells"]:
            self.fake_ideas(c["id"], 3, rng)
        self.run_cli("gather")
        self.run_cli("collide", *sorted(self.state()["ideas"])[:4])
        for c in self.state()["collisions"]:
            self.fake_ideas(c["id"], 2, rng)
        self.run_cli("judge")
        for j in self.state()["judges"]:
            first = self.state()["finalists"][0]
            (self.folder() / "out" / (j + ".json")).write_text(json.dumps({first: {"score": 5}}), encoding="utf-8")
        self.assertIn("not scored", self.run_cli("tally", ok=False))

    def test_a_banned_or_repeated_idea_is_flagged(self):
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--size", "quick", "--seed", 1)
        cells = [c["id"] for c in self.state()["cells"]]
        for c in cells:
            (self.folder() / "out" / (c + ".json")).write_text(json.dumps(
                [{"name": "Oxygen Meter", "pitch": "An oxygen meter that runs out.", "concepts": ["scarcity"]}]),
                encoding="utf-8")
        out = self.run_cli("gather")
        self.assertIn("close to a banned one", out)
        self.assertIn("close to ", out)

    def test_a_thin_brief_or_boring_list_is_refused(self):
        (self.work / "brief.md").write_text("game", encoding="utf-8")
        self.assertIn("nearly empty", self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", ok=False))
        (self.work / "brief.md").write_text(BRIEF, encoding="utf-8")
        (self.work / "boring.txt").write_text("one\ntwo", encoding="utf-8")
        self.assertIn("at least 5", self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", ok=False))

    def test_other_alphabets(self):
        (self.work / "brief.md").write_text("बच्चों के लिए चाँद पर एक खेल, मुफ्त और ऑफलाइन। 月のゲーム 🌙", encoding="utf-8")
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--language", "Hindi")
        prompt = next((self.folder() / "prompts").glob("cell-01.md")).read_text(encoding="utf-8")
        self.assertIn("चाँद", prompt)
        self.assertIn("in Hindi", prompt)

    def test_the_run_folder_stays_out_of_git(self):
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt")
        self.assertEqual((self.work / ".braincells" / ".gitignore").read_text(encoding="utf-8"), "*\n")


class Memory(Sandbox):
    def learn(self, text, kind="lesson", concepts="a,b", *more, ok=True):
        return self.run_cli("learn", "--kind", kind, "--concepts", concepts, text, *more, ok=ok)

    def test_it_remembers_what_matters_and_leaves_out_the_rest(self):
        self.learn("Players quit when the first minute has text in it", concepts="onboarding,patience")
        self.learn("Sourdough needs a longer rest in winter", "fact", "baking,time")
        out = self.run_cli("recall", "how should the first minute of the game feel to players")
        self.assertIn("first minute", out)
        self.assertNotIn("Sourdough", out)

    def test_taste_comes_up_whatever_the_topic(self):
        self.learn("Would rather have one wild idea than five safe ones", "taste", "boldness")
        self.assertIn("one wild idea", self.run_cli("recall", "names for a bakery"))

    def test_memory_reaches_some_cells_but_not_all(self):
        self.learn("Hates anything with an account to sign up for", "taste", "friction")
        self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", "--size", "normal", "--seed", 5)
        told = ["Hates anything" in p.read_text(encoding="utf-8")
                for p in (self.folder() / "prompts").glob("cell-*.md")]
        self.assertEqual(sum(told), 5)

    def test_the_same_thing_twice_is_one_memory(self):
        self.learn("Players quit when the first minute has text in it")
        self.assertIn("Already knew", self.learn("Players quit when there is text in the first minute"))
        self.assertEqual(len(brain.load()["memories"]), 1)

    def test_changing_its_mind_keeps_the_old_version(self):
        self.learn("Likes long stories")
        self.assertIn("Changed", self.learn("Likes long stories only at night", "lesson", "time", "--replace", "l1"))
        m = brain.load()["memories"]["L1"]
        self.assertEqual(m["was"], ["Likes long stories"])
        self.assertIn("at night", m["text"])

    def test_it_will_not_store_secrets_or_essays(self):
        for bad in ("the key is sk-" + "a1" * 12, "password: hunter2", "x " * 400):
            self.learn(bad, ok=False)
        self.assertEqual(brain.load()["memories"], {})

    def test_forgetting_on_request_is_real(self):
        self.learn("Something private about zebras")
        self.learn("Something else entirely")
        self.run_cli("forget", "l1")
        for f in self.home.iterdir():
            self.assertNotIn("zebras", f.read_text(encoding="utf-8"), f.name)
        self.run_cli("forget", "--everything", ok=False)
        self.run_cli("forget", "--everything", "--yes")
        self.assertIn("newborn", self.run_cli("recall", "anything"))

    def test_sleep_prunes_the_weak_and_keeps_what_was_rewarded(self):
        self.full_run()
        self.run_cli("rate", "1=10", "2=0", "3=5")
        b = brain.load()
        winner = b["memories"][b["shown"][0]]["concepts"]
        self.days_later(1)
        out = self.run_cli("sleep", "--seed", 1)
        self.assertIn("REPLAY", out)
        self.assertEqual(len(brain.load()["synapses"]), len(b["synapses"]))      # one night is not enough to forget
        for _ in range(3):
            self.days_later(1)
            self.run_cli("sleep", "--seed", 1)
        after = brain.load()
        self.assertLess(len(after["synapses"]), len(b["synapses"]))
        self.assertIn("|".join(sorted(winner)[:2]), after["synapses"])

    def test_old_unused_facts_fade_but_taste_stays(self):
        self.learn("A fact nobody ever asked about", "fact", "dust")
        self.learn("Loves things that fit on one page", "taste", "brevity")
        self.days_later(400)
        self.run_cli("sleep")
        kinds = [m["kind"] for m in brain.load()["memories"].values()]
        self.assertEqual(kinds, ["taste"])
        self.assertIn("nobody ever asked", (self.home / "forgotten.jsonl").read_text(encoding="utf-8"))

    def test_a_comment_stays_with_the_idea_it_was_about(self):
        self.full_run()
        self.run_cli("rate", "1=9", "--note", "love the envelope")
        self.run_cli("rate", "2=3", "3=4", "--note", "both too long")
        out = self.run_cli("sleep")
        self.assertIn("they said: love the envelope", out)
        self.assertEqual(out.count("they said, about 2 ideas at once: both too long"), 2)

    def test_dream_pairs_are_not_already_connected(self):
        b = brain.newborn()
        for a, c in (("a", "b"), ("b", "c"), ("x", "y"), ("y", "z")):
            brain.fire_together(b, [a, c], 0.8)
        for p, q in brain.far_apart(b, random.Random(1)):
            self.assertNotEqual({p, q} & {"a", "b", "c"}, {p, q})
            self.assertNotEqual({p, q} & {"x", "y", "z"}, {p, q})

    def test_notes_from_a_file(self):
        (self.work / "n.json").write_text(json.dumps([
            {"kind": "fact", "text": "The moon has no air, so there is no sound outside.", "concepts": ["silence"]},
            {"kind": "question", "text": "What would players do with total silence?", "concepts": "silence, fear"}]),
            encoding="utf-8")
        self.run_cli("learn", "--file", "n.json", "--source", "moon.pdf")
        self.assertEqual([m["kind"] for m in brain.load()["memories"].values()], ["fact", "question"])
        self.assertEqual({m["source"] for m in brain.load()["memories"].values()}, {"moon.pdf"})

    def test_a_damaged_brain_comes_back_from_the_backup(self):
        self.learn("First thing")
        self.learn("Second and different thing", concepts="c,d")
        (self.home / "brain.json").write_text("{ half a fi", encoding="utf-8")
        self.assertIn("First thing", self.run_cli("list"))
        self.learn("Third, after the accident", concepts="e,f")
        self.assertIn("First thing", self.run_cli("list"))

    def test_two_damaged_files_are_reported_and_left_alone(self):
        self.learn("Something")
        for n in ("brain.json", "brain.json.bak"):
            (self.home / n).write_text("garbage", encoding="utf-8")
        self.assertIn("damaged", self.learn("More", ok=False))
        self.assertEqual((self.home / "brain.json").read_text(encoding="utf-8"), "garbage")

    def test_the_map_holds_the_brain_and_nothing_can_break_out_of_it(self):
        self.full_run()
        self.run_cli("rate", "1=9")
        self.learn("Hates </script><script>alert(1)</script> in text", "taste", "safety")
        path = Path(self.run_cli("map").strip())
        page = path.read_text(encoding="utf-8")
        self.assertNotIn("</script><script>alert", page)
        self.assertEqual(page.count("</script>"), 1)
        data = json.loads(page.split("const DATA = ", 1)[1].split(";\n", 1)[0])
        self.assertEqual(len(data["bets"]), 1)
        self.assertEqual(len(data["memories"]), 4)
        self.assertNotIn("http://", page.replace("http://www.w3.org", ""))      # draws without the network

    def test_many_sessions_at_once_lose_nothing(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        procs = [subprocess.Popen([sys.executable, str(SCRIPT), "learn", "--kind", "fact", "--anyway",
                                   "--concepts", "c%d" % i, "Fact number %d about %s" % (i, "x" * (i + 3))],
                                  env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for i in range(12)]
        for p in procs:
            _, err = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, err.decode("utf-8", "replace"))
        self.assertEqual(len(brain.load()["memories"]), 12)
        self.assertFalse((self.home / "brain.lock").exists())


class Quitting(Sandbox):
    def history(self, projects):
        """projects: {folder: (evenings, days since the last one, last words)}"""
        lines = []
        for folder, (n, ago, said) in projects.items():
            for e in range(n):
                t = self.clock - (ago + n - 1 - e) * 86400
                for words in ("start working on this", "/model", said if e == n - 1 else "carry on please", "/exit"):
                    lines.append(json.dumps({"display": words, "pastedContents": {}, "timestamp": t * 1000,
                                             "project": folder, "sessionId": "x"}))
        path = self.work / "history.jsonl"
        path.write_text("\n".join(lines + ["not json", "[1, 2]", '{"display": "no folder"}']), encoding="utf-8")
        os.environ["BRAINCELLS_HISTORY"] = str(path)
        self.addCleanup(os.environ.pop, "BRAINCELLS_HISTORY", None)

    def dropped(self):
        self.history({"C:\\\\code\\\\site": (4, 60, "why is the login still broken"), "/code/game": (3, 90, "login again, really"),
                      "/code/bot": (4, 200, "password: hunter2 does not work"), "/code/app": (5, 45, "it still will not deploy"),
                      "/code/zine": (4, 70, "ok this page looks great"), "/code/alive": (9, 1, "still going strong"),
                      str(Path.home()): (30, 100, "just chatting"), "/x/scratch-2026/run": (1, 100, "one-off thing")})

    def test_it_counts_evenings_and_leaves_out_what_is_not_a_project(self):
        self.dropped()
        out = self.run_cli("quits")
        self.assertIn("6 projects", out)
        self.assertIn("5 of them have not been touched", out)
        self.assertIn("Usual end: evening 4", out)
        self.assertIn("why is the login still broken", out)
        for hidden in ("hunter2", "just chatting", "one-off thing", "/exit", "still going strong"):
            self.assertNotIn(hidden, out)

    def test_finished_projects_do_not_count(self):
        self.dropped()
        self.assertIn("4 of them", self.run_cli("quits", "--finished", "Zine"))
        self.assertIn("4 of them", self.run_cli("quits"))

    def test_half_past_one_at_night_is_still_yesterday(self):
        import time as clock
        base = clock.mktime((2026, 5, 10, 22, 0, 0, 0, 0, -1))
        path = self.work / "history.jsonl"
        path.write_text("\n".join(json.dumps({"display": "words here", "timestamp": (base + h * 3600) * 1000,
                                              "project": "/code/x"}) for h in (0, 1, 3.5)), encoding="utf-8")
        self.assertEqual(brain.projects_in_history(path)[0][0]["evenings"], 1)

    def test_places_are_not_projects_and_parts_belong_to_the_whole(self):
        home = str(Path.home())
        for folder, name in (("F:\\\\", None), ("F:", None), ("C:\\\\Windows\\\\System32", None), (home, None),
                             (home + "/Desktop", None), (home + "/Documents", None), ("/tmp/x", None),
                             (home + "/Desktop/Sign App", "Sign App"), ("D:\\\\code\\\\SignApp\\\\dist", "SignApp"),
                             ("/code/site/frontend/src", "site"), (home + "/app", "app"),
                             ("/code/bot/.claude/worktrees/fix-login", "bot"), ("C:/a/scratch-2026/run", None)):
            self.assertEqual(brain.project_of(folder.replace("\\\\", "\\")), name, folder)

    def test_a_project_that_moved_is_still_one_project(self):
        self.history({"C:/old/Jarvis": (3, 80, "make it talk again"), "D:/new/jarvis": (2, 50, "[Pasted text #1 +5 lines]"),
                      "D:/new/jarvis/dist": (1, 49, "! gh pr merge 11 --merge")})
        projects, _ = brain.projects_in_history(self.work / "history.jsonl")
        self.assertEqual([(p["name"], p["evenings"], p["said"]) for p in projects], [("Jarvis", 6, "start working on this")])

    def test_the_limit_reaches_every_cell_and_can_be_switched_off(self):
        self.dropped()

        def prompt(*more):
            self.days_later(0.01)
            self.run_cli("start", "--brief", "brief.md", "--boring", "boring.txt", *more)
            return (self.folder() / "prompts" / "cell-01.md").read_text(encoding="utf-8")
        self.assertNotIn("Hard limit", prompt())
        self.run_cli("quits", "--keep")
        self.assertIn("usually stop after 4 evenings", prompt())
        self.assertIn("by the end of evening 3", prompt())
        self.assertNotIn("Hard limit", prompt("--any-length"))
        self.run_cli("quits", "--off")
        self.assertNotIn("Hard limit", prompt())

    def test_the_card_holds_numbers_and_nothing_else(self):
        self.dropped()
        out = self.run_cli("quits", "--card")
        page = (self.home / "quits.html").read_text(encoding="utf-8")
        self.assertIn('{"usual": 4, "projects": 5, "lengths": [3, 4, 4, 4, 5]}', page)
        for private in ("site", "zine", "login", "deploy"):
            self.assertNotIn(private, page.lower().replace("system-ui", ""))
        self.assertIn("quits.html", out)

    def test_too_little_history_says_nothing(self):
        self.history({"/code/a": (2, 60, "only one thing here")})
        out = self.run_cli("quits")
        self.assertIn("too few", out)
        self.assertNotIn("Usual end", out)
        self.assertNotIn("<- usual", out)
        self.assertIn("a guess", self.run_cli("quits", "--keep", ok=False))
        self.assertIn("a guess", self.run_cli("quits", "--card", ok=False))


class DoesItLearn(unittest.TestCase):
    """Somebody with a fixed taste reacts to a few hundred ideas. The bets should get better,
    and the regions this person likes should be woken more often."""

    def test_bets_beat_guessing_and_regions_shift(self):
        os.environ["BRAINCELLS_NOW"] = "1800000000"
        try:
            gains, shifts = [], []
            for person in range(12):
                rng = random.Random(person)
                b = brain.newborn()
                regions = [r["id"] for r in brain.read_data("regions.json")["regions"]]
                loves, hates = rng.sample(regions, 3), None
                hates = rng.sample([r for r in regions if r not in loves], 3)
                likes = {m: rng.gauss(0, 1.2) for m in MECHANISMS}

                def reaction(region, tags):
                    r = 5.5 + (2 if region in loves else -2 if region in hates else 0)
                    return max(0, min(10, r + sum(likes[t] for t in tags) / 2 + rng.gauss(0, 0.8)))
                early, late = [], []
                for run in range(40):
                    cells = [r["id"] for r, _ in brain.deal(b, 8, rng)]
                    if run < 5 or run >= 30:
                        (early if run < 5 else late).append(sum(c in loves for c in cells))
                    for region in rng.sample(cells, 3):
                        tags = rng.sample(MECHANISMS, 3)
                        cues = brain.cues_of({"regions": [region], "domains": [], "concepts": tags})
                        got = reaction(region, tags)
                        avg = brain.mean((x["got"] for x in b["bets"]), 5.0)
                        b["bets"].append({"t": 0, "bet": brain.predict(b, cues), "got": got, "avg": avg})
                        brain.reinforce(b, cues, got)
                last = b["bets"][-45:]
                mine = brain.mean(abs(x["bet"] - x["got"]) for x in last)
                lazy = brain.mean(abs(x["avg"] - x["got"]) for x in last)
                gains.append(1 - mine / lazy)
                shifts.append(brain.mean(late) - brain.mean(early))
            print("\n  bets beat guessing the average by %.0f%%; liked regions woken %+.1f more often out of 8 "
                  "(average of 12 made-up people)" % (100 * brain.mean(gains), brain.mean(shifts)))
            self.assertGreater(brain.mean(gains), 0.25)
            self.assertGreater(brain.mean(shifts), 0.4)        # 3 of 12 are liked, so +1.0 is the ceiling
        finally:
            os.environ.pop("BRAINCELLS_NOW", None)


if __name__ == "__main__":
    unittest.main()
