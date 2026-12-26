# Extraction evaluation

`python eval/evaluate.py --write` scores DocReverse's extraction against labelled answers and writes
[RESULTS.md](RESULTS.md).

## Two sets

| Folder | Documents | Used for |
|---|---|---|
| `dev/` | 4 (refunds, leave, change management, purchasing) | Working on the rules. Scores here say nothing about accuracy: the rules were fitted to these files |
| `heldout/` | 6 (warehouse, clinic, data breach, hiring, month-end close, field service) | The reported accuracy |

`dev/` was the first held-out set. Its errors were studied to improve the rules, which used it up. The six documents
in `heldout/` were written, labelled and committed *before* the rules were changed, and only their total scores were
looked at until the new rules were committed. The git history shows the order.

| Rules, scored on `heldout/` | Entity F1 | Relation precision | Relation recall | Relation F1 |
|---|---|---|---|---|
| Before (text between neighbouring names) | 73% | 76% | 28% | 41% |
| After (verb events and document context) | 94% | 94% | 81% | 87% |

**Do not tune the rules on `heldout/`.** The errors in RESULTS.md are left unfixed on purpose. Once one of them is used to
change a rule, move the files to `dev/` and write new ones.

Version 1.3 changed file reading after the held-out set had been opened: numbered section titles are no longer taken for
process steps, a fault that showed in both folders. No extraction rule was changed because of a held-out error, and the
scores did not move.

## Labelling rules

- **Entities** are roles, teams, systems and artifacts (forms, requests, documents), as a careful reader would name
  them. Plurals are folded into the singular. `A|B` lists accepted names, for example `Legal Team|Legal`.
- **Relations** use DocReverse's predicate set: `approves`, `reviews`, `responsible_for`, `reports_to`, `creates`,
  `submits`, `sends_to`, `uses`, `stored_in`, `depends_on`, `triggers`.
- Only relations between two entities are labelled. Free-text objects ("approves refunds above $1,000") are left
  out, and predicted relations with a free-text object are not scored.
- "A creates X in S" gives `A creates X` and `A uses S`. "A sends X to B" gives `A submits X` and `A sends_to B`.
  "X is stored in S" gives `X stored_in S`. "S integrates or syncs with T" gives `S depends_on T`; "S feeds T" gives
  `T depends_on S`.
- A reference such as "the request" or "it" counts as the artifact it refers to.
- The value of an `Owner:` field is labelled as a team or role; the field name itself is not an entity.

## Limits

- 79 labelled relations and 99 entities is a small sample: one more hit or miss moves relation recall by about one point.
- The documents are synthetic, short and cleanly written. Real company documents are longer and messier, and scores on
  them will be lower.
- The documents and the rules have the same author, so the set is not independent of the rules even though it was
  written first. The labels are a single reading; a second labeller would disagree on some borderline verbs.
