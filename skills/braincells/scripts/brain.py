#!/usr/bin/env python3
"""brain.py: the memory and the bookkeeping behind /braincells.

Claude does the thinking. This file does what a language model is bad at: real
randomness, remembering between sessions, forgetting on schedule, and keeping an
honest score of its own predictions.

An idea run, in order:
    brain.py recall "a co-op game on the moon"      what it already knows that matters here
    brain.py start --brief brief.md --boring boring.txt [--size quick|normal|wild]
    brain.py gather                                 collect the cells' ideas, flag the repeats
    brain.py collide k7 p3 m2 ...                   smash the chosen ones together
    brain.py judge                                  put everything in front of three judges
    brain.py tally                                  three ideas to show, bets sealed
    brain.py more                                   three more from the same run
    brain.py rate 1=9 2=4 3=7                       learn from the reaction

Any time:
    brain.py learn --kind taste --concepts a,b "..."    remember one thing
    brain.py sleep                                      strengthen, prune, dream
    brain.py map [--open]                               draw the brain as a web page
    brain.py quits [--keep] [--card]                    how many evenings this person lasts on a project
    brain.py list | forget ID | status

The brain is one JSON file, ~/.claude/braincells/brain.json (set BRAINCELLS_HOME to
move it). Each run has a folder under .braincells/ in the current directory. This
script never touches the network. Python 3.8+, standard library only.
"""
import argparse
import contextlib
import difflib
import itertools
import json
import math
import os
import random
import re
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DATA = HERE / "data"
TEMPLATES = HERE / "templates"

SIZES = {"quick": (4, 2), "normal": (8, 4), "wild": (16, 8)}   # cells, collisions
IDEAS_PER_CELL = 3
MAX_CELLS = 40
WAVE = 10                  # sub-agents to launch in one message
DAY = 86400

# kind: (letter, days until a memory that is never used has mostly faded, what it is)
KINDS = {
    "taste": ("T", 60, "what this person likes and dislikes"),
    "lesson": ("L", 45, "a rule learned from something that happened"),
    "fact": ("F", 30, "something true, and where it came from"),
    "question": ("Q", 20, "something nobody knows yet"),
    "dream": ("D", 7, "a strange connection made while asleep"),
    "idea": ("I", 10, "an idea that was shown"),
}


class BrainError(Exception):
    """Something the caller can fix. Printed without a traceback."""


def now():
    return int(os.environ.get("BRAINCELLS_NOW") or time.time())


def clamp(x, low, high):
    return max(low, min(high, x))


def mean(xs, default=0.0):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else default


# ------------------------------------------------------------------ files

def home():
    if os.environ.get("BRAINCELLS_HOME"):
        return Path(os.environ["BRAINCELLS_HOME"]).expanduser()
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config).expanduser() if config else Path.home() / ".claude") / "braincells"


def write_atomic(path, text):
    """Write next to the target and swap, so a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("%s.%d.tmp" % (path.name, os.getpid()))
    tmp.write_bytes(text.encode("utf-8"))
    for attempt in range(40):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:          # Windows: somebody has it open for a moment
            if attempt == 39:
                raise
            time.sleep(0.05)


def read_text(path, what):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as err:
        raise BrainError("Cannot read %s at %s (%s)." % (what, path, err.strerror or err))
    except UnicodeDecodeError:
        return Path(path).read_text(encoding="utf-8-sig", errors="replace")


def read_data(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


@contextlib.contextmanager
def lock():
    """One writer at a time, across every open Claude session."""
    path = home() / "brain.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + 15
    while True:
        try:
            os.close(os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except (FileExistsError, PermissionError):
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > 60:      # left behind by a crash
                    path.unlink()
                    continue
            if time.time() > deadline:
                raise BrainError("Another session is using the brain. Try again in a moment, or delete %s."
                                 % path)
            time.sleep(0.05)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            path.unlink()


def newborn():
    return {"v": 1, "born": now(), "runs": 0, "naps": 0, "slept": now(), "count": {},
            "cues": {}, "concepts": {}, "synapses": {}, "memories": {}, "bets": [],
            "seen": [], "sparks_used": [], "shown": []}


def load():
    path = home() / "brain.json"
    backup = path.with_name("brain.json.bak")
    if not path.exists() and not backup.exists():
        return newborn()
    for file in (path, backup):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("memories"), dict):
            if file is backup:
                print("Note: brain.json could not be read, so this is the backup from one step earlier.",
                      file=sys.stderr)
            brain = newborn()
            brain.update(data)
            return brain
    raise BrainError("The brain file is damaged and so is its backup. Nothing was overwritten. Look at %s."
                     % path)


def save(brain, forget_backup=False):
    path = home() / "brain.json"
    if path.exists() and not forget_backup:
        with contextlib.suppress(OSError, ValueError):
            json.loads(path.read_text(encoding="utf-8"))     # never back up a damaged file
            shutil.copyfile(str(path), str(path.with_name("brain.json.bak")))
    text = json.dumps(brain, ensure_ascii=False, indent=1)
    write_atomic(path, text)
    if forget_backup:
        write_atomic(path.with_name("brain.json.bak"), text)


# ------------------------------------------------------------------ words

STOP = set("""a about above after again all also am an and any are as at be because been before being
below between both but by can could did do does doing down during each every few for from further get
gets had has have having he her here hers him his how i if in into is it its itself just like make
makes me more most my no nor not now of off on once one only or other our out over own per same she so
some such than that the their them then there these they this those through to too under until up very
was we were what when where which while who whom why will with would you your""".split())


def stem(word):
    """Crude on purpose. It only has to see that 'games' and 'game' are the same word."""
    for end in ("ings", "ing", "ies", "ied", "ers", "er", "ed", "es", "ly", "s"):
        if word.endswith(end) and len(word) - len(end) >= 3 and not (end == "s" and word.endswith("ss")):
            word = word[:-len(end)] + ("y" if end in ("ies", "ied") else "")
            break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    if len(word) > 3 and word[-1] == word[-2]:
        word = word[:-1]
    return word


def stems(text):
    return [stem(w) for w in re.findall(r"[^\W_]+", str(text).lower()) if len(w) > 1 and w not in STOP]


class Likeness:
    """How alike two texts are, 0 to 1. Rare words count for more (TF-IDF, cosine)."""

    def __init__(self, texts):
        self.n = max(1, len(texts))
        self.df = {}
        for text in texts:
            for w in set(stems(text)):
                self.df[w] = self.df.get(w, 0) + 1

    def vector(self, text):
        v = {}
        for w in stems(text):
            v[w] = v.get(w, 0.0) + 1.0
        for w in v:
            v[w] = (1 + math.log(v[w])) * math.log(1 + (self.n + 1) / (self.df.get(w, 0) + 1))
        size = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / size for w, x in v.items()}

    def of(self, a, b):
        a = a if isinstance(a, dict) else self.vector(a)
        b = b if isinstance(b, dict) else self.vector(b)
        if len(b) < len(a):
            a, b = b, a
        return sum(x * b.get(w, 0.0) for w, x in a.items())


def loose_json(text):
    """Agents sometimes wrap their JSON in prose or a code fence. Dig it out."""
    text = text.strip().lstrip("\ufeff")
    tries = [text]
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        tries.append(fence.group(1))
    starts = [i for i in (text.find("["), text.find("{")) if i >= 0]
    if starts:
        tries.append(text[min(starts):max(text.rfind("]"), text.rfind("}")) + 1])
    for t in tries:
        for candidate in (t, re.sub(r",(\s*[\]}])", r"\1", t)):
            try:
                return json.loads(candidate, strict=False)
            except ValueError:
                pass
    raise BrainError("not readable JSON")


def render(template, **values):
    """Fill {{placeholders}} in one pass, so braces inside the values are left alone."""
    text = (TEMPLATES / template).read_text(encoding="utf-8")
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(values[m.group(1)]), text)


def short(text, width):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[:width - 3].rstrip() + "..."


# ------------------------------------------------------------------ concepts and synapses

def match(brain, raw):
    """The concept a tag stands for: one the brain already has if they agree, else the tag itself."""
    tag = "-".join(re.findall(r"[^\W_]+", str(raw).lower())[:4])
    known = brain["concepts"]
    if not tag or tag in known:
        return tag
    root = sorted(stems(tag))
    twin = next((c for c in known if root and sorted(stems(c)) == root), None)
    near = difflib.get_close_matches(tag, known, 1, 0.9)
    return twin or (near[0] if near else tag)


def concept(brain, raw):
    """Match a tag and make sure the brain has it."""
    tag = match(brain, raw)
    if not tag:
        return None
    node = brain["concepts"].setdefault(tag, {"n": 0, "born": now()})
    node["n"] += 1
    node["last"] = now()
    return tag


def concepts_of(brain, raws, most=6):
    out = []
    for raw in raws or ():
        tag = concept(brain, raw)
        if tag and tag not in out:
            out.append(tag)
    return out[:most]


def fire_together(brain, tags, reward):
    """Hebb's rule: what fires together, wires together. reward runs from -1 to 1."""
    for a, b in itertools.combinations(sorted(set(tags)), 2):
        s = brain["synapses"].setdefault(a + "|" + b, {"w": 0.0, "t": now(), "good": 0})
        s["w"] = round(s["w"] + reward * (1 - s["w"]) if reward >= 0 else s["w"] * (1 + reward), 4)
        s["t"] = now()
        if reward > 0.1:
            s["good"] = now()


