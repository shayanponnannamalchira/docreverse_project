"""DocReverse as a Streamlit app, so it can be hosted and tried without installing anything.

    pip install -r requirements.txt
    streamlit run streamlit_app.py --server.address 127.0.0.1

Every visitor gets a private index in a temporary folder that is deleted when the session ends. The optional AI layer
is switched off here: a public page must not send visitors' documents to another service or spend the owner's API key.
"""
from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import List

import streamlit as st

from docreverse.config import SUPPORTED_EXTENSIONS
from docreverse.graph import node_id
from docreverse.raci import to_csv
from docreverse.server import SAMPLES, ApiError, App

PAGES = ["Overview", "Processes", "Responsibilities", "Explore", "Issues", "Ask", "Documents"]
QUESTIONS = ["Who approves expense claims over $2,500?", "How does a vendor get approved?", "What happens in a Severity 1 incident?"]
COLOURS = {"role": "#136f8a", "team": "#2f7a4d", "system": "#a65508", "process": "#7a4fa3", "artifact": "#5f6f79", "document": "#b03a5b"}
MAX_DOCUMENTS = 50
MAX_ARROWS = 40


# ---------------------------------------------------------------- helpers
def esc(text: object) -> str:
    """Document text is untrusted: show Markdown, HTML, links and $formulas$ as the characters they are."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|$~<>:&=])", r"\\\1", " ".join(str(text).split()))


def words(name: str) -> str:
    return name.replace("_", " ")


def plural(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def quote(sentences: List[str]) -> None:
    for s in sentences:
        st.markdown(f"> {esc(s)}")


def new_app() -> App:
    folder = tempfile.TemporaryDirectory(prefix="docreverse-", ignore_cleanup_errors=True)
    app = App(str(Path(folder.name) / "index.db"))
    app.llm.client = None
    app.folder = folder         # deleted together with the app when the session ends
    return app


def session_app() -> App:
    if "app" not in st.session_state:
        app = new_app()
        app.add_samples()
        st.session_state.app = app
    return st.session_state.app


def show_topic(node_id: str) -> None:
    st.session_state.page = "Explore"
    st.session_state.topic = node_id


def show_page(name: str) -> None:
    st.session_state.page = name


def show_issue(issue: dict) -> None:
    with st.container(border=True):
        level = ":orange-badge[Check this]" if issue["severity"] == "warn" else ":gray-badge[For information]"
        st.markdown(f"{level} **{words(issue['kind']).capitalize()}**")
        st.markdown(esc(issue["message"]))
        quote(issue["evidence"])


# ---------------------------------------------------------------- pages
def overview(app: App) -> None:
    summary, issues = app.summary(), app.issues()
    counts = summary["overview"]
    st.title("How this company works, according to its documents")
    row = st.container(horizontal=True, gap="large")        # wraps on a phone, where columns would stack
    for label, n in [
            ("Documents", counts["documents"]), ("Processes", counts["processes"]), ("Relations", counts["relations"]),
            ("Rules", counts["rules"]), ("Issues", len(issues))]:
        row.metric(label, n, width="content")

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Look at these first")
        # a contradiction between documents says more than an old review date
        first = sorted(issues, key=lambda i: (i["severity"] != "warn", i["kind"] != "conflicting_numbers"))[:3]
        for issue in first:
            show_issue(issue)
        if not issues:
            st.write("No problems found.")
        else:
            st.button(f"See all {plural(len(issues), 'issue')}", on_click=show_page, args=("Issues",))
    with right:
        st.subheader("Biggest knock-on effect")
        st.caption("How many items are affected if this one changes or fails.")
        for row in summary["critical"]:
            st.button(f"{esc(row['name'])}: {row['downstream']}", key=f"critical-{row['kind']}-{row['name']}",
                      on_click=show_topic, args=(node_id(row["kind"], row["name"]),), width="stretch")


def processes(app: App) -> None:
    st.title("Processes")
    found = app.processes()
    if not found:
        st.info("No processes were found. DocReverse looks for numbered steps under a heading such as “Procedure”.")
        return
    by_id = {p["id"]: p for p in found}
    p = by_id[st.selectbox("Process", list(by_id), format_func=lambda i: f"{by_id[i]['name']} ({by_id[i]['document']})")]
    source = {"stated": "stated in the document", "inferred": "a guess from the steps, please confirm"}.get(p["owner_source"], "")
    st.markdown(f"**Owner:** {esc(p['owner'])} ({source})" if p["owner"] else "**Owner:** nobody is named")
    if p["trigger"]:
        st.markdown(f"**Starts:** {esc(p['trigger'])}")
    if p["systems"]:
        st.markdown(f"**Systems:** {esc(', '.join(p['systems']))}")
    for step in p["steps"]:
        with st.container(border=True):
            number, text = st.columns([1, 14])
            number.markdown(f"**{step['n']}**")
            text.markdown(esc(step["text"]))
            notes = ["Decision"] if step["is_decision"] else []
            notes += [f"Done by {step['actor']}"] if step["actor"] else ["Nobody is named for this step"]
            notes += [f"In {', '.join(step['systems'])}"] if step["systems"] else []
            text.caption(esc(". ".join(notes)))


def responsibilities(app: App) -> None:
    st.title("Responsibilities")
    matrix = app.raci()
    if not matrix["rows"]:
        st.info("The matrix is built from processes, and none were found in these documents.")
        return
    st.write("**R** carries out steps, **A** owns the process, **C** approves or reviews, **I** is informed.")
    # two documents may describe a process of the same name: the table needs distinct column names
    names = [r["process"] for r in matrix["rows"]]
    titles = [n if names.count(n) == 1 else f"{n} ({r['document']})" for n, r in zip(names, matrix["rows"])]
    table = {"Role or team": matrix["people"]}
    for i, (title, row) in enumerate(zip(titles, matrix["rows"])):
        table[title if title not in table else f"{title} {i + 1}"] = [row["cells"].get(person, "") for person in matrix["people"]]
    st.dataframe(table, hide_index=True, height="content", column_config={"Role or team": st.column_config.TextColumn(pinned=True)})
    for row in matrix["rows"]:
        if row["problems"]:
            st.warning(f"{esc(row['process'])}: {', '.join(row['problems'])}.")
    st.download_button("Download as CSV", "\ufeff" + to_csv(matrix), "responsibilities.csv", "text/csv")


def dot(app: App, node_id: str) -> tuple:
    """The chosen item and its direct neighbours as Graphviz source, and how many arrows were left out."""
    graph = app.model.graph
    edges = graph.in_edges(node_id) + graph.out_edges(node_id)

    def text(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = ["digraph {", 'rankdir=LR; bgcolor="transparent"; nodesep=0.15; ranksep=1.1;',
             'node [shape=box, style=filled, color="transparent", fontcolor="white", fontname="Arial", fontsize=12];',
             'edge [color="#7b8891", fontcolor="#7b8891", fontname="Arial", fontsize=10];']
    shown = edges[:MAX_ARROWS]
    for nid in dict.fromkeys([node_id, *(n for e in shown for n in (e.src, e.dst))]):
        node = graph.nodes[nid]
        lines.append(f"{text(nid)} [label={text(node.label)}, fillcolor={text(COLOURS.get(node.kind, '#5f6f79'))}];")
    lines += [f"{text(e.src)} -> {text(e.dst)} [label={text(words(e.rel))}];" for e in shown]
    return "\n".join([*lines, "}"]), len(edges) - len(shown)


def reach(title: str, items: List[dict], none: str) -> None:
    st.subheader(title)
    if not items:
        st.write(none)
    for item in items:
        how = "directly" if item["depth"] == 1 else f"in {item['depth']} steps"
        st.markdown(f"- {esc(item['label'])} ({item['kind']}, {how})")


def explore(app: App) -> None:
    st.title("Explore")
    nodes = {nid: n for nid, n in app.model.graph.nodes.items() if n.kind != "document" and app.model.graph.degree(nid)}
    if not nodes:
        st.info("No people, systems or processes were found in these documents.")
        return
    order = sorted(nodes, key=lambda nid: nodes[nid].label.lower())
    if st.session_state.get("topic") not in nodes:
        st.session_state.topic = "system:sap" if "system:sap" in nodes else max(order, key=app.model.graph.degree)
    chosen = st.selectbox("Person, team, system, form or process", order, key="topic",
                          format_func=lambda nid: f"{nodes[nid].label} ({nodes[nid].kind})")
    topic = app.topic(chosen)
    for term in topic["terms"]:
        st.markdown(f"**{esc(term['term'])}** is {esc(term['definition'])}")

    left, right = st.columns(2, gap="large")
    with left:
        reach("If it changes or fails, this is affected", topic["affects"], "Nothing in the documents depends on it.")
    with right:
        reach("It depends on", topic["depends_on"], "The documents name nothing it depends on.")

    st.subheader("Direct links")
    source, hidden = dot(app, chosen)
    st.graphviz_chart(source)
    if hidden:
        st.caption(f"{plural(hidden, 'more link')} listed below but not drawn.")
    st.subheader("The sentences that say so")
    for r in topic["relations"]:
        st.markdown(f"**{esc(r['subject'])}** {words(r['relation'])} **{esc(r['object'])}**")
        quote(r["evidence"])


def issues(app: App) -> None:
    st.title("Issues")
    found = app.issues()
    if not found:
        st.success("No problems found.")
        return
    st.write("Each one is a question to check against the sentences shown, not a verdict.")
    kinds = sorted({i["kind"] for i in found})
    wanted = st.multiselect("Show only", kinds, format_func=lambda k: words(k).capitalize(), placeholder="All kinds")
    for issue in found:
        if not wanted or issue["kind"] in wanted:
            show_issue(issue)


def ask(app: App) -> None:
    st.title("Ask")
    st.write("Finds the facts and passages that answer your question. No AI is used: every result comes from a sentence in the documents.")

    def use(question: str) -> None:
        st.session_state.question = question

    if any(Path(d["path"]).parent == SAMPLES for d in app.model.docs.values()):     # they are about the sample company
        for i, q in enumerate(QUESTIONS):
            st.button(esc(q), key=f"example-{i}", on_click=use, args=(q,))
    question = st.text_input("Question", key="question", max_chars=500)
    if not question.strip():
        return
    answer = app.ask(question)
    if not answer["facts"] and not answer["passages"]:
        st.info("Nothing in the documents relates to that question.")
        return
    if answer["facts"]:
        st.subheader("Facts")
        for fact in answer["facts"]:
            st.markdown(f"- {esc(fact)}")
    if answer["passages"]:
        st.subheader("Passages")
    for p in answer["passages"]:
        with st.container(border=True):
            st.markdown(f"**{esc(p['title'])}**, {esc(p['section'])}")
            for line in filter(None, map(str.strip, p["text"].splitlines())):
                st.markdown(esc(line))


def add_files(app: App, files: list) -> None:
    added, problems = 0, []
    room = MAX_DOCUMENTS - len(app.model.docs)
    with st.spinner("Reading the documents"):
        for f in files[:max(room, 0)]:
            try:
                app.upload(f.name, f.getvalue())
                added += 1
            except ApiError as e:
                problems.append(str(e))
    if len(files) > room:
        problems.append(f"This page holds {MAX_DOCUMENTS} documents at most. Run DocReverse on your computer for more.")
    st.session_state.result = (added, problems)


def documents(app: App) -> None:
    st.title("Documents")
    added, problems = st.session_state.pop("result", (0, []))
    if added:
        st.success(f"{plural(added, 'document')} read.")
    for problem in problems:
        st.error(esc(problem))

    with st.form("add", clear_on_submit=True):
        files = st.file_uploader("Add your own documents", accept_multiple_files=True, type=sorted(e[1:] for e in SUPPORTED_EXTENSIONS))
        st.caption("They are kept in a temporary folder for this visit only. If this page is on the internet, do not add confidential documents.")
        if st.form_submit_button("Add documents", type="primary") and files:
            add_files(app, files)
            st.rerun()

    listed = app.summary()["documents"]
    row = st.container(horizontal=True)
    if listed and row.button("Remove all"):
        for d in listed:
            app.remove(d["id"])
        st.rerun()
    if row.button("Add the sample company"):
        app.add_samples()
        st.rerun()
    if listed:
        row.download_button("Download full report", app.report(), "docreverse-report.md", "text/markdown")
    for d in listed:
        with st.container(border=True):
            text, action = st.columns([5, 1], vertical_alignment="center")
            text.markdown(f"**{esc(d['title'])}**")
            text.caption(f"{esc(d['file'])}, {plural(d['sections'], 'section')}, owner: {esc(d['owner'] or 'not stated')}")
            if action.button("Remove", key=f"remove-{d['id']}", width="stretch"):
                app.remove(d["id"])
                st.rerun()


# ---------------------------------------------------------------- the page
def main() -> None:
    st.set_page_config(page_title="DocReverse", page_icon=":material/account_tree:", layout="wide")
    app = session_app()
    with st.sidebar:
        st.header("DocReverse")
        st.write("Reads company documents and rebuilds how the company works: who does what, in which system, and where documents disagree.")
        page = st.radio("Page", PAGES, key="page", label_visibility="collapsed")
        st.caption("The company shown first is made up. Add your own files under Documents.")
        st.markdown("[Source code on GitHub](https://github.com/shayanponnannamalchira/docreverse_project)")
    if page != "Documents" and not app.model.docs:
        st.title("No documents yet")
        st.write("Add your own files, or bring back the sample company.")
        st.button("Go to Documents", type="primary", on_click=show_page, args=("Documents",))
        return
    dict(zip(PAGES, [overview, processes, responsibilities, explore, issues, ask, documents]))[page](app)


main()
