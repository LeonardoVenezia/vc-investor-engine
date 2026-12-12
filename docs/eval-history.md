# Evaluation history

Which set was used for what, so no number is presented as something it is not.

| date | set | use | outcome |
|---|---|---|---|
| 11 Dec | `extract/dev` | iterating | - |
| 11 Dec | `extract/eval` (10 fixtures, 15 people) | frozen, scored when a change is proposed | baseline 13/15, now 15/15 |
| 12 Dec | `extract/eval2` (5 fixtures) | reserved for the model comparison; **scored once by accident** when the bench grew a loop over reserved folders (100 % precision, 88 % recall) | still the set for the model comparison, but it is not a virgin hold-out |
| 12 Dec | `extract/eval3` (12 fixtures) | fresh out-of-sample, then used to fix 5 failures | 93/88 first, 100/100 after fixing (burned) |
| 12 Dec | `extract/eval4` (6 fixtures) | fresh out-of-sample, then used to fix 4 failures | 100/45 first, 100/100 after fixing (burned) |
| 12 Dec | `extract/eval5` (8 fixtures) | fresh out-of-sample, then used to fix attribution | 50/54 first, 88/54 after the attribution guard (burned) |

Every number above comes from a small synthetic set. None of them estimates real-world
performance, and none of them shows whether a model would do better: the model path has not been
run since the pause.