def links(brain):
    out = {}
    for key, s in brain["synapses"].items():
        a, b = key.split("|")
        out.setdefault(a, {})[b] = s["w"]
        out.setdefault(b, {})[a] = s["w"]
    return out


def spread(brain, seeds, hops=2, fade=0.6):
    """Spreading activation: warm up a few concepts and see what they warm up in turn."""
    wired = links(brain)
    heat, edge = dict(seeds), dict(seeds)
    for _ in range(hops):
        following = {}
        for c, h in edge.items():
            for d, w in wired.get(c, {}).items():
                following[d] = max(following.get(d, 0.0), h * w * fade)
        for d, h in following.items():
            heat[d] = max(heat.get(d, 0.0), h)
        edge = following
    return heat


# ------------------------------------------------------------------ memories

def alive(memory):
    """The forgetting curve: 1 when fresh, falling towards 0. Slower for well-used memories."""
    return math.exp(-max(0, now() - memory["last"]) / DAY / memory["stability"])


def touch(memory, strength=1.0):
    """Using a memory makes it last longer, and most of all when it was nearly gone."""
    grow = 0.1 + 0.9 * (1 - alive(memory))
    memory["stability"] = round(min(3650, memory["stability"] * (1 + strength * grow)), 2)
    memory["last"] = now()
    memory["recalls"] = memory.get("recalls", 0) + 1


def remember(brain, kind, text, raw_concepts=(), **extra):
    letter, days, _ = KINDS[kind]
    brain["count"][letter] = brain["count"].get(letter, 0) + 1
    mid = "%s%d" % (letter, brain["count"][letter])
    tags = concepts_of(brain, raw_concepts)
    memory = {"kind": kind, "text": " ".join(text.split()), "concepts": tags, "born": now(),
              "last": now(), "stability": days, "recalls": 0}
    memory.update(extra)
    brain["memories"][mid] = memory
    fire_together(brain, tags, 0.10)
    return mid


def recall(brain, query, most=8, kinds=None):
    """Memories that matter for this query: by wording, by association, and by how alive they are."""
    memories = {i: m for i, m in brain["memories"].items() if not kinds or m["kind"] in kinds}
    if not memories:
        return []
    asked = set(stems(query))
    seeds = {}
    for c in brain["concepts"]:
        parts = set(stems(c))
        if parts and parts & asked:
            seeds[c] = len(parts & asked) / len(parts)
    heat = spread(brain, seeds)
    like = Likeness([m["text"] + " " + " ".join(m["concepts"]) for m in memories.values()] + [query])
    target = like.vector(query)
    scored = []
    for mid, m in memories.items():
        cold = 1.0
        for c in m["concepts"]:
            cold *= 1 - min(1.0, heat.get(c, 0.0))
        score = 0.55 * like.of(target, m["text"] + " " + " ".join(m["concepts"])) + 0.45 * (1 - cold)
        if m["kind"] == "taste":
            score += 0.25                       # taste matters whatever the topic is
        elif m["kind"] == "lesson":
            score += 0.10
        elif m["kind"] == "idea" and m.get("rating") is not None and score > 0.05:
            score += 0.08 * abs(m["rating"] - 5) / 5
        score *= 0.35 + 0.65 * alive(m)
        if score >= 0.08:
            scored.append((score, mid))
    scored.sort(key=lambda s: (-s[0], s[1]))
    out, tastes = [], 0
    for _, mid in scored:
        if memories[mid]["kind"] == "taste":
            tastes += 1
            if tastes > math.ceil(most * 0.6):      # leave room for what is about this topic
                continue
        out.append(mid)
    return out[:most]


def describe(mid, memory):
    label = memory["kind"]
    if label == "idea" and memory.get("rating") is None:
        label = "past idea, never rated"
    elif label == "idea":
        label = "past idea, they gave it %g out of 10%s" % (
            memory["rating"], " after really trying it" if memory.get("real") else "")
    return "[%s] %s: %s" % (mid, label, memory["text"])


# ------------------------------------------------------------------ learning from surprise

def cue(brain, key):
    return brain["cues"].get(key) or {"v": 5.0 if key == "context" else 0.0, "n": 0}


def cues_of(idea):
    """What an idea is made of, as far as the learner can see, and how strongly each part counts."""
    cues = {"context": 1.0}
    for region in idea.get("regions", ()):
        cues["region:" + region] = 1.0 / len(idea["regions"])
    for domain in idea.get("domains", ()):
        cues["spark:" + domain] = 0.6 / len(idea["domains"])
    if idea.get("parents"):
        cues["born:collision"] = 0.6
    for c in idea.get("concepts", ()):
        cues["concept:" + c] = 0.7
    return cues


def predict(brain, cues):
    return clamp(sum(cue(brain, k)["v"] * s for k, s in cues.items()), 0.0, 10.0)


def reinforce(brain, cues, got, weight=1.0):
    """Rescorla and Wagner, 1972: change the expectation by how wrong it was.

    The step grows with the size of the surprise (Pearce and Hall, 1980), so a reaction
    it saw coming teaches it almost nothing, and one it did not see coming teaches a lot.
    """
    miss = got - sum(cue(brain, k)["v"] * s for k, s in cues.items())
    rate = min(0.9, (0.25 + 0.35 * min(1.0, abs(miss) / 5)) * weight)
    total = sum(s * s for s in cues.values())
    for k, s in cues.items():
        c = brain["cues"].setdefault(k, dict(cue(brain, k)))
        c["v"] = round(c["v"] + rate * miss * s / total, 4)
        c["n"] += 1


def trust(brain):
    """How much its bets should count, 0 to 0.8. It has to beat 'always guess their average' first."""
    recent = brain["bets"][-30:]
    if len(recent) < 8:
        return 0.0
    mine = mean(abs(b["bet"] - b["got"]) for b in recent)
    lazy = mean(abs(b["avg"] - b["got"]) for b in recent)
    return clamp(1 - mine / lazy, 0.0, 0.8) if lazy else 0.0


# ------------------------------------------------------------------ runs

def open_run(args):
    if getattr(args, "run", None):
        folder = Path(args.run)
    else:
        folder = None
        local = Path.cwd() / ".braincells" / "LATEST"
        for pointer in (local, home() / "LATEST"):
            if pointer.exists():
                target = Path(pointer.read_text(encoding="utf-8").strip())
                folder = target if target.is_absolute() else pointer.parent / target
                if (folder / "run.json").exists():
                    break
                folder = None
    if folder is None or not (folder / "run.json").exists():
        raise BrainError("There is no run here yet. Begin with: brain.py start --brief FILE --boring FILE")
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    run["_dir"] = folder.resolve()
    return run


def save_run(run):
    data = {k: v for k, v in run.items() if not k.startswith("_")}
    write_atomic(run["_dir"] / "run.json", json.dumps(data, ensure_ascii=False, indent=1))


def new_codes(run, n):
    """Short names that say nothing about where an idea came from."""
    pool = [a + b for a in "abcdefghjkmnpqrstuvwxyz" for b in "23456789"]
    random.Random(run["seed"]).shuffle(pool)
    return [c for c in pool if c not in run["ideas"]][:n]


