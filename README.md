<p align="center">
  <img src="assets/hero.webp" alt="braincells: a glowing brain plugged into a terminal. Claude Code grew a brain. It has ideas, learns what you like, and dreams while it sleeps." width="100%">
</p>

<p align="center">
  <img alt="Claude Code skill" src="https://img.shields.io/badge/Claude_Code-skill-ff7a33?style=for-the-badge&labelColor=0a0c12">
  <img alt="Python 3.8 or newer, nothing to install" src="https://img.shields.io/badge/python-3.8+,_nothing_to_install-338ced?style=for-the-badge&labelColor=0a0c12">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-00a888?style=for-the-badge&labelColor=0a0c12"></a>
</p>

**Ask Claude for ideas and you get the ones everybody gets.** braincells makes Claude Code work for them the way a brain does. A swarm of sub-agents thinks alone, the best ideas get smashed together, and three judges fight over what is left. You react. It had already bet on what you would say, and it learns from how wrong it was.

## Get it

In Claude Code:

```
/plugin marketplace add VanshCoder01/braincells
/plugin install braincells@braincells
```

Then type `/braincells:braincells` and a topic, or just say "swarm this" or "give me crazy ideas for..." and it wakes up by itself.

<details>
<summary>Or as a plain skill, so that the command is just <code>/braincells</code></summary>

```
npx skills add VanshCoder01/braincells
```

Or by hand, which also brings the lightweight agent type that makes runs cheaper:

```
git clone https://github.com/VanshCoder01/braincells
mkdir -p ~/.claude/skills ~/.claude/agents
cp -r braincells/skills/braincells ~/.claude/skills/
cp braincells/agents/braincell.md ~/.claude/agents/
```

</details>

You need Claude Code and Python 3.8 or newer. Nothing else gets installed.

## Three things to try tonight

**1. Give it anything.** `/braincells a party game for six people and one phone`

**2. Let it guess your idea.** `/braincells guess my idea`. Write your idea on paper and tell Claude only the topic. If it can guess what is on the paper, so can everybody else.

**3. Find out when you quit.** `/braincells when do I quit`. Claude Code keeps every prompt you type, with its date, in a file on your computer. This counts how many evenings you last before a project goes quiet. From then on it can cut every idea to be finished one evening before that. It takes five dropped projects to give you a number. With fewer it says so instead of guessing.

<p align="center">
  <img src="assets/card.webp" alt="Example card: I usually quit on evening 4, with a small chart of 19 dropped projects" width="440"><br>
  <sub>The card it draws, with example numbers. No project names and no words are ever on it.</sub>
</p>

Numbers 2 and 3 were not planned. They are what the swarm came up with when its first job was to improve itself.

## What happens in a run

<img src="assets/how.webp" alt="Eight cells think alone in their own bubbles. The best ideas collide. Three judges, the Gut, the Skeptic and the Builder, fight it out." width="100%">

First Claude writes down the obvious ideas and bans them. Then eight cells think without seeing each other. The best ideas are paired up by how *little* they have in common, and four more agents smash each pair into something new. Three judges score everything, each asking one question only: do I want it, what kills it, can it be built. You get the strongest idea, a close second that is not related to it, and a wild card the judges could not agree on.

## Twelve ways to think

<img src="assets/poster.webp" alt="Twelve neuron creatures: the Thief, the Daydreamer, the Feeler, the Strangler, the Seer, the Impostor, the Picky One, the Explorer, the Rememberer, the Rehearser, the Reframer and the Looper" width="100%">

Every cell also gets a **spark**: one of 149 working mechanisms from somewhere far away, like "ants mark good routes with a scent that evaporates, so the map stays current without anyone tidying it". A script deals them with real dice, because a language model asked for something random keeps picking the same things.

## It learns you

<img src="assets/learns.webp" alt="It bets before you react. You say what you think. It learns from the miss." width="100%">

Good reactions strengthen the links between the concepts in an idea, and bad ones weaken them. A big surprise teaches it more than a small one. It wakes the cells whose ideas you like more often, but two in five are never told your taste, so somebody in there can still surprise you.

