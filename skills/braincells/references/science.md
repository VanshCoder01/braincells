# Where the parts come from

Each part copies a finding about how people think, learn or forget. "Copies" is generous: these are
simple versions of the idea, and the regions a cell is named after never work alone in a real head. The
model does not change either. What changes is a file, what gets recalled from it, which cells wake, and
what it bets.

| In people | In braincells | In the code |
| --- | --- | --- |
| Groups that talk while brainstorming have fewer ideas than the same number of people working alone (Diehl and Stroebe, 1987) | Cells never see each other's work | `cmd_start` |
| Creative thinking uses the network that wanders and the network that controls, which normally take turns (Beaty and others, 2018) | Cells wander, judges control, and no agent does both | templates `cell.md`, `judge.md` |
| People reach for the most typical example first (Ward, 1994) | The obvious ideas are written down and banned | `boring.txt` |
| A good analogy carries over the relations, not the looks (Gentner, 1983) | Sparks: take how it works, leave what it looks like | `sparks.json` |
| Creative ideas join things that are far apart in memory (Mednick, 1962) | Collisions pair the ideas that are least alike | `cmd_collide` |
| Many processes compete, and the winner is broadcast to all the others (Baars, 1988) | You choose what gets attention, and every collision sees the winners | `cmd_gather` |
| One thought warms up its neighbours (Collins and Loftus, 1975) | Recall spreads through the synapses, two steps out | `spread` |
| What fires together wires together (Hebb, 1949) | A good reaction strengthens the links between an idea's concepts, a bad one weakens them | `fire_together` |
| Dopamine cells answer to the difference between what was expected and what came (Schultz, Dayan and Montague, 1997) | It bets before you react, and learns from the miss | `cmd_rate` |
| Expectation changes in proportion to the error (Rescorla and Wagner, 1972), and surprise raises attention (Pearce and Hall, 1980) | The same rule, with a bigger step after a bigger surprise | `reinforce` |
| Memories fade along a curve (Ebbinghaus, 1885), and spaced use slows it more than cramming (Cepeda and others, 2006) | Unused memories fade, and one that is used when nearly gone gains the most | `alive`, `touch` |
| Recalling something makes it open to change (Nader, Schafe and LeDoux, 2000) | A belief that turns out wrong is rewritten, and its older versions are kept | `learn --replace` |
| Sleep may turn all the synapses down so that the strong ones stand out (Tononi and Cirelli, 2014) | `sleep` shrinks every link and drops the weakest | `cmd_sleep` |
| The hippocampus replays the day while the slower cortex pulls out the pattern (McClelland, McNaughton and O'Reilly, 1995) | Reactions are replayed and turned into a few rules | `sleep.md` |
| Being tested beats reading again (Roediger and Karpicke, 2006), and guessing first helps even when the guess is wrong (Richland, Kornell and Kao, 2009) | Guess, read, close the book, take an exam somebody else wrote | `learn.md` |

## Where it is not like a brain on purpose

- **Two in five cells are never told what you like.** A brain cannot unknow your taste. This one can, and
  it is what keeps it from handing you the same idea for ever.
- **It keeps an honest score.** Its own bets count for nothing until they beat the dumbest possible
  guesser, the one that always says your average.
- **The dice are real.** Ask a language model for something random and it keeps picking the same things, so
  the script does the dealing.
- **Forgetting on request is complete.** The memory goes, and so does the copy in the backup.
