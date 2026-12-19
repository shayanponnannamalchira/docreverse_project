# Extraction evaluation

`python eval/evaluate.py --write` scores DocReverse's extraction against hand-labelled answers and writes
[RESULTS.md](RESULTS.md).

## Why a held-out set

The documents in `sample_docs/` were written alongside the extraction rules, so scores on them would flatter the
rules. The four documents in `heldout/` were written afterwards, in a different domain (refunds, leave, change
management, purchasing), and labelled from the text before DocReverse was run on them.

**Do not tune the rules on these files.** Once a rule is changed because of an error listed in RESULTS.md, these
documents stop being held out. To measure a fix fairly, add new documents and labels first.

## Labelling rules

- **Entities** are roles, teams, systems and artifacts (forms, requests, documents), as a careful reader would name
  them. Plurals are folded into the singular. `A|B` lists accepted names, for example `Legal Team|Legal`.
- **Relations** use DocReverse's predicate set: `approves`, `reviews`, `responsible_for`, `reports_to`, `creates`,
  `submits`, `sends_to`, `uses`, `stored_in`, `depends_on`, `triggers`.
- Only relations between two entities are labelled. Free-text objects ("approves refunds above $1,000") are left
  out, and predicted relations with a free-text object are not scored.
- "A creates X in S" gives `A creates X` and `A uses S`. "A sends X to B" gives `A submits X` and `A sends_to B`.
  "X is stored in S" gives `X stored_in S`. "S integrates or syncs with T" gives `S depends_on T`.
- A reference such as "the request" or "Requests longer than fifteen days" counts as the artifact it refers to.
- The value of an `Owner:` field is labelled as a team; the field name itself is not an entity.

## Limits

35 labelled relations and 44 entities is a small sample: one more hit or miss moves relation recall by about
3 points. The labels are one person's reading; a second labeller would disagree on some borderline verbs.