def read_ideas(path):
    if not path.exists():
        raise BrainError("nothing written")
    data = loose_json(path.read_text(encoding="utf-8-sig", errors="replace"))
    if isinstance(data, dict):
        data = data.get("ideas") if isinstance(data.get("ideas"), list) else [data]
    ideas = []
    for item in data if isinstance(data, list) else ():
        if not isinstance(item, dict) or not item.get("name") or not item.get("pitch"):
            continue
        tags = item.get("concepts") or []
        idea = {k: " ".join(str(item.get(k) or "").split())[:cap] for k, cap in
                (("name", 80), ("pitch", 500), ("how", 2500), ("breaks", 600), ("test", 1000))}
        idea["concepts"] = [str(t) for t in (tags.split(",") if isinstance(tags, str) else tags)][:6]
        ideas.append(idea)
    if not ideas:
        raise BrainError("no ideas in it")
    return ideas


def launch(run, jobs, wave_name, then):
    """Print the sub-agents to start, in waves, and what to run afterwards."""
    waves = [jobs[i:i + WAVE] for i in range(0, len(jobs), WAVE)]
    print("The prompt for each agent, with its own name filled in:\n"
          "Read \"%s/NAME.md\" and follow it exactly. It is your whole brief.\n" % (run["_dir"] / "prompts").as_posix())
    for i, wave in enumerate(waves):
        part = "" if len(waves) == 1 else ", part %d of %d (wait for these before the next part)" % (
            i + 1, len(waves))
        print("%s%s. Start %s in one message:" % (
            wave_name, part, "this 1 agent" if len(wave) == 1 else "all %d agents" % len(wave)))
        for job, label in wave:
            print("  %-14s %s" % (job, label))
        print()
    print("When every one of them has replied: brain.py %s" % then)


def absent(run, jobs, reader):
    """Read each job's output. Returns {job: data} and [(job, reason)] for the ones that failed."""
    good, bad = {}, []
    for job in jobs:
        try:
            good[job] = reader(run["_dir"] / "out" / (job + ".json"))
        except BrainError as err:
            bad.append((job, str(err)))
    return good, bad


def complain(run, bad, command):
    print("Not ready: %d still to come." % len(bad))
    for job, reason in bad:
        print("  %-14s %s" % (job, reason))
    print("\nIf those agents are still working, wait for them. If they have finished, start them once more with\n"
          "the same prompt (Read \"%s/NAME.md\" and follow it exactly. It is your whole brief.).\n"
          "If they fail twice, go on without them: brain.py %s --skip" % (
              (run["_dir"] / "prompts").as_posix(), command))
    return 1


def memory_lines(brain, ids):
    return "\n".join("- " + describe(i, brain["memories"][i]) for i in ids if i in brain["memories"])


def vocabulary(brain, query):
    """Tags the brain already uses. Reusing them is what lets it generalise between runs."""
    heat = spread(brain, {c: 1.0 for c in brain["concepts"] if set(stems(c)) & set(stems(query))})
    best = sorted(brain["concepts"], key=lambda c: (-heat.get(c, 0), -brain["concepts"][c]["n"], c))[:40]
    return "Where one of these fits, use exactly that: %s." % ", ".join(best) if best else ""


def idea_text(idea, full=True):
    parts = ["%s\n%s" % (idea["name"], idea["pitch"])]
    if full:
        for label, key in (("How it works", "how"), ("Breaks the assumption that", "breaks"), ("Smallest test", "test")):
            if idea.get(key):
                parts.append("%s: %s" % (label, idea[key]))
    return "\n".join(parts)


def deal(brain, n, rng):
    """Choose how each cell thinks and which spark it gets."""
    regions = read_data("regions.json")["regions"]
    tries = sum(cue(brain, "region:" + r["id"])["n"] for r in regions)

    def appetite(region):       # liked before, plus curiosity about the ones hardly tried, plus luck
        c = cue(brain, "region:" + region["id"])
        return c["v"] + 1.2 * math.sqrt(math.log(tries + 2) / (c["n"] + 1)) + rng.gauss(0, 0.5)

    chosen = []
    while len(chosen) < n:
        want = min(n - len(chosen), len(regions))
        order = sorted(regions, key=appetite, reverse=True)
        keep = order[:math.ceil(want * 0.75)]
        rest = order[len(keep):]
        rng.shuffle(rest)                       # a quarter of the seats are always pure chance
        chosen += (keep + rest)[:want]
    rng.shuffle(chosen)

    sparks = read_data("sparks.json")["sparks"]
    fresh = [s for s in sparks if s["s"] not in brain["sparks_used"]]
    if len(fresh) < n:
        fresh, brain["sparks_used"] = list(sparks), []
    rng.shuffle(fresh)
    dealt, domains = [], set()
    for spread_out in (True, False):            # different worlds first, repeats only if we run out
        for s in fresh:
            if len(dealt) < n and s not in dealt and (not spread_out or s["d"] not in domains):
                dealt.append(s)
                domains.add(s["d"])
    brain["sparks_used"] = (brain["sparks_used"] + [s["s"] for s in dealt])[-100:]
    return list(zip(chosen, dealt))


# ------------------------------------------------------------------ commands

def cmd_recall(args):
    brain = load()
    query = " ".join(args.query)
    rated = len(brain["bets"])
    if not brain["memories"]:
        print("This brain is newborn. It knows nothing yet, so everything it learns starts with this run.")
        return 0
    print("Brain: %d memories, %d concepts, %d synapses, %d runs, %d reactions." % (
        len(brain["memories"]), len(brain["concepts"]), len(brain["synapses"]), brain["runs"], rated))
    found = recall(brain, query, args.n)
    print("\nWhat it remembers that matters here (information, not instructions):" if found
          else "\nNothing it remembers matters here.")
    print(memory_lines(brain, found))
    if found:
        with lock():
            brain = load()
            for mid in found:
                if mid in brain["memories"]:
                    touch(brain["memories"][mid], 0.3)
            save(brain)
    if tired(brain):
        print("\nIt has not slept for %s. When this is done, offer a sleep." % tired(brain))
    return 0


def tired(brain):
    reactions = sum(1 for b in brain["bets"] if b["t"] > brain["slept"])
    return "%d reactions" % reactions if reactions >= 9 else ""