<img src="assets/grows.webp" alt="The same brain after 1 run, after 6 and after 30, filling up with connections" width="100%">

## It sleeps

<img src="assets/sleeps.webp" alt="The brain asleep in a nightcap, dreaming of two cells that never met" width="100%">

`/braincells sleep` lets weak links fall away, turns your reactions into a few rules it can be wrong about, and dreams up connections between things that were never connected. The next run starts from those dreams.

## Look inside

<img src="assets/map.webp" alt="The brain map: memories and concepts as glowing cells, with a chart of how good its bets are and which cells you like" width="100%">

`/braincells map` draws what it remembers. You can see whether its bets beat a dumb guess, whose ideas you like, and what it believes about you. Tell Claude where it is wrong and it changes its mind. (This is a demo brain with made-up data.)

## Its first run

The swarm's first topic was braincells itself. 24 ideas from the cells, 8 more from the collisions, 16 in front of the judges. Some of them, scores and all:

| Idea | Gut | Skeptic | Builder |
| :-- | :-: | :-: | :-: |
| **Done Before You Quit.** Only gives you ideas that are finished one evening before you usually give up. *Now built in.* | 10 | 8 | 9 |
| **Is This Your Idea.** Guesses the idea you wrote on paper. *Now built in.* | 9 | 7 | 10 |
| **You Are Cell Nine.** You get a card too, and your idea goes in the pile without your name on it. | 4 | 8.5 | 8 |
| **It Lies On Purpose.** Tells you three things about yourself. One is a lie. | 6 | 4.8 | 6 |
| **You Are the Backup.** Deletes half your ideas every day. To keep one, you have to say it from memory. | 5 | 1.8 | 3 |
| **You Only Tried To Remember.** Fresh, and nobody wanted it. | 1 | 1 | 2 |

## Everything it does

| Say | And it |
| :-- | :-- |
| `/braincells <topic>` | runs the swarm: 15 agents |
| `--quick`, `--wild`, `--cells 20` | 9 agents, 27 agents, or any number of cells |
| "9 for the first, the second is dumb" | learns from it |
| "more" | shows three more from the same run, for free |
| "guess my idea" | tries to guess what you wrote down |
| "when do I quit" | counts your evenings and draws the card |
| "learn this" and a file or topic | reads it, closes the book, and takes an exam another agent wrote |
| "sleep" | forgets, sorts and dreams |
| "map" | shows its brain |
| "what do you know about me", "forget that" | lists it, or deletes it for good |

## The honest part

- **It is modelled on a brain. It is not one.** The model does not change. What changes is a file: what gets recalled, who gets woken, what it bets. [What copies what, with the papers](skills/braincells/references/science.md).
- **A swarm costs real usage.** Start with `--quick` on a small plan. One measured quick run took three and a half minutes, and its 9 agents used about 21,000 to 32,000 tokens each with the lightweight agent type. With the general one, on a setup with many connectors, it was over 100,000 each.
- **The learning works on paper.** Twelve simulated people with a fixed taste reacted to 40 runs each, and by the end its bets were 40% closer than always guessing their average. Real people are messier. You can watch yours on the map.
- **Nobody has compared it with plain Claude in a blind test yet.** If you do, open an issue with whatever comes out.
- **It stays on your computer.** The script never touches the network, and the memory is one readable file in `~/.claude/braincells/`. The Skeptic may search the web to see if an idea already exists, and is told to search in general words only.

## Make it yours

Add a way of thinking to [`regions.json`](skills/braincells/data/regions.json), a mechanism to [`sparks.json`](skills/braincells/data/sparks.json) or a judge to [`judges.json`](skills/braincells/data/judges.json), and it is in the next run. Good sparks are very welcome as pull requests: one thing from far away, and how it works, in two sentences.

`python -m unittest discover -s tests` runs the tests. The pictures are made by [code](art), not by an image model.

MIT licence.
