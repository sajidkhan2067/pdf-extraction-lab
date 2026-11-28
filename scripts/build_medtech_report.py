"""Build a portable, self-contained report from retained public-corpus evidence."""

import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pdf_extractor.exports import atomic

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/medtech"


def main():
    sources = json.loads((RESULTS / "sources.json").read_text())
    plans = json.loads((RESULTS / "screening_plan.json").read_text())
    evaluations = [
        json.loads(p.read_text()) for p in sorted((RESULTS / "evaluations").glob("M*.json"))
    ]
    by_id = {s["id"]: s for s in sources}
    by_plan = {p["source"]["id"]: p for p in plans}
    for evaluation in evaluations:
        source = by_id[evaluation["id"]]
        if evaluation["sha256"] != source["sha256"]:
            raise ValueError("Evaluation/source mismatch: " + source["id"])
        evaluation.update(title=source["title"], family=source["family"], url=source["url"])
        atomic(RESULTS / "evaluations" / (source["id"] + ".json"), json.dumps(evaluation, indent=2))
    atomic(RESULTS / "evaluation.json", json.dumps(evaluations, indent=2))
    audit = json.loads((RESULTS / "manual_checks.json").read_text())
    coverage = json.loads((RESULTS / "coverage.json").read_text())
    digest_checks = []
    for source in sources:
        actual = hashlib.sha256((ROOT / source["path"]).read_bytes()).hexdigest()
        digest_checks.append({"id": source["id"], "matches": actual == source["sha256"]})
    outcomes = Counter(e["outcome"] for e in evaluations)
    finding_codes = Counter()
    engines = Counter()
    invariants = []
    for evaluation in evaluations:
        finding_codes.update(evaluation.get("finding_codes", {}))
        if evaluation["outcome"] != "failed":
            result = json.loads((ROOT / evaluation["output_path"] / "document.json").read_text())
            engines.update(p["engine"] for p in result["pages"] if p["status"] != "excluded")
            invariants.append(evaluation.get("invariants", {}))
    tests_log = (ROOT / "results/public_tests.log").read_text()
    passed = re.search(r"(\d+) passed", tests_log)
    summary = {
        "date": datetime.now(ZoneInfo("America/Regina")).strftime("%Y-%m-%d"),
        "public_pdfs": len(sources),
        "unique_source_hashes": len({s["sha256"] for s in sources}),
        "source_pages_native_inspected": sum(len(p["page_features"]) for p in plans),
        "source_pages": sum(s["pages"] for s in sources),
        "pages_selected_for_structured_extraction": sum(len(p["selected_pages"]) for p in plans),
        "full_document_runs": sum(p["scope"] == "full_document" for p in plans),
        "sampled_document_runs": sum(p["scope"] != "full_document" for p in plans),
        "semantic_document_categories": len({s["family"] for s in sources}),
        "outcomes": dict(outcomes),
        "selected_page_engines": dict(engines),
        "input_hash_checks_passed": sum(x["matches"] for x in digest_checks),
        "software_tests_passed": int(passed[1]) if passed else None,
        "selected_assertions_passed": audit["facts_passed"],
        "selected_assertions_total": audit["facts_total"],
        "selected_assertion_documents": len({c["source_id"] for c in audit["checks"]}),
        "known_unresolved_case_count": len(audit["known_unresolved"]),
        "catalogued_patterns": len(coverage),
        "catalogue_states": dict(Counter(c["status"] for c in coverage)),
        "finding_codes": dict(finding_codes),
        "unique_block_ids_all_runs": all(x.get("unique_block_ids") for x in invariants),
        "all_source_pages_accounted": all(x.get("source_pages_accounted") for x in invariants),
        "table_assembly_reference_coverage_all_applicable_runs": all(
            x.get("assembly_cell_reference_coverage") in {None, 1.0} for x in invariants
        ),
        "notice": "Not an overall accuracy measurement. Public PDFs do not establish coverage of private templates. All outputs are unverified.",
    }
    atomic(RESULTS / "summary.json", json.dumps(summary, indent=2))
    corpus = []
    for evaluation in evaluations:
        source = by_id[evaluation["id"]]
        plan = by_plan[evaluation["id"]]
        corpus.append(
            {
                **evaluation,
                "source_page": source["source_page"],
                "pages": source["pages"],
                "sha256": source["sha256"],
                "selected_pages": plan["selected_pages"],
                "family_note": source.get(
                    "family_note", "Semantic category; not a distinct layout template"
                ),
            }
        )
    data = {"summary": summary, "corpus": corpus, "audit": audit, "coverage": coverage}
    encoded = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    template = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Public MedTech PDF Validation</title><style>