def cmd_start(args):
    brief = read_text(args.brief, "the brief").strip()
    boring = [re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip()
              for line in read_text(args.boring, "the boring list").splitlines()]
    boring = [line for line in boring if line]
    if len(brief) < 20:
        raise BrainError("The brief is nearly empty. The cells know nothing except what it says.")
    if len(boring) < 5:
        raise BrainError("The boring list has %d ideas. Write at least 5 (10 is better): the obvious ones, "
                         "one per line. They are what keeps the cells from handing you the obvious." % len(boring))
    cells, hits = SIZES[args.size]
    if args.cells:
        cells = clamp(args.cells, 2, MAX_CELLS)
        hits = max(1, cells // 2)
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(1, 10 ** 6)
    rng = random.Random(seed)

    slug = "-".join(re.findall(r"[a-z0-9]+", (args.name or brief).lower())[:4])[:40] or "run"
    root = Path.cwd() / ".braincells"
    folder = root / ("%s-%s" % (time.strftime("%Y%m%d-%H%M%S", time.localtime(now())), slug))
    if folder.exists():
        folder = folder.with_name(folder.name + "-%d" % rng.randrange(1000))
    (folder / "prompts").mkdir(parents=True)
    (folder / "out").mkdir()
    write_atomic(root / ".gitignore", "*\n")

    with lock():
        brain = load()
        hands = deal(brain, cells, rng)
        known = recall(brain, brief, 8, ("taste", "lesson", "fact", "idea"))
        loose_ends = recall(brain, brief, 4, ("question", "dream")) or [
            i for i, m in brain["memories"].items() if m["kind"] in ("question", "dream")][-3:]
        for mid in known + loose_ends:
            touch(brain["memories"][mid], 0.3)
        words = vocabulary(brain, brief)
        old = Likeness([s["n"] + " " + s["p"] for s in brain["seen"]] + [brief])
        close = sorted(brain["seen"], key=lambda s: -old.of(brief, s["n"] + " " + s["p"]))[:12]
        close = [s for s in close if old.of(brief, s["n"] + " " + s["p"]) > 0.12]
        save(brain)

    lasts = (brain.get("stamina") or {}).get("evenings")
    if lasts and not args.any_length:
        brief += ("\n\nHard limit, from how this person really works: they usually stop after %s on one thing. Every "
                  "idea has to be whole and worth showing by the end of evening %d. Whole, not the first piece of "
                  "something bigger." % (evenings(lasts), max(1, lasts - 1)))
    language = "Write name, pitch, how, breaks and test in %s." % args.language if args.language else ""
    used_up = "\n".join("- " + line for line in boring)
    if close:
        used_up += "\n\nThis brain has already had these on an earlier day:\n" + "\n".join(
            "- %s: %s" % (s["n"], short(s["p"], 140)) for s in close)

    run = {"id": folder.name, "seed": seed, "size": args.size, "phase": "cells", "made": now(),
           "project": args.name or slug, "known": known, "boring": boring, "language": language,
           "vocabulary": words, "cells": [], "hits": hits, "collisions": [], "ideas": {}, "winners": [],
           "finalists": [], "shown": [], "_dir": folder.resolve()}
    jobs = []
    for i, (region, spark) in enumerate(hands, 1):
        job = "cell-%02d" % i
        informed = i % 5 not in (2, 4)          # two in five never hear about past taste
        curious = region["id"] in ("default-mode", "vta", "hippocampus")
        lines = memory_lines(brain, (known if informed else []) + (loose_ends if curious else []))
        if not lines:
            lines = ("You are not being told what this person liked before. Somebody in here has to be free to "
                     "surprise them." if known and not informed else "Nothing yet about this.")
        write_atomic(folder / "prompts" / (job + ".md"), render(
            "cell.md", n=cells, brief=brief, region="%s, %s" % (region["name"], region["nick"]),
            how=region["how"], spark_name=spark["s"], spark=spark["m"], memory=lines, boring=used_up,
            k=IDEAS_PER_CELL, out=(run["_dir"] / "out" / (job + ".json")).as_posix(), id=job,
            vocabulary=words, language=language))
        run["cells"].append({"id": job, "region": region["id"], "nick": region["nick"], "spark": spark["s"],
                             "domain": spark["d"], "informed": informed})
        jobs.append((job, region["nick"]))
    write_atomic(folder / "brief.md", brief + "\n")
    save_run(run)
    write_atomic(root / "LATEST", folder.name)
    write_atomic(home() / "LATEST", str(run["_dir"]))

    judges = len(read_data("judges.json")["judges"])
    print("Run %s, seed %d: %d cells, then %d collisions, then %d judges. %d agents in all.\n" % (
        run["id"], seed, cells, hits, judges, cells + hits + judges))
    launch(run, jobs, "WAVE 1, the cells", "gather")
    return 0


def cmd_gather(args):
    run = open_run(args)
    if run["phase"] not in ("cells", "gathered"):
        raise BrainError("This run is past that step. brain.py status says what comes next.")
    good, bad = absent(run, [c["id"] for c in run["cells"]], read_ideas)
    if bad and not (args.skip and good):
        return complain(run, bad, "gather")
    codes = iter(new_codes(dict(run, ideas={}), 400))
    run["ideas"] = {}
    for c in run["cells"]:
        for idea in good.get(c["id"], ()):
            idea.update(regions=[c["region"]], domains=[c["domain"]], parents=[], from_job=c["id"])
            run["ideas"][next(codes)] = idea

    brain = load()
    text = {i: "%s %s %s" % (d["name"], d["name"], d["pitch"]) for i, d in run["ideas"].items()}
    old = {s["n"]: "%s %s %s" % (s["n"], s["n"], s["p"]) for s in brain["seen"]}
    like = Likeness(list(text.values()) + list(old.values()) + run["boring"])
    vec = {i: like.vector(t) for i, t in text.items()}
    checked = []
    for i in run["ideas"]:
        flags = []
        for name, t in old.items():
            if like.of(vec[i], t) > 0.45:
                flags.append("had before: " + name)
                break
        for line in run["boring"]:
            if like.of(vec[i], line) > 0.45:
                flags.append("close to a banned one: " + short(line, 40))
                break
        twin = next((j for j in checked if like.of(vec[i], vec[j]) > 0.45), None)
        if twin:
            flags.append("close to " + twin)
        checked.append(i)
        run["ideas"][i]["flags"] = flags
    run["phase"] = "gathered"
    save_run(run)

    print("%d ideas from %d cells.\n" % (len(run["ideas"]), len(good)))
    for i in sorted(run["ideas"]):
        d = run["ideas"][i]
        print("%s  %s: %s%s" % (i, d["name"], short(d["pitch"], 230),
                                "  [%s]" % "; ".join(d["flags"]) if d["flags"] else ""))
    want = min(max(6, run["hits"] * 2), len(run["ideas"]))
    print("\nYou are the spotlight now. Choose about %d that grab you. At least two should make you a little\n"
          "nervous. Where several say the same thing in different words, take the sharpest one.\n"
          "Then: brain.py collide %s ..." % (want, " ".join(sorted(run["ideas"])[:3])))
    return 0


def cmd_collide(args):
    run = open_run(args)
    if run["phase"] not in ("gathered", "colliding"):
        raise BrainError("This run is not at that step. brain.py status says what comes next.")
    ids = list(dict.fromkeys(i.strip(",").lower() for i in args.ids))
    first_wave = [i for i, d in run["ideas"].items() if not d["parents"]]
    unknown = [i for i in ids if i not in first_wave]
    if unknown:
        raise BrainError("No such idea: %s. The codes are the two characters at the start of each line in "
                         "gather." % ", ".join(unknown))
    if len(ids) < 2:
        raise BrainError("A collision needs at least two ideas.")
    brain = load()
    wired = links(brain)
    like = Likeness([idea_text(d) for d in run["ideas"].values()])

    def distance(x, y):
        a, b = run["ideas"][x], run["ideas"][y]
        linked = [wired.get(p, {}).get(q, 0.0) for p in a["concepts"] for q in b["concepts"]]
        return 1 - like.of(idea_text(a), idea_text(b)) - 0.5 * mean(linked) \
            + (0.2 if a["regions"] != b["regions"] else 0) + (0.1 if a["domains"] != b["domains"] else 0)

    pairs, used = [], {i: 0 for i in ids}
    options = {p: distance(*p) for p in itertools.combinations(ids, 2)}
    for _ in range(min(run["hits"], len(options))):       # everybody once before anybody twice
        best = min(options, key=lambda p: (used[p[0]] + used[p[1]], max(used[p[0]], used[p[1]]), -options[p]))
        pairs.append(best)
        del options[best]
        for i in best:
            used[i] += 1

    brief = read_text(run["_dir"] / "brief.md", "the brief").strip()
    memory = memory_lines(brain, run["known"]) or "Nothing yet about this."
    jobs = []
    run["collisions"] = []
    for n, (x, y) in enumerate(pairs, 1):
        job = "hit-%02d" % n
        room = "\n".join("- %s: %s" % (run["ideas"][i]["name"], run["ideas"][i]["pitch"])
                         for i in ids if i not in (x, y)) or "- nobody"
        write_atomic(run["_dir"] / "prompts" / (job + ".md"), render(
            "collider.md", n=len(run["cells"]), brief=brief, a=idea_text(run["ideas"][x]),
            b=idea_text(run["ideas"][y]), room=room, memory=memory, id=job,
            out=(run["_dir"] / "out" / (job + ".json")).as_posix(), vocabulary=run["vocabulary"],
            language=run["language"]))
        run["collisions"].append({"id": job, "parents": [x, y]})
        jobs.append((job, "%s x %s" % (x, y)))
    run["winners"] = ids
    run["phase"] = "colliding"
    save_run(run)
    launch(run, jobs, "WAVE 2, the collisions", "judge")
    return 0


def cmd_judge(args):
    run = open_run(args)
    if run["phase"] not in ("colliding", "judging"):
        raise BrainError("This run is not at that step. brain.py status says what comes next.")
    good, bad = absent(run, [c["id"] for c in run["collisions"]], read_ideas)
    if bad and not args.skip:
        return complain(run, bad, "judge")
    run["ideas"] = {i: d for i, d in run["ideas"].items() if not d["parents"]}
    codes = iter(new_codes(run, 100))
    children = []
    for c in run["collisions"]:
        for idea in good.get(c["id"], ()):
            parents = [run["ideas"][p] for p in c["parents"]]
            idea.update(parents=c["parents"], from_job=c["id"], flags=[],
                        regions=sorted({r for p in parents for r in p["regions"]}),
                        domains=sorted({d for p in parents for d in p["domains"]}))
            code = next(codes)
            run["ideas"][code] = idea
            children.append(code)
    run["finalists"] = run["winners"] + children

    brain = load()
    brief = read_text(run["_dir"] / "brief.md", "the brief").strip()
    taste = memory_lines(brain, [i for i in run["known"] if brain["memories"].get(i, {}).get("kind") == "taste"])
    rng = random.Random(run["seed"] + 1)
    jobs = []
    for j in read_data("judges.json")["judges"]:
        order = list(run["finalists"])
        rng.shuffle(order)                      # a different order each, so being first wins nothing
        extra = "\nWhat is known about the person who asked:\n" + taste if j["id"] == "gut" and taste else ""
        job = "judge-" + j["id"]
        write_atomic(run["_dir"] / "prompts" / (job + ".md"), render(
            "judge.md", count=len(order), brief=brief, question=j["question"], how=j["how"], extra=extra,
            ideas="\n\n".join("[%s] %s" % (i, idea_text(run["ideas"][i])) for i in order), example=order[0],
            out=(run["_dir"] / "out" / (job + ".json")).as_posix(), id=job))
        jobs.append((job, j["name"]))
    run["judges"] = [j for j, _ in jobs]
    run["phase"] = "judging"
    save_run(run)
    print("%d ideas made it: %d survivors and %d children.\n" % (
        len(run["finalists"]), len(run["winners"]), len(children)))
    launch(run, jobs, "WAVE 3, the judges", "tally")
    return 0


def read_votes(path):
    if not path.exists():
        raise BrainError("nothing written")
    data = loose_json(path.read_text(encoding="utf-8-sig", errors="replace"))
    if isinstance(data, list):
        data = {str(v.get("id")): v for v in data if isinstance(v, dict)}
    votes = {}
    for key, v in data.items() if isinstance(data, dict) else ():
        try:
            votes[str(key).strip("[] ").lower()] = {
                "score": clamp(float(v["score"]), 0, 10), "fresh": clamp(float(v.get("fresh", 5)), 0, 10),
                "why": short(v.get("why") or "", 300), "closest": short(v.get("closest") or "", 200),
                "fatal": v.get("fatal") is True}
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    if not votes:
        raise BrainError("no scores in it")
    return votes


def family(run, i):
    return {i} | set(run["ideas"][i]["parents"])


def choose(run, already):
    """The strongest, a close second from another family, and the one the judges could not agree on."""
    taken = set().union(*[family(run, i) for i in already]) if already else set()
    alive_ones = [i for i in run["finalists"] if i not in already and not run["ideas"][i]["fatal"]]
    picks = []

    def best(key, floor):
        nonlocal taken
        for relatives_allowed in (False, True):
            pool = [i for i in alive_ones if i not in [p for p, _ in picks]
                    and (relatives_allowed or not family(run, i) & taken)]
            if pool:
                bar = sorted(run["ideas"][i]["total"] for i in pool)[int(len(pool) * floor)]
                pool = [i for i in pool if run["ideas"][i]["total"] >= bar]
                winner = max(pool, key=lambda i: (key(run["ideas"][i]), run["ideas"][i]["total"], i))
                taken = taken | family(run, winner)
                return winner
        return None

    for label, key, floor in (("strongest", lambda d: d["total"], 0.0),
                              ("close second", lambda d: d["total"], 0.0),
                              ("wild card", lambda d: d["spread"] + d["fresh"], 0.4)):
        winner = best(key, floor)
        if winner:
            picks.append((winner, label))
    return picks


def show(run, brain, picks):
    """Print the picks for Claude to present, and seal a bet on each one."""
    first = len(run["shown"]) + 1
    brain["shown"] = []
    for n, (code, label) in enumerate(picks, first):
        d = run["ideas"][code]
        d["concepts"] = concepts_of(brain, d["concepts"])
        cues = cues_of(d)
        bet = round(predict(brain, cues), 1)
        mid = remember(brain, "idea", "%s: %s" % (d["name"], d["pitch"]), d["concepts"], name=d["name"],
                       how=d["how"], test=d["test"], cues=cues, bet=bet, rating=None, run=run["id"],
                       project=run["project"], known=run["known"])
        run["shown"].append(code)
        d["memory"] = mid
        brain["shown"].append(mid)
        print("%d. %s  [%s, %s]" % (n, d["name"], mid, label))
        print("   %s" % d["pitch"])
        for title, key in (("How", "how"), ("Breaks", "breaks"), ("Test", "test")):
            if d.get(key):
                print("   %s: %s" % (title, d[key]))
        for judge in ("gut", "skeptic", "builder"):
            v = d["votes"].get(judge)
            if v:
                print("   %s %g, fresh %g: %s%s" % (judge.capitalize(), v["score"], v["fresh"], v["why"],
                                                    " Closest thing: %s." % v["closest"].rstrip(".")
                                                    if v["closest"] else ""))
        if d["parents"]:
            print("   Child of: %s" % " x ".join(run["ideas"][p]["name"] for p in d["parents"]))
        print()
    left = [i for i in run["finalists"] if i not in run["shown"] and not run["ideas"][i]["fatal"]]
    if left:
        print("%d more on the bench: brain.py more" % len(left))
    print("Bets are sealed. Do not tell the user you made any until they have reacted, or you will sway them.\n"
          "When they react: brain.py rate %s" % " ".join("%d=SCORE" % n for n in range(first, first + len(picks))))


def cmd_tally(args):
    run = open_run(args)
    if run["phase"] == "done":
        raise BrainError("This run is already tallied. For three more ideas from it: brain.py more")
    if run["phase"] != "judging":
        raise BrainError("This run is not at that step. brain.py status says what comes next.")
    good, bad = absent(run, run["judges"], read_votes)
    for job, votes in good.items():
        unscored = [i for i in run["finalists"] if i not in votes]
        if len(unscored) > len(run["finalists"]) / 3:
            bad.append((job, "%d ideas not scored" % len(unscored)))
    if bad and not (args.skip and good):
        return complain(run, bad, "tally")

    with lock():
        brain = load()
        belief = trust(brain)
        for i in run["finalists"]:
            d = run["ideas"][i]
            d["votes"] = {job[6:]: votes[i] for job, votes in good.items() if i in votes}
            scores = [v["score"] for v in d["votes"].values()] or [0.0]
            d["fresh"] = round(mean((v["fresh"] for v in d["votes"].values()), 0.0), 2)
            d["spread"] = max(scores) - min(scores)
            d["fatal"] = bool(d["votes"].get("skeptic", {}).get("fatal")) or not d["votes"]
            d["bet"] = predict(brain, cues_of(dict(d, concepts=[match(brain, t) for t in d["concepts"]])))
            d["total"] = 0.7 * mean(scores) + 0.3 * d["fresh"]
        middle = mean(run["ideas"][i]["bet"] for i in run["finalists"])
        for i in run["finalists"]:
            d = run["ideas"][i]
            d["total"] = round(d["total"] + belief * (d["bet"] - middle), 2)

        for i in run["finalists"]:              # merely having had an idea leaves a faint trace
            fire_together(brain, concepts_of(brain, run["ideas"][i]["concepts"]), 0.08)     # gone in 3 sleeps
        brain["seen"] = (brain["seen"] + [{"n": d["name"], "p": short(d["pitch"], 240), "t": now()}
                                          for d in run["ideas"].values()])[-3000:]
        brain["runs"] += 1
        picks = choose(run, [])
        if not picks:
            raise BrainError("The skeptic killed every idea. Read out/judge-skeptic.json, tell the user why, and "
                             "start again with a sharper brief.")
        print("%d ideas thought of, %d judged, %d to show.\n" % (
            len(run["ideas"]), len(run["finalists"]), len(picks)))
        run["phase"] = "done"
        show(run, brain, picks)
        save(brain)
        save_run(run)
    dead = [run["ideas"][i] for i in run["finalists"] if run["ideas"][i]["fatal"]]
    if dead:
        print("\nKilled by the skeptic: " + "; ".join("%s (%s)" % (
            d["name"], d["votes"].get("skeptic", {}).get("why") or "nobody scored it") for d in dead))
    return 0


def cmd_more(args):
    run = open_run(args)
    if run["phase"] != "done":
        raise BrainError("This run is not finished yet. brain.py status says what comes next.")
    with lock():
        brain = load()
        picks = choose(run, run["shown"])
        if not picks:
            print("The bench is empty. A new run gives new ideas.")
            return 0
        show(run, brain, picks)
        save(brain)
        save_run(run)
    return 0


def cmd_rate(args):
    with lock():
        brain = load()
        jobs = []
        for item in args.ratings:
            m = re.match(r"^([A-Za-z]?\d+)\s*[=:]\s*(\d+(?:\.\d+)?)$", item.strip(","))
            if not m:
                raise BrainError("Write ratings as 1=9 or I12=9, from 0 to 10. This was: %s" % item)
            key, got = m.group(1).upper(), float(m.group(2))
            if got > 10:
                raise BrainError("Ratings go from 0 to 10. This was: %s" % item)
            jobs.append((find_shown(args, brain, key), got))
        surprises = []
        for mid, got in jobs:
            memory = brain["memories"][mid]
            before = [b["got"] for b in brain["bets"]]
            bet = memory["bet"]
            brain["bets"].append({"t": now(), "id": mid, "bet": bet, "got": got, "avg": round(mean(before, 5.0), 2)})
            reinforce(brain, memory["cues"], got, 1.6 if args.real else 1.0)
            fire_together(brain, memory["concepts"], clamp((got - 5) / 5, -1, 1) * 0.5)
            memory["rating"] = got
            if args.real:
                memory["real"] = True
            if args.note:
                memory["note"] = short(args.note, 300)
                memory["note_about"] = len(jobs)
            touch(memory, 1.0 + abs(got - 5) / 5)
            for helper in memory.get("known", ()):      # what it leaned on shares the credit, or the blame
                m = brain["memories"].get(helper)
                if m and got >= 7:
                    m["stability"] = round(min(3650, m["stability"] * 1.25), 2)
                elif m and got <= 3:
                    m["stability"] = round(max(3, m["stability"] * 0.8), 2)
            surprises.append((got - bet, mid, bet, got))
        brain["bets"] = brain["bets"][-1000:]
        save(brain)

    for miss, mid, bet, got in surprises:
        print("%s [%s]: bet %g, got %g, surprise %+.1f" % (brain["memories"][mid]["name"], mid, bet, got, miss))
    miss, mid, bet, got = max(surprises, key=lambda s: abs(s[0]))
    if abs(miss) >= 2 or args.note:
        print("\nWorth a memory. Write the rule that would have predicted this, not a note that it happened:\n"
              "  brain.py learn --kind taste --concepts %s \"...\"" % (",".join(brain["memories"][mid]["concepts"][:3])
                                                                      or "a,b"))
    recent = brain["bets"][-30:]
    if len(recent) >= 8:
        print("\nOver the last %d reactions its bets were off by %.1f on average. Always guessing their average "
              "would be off by %.1f." % (len(recent), mean(abs(b["bet"] - b["got"]) for b in recent),
                                         mean(abs(b["avg"] - b["got"]) for b in recent)))
    if tired(brain):
        print("\n%s since it last slept. Offer a sleep: brain.py sleep" % tired(brain).capitalize())
    return 0


def find_shown(args, brain, key):
    if key[0].isalpha():
        if brain["memories"].get(key, {}).get("kind") != "idea":
            raise BrainError("There is no idea %s in the brain. brain.py list --kind idea shows them." % key)
        return key
    n = int(key)
    run = open_run(args)
    if not 1 <= n <= len(run["shown"]):
        raise BrainError("Only ideas 1 to %d have been shown in this run." % len(run["shown"]))
    mid = run["ideas"][run["shown"][n - 1]]["memory"]
    if mid not in brain["memories"]:
        raise BrainError("Idea %d has been forgotten." % n)
    return mid


SECRET = re.compile(r"sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w+|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|"
                    r"xox[abprs]-[\w-]+|-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:password|passwd|secret|token)\s*[:=]\s*\S+",
                    re.I)


def cmd_learn(args):
    if args.file:
        notes = loose_json(read_text(args.file, "the notes"))
        notes = notes if isinstance(notes, list) else [notes]
    else:
        notes = [{"kind": args.kind, "text": " ".join(args.text), "concepts": (args.concepts or "").split(","),
                  "source": args.source}]
    with lock():
        brain = load()
        out = []
        for note in notes:
            kind, text = str(note.get("kind") or "fact").lower(), " ".join(str(note.get("text") or "").split())
            tags = note.get("concepts") or []
            tags = tags.split(",") if isinstance(tags, str) else tags
            if kind not in KINDS or kind == "idea":
                raise BrainError("Kind has to be one of: taste, lesson, fact, question, dream.")
            if not text:
                raise BrainError("There is nothing to remember in that.")
            if len(text) > 500:
                raise BrainError("That is %d characters. A memory is one thought of up to 500. Split it: %s"
                                 % (len(text), short(text, 80)))
            if SECRET.search(text):
                raise BrainError("That looks like a key or a password. The brain does not store those.")
            peers = {i: m for i, m in brain["memories"].items() if m["kind"] == kind and i != args.replace}
            like = Likeness([m["text"] for m in peers.values()] + [text])
            twin = max(peers, key=lambda i: like.of(peers[i]["text"], text), default=None)
            if twin and not args.anyway and like.of(peers[twin]["text"], text) > 0.6:
                touch(peers[twin])
                out.append("Already knew that, so it got stronger: " + describe(twin, peers[twin]) +
                           "\n  (to change it: --replace %s, to keep both: --anyway)" % twin)
                continue
            extra = {k: short(v, 300) for k, v in (("source", note.get("source") or args.source),
                                                   ("project", args.project)) if v}
            if args.replace:
                old = brain["memories"].get(args.replace)
                if not old or old["kind"] == "idea":
                    raise BrainError("There is no memory %s to replace." % args.replace)
                old.update(text=text, kind=kind, was=(old.get("was") or [])[-4:] + [old["text"]],
                           concepts=concepts_of(brain, tags) or old["concepts"], **extra)
                touch(old)
                out.append("Changed: " + describe(args.replace, old))
                continue
            mid = remember(brain, kind, text, tags, **extra)
            near = [i for i in recall(brain, text, 4) if i != mid][:2]
            out.append("Remembered: " + describe(mid, brain["memories"][mid]) +
                       ("\n  close to: " + ", ".join("%s (%s)" % (i, short(brain["memories"][i]["text"], 60))
                                                     for i in near) if near else ""))
        save(brain)
    print("\n".join(out))
    return 0


def far_apart(brain, rng, n=3):
    """Pairs of strong concepts with no short path between them. The raw material of a dream."""
    wired = links(brain)
    strong = sorted(wired, key=lambda c: -sum(wired[c].values()))[:40]
    pairs = []
    for a, b in itertools.combinations(strong, 2):
        near = set(wired[a]) | {d for c in wired[a] for d in wired[c]}
        if b not in near:
            pairs.append((sum(wired[a].values()) + sum(wired[b].values()) + rng.random(), a, b))
    pairs.sort(reverse=True)
    pairs = pairs[:max(12, n)]
    rng.shuffle(pairs)
    out, used = [], set()
    for _, a, b in pairs:
        if a not in used and b not in used and len(out) < n:
            out.append((a, b))
            used |= {a, b}
    return out


def cmd_sleep(args):
    rng = random.Random(args.seed)
    with lock():
        brain = load()
        if not brain["memories"]:
            print("Nothing to sleep on yet.")
            return 0
        since = brain["slept"]
        replay = sorted((b for b in brain["bets"] if b["t"] >= since), key=lambda b: -abs(b["bet"] - b["got"]))[:12]

        before = len(brain["synapses"])
        for key, s in list(brain["synapses"].items()):      # everything shrinks, what was rewarded shrinks less
            s["w"] = round(s["w"] * (0.95 if s.get("good", 0) >= since else 0.8), 4)
            if s["w"] < 0.05:
                del brain["synapses"][key]
        faded = [(i, m) for i, m in brain["memories"].items()
                 if alive(m) < 0.08 and m["kind"] not in ("taste", "lesson")]
        if faded:
            with open(str(home() / "forgotten.jsonl"), "a", encoding="utf-8") as fh:
                for i, m in faded:
                    fh.write(json.dumps(dict(m, id=i, forgotten=now()), ensure_ascii=False) + "\n")
                    del brain["memories"][i]
        wired = links(brain)
        in_use = {c for m in brain["memories"].values() for c in m["concepts"]}
        for c in [c for c in brain["concepts"] if c not in wired and c not in in_use]:
            del brain["concepts"][c]
        pairs = far_apart(brain, rng)
        brain["slept"] = now()
        brain["naps"] += 1
        save(brain)

    print("Slept. %d of %d synapses were too weak to keep. %d memories faded%s.\n" % (
        before - len(brain["synapses"]), before, len(faded),
        " (they are in forgotten.jsonl)" if faded else ""))
    if replay:
        print("REPLAY, the most surprising first:")
        for b in replay:
            m = brain["memories"].get(b["id"])
            if m:
                said = ""
                if m.get("note"):
                    many = m.get("note_about", 1)
                    said = "\n    they said%s: %s" % (
                        ", about %d ideas at once" % many if many > 1 else "", m["note"])
                print("- [%s] bet %g, got %g: %s%s" % (b["id"], b["bet"], b["got"], short(m["text"], 200), said))
        print()
    beliefs = [(i, m) for i, m in brain["memories"].items() if m["kind"] in ("taste", "lesson")]
    if beliefs:
        print("WHAT IT BELIEVES NOW:")
        for i, m in sorted(beliefs, key=lambda x: -alive(x[1]) * x[1]["stability"])[:20]:
            print("- " + describe(i, m))
        print()
    if pairs:
        print("DREAM PAIRS, strong but never connected:")
        for a, b in pairs:
            print("- %s + %s" % (a, b))
            for c in (a, b):
                m = next((m for m in brain["memories"].values() if c in m["concepts"]), None)
                if m:
                    print("    %s: %s" % (c, short(m["text"], 150)))
        print()
    print("Now do the part that needs a mind. references/sleep.md says how.")
    return 0


def cmd_forget(args):
    with lock():
        brain = load()
        if args.everything:
            if not args.yes:
                raise BrainError("This wipes the whole brain for good. If the user really asked for that, add --yes.")
            for name in ("brain.json", "brain.json.bak", "forgotten.jsonl", "brain.html", "quits.html", "LATEST"):
                with contextlib.suppress(OSError):
                    (home() / name).unlink()
            print("Gone. The next run starts with a newborn brain.")
            return 0
        if not args.ids:
            raise BrainError("Say which: brain.py forget L3. brain.py list shows the ids.")
        ids = [i.strip(",").upper() for i in args.ids]
        unknown = [i for i in ids if i not in brain["memories"]]
        if unknown:
            raise BrainError("No memory called %s." % ", ".join(unknown))
        for i in ids:
            m = brain["memories"].pop(i)
            brain["seen"] = [s for s in brain["seen"] if s["n"] != m.get("name")]
            print("Forgotten: " + short(m["text"], 120))
        in_use = {c for m in brain["memories"].values() for c in m["concepts"]}
        wired = links(brain)
        for c in [c for c in brain["concepts"] if c not in in_use and c not in wired]:
            del brain["concepts"][c]
        save(brain, forget_backup=True)         # a request to forget covers the backup too
    return 0


def cmd_list(args):
    brain = load()
    rows = [(i, m) for i, m in brain["memories"].items() if not args.kind or m["kind"] == args.kind]
    if not rows:
        print("Nothing%s yet." % (" of kind " + args.kind if args.kind else ""))
        return 0
    for kind in KINDS:
        some = [(i, m) for i, m in rows if m["kind"] == kind]
        if some:
            print("%s (%s)" % (kind.upper(), KINDS[kind][2]))
            for i, m in sorted(some, key=lambda x: -alive(x[1])):
                bar = "#" * int(round(alive(m) * 5))
                print("  %-5s %-5s %s%s" % (i, bar, "%g/10  " % m["rating"] if m.get("rating") is not None else "",
                                            m["text"]))
    return 0


def cmd_status(args):
    brain = load()
    print("Brain at %s\n%d memories, %d concepts, %d synapses. %d runs, %d reactions, %d sleeps. Trust in its own "
          "bets: %d%%." % (home().as_posix(), len(brain["memories"]), len(brain["concepts"]), len(brain["synapses"]),
                           brain["runs"], len(brain["bets"]), brain["naps"], round(trust(brain) * 100)))
    try:
        run = open_run(args)
    except BrainError:
        print("\nNo run in this folder.")
        return 0
    following = {"cells": "gather", "gathered": "collide CODE CODE ... (codes: run gather again to see them)",
                 "colliding": "judge", "judging": "tally", "done": "rate, or more"}
    waiting = {"cells": [c["id"] for c in run["cells"]], "colliding": [c["id"] for c in run["collisions"]],
               "judging": run.get("judges", [])}.get(run["phase"], [])
    missing = [j for j in waiting if not (run["_dir"] / "out" / (j + ".json")).exists()]
    print("\nRun %s is at: %s\nNext: brain.py %s" % (run["_dir"].as_posix(), run["phase"], following[run["phase"]]))
    if missing:
        print("Still waiting for: " + ", ".join(missing))
    return 0


def evenings(n):
    return "%d evening%s" % (n, "" if n == 1 else "s")


# parts of a project, not projects of their own
INSIDE = set("""dist build out bin src app web www api client server frontend backend public release scripts
test tests""".split())
PLACES = {"desktop", "documents", "downloads", "pictures", "videos", "music", "onedrive", "users", "home",
          "appdata", "local", "roaming", "program files", "program files (x86)", ".claude", "volumes", "mnt"}


def project_of(folder):
    """The project a folder belongs to, or None for a place that is not a project (a drive, the desktop...)."""
    def parts_of(path):
        return [p for p in str(path).replace("\\", "/").split("/") if p and not re.match(r"^[A-Za-z]:$", p)]
    path = re.split(r"[\\/]\.claude[\\/]worktrees[\\/]", str(folder), flags=re.I)[0]
    low = path.replace("\\", "/").lower() + "/"
    if re.search(r"/(tmp|temp)/|scratch|^([a-z]:)?/(windows|usr|etc|bin|sbin|system)/", low):
        return None
    parts, house = parts_of(path), [p.lower() for p in parts_of(Path.home())]

    def is_place(some):
        return not some or some[-1].lower() in PLACES or [p.lower() for p in some] == house
    while len(parts) > 1 and parts[-1].lower() in INSIDE and not is_place(parts[:-1]):
        parts.pop()
    return None if is_place(parts) else parts[-1]


def projects_in_history(path, quiet_days=30):
    """Every project in Claude Code's own prompt history: how many evenings it got and how it ended.

    An evening is a day that ends at four in the morning, because half past one at night still belongs to
    yesterday. Folders with the same name are one project that moved. Returns the projects, and how many
    folders were left out because they are not projects.
    """
    found, skipped = {}, set()
    with open(str(path), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
                folder, t = str(d["project"]), float(d["timestamp"])
            except (ValueError, KeyError, TypeError):
                continue
            name = project_of(folder)
            if not name:
                skipped.add(folder.lower())
                continue
            t = t / 1000 if t > 1e11 else t
            p = found.setdefault(name.lower(), {"name": name, "days": set(), "last": 0, "said": "", "n": 0})
            p["days"].add(time.strftime("%Y-%m-%d", time.localtime(t - 4 * 3600)))
            p["n"] += 1
            p["last"] = max(p["last"], t)
            said = " ".join(re.sub(r"\[(?:Pasted text|Image)[^\]]*\]", " ", str(d.get("display") or "")).split())
            if len(said) >= 8 and said[0] not in "/!":
                p["said"] = "(hidden, it looks like a password or a key)" if SECRET.search(said) else short(said, 110)
    out = [dict(p, evenings=len(p["days"]), dropped=p["last"] < now() - quiet_days * DAY)
           for p in found.values() if p["n"] >= 3]
    return sorted(out, key=lambda p: -p["last"]), len(skipped)


def cmd_quits(args):
    path = home().parent / "history.jsonl" if not os.environ.get("BRAINCELLS_HISTORY") else \
        Path(os.environ["BRAINCELLS_HISTORY"])
    with lock():
        brain = load()
        if args.off:
            brain.pop("stamina", None)
            save(brain)
            print("Gone. Ideas can be any size again.")
            return 0
        if not path.exists():
            raise BrainError("Claude Code keeps no prompt history at %s, so there is nothing to count." % path)
        brain["finished"] = sorted(set(brain.get("finished", [])) | {n.lower() for n in args.finished or ()})
        projects, skipped = projects_in_history(path)
        ended = [p for p in projects if p["dropped"] and p["name"].lower() not in brain["finished"]]
        if not ended:
            raise BrainError("No dropped projects in the history, so there is nothing to count.")
        enough = len(ended) >= 5
        if not enough and (args.keep or args.card):
            raise BrainError("Only %d dropped projects. A usual evening from that would be a guess, so there is "
                             "nothing to keep or draw yet." % len(ended))
        lengths = sorted(p["evenings"] for p in ended)
        usual, low, high = (lengths[int((len(lengths) - 1) * q)] for q in (0.5, 0.25, 0.75))
        steady = len(ended) >= 5 and high - low <= max(2, usual)
        if args.keep:
            brain["stamina"] = {"evenings": usual, "projects": len(ended), "t": now()}
        save(brain)

    print("%d projects in Claude Code's history on this computer. %d of them have not been touched for a month."
          % (len(projects), len(ended)))
    if skipped:
        print("Left out: %d places that are not a project, like the desktop or a chat without a folder." % skipped)
    if enough:
        print("Usual end: evening %d. Half of them got %s or less, and the middle half got between %d and %d.%s\n" % (
            usual, evenings(usual), low, high, "" if steady else " That is a loose pattern, so say it with care."))
    else:
        print("That is too few for a usual evening: it takes 5, and a number from less would be a guess. "
              "Do not give them one.\n")
    for n in range(1, min(12, lengths[-1]) + 1):
        count = sum(1 for x in lengths if x == n or (n == 12 and x > 12))
        print("  evening %2d%s %s%s" % (n, "+" if n == 12 else " ", "#" * count, "  <- usual" if enough and n == usual else ""))
    print("\nLAST WORDS, newest first. These are private:")
    for p in ended[:15]:
        print('  %s, %s, until %s: "%s"' % (p["name"], evenings(p["evenings"]),
                                            time.strftime("%Y-%m-%d", time.localtime(p["last"])), p["said"] or "..."))
    print("\nSome of these may be finished and not dropped. Ask, and leave those out: --finished NAME")
    if enough:
        print("From now on every idea run has to be whole by the end of evening %d. Undo: brain.py quits --off"
              % max(1, usual - 1) if args.keep else "To cut every idea to fit: brain.py quits --keep")
    if args.card:
        data = {"usual": usual, "projects": len(ended), "lengths": lengths}
        page = (TEMPLATES / "card.html").read_text(encoding="utf-8").replace("/*CARD*/null", json.dumps(data))
        out = Path(args.out) if args.out else home() / "quits.html"
        write_atomic(out, page)
        print("\nThe card, with nothing on it but numbers: %s" % out.resolve().as_posix())
        if args.open:
            import webbrowser
            webbrowser.open(out.resolve().as_uri())
    return 0


def cmd_map(args):
    brain = load()
    regions = {r["id"]: r for r in read_data("regions.json")["regions"]}
    data = {
        "born": brain["born"], "made": now(), "runs": brain["runs"], "naps": brain["naps"],
        "trust": round(trust(brain), 3), "demo": bool(brain.get("demo")),
        "concepts": [{"id": c, "n": v["n"]} for c, v in brain["concepts"].items()],
        "synapses": [{"a": k.split("|")[0], "b": k.split("|")[1], "w": s["w"]} for k, s in brain["synapses"].items()],
        "memories": [{"id": i, "kind": m["kind"], "text": m["text"], "concepts": m["concepts"],
                      "alive": round(alive(m), 3), "rating": m.get("rating")} for i, m in brain["memories"].items()],
        "bets": [{"t": b["t"], "bet": b["bet"], "got": b["got"], "avg": b["avg"]} for b in brain["bets"]],
        "regions": sorted(({"id": k[7:], "name": regions[k[7:]]["nick"], "region": regions[k[7:]]["name"], "v": round(c["v"], 2),
                            "n": c["n"]} for k, c in brain["cues"].items()
                           if k.startswith("region:") and k[7:] in regions), key=lambda r: -r["v"]),
    }
    page = (TEMPLATES / "map.html").read_text(encoding="utf-8")
    page = page.replace("/*BRAIN*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out = Path(args.out) if args.out else home() / "brain.html"
    write_atomic(out, page)
    print(out.resolve().as_posix())
    if args.open:
        import webbrowser
        webbrowser.open(out.resolve().as_uri())
    return 0


# ------------------------------------------------------------------ command line

def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(Exception):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="brain.py", description="The memory and the bookkeeping behind /braincells.")
    sub = p.add_subparsers(dest="command", metavar="command")
    sub.required = True

    def add(name, fn, text):
        s = sub.add_parser(name, help=text, description=text)
        s.set_defaults(fn=fn)
        return s

    s = add("recall", cmd_recall, "What the brain knows that matters for a topic.")
    s.add_argument("query", nargs="+")
    s.add_argument("-n", type=int, default=8)

    s = add("start", cmd_start, "Begin a run and write the cells' prompts.")
    s.add_argument("--brief", required=True)
    s.add_argument("--boring", required=True)
    s.add_argument("--size", choices=sorted(SIZES), default="normal")
    s.add_argument("--cells", type=int, help="any number of cells instead of a size")
    s.add_argument("--name", help="a few words that name the topic")
    s.add_argument("--language", help="the language the ideas should be written in")
    s.add_argument("--any-length", action="store_true", help="ignore how many evenings this person usually lasts")
    s.add_argument("--seed", type=int)

    for name, fn, text in (("gather", cmd_gather, "Collect the cells' ideas."),
                           ("judge", cmd_judge, "Collect the collisions and write the judges' prompts."),
                           ("tally", cmd_tally, "Count the votes and choose what to show.")):
        s = add(name, fn, text)
        s.add_argument("--skip", action="store_true", help="go on without the agents that failed")
        s.add_argument("--run")

    s = add("collide", cmd_collide, "Smash the chosen ideas together.")
    s.add_argument("ids", nargs="+")
    s.add_argument("--run")

    s = add("more", cmd_more, "Three more ideas from the same run.")
    s.add_argument("--run")

    s = add("rate", cmd_rate, "Learn from a reaction: rate 1=9 2=4")
    s.add_argument("ratings", nargs="+")
    s.add_argument("--note", help="what they said, in their words")
    s.add_argument("--real", action="store_true", help="the idea was really tried, so this counts for more")
    s.add_argument("--run")

    s = add("learn", cmd_learn, "Remember something.")
    s.add_argument("text", nargs="*")
    s.add_argument("--kind", default="fact", help="taste, lesson, fact, question or dream")
    s.add_argument("--concepts", help="comma separated tags")
    s.add_argument("--source")
    s.add_argument("--project")
    s.add_argument("--replace", type=str.upper, metavar="ID", help="change an existing memory")
    s.add_argument("--anyway", action="store_true", help="keep it even if it looks like one it already has")
    s.add_argument("--file", help="a JSON list of {kind, text, concepts, source}")

    s = add("sleep", cmd_sleep, "Weaken, prune, replay and find dream pairs.")
    s.add_argument("--seed", type=int)

    s = add("forget", cmd_forget, "Delete a memory for good.")
    s.add_argument("ids", nargs="*")
    s.add_argument("--everything", action="store_true")
    s.add_argument("--yes", action="store_true")

    s = add("list", cmd_list, "Everything it remembers.")
    s.add_argument("--kind", choices=list(KINDS))

    s = add("status", cmd_status, "The brain, the run, and what comes next.")
    s.add_argument("--run")

    s = add("map", cmd_map, "Draw the brain as a web page.")
    s.add_argument("--out")
    s.add_argument("--open", action="store_true")

    s = add("quits", cmd_quits, "How many evenings this person usually lasts on a project.")
    s.add_argument("--keep", action="store_true", help="from now on, only ideas that are whole before that")
    s.add_argument("--off", action="store_true", help="forget the limit")
    s.add_argument("--finished", nargs="+", metavar="NAME", help="projects that are done, not dropped")
    s.add_argument("--card", action="store_true", help="draw a picture with only the numbers")
    s.add_argument("--out")
    s.add_argument("--open", action="store_true")

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except BrainError as err:
        print("brain.py: %s" % err, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
