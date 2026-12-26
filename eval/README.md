# Extraction evaluation

`python eval/evaluate.py --write` scores DocReverse's extraction against labelled answers and writes
[RESULTS.md](RESULTS.md).

## Two sets

| Folder | Documents | Used for |
|---|---|---|
| `dev/` | 10, the two earlier held-out sets | Working on the rules. Scores here say nothing about accuracy: the rules were fitted to these files |
| `heldout/` | 8 (factory, company cards, severe weather, grants, access control, school kitchens, release meeting, building maintenance) | The reported accuracy |

Each held-out set is used once. When its errors have been studied it moves to `dev/`, and a new set is written, labelled
and committed *before* the rules change again. The git history shows the order. The third set, now in `heldout/`, is
deliberately harder: tables, legal wording, an e-mail, meeting minutes, HTML and wrapped lines.

| Rules, all scored on the present `heldout/` | Entity F1 | Relation precision | Relation recall | Relation F1 |
|---|---|---|---|---|
| 1.1 (text between neighbouring names) | 78% | 73% | 15% | 24% |
| 1.3 (verb events and document context) | 89% | 86% | 44% | 58% |
| 1.4 (more sentence patterns, tables, pronouns) | 91% | 94% | 76% | 84% |

On the second set, version 1.3 had scored 94% precision and 81% recall. That set was short and plainly worded; the drop to
44% recall on this one is the reason to keep writing new sets.

While the 1.4 rules were written, only the total scores of version 1.3 on this set were looked at. The 1.4 score comes from
the first run after the rules were committed.

**Do not tune the rules on `heldout/`.** The errors in RESULTS.md are left unfixed on purpose.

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

- 109 labelled relations and 115 entities is a small sample: one more hit or miss moves relation recall by about one point.
- The documents are synthetic and short. Real company documents are longer and messier, and scores on
  them will be lower.
- The documents and the rules have the same author, who knew the texts while writing the rules. The set is therefore not
  independent, even though it was written first and its errors were not looked at, and the scores are likely optimistic. The labels are a single reading; a second labeller would disagree on some borderline verbs.
