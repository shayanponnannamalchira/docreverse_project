# DocReverse

**Reverse-engineer company documents into a queryable model of how the organisation actually works.**

**[Try the live demo](https://docreverseproject.streamlit.app/)** with a made-up company. Nothing to install, no account needed. If it is asleep, wake it with the button and wait a moment.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies](https://img.shields.io/badge/core%20dependencies-none-brightgreen)
[![tests](https://github.com/shayanponnannamalchira/docreverse_project/actions/workflows/tests.yml/badge.svg)](https://github.com/shayanponnannamalchira/docreverse_project/actions/workflows/tests.yml)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

DocReverse reads policies, SOPs, runbooks, spreadsheets, slide decks, web pages and e-mails, and rebuilds the operating model they describe: **who does what, in which system, in what order, under which rules**, and **where the documents contradict each other or leave gaps**.

![Overview page: counts, problems found with their evidence, and the items with the biggest knock-on effect](docs/images/overview.png)

| | |
|---|---|
| **Accuracy** | 94% precision, 76% recall on relations in eight held-out synthetic documents, up from 73% / 15% in the first version. [How it was measured](#accuracy) |
| **Speed** | 500 short documents read and indexed in about 8 seconds on a laptop |
| **Dependencies** | None. Python standard library only: own parsers for Word, Excel and PowerPoint, own graph, own web server |
| **Quality** | 118 tests, lint and coverage checks, on Linux and Windows |

- **Finds problems, with proof:** contradicting deadlines, processes without an owner, references to missing documents. Every finding quotes the sentence it came from.
- **Knowledge graph:** ask what breaks if SAP goes down, or who depends on the Line Manager.
- **Responsibility matrix (RACI)** worked out from the text, as a page, Markdown or CSV.
- **Compare two versions** of a policy and see what changed in the way of working, not in the wording.
- **Two interfaces:** a local web page with no dependencies, and an optional Streamlit app for hosting a public demo.
- **Private:** runs on your machine, no account, no API key. An AI layer is optional and redacts sensitive data first.
- Reads `.txt .md .rst .log .html .csv .docx .xlsx .pptx .eml .pdf`

## Contents

- [Why](#why)
- [What you get](#what-you-get)
- [Example](#example)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Web interface](#web-interface)
- [Streamlit app](#streamlit-app)
- [Commands](#commands)
- [How it works](#how-it-works)
- [Using it on your own documents](#using-it-on-your-own-documents)
- [Optional AI mode](#optional-ai-mode)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Accuracy](#accuracy)
- [Limitations](#limitations)
- [Design decisions](#design-decisions)
- [Privacy](#privacy)
- [Extending](#extending)
- [Roadmap](#roadmap)
- [License](#license)

## Why

Knowledge about how a company runs is scattered across documents written by different people at different times. Nobody holds the whole picture, so you get processes with no owner, a policy that says 3 days while the procedure says 5, references to documents that no longer exist, and systems everyone uses but nobody has documented. DocReverse turns that pile into something you can ask questions of.

## What you get

| You ask | DocReverse answers from |
|---|---|
| What processes exist, and what are the steps? | Ordered lists and sequence wording under process-like headings |
| Who owns, approves or reviews what? | Sentence analysis into (subject, verb, object) relations |
| Which systems are used, and by whom? | Tool-name detection and `uses` relations |
| What is affected if SAP changes or fails? | Graph traversal (impact analysis, both directions) |
| What is missing or inconsistent? | Gap detectors: ownerless processes, conflicting numbers, broken references, stale documents |
| How does X work? / a free-form question | Full-text search plus graph facts, optionally an AI-written answer |

## Example

Given the sentence:

```text
Employee creates the Expense Report in Concur and attaches all receipts.
```

DocReverse extracts:

```text
entities   Employee (role) · Expense Report (artifact) · Concur (system)
relations  Employee  creates  Expense Report
           Employee  uses     Concur
```

Passive voice is handled too: *"The Expense Report is approved by the Line Manager."* becomes `Line Manager approves Expense Report`.

Across documents, `gaps` reports problems like these (abridged):

```text
[WARN] conflicting_numbers: Possible conflict: 3 business days vs 5 business days in similar statements.
[WARN] broken_reference: FIN-102 Expense Reimbursement SOP references HR-204, which is not among the ingested documents.
```

The repository includes a small made-up company in `sample_docs/` with deliberately planted problems, and a generated report in [docs/example_report.md](docs/example_report.md).

## Installation

Requires **Python 3.10 or newer**. Nothing else is needed for the core.

```bash
git clone https://github.com/shayanponnannamalchira/docreverse_project.git
cd docreverse_project
```

Optional extras:

```bash
pip install pypdf        # read PDF files (or install poppler's `pdftotext`)
pip install anthropic    # AI answers and deep extraction
pip install -e .         # optional: installs a `docreverse` command
```

## Quick start

```bash
python -m docreverse serve
```

Your browser opens. Choose **Add the sample documents** to try it on a made-up company, or drop in your own files.

Prefer the terminal? The same engine is available as commands:

```bash
python -m docreverse ingest sample_docs     # read everything, build .docreverse/index.db
python -m docreverse status
python -m docreverse processes
python -m docreverse processes --show "Expense" --mermaid
python -m docreverse explain "Line Manager"
python -m docreverse impact Concur
python -m docreverse impact "Expense Reimbursement SOP" --direction up
python -m docreverse gaps
python -m docreverse raci
python -m docreverse ask "who approves expense claims over 2500"
python -m docreverse report --out out/report.md
python -m docreverse graph --format mermaid --out out/graph.mmd
```

Compare two versions of the documents (output abridged):

```text
$ python -m docreverse compare policies-2025/ policies-2026/
~ rule     [FIN-101 Expense Policy] Receipts are mandatory for any expense over $50.
             was: Receipts are mandatory for any expense over $25.
~ owner    [Expense Reimbursement SOP] Finance Operations Lead
             was: Accounts Payable Supervisor
- step     [Expense Reimbursement SOP] Payroll Team schedules payment in the next payroll run.
```

Re-running `ingest` is incremental: unchanged files are skipped, unless the vocabulary file changed.

## Web interface

| Page | What it is for |
|---|---|
| **Overview** | Counts, the most serious problems, and what would cause the most disruption |
| **Processes** | Each recovered process as a step-by-step flow with owner, people, systems and decisions |
| **Responsibilities** | Who is responsible, accountable, consulted and informed in each process |
| **Explore** | Interactive map. Pick a person, system or process to see what it affects, what it depends on and the sentences that say so |
| **Issues** | Every gap and contradiction, with evidence |
| **Ask** | Question in, facts and source passages out (or a written answer with the optional AI layer) |
| **Documents** | Add files by drag and drop, or remove them |

![Responsibility matrix: roles as rows, processes as columns](docs/images/raci.png)

| Explore | Processes |
|---|---|
| ![Map with Concur selected, showing the roles and process that depend on it](docs/images/explore.png) | ![Access Request Procedure shown as four steps](docs/images/process.png) |

It has light and dark themes, works on narrow screens and by keyboard, and loads nothing from the internet. The server listens on `127.0.0.1` only and refuses requests from other websites.

`python -m docreverse snapshot --out site` writes the same pages as static files: a read-only copy to share or host anywhere.

## Streamlit app

The same engine as a [Streamlit](https://streamlit.io) app, running at **[docreverseproject.streamlit.app](https://docreverseproject.streamlit.app/)** so that people can try it without installing anything. It opens with the sample company and lets each visitor add their own files.

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py --server.address 127.0.0.1
```

To host your own copy, sign in to [Streamlit Community Cloud](https://share.streamlit.io), choose **Create app**, and select your fork, the branch `main` and the file `streamlit_app.py`.

Every visitor has a separate index in a temporary folder that is deleted after the visit. The AI layer is always off there, even if an API key is set. For real company documents use `python -m docreverse serve` on your own machine.

## Commands

| Command | What it does | Useful options |
|---|---|---|
| `ingest PATH...` | Read files or folders and build the index | `--gazetteer FILE` `--force` `--prune` `--deep` |
| `serve` | Open the web interface | `--port N` `--no-browser` `--gazetteer FILE` |
| `status` | Counts of documents, processes, relations, rules, graph size | |
| `processes` | List processes, or show one in full | `--show NAME` `--mermaid` |
| `explain TOPIC` | Profile of a role, team, system, form or process | |
| `impact TOPIC` | What is affected, or what it depends on | `--direction down\|up` `--depth N` |
| `gaps` | List detected problems with evidence | `--stale-days N` `--format json` `--fail-on warn` |
| `raci` | Responsibility matrix | `--format markdown\|csv\|json` `--out FILE` |
| `compare OLD NEW` | What changed between two versions | `--format json` |
| `snapshot` | Write the web interface as static files | `--out DIR` `--question TEXT` |
| `ask QUESTION` | Answer a question from the documents | `--no-llm` |
| `search QUERY` | Ranked full-text search | `-k N` |
| `graph` | Export the knowledge graph | `--format mermaid\|dot\|json` `--max-nodes N` `--out FILE` |
| `report` | Write the full Markdown report | `--out FILE` |

Global option: `--db PATH` (or env var `DOCREVERSE_DB`) chooses the index file, so projects can keep separate indexes.

### Problems it detects

`ownerless_process` · `inferred_owner` · `thin_process` · `broken_reference` · `missing_document` · `undocumented_system` · `undefined_acronym` · `stale_document` · `partly_read` · `duplicate_process` · `conflicting_numbers`

### Checking documents in CI

Keep policies in Git and let a pull request fail when it introduces a contradiction or a broken reference:

```yaml
- run: python -m docreverse ingest policies/
- run: python -m docreverse gaps --fail-on warn
```

## How it works

```mermaid
flowchart LR
    A[Files<br/>md docx xlsx pptx pdf html csv eml] --> B[Loaders<br/>neutral blocks]
    B --> C[Structure<br/>sections, title, type, owner fields]
    C --> D[Extraction<br/>entities, relations, rules,<br/>numbers, references, terms]
    D --> E[Process recovery<br/>steps, actors, owner]
    E --> F[(SQLite + full-text index)]
    F --> G[Knowledge graph]
    G --> H[explain / impact / gaps / ask / report]
    H --> I[Web interface]
    H --> J[Command line]
```

1. **Read.** Each loader turns a file into neutral blocks (headings, paragraphs, list items, table rows, formulas, comments). Word, PowerPoint and Excel are parsed straight from their XML. Excel formulas and Word reviewer comments are kept.
2. **Structure.** Blocks are grouped into sections; the title, document code (such as `FIN-102`), document type and header fields (`Owner:`, `Last Reviewed:`) are found.
3. **Extract.** Rule-based detection of four entity kinds (role, team, system, artifact), names learned from how the document uses them, relations from verb events (active and passive voice, shared subjects, "it" and "the request", negation), rules (must / must not / should / may), numbers with units, cross-references and glossary terms.
4. **Recover processes.** Ordered steps become processes with an actor and systems per step, decision flags, and an owner marked *stated* or *inferred*.
5. **Store and graph.** Everything goes into one SQLite file with full-text search (BM25), then into a graph with evidence on every edge.
6. **Analyse.** Impact analysis treats *flow* edges (sends_to, approves, triggers...) as carrying impact forward and *dependency* edges (uses, depends_on, references...) as carrying it backward. People and teams are shown as affected but not chained through.

## Using it on your own documents

```bash
python -m docreverse ingest /path/to/your/documents
python -m docreverse status
python -m docreverse gaps
```

Run `status` and `gaps` first: they show quickly how well the extraction fits your writing style. If systems or roles are missed, add a vocabulary file:

```json
{
  "systems": ["Workday", "PagerDuty"],
  "roles":   ["Incident Commander"],
  "teams":   ["Security Team"],
  "aliases": {"SAP ERP": "SAP", "Service Now": "ServiceNow"}
}
```

```bash
python -m docreverse ingest /path/to/docs --gazetteer company.json
```

Treat every finding as a question to verify against the evidence sentence it shows.

## Optional AI mode

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
python -m docreverse ask "how does a vendor get approved?"
python -m docreverse ingest /path/to/docs --deep
```

- `ask` writes a cited answer from retrieved passages and graph facts. Without a key it shows the relevant passages instead.
- `ingest --deep` asks the model to extract processes, relations, rules and terms section by section, and marks them as coming from the model.
- The model name defaults to `claude-sonnet-5-5`; change it with `DOCREVERSE_MODEL`.
- Before any text is sent, e-mail addresses, phone numbers, SSNs, Luhn-valid card numbers, IBANs and key-like secrets are replaced with placeholders (best effort).

## Project structure

```text
docreverse_project/
├── docreverse/
│   ├── cli.py            command-line interface
│   ├── config.py         defaults and supported extensions
│   ├── models.py         data classes
│   ├── textutil.py       sentence splitting, stop-words, helpers
│   ├── structure.py      blocks -> sections, title, code, type, fields
│   ├── pipeline.py       analysis, chunking, file discovery, incremental ingest
│   ├── store.py          SQLite schema and full-text search
│   ├── model.py          loads the store, builds the graph
│   ├── graph.py          knowledge graph, impact analysis, exports
│   ├── analyze.py        overview, ownership, systems map, gap detectors
│   ├── qa.py             retrieval + graph facts -> answer
│   ├── raci.py           responsibility matrix
│   ├── compare.py        differences between two versions
│   ├── report.py         Markdown report with Mermaid diagrams
│   ├── snapshot.py       static copy of the web interface
│   ├── llm.py            optional AI layer
│   ├── server.py         local web server and JSON API
│   ├── web/              the interface: plain HTML, CSS and JavaScript
│   ├── redact.py         removes sensitive tokens before AI calls
│   ├── ingest/           text, html, office (docx/pptx/xlsx), other (csv/pdf/eml)
│   └── extract/          entities, context, relations, processes, rules, facts
├── streamlit_app.py      optional Streamlit app (settings in .streamlit/)
├── eval/                 labelled documents and the accuracy script
├── tests/                118 tests and Office-file builders
├── sample_docs/          fictional company documents with planted problems
├── scripts/make_samples.py
├── .github/workflows/    runs the tests on Linux and Windows, lint and coverage
└── docs/                 design guide, project report, example output, screenshots
```

For a plain-language explanation, read the [project report](docs/Project_Report.pdf) (source in `docs/report/`, printed by `scripts/build_report.py`). A detailed walk-through of every module is in [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md).

## Testing

```bash
python -m unittest discover -s tests -t .
```

Tests of the Streamlit app are skipped when Streamlit is not installed. The 118 tests cover extraction, the file loaders, every command, the web API (including its security checks), the accuracy scorer and end-to-end runs over the sample documents. GitHub Actions runs them on Linux and Windows, plus lint (`ruff`), a coverage floor, and a check that the published accuracy figures match the code.

## Accuracy

Measured on eight documents (factory, company cards, severe weather, grants, access control, school kitchens, a release
meeting, building maintenance) that were written, labelled and committed **before** the current rules. They include
tables, legal wording, an e-mail, minutes and wrapped lines.

| Relations between entities, same eight documents | Precision | Recall | F1 |
|---|---|---|---|
| 1.1: text between neighbouring names | 73% | 15% | 24% |
| 1.3: verb events and document context | 86% | 44% | 58% |
| **1.4: more sentence patterns, tables, pronouns** | **94%** | **76%** | **84%** |

Entities (name and kind) went from 78% to 91% F1. Version 1.3 had scored 81% recall on an earlier, easier set of six
documents; the harder set showed that figure was too kind. The remaining errors are listed, unfixed, in
[eval/RESULTS.md](eval/RESULTS.md): fixing them would turn the test into training data. The set is small (109 relations,
115 entities) and synthetic, and has the same author as the rules, so expect lower figures on real company documents.
Method and labelling rules: [eval/](eval/README.md).

```bash
python eval/evaluate.py --write
```

## Limitations

- **Heuristics, not understanding.** Expect missed and occasionally wrong relations; each shows its evidence sentence.
- **Naming.** Lowercase roles are mostly recognised only after a determiner, and unusual job titles or product names may need the vocabulary file. A place name after "in" can be mistaken for a system.
- **Prose-only processes** with no steps or sequence words are missed (try `--deep`).
- **Conflict detection** compares sentence similarity, so it can raise false alarms or miss differently worded conflicts.
- **Spreadsheets:** the first 5,000 rows of a sheet are read, and `gaps` reports a file that was cut. Formulas are searchable but not yet modelled as a dependency graph.
- **Scanned PDFs** need OCR first. English only.
- Documents describe what *should* happen, not necessarily what people do.

## Design decisions

- **Rules before AI.** Findings about who approves what must be traceable. Every result here points to a sentence and is the same on every run; the AI layer only adds to it and is marked as such.
- **No dependencies.** The people who hold these documents often cannot install packages or use a cloud service. The cost is maintaining small parsers for Office files.
- **Learn names from use.** No word list contains "Grants Convenor" or "GitHub Actions". Being the subject of "approves" or following "deployed using" gives the kind away, so one clear sentence is enough for the whole document.
- **Impact stops at people.** If SAP fails, the accountant is affected, but not everything else the accountant does. Chaining through people would make nearly everything depend on everything.

## Privacy

Run on your own machine, nothing leaves it unless you opt in to the AI features. If you host the Streamlit app, visitors' files are sent to that host and kept there until their session ends. The index is a local file; `.docreverse/` is git-ignored. Files added in the browser are copied to `uploads/` beside the index, and that copy is deleted when you remove the document. Only analyse documents you are permitted to process, and treat generated reports with the same care as the source documents, since they quote them.

## Extending

- **New file format:** write `load_xxx(path) -> (blocks, metadata)`, register it in `docreverse/ingest/__init__.py`, add the extension to `config.py`.
- **New relation verb:** add its forms to `_ACTIVE` or `_PASSIVE` in `extract/relations.py` and the predicate to the flow or dependency set in `graph.py`.
- **New check:** add a block to `Analyzer.gaps()` in `analyze.py`.
- **Another language:** replace the role, verb and cue lists.

## Roadmap

- [ ] OCR for scanned documents
- [ ] Spreadsheet formula dependency graph
- [ ] Semantic (embedding) search alongside keyword search
- [ ] Labelled evaluation set from real documents

## License

[MIT](LICENSE)

## Author

Shayan Ponnanna Malchira