:root{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;color:#1c3540;background:#f5f8fa;font-size:16px;--teal:#08766f;--border:#d6e3e7}*{box-sizing:border-box}body{margin:0}header{padding:52px max(25px,calc((100vw - 1200px)/2));background:#113e47;color:#fff}header span{font-size:.77rem;letter-spacing:.12em;color:#a5d9ce}h1{font-size:clamp(2rem,4vw,3.1rem);letter-spacing:-.04em;margin:15px 0}header p{max-width:860px;line-height:1.8;color:#d6e8eb}.wrap{max-width:1250px;padding:28px;margin:auto}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:4px}.metric{background:#fff;border:1px solid var(--border);border-radius:9px;padding:20px}.metric strong{font-size:1.8rem;display:block}.metric span{font-size:.85rem;color:#607883;line-height:1.7}.notice{background:#fff6e5;border:1px solid #ead7af;border-radius:8px;padding:18px;margin:25px 0;line-height:1.8;font-size:.91rem}.tabs{display:flex;gap:8px;flex-wrap:wrap;border-bottom:1px solid var(--border);margin:30px 0 25px}.tabs button{font:inherit;border:0;border-bottom:3px solid transparent;padding:12px;background:none;color:#57727e;cursor:pointer}.tabs button.active{color:var(--teal);border-bottom-color:var(--teal);font-weight:700}section{display:none}section.active{display:block}h2{font-size:1.45rem;letter-spacing:-.025em}h3{font-size:1.07rem}p,li{line-height:1.8}p{color:#48636f}a{color:#08766f}.filter{display:flex;gap:12px;margin:20px 0}input,select{font:inherit;border:1px solid #bacfd5;border-radius:6px;background:white;padding:11px}input{flex:1;min-width:100px}.table-wrap{overflow:auto;border:1px solid var(--border);border-radius:8px;background:white}table{border-collapse:collapse;width:100%;font-size:.84rem}th,td{padding:13px 14px;text-align:left;border-bottom:1px solid #e0e9ec;vertical-align:top;min-width:90px}th{background:#eaf3f2;font-weight:650}td{line-height:1.7}td small{display:block;font-size:.73rem;color:#6b808a;margin-top:7px;overflow-wrap:anywhere;max-width:350px}.badge{display:inline-block;border-radius:20px;background:#e5f2ef;color:#276d5d;padding:4px 9px;font-size:.75rem;white-space:nowrap}.badge.warn{background:#fff1d6;color:#885c13}.badge.error{background:#fae7e3;color:#a44137}.card{background:white;border:1px solid var(--border);border-radius:8px;padding:23px;margin:18px 0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}code{font-size:.85em;background:#edf3f5;padding:2px 5px;border-radius:4px}.subtle{font-size:.83rem;color:#6b7f89}pre{white-space:pre-wrap;background:#163b45;color:#e2eff0;border-radius:7px;padding:20px;font-size:.85rem;line-height:1.8}footer{border-top:1px solid var(--border);padding-top:25px;margin-top:35px;font-size:.83rem;color:#657e89}.empty{padding:25px}@media(max-width:800px){.metrics{grid-template-columns:1fr 1fr}.grid{grid-template-columns:1fr}.wrap{padding:18px}.filter{flex-direction:column}}@media print{header{background:white;color:#163b45;padding:20px}header span,header p{color:#48636f}.tabs,.filter{display:none}section{display:block!important;break-before:page}.wrap{max-width:none}a{color:inherit}.metric{padding:10px}.table-wrap{overflow:visible}table{font-size:9pt}th,td{padding:5px}.card{break-inside:avoid}}
</style></head><body><header><span>PUBLIC DOCUMENTS · RETAINED EVIDENCE</span><h1>MedTech PDF extraction validation</h1><p>Actual regulator, manufacturer and clinical-trial PDFs. The report separates file processing, structural checks, selected source facts and unresolved extraction errors.</p><p id="date" class="subtle"></p></header><main class="wrap"><div id="metrics" class="metrics"></div><div class="notice"><strong>This is not 100% accuracy, nor validation of 100 private templates.</strong> The corpus contains 100 distinct public PDFs across semantic document categories. Some files are revisions or share a layout. Only the stated page groups and selected facts were checked. An unflagged result can still be wrong.</div><nav class="tabs"><button data-tab="overview" class="active">Findings</button><button data-tab="sources">100 public PDFs</button><button data-tab="checks">Source checks</button><button data-tab="coverage">Corner cases</button><button data-tab="system">System and research</button></nav>
<section id="overview" class="active"><h2>What the evidence supports</h2><p id="scope"></p><div id="outcomes" class="table-wrap"></div><p class="subtle">An extraction outcome is a processing result. “No detected issues” is not a human accuracy judgment. Dynamic XFA content remains partial native XML recovery.</p><div class="grid"><article class="card"><h3>Corrections supported by source evidence</h3><ul><li>Contents entries retained as data instead of mistaken headers.</li><li>Merged monitor settings reconciled with a matching drawn grid.</li><li>First key/value fields kept as data rather than hidden in headers.</li><li>A UDI table joined across pages while retaining original cell pages.</li><li>XFA form text recovered separately from placeholder PDF pages.</li></ul></article><article class="card"><h3>Checks added after observed failures</h3><ul><li>Captioned table missing from structured output.</li><li>Model grid conflicting with native vector geometry.</li><li>Flattened subrow options and title/table ambiguity.</li><li>Dark-band and suspicious OCR-heading review hints.</li><li>Known severe risks carried into retrieval records.</li></ul></article></div><h2>Known unresolved cases</h2><p>These are retained counterexamples. Detecting a problem does not repair its data. Automated findings can also be false positives.</p><div id="unresolved"></div><h2>Validation limits</h2><p>The selected source checks are a small audit, not a random sample or full gold transcription. The same corpus informed repairs, so it is not a held-out evaluation. No complete precision, recall, table TEDS or heading-tree accuracy score is claimed. Native-token recall is a diagnostic and can be 100% even when a whole table lacks structure.</p><p>The earlier interrupted workspace run is excluded from these totals. Results here come from the retained replacement corpus, its current outputs and the final replay of source-matched parser checkpoints. Replays validate postprocessing; their timings are not cold inference benchmarks.</p></section>
<section id="sources"><h2>Public PDF corpus</h2><p>Every row has a source URL, exact SHA-256 and explicit page selection. Full-document runs and sampled long documents remain separate. Categories describe document purpose, not independently verified layout templates.</p><div class="filter"><input id="source-search" type="search" placeholder="Search document, publisher URL or category" aria-label="Search corpus"><select id="scope-filter" aria-label="Filter scope"><option value="all">All scopes</option><option value="full_document">Full documents</option><option value="selected_page_groups">Selected page groups</option></select></div><p id="source-count" class="subtle"></p><div id="source-table" class="table-wrap"></div></section>
<section id="checks"><h2>Selected source checks</h2><p id="check-summary"></p><p>Expected values were read from original public page images. Multiple checks from the same table are correlated. Passing one selected value does not verify other values, headers or pages.</p><div id="checks-table" class="table-wrap"></div></section>
<section id="coverage"><h2>Corner-case catalogue</h2><p id="coverage-summary"></p><p><strong>Source observed</strong> means the input or extraction exhibits the pattern. <strong>Spot checked</strong> is limited to the listed source facts. <strong>Unit only</strong> checks software rules with model objects or API calls, without generated PDF fixtures. <strong>Unresolved</strong> and <strong>not validated</strong> remain explicit.</p><div class="filter"><input id="case-search" type="search" placeholder="Search a challenge" aria-label="Search corner cases"><select id="case-filter" aria-label="Filter evidence state"><option value="all">All evidence states</option><option value="spot_checked">Spot checked</option><option value="source_observed">Source observed</option><option value="unit_only">Unit only</option><option value="unresolved">Unresolved</option><option value="not_validated">Not validated</option></select></div><div id="cases-table" class="table-wrap"></div></section>
<section id="system"><h2>How to use the application</h2><pre>chmod +x setup.sh run.sh
./setup.sh
./run.sh

Open http://127.0.0.1:8000</pre><p>Install Python 3.11/3.12 and English Tesseract first, as described in README.md. Initial use downloads models. The upload interface displays extracted text and tables beside original pages, saves review decisions and exports JSON, Markdown, CSV and contextual chunks. Docker is supplied but was not built here. Native DOCX and LibreOffice DOC paths are not end-to-end validated by this PDF corpus.</p><h2>Pipeline</h2><div class="table-wrap"><table><thead><tr><th>Stage</th><th>Evidence and behavior</th></tr></thead><tbody><tr><td>Inspect</td><td>Count all physical pages, retain native text, inspect images/forms/layers, record selected scope.</td></tr><tr><td>Parse</td><td>Docling layout, heading hierarchy, table structure and OCR in bounded batches. Native fallback is explicit.</td></tr><tr><td>Reconstruct</td><td>Global section state, supported grid-span repairs and conservative continuation joins with original cell references.</td></tr><tr><td>Check</td><td>Rendered OCR, native-token gaps, grid disagreement, missing captioned tables and localized risks.</td></tr><tr><td>Review and export</td><td>Human review against the page; every retrieval chunk remains unverified and carries known-risk metadata.</td></tr></tbody></table></div><p>A chunk marked <code>blocked_for_qa=true</code> should be excluded from automatic answers. A false value for that flag does not certify correctness. This app exports extraction evidence; it does not deploy a vector database or complete Q/A service.</p><h2>Research checked</h2><ul><li><a href="https://docling-project.github.io/docling/usage/heading_levels/">Docling heading hierarchy</a>: heading depth uses outline, numbering and style signals and is separately enabled.</li><li><a href="https://docling-project.github.io/docling/usage/advanced_options/">Docling advanced options</a>: table matching and accurate-mode configuration.</li><li><a href="https://docs.aws.amazon.com/textract/latest/dg/textract-best-practices.html">Amazon Textract best practices</a>: merged cells and table-structure differences can yield inconsistent results.</li><li><a href="https://github.com/opendatalab/OmniDocBench">OmniDocBench</a>: evaluation separates text, tables, formulas and reading order. The full benchmark was not run for this app.</li></ul><p>No AWS service or hosted LLM is presented as tested here. The implemented local stack uses Docling 2.151.1, PyMuPDF 1.26.6, pdfplumber 0.11.9 and Tesseract, with exact package versions recorded in outputs.</p><h2>What to validate next</h2><p>Run a held-out, representative sample of your actual template families, with independently labeled text, heading paths, reading order, table cells and continuation links. Split by template family and revision to avoid leakage. Define field-specific release rules, track false positives and false negatives, and keep unresolved regions out of automatic answers. Public examples cannot substitute for this acceptance set.</p></section>
<footer>Original documents remain with their publishers. This report contains selected factual checks and links, not a redistribution of the full PDF corpus. No generated PDFs were used as validation inputs.</footer></main><script type="application/json" id="data">__DATA__</script><script>
const D=JSON.parse(document.getElementById('data').textContent),S=D.summary,$=id=>document.getElementById(id);function e(tag,text){let n=document.createElement(tag);if(text!=null)n.textContent=text;return n;}function table(headers,rows){let t=e('table'),h=e('thead'),hr=e('tr');headers.forEach(x=>hr.append(e('th',x)));h.append(hr);t.append(h);let b=e('tbody');rows.forEach(row=>{let r=e('tr');row.forEach(value=>{let c=e('td');c.append(value instanceof Node?value:document.createTextNode(String(value??'')));r.append(c);});b.append(r);});t.append(b);return t;}function link(text,url){let a=e('a',text);a.href=url;a.target='_blank';a.rel='noopener';return a;}function badge(text,type=''){let b=e('span',text);b.className='badge '+type;return b;}function sourceLink(id,page){let c=D.corpus.find(c=>c.id===id);return link(id+(page?' · p'+page:''),c.url.split('#')[0]+(page?'#page='+page:''));}function display(value){return typeof value==='string'?value:JSON.stringify(value);}function count(value,label){let n=e('div');n.className='metric';n.append(e('strong',value.toLocaleString()),e('span',label));return n;}
$('date').textContent='Evidence report · '+S.date+' · English-focused extraction';$('metrics').append(count(S.public_pdfs,'unique public PDFs'),count(S.source_pages_native_inspected,'source pages inspected'),count(S.pages_selected_for_structured_extraction,'pages selected for structured extraction'),count(S.selected_assertions_passed+'/'+S.selected_assertions_total,'selected source assertions passed'));
$('scope').textContent=`${S.full_document_runs} documents were processed in full; ${S.sampled_document_runs} longer documents used recorded page groups. The corpus has ${S.semantic_document_categories} semantic categories. All ${S.input_hash_checks_passed} input digests match. ${S.software_tests_passed} software/source-integrity tests passed, including 100 input-hash checks; this test count is not a semantic extraction score.`;
$('outcomes').append(table(['Processing outcome','Documents'],Object.entries(S.outcomes).map(([k,v])=>[k.replaceAll('_',' '),v])));
D.audit.known_unresolved.forEach(issue=>{let c=e('article');c.className='card';c.append(sourceLink(issue.source_id,issue.pages[0]),e('p',issue.issue));let meta=e('p');meta.className='subtle';meta.append(badge(issue.status.replaceAll('_',' '),'error'),document.createTextNode(' · detector: '+issue.detector+' · pages '+issue.pages.join(', ')));c.append(meta);$('unresolved').append(c);});
function renderSources(){let q=$('source-search').value.toLowerCase(),scope=$('scope-filter').value;let rows=D.corpus.filter(c=>(scope==='all'||c.scope===scope)&&(!q||(c.title+' '+c.family+' '+c.url+' '+c.id).toLowerCase().includes(q)));$('source-count').textContent=rows.length+' of '+D.corpus.length+' source documents';$('source-table').replaceChildren(table(['Source','Category','Physical pages','Extraction scope','Outcome and detected risks'],rows.map(c=>{let title=e('div');title.append(link(c.id+' · '+c.title,c.url));let hash=e('small','SHA-256: '+c.sha256);title.append(hash);let last=e('div');last.append(badge(c.outcome.replaceAll('_',' '),c.outcome==='failed'?'error':c.outcome==='partial_xfa_native_content'?'warn':''));last.append(e('small',c.error||Object.entries(c.finding_codes||{}).filter(([code])=>!['SOURCE_GLYPHS_RESTORED','VISUAL_CONTENT_UNVERIFIED'].includes(code)).map(([k,v])=>k+' ('+v+')').join(', ')||'No detected issue; still unverified'));return [title,c.family.replaceAll('_',' '),c.pages,c.scope==='full_document'?'Full document':c.selected_pages.join(', '),last];})));}renderSources();$('source-search').oninput=renderSources;$('scope-filter').onchange=renderSources;
$('check-summary').textContent=`${S.selected_assertions_passed} of ${S.selected_assertions_total} selected assertions passed across ${S.selected_assertion_documents} documents. The known unresolved cases above are separate and remain unresolved.`;$('checks-table').append(table(['Source','Selected challenge','Expected','Observed','Result'],D.audit.checks.map(c=>[sourceLink(c.source_id,c.pages[0]),c.challenge,display(c.expected),display(c.observed),badge(c.status,c.status==='pass'?'':'error')])));
$('coverage-summary').textContent=S.catalogued_patterns+' catalogued patterns. '+Object.entries(S.catalogue_states).map(([k,v])=>v+' '+k.replaceAll('_',' ')).join('; ')+'. These states do not add up to a claim that every pattern was correctly extracted.';
function renderCases(){let q=$('case-search').value.toLowerCase(),status=$('case-filter').value;let cases=D.coverage.filter(c=>(status==='all'||c.status===status)&&(!q||(c.challenge+' '+c.handling+' '+c.group).toLowerCase().includes(q)));$('cases-table').replaceChildren(table(['Case','Challenge','Evidence state','Handling or boundary'],cases.map(c=>[c.id+' · '+c.group,c.challenge,evidence(c),c.handling])));}function evidence(c){let n=e('div');n.append(badge(c.status.replaceAll('_',' '),['unresolved','not_validated'].includes(c.status)?'warn':''));if(c.source_id){n.append(e('br'),sourceLink(c.source_id));}return n;}renderCases();$('case-search').oninput=renderCases;$('case-filter').onchange=renderCases;
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('active',x===b));document.querySelectorAll('section').forEach(s=>s.classList.toggle('active',s.id===b.dataset.tab));});
</script></body></html>"""
    report = template.replace("__DATA__", encoded)
    path = ROOT / "MedTech_Public_PDF_Validation_Report.html"
    atomic(path, report)
    atomic(ROOT / "src/pdf_extractor/static/validation.html", report)
    md = [
        "# Public MedTech PDF validation",
        "",
        f"Report date: {summary['date']}",
        "",
        f"{summary['public_pdfs']} unique public PDFs; {summary['source_pages_native_inspected']} source pages inspected; {summary['pages_selected_for_structured_extraction']} pages selected for structured extraction. {summary['full_document_runs']} complete documents and {summary['sampled_document_runs']} sampled long documents. No generated PDF fixtures.",
        "",
        f"{summary['selected_assertions_passed']}/{summary['selected_assertions_total']} selected source assertions across {summary['selected_assertion_documents']} documents. {summary['software_tests_passed']} software/source-integrity tests passed, including 100 input-hash checks. These are not overall accuracy measures.",
        "",
        "## Processing outcomes",
        "",
        "| Outcome | Documents |",
        "| --- | --- |",
    ]
    md.extend(f"| {name} | {count} |" for name, count in outcomes.items())
    md.extend(["", "## Known unresolved cases", ""])
    md.extend(
        f"- {c['source_id']}, pages {c['pages']}: {c['issue']}" for c in audit["known_unresolved"]
    )
    md.extend(
        [
            "",
            "The public PDFs do not validate the user's private templates. Selected facts are not complete page transcriptions. The corpus informed repairs and is not held out. Unknown errors may escape every check. Native-token recall does not establish correct structure. See the HTML report and CORNER_CASES.md for the full evidence boundary.",
        ]
    )
    atomic(ROOT / "TEST_REPORT.md", "\n".join(md))
    print(path, path.stat().st_size)
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k not in {"finding_codes", "catalogue_states"}},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
