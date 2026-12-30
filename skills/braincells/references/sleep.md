# Sleep

`BRAIN sleep` does the mechanical half by itself. Every synapse shrinks, and what was rewarded since the
last sleep shrinks least. Whatever is too weak goes. Memories nobody has used in a long time move to
`forgotten.jsonl`. Then it prints three lists, and the rest needs a mind.

`BRAIN` is the command from SKILL.md.

## 1. Replay: turn reactions into rules

Read REPLAY next to WHAT IT BELIEVES NOW. Look for one rule that explains several reactions at once, and
start with the ones it got most wrong.

- One to three rules are plenty: `BRAIN learn --kind taste --concepts a,b "..."`. Use `lesson` for how the
  world works and `taste` for what this person likes.
- A rule has to be able to turn out wrong. "Likes good ideas" cannot. "Loses interest when it needs other
  people to join first" can.
- If two beliefs contradict each other, find the condition that separates them ("in games yes, in tools
  no") and change one: `--replace ID`.
- Nothing new in the replay? Then add nothing. An invented rule is worse than none.

## 2. Dream: connect what was never connected

For each of the DREAM PAIRS, take both halves as given and ask where they would both be true at once, and
what that would make possible. Let it be strange. One or two sentences, a what-if and not a product:

`BRAIN learn --kind dream --concepts <both of them, and one more> "What if ..."`

If it leaves you with a question instead, store it as `question`. The next idea run hands these to the
Daydreamer, the Explorer and the Rememberer. Most dreams are nonsense and fade within a week or two. That
is how it is supposed to be.

## 3. Wake up

Tell the user in a few lines: what it let go of, what it now believes about them in plain words, so they
can correct it, and the best dream. If they correct a belief, `--replace` it on the spot.
