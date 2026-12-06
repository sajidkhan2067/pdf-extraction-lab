"use strict";
const $ = (id) => document.getElementById(id);
const state = {
  jobs: [],
  job: null,
  result: null,
  tab: "text",
  section: "all",
  search: "",
  page: 1,
  selection: null,
  limit: 150,
  poll: null,
  request: 0,
};
function node(tag, props = {}, children = []) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "className") e.className = v;
    else if (v != null) e.setAttribute(k, v);
  }
  for (const c of children) e.append(c);
  return e;
}
async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let d;
    try {
      d = await response.json();
    } catch {
      d = { detail: response.statusText };
    }
    throw new Error(d.detail || "Request failed");
  }
  return response.json();
}
function message(text) {
  $("upload-error").textContent = text;
  $("upload-error").classList.toggle("hidden", !text);
}
async function refreshJobs() {
  try {
    state.jobs = await api("/api/jobs");
    $("jobs").replaceChildren(
      ...state.jobs.map((j) =>
        node(
          "button",
          {
            className: "job-card" + (state.job?.id === j.id ? " selected" : ""),
            onclick: () => openJob(j.id),
          },
          [
            node("strong", { text: j.filename }),
            node("span", { text: j.status.replaceAll("_", " ") }),
          ],
        ),
      ),
    );
  } catch (e) {
    message(e.message);
  }
}
async function openJob(id) {
  const request = ++state.request;
  clearTimeout(state.poll);
  state.result = null;
  state.selection = null;
  state.section = "all";
  state.limit = 150;
  state.page = 1;
  state.search = "";
  $("search").value = "";
  location.hash = id;
  $("welcome").classList.add("hidden");
  $("job-view").classList.remove("hidden");
  $("result-view").classList.add("hidden");
  $("archive-view").classList.add("hidden");
  try {
    const job = await api(`/api/jobs/${id}`);
    if (request !== state.request) return;
    state.job = job;
    renderJob();
    await refreshJobs();
    if (request === state.request) await pollJob();
  } catch (e) {
    message(e.message);
  }
}
function renderJob() {
  const j = state.job;
  $("document-name").textContent = j.filename;
  $("job-message").textContent = j.message;
  $("job-status").textContent = j.status.replaceAll("_", " ");
  $("progress").max = Math.max(1, j.total);
  $("progress").value = j.done;
  $("progress").classList.toggle("hidden", j.status === "complete");
  $("failure").classList.toggle("hidden", !j.error);
  $("failure").textContent = j.error || "";
  $("resume").classList.toggle(
    "hidden",
    !["failed", "interrupted"].includes(j.status),
  );
}
async function pollJob() {
  if (!state.job) return;
  const id = state.job.id;
  const request = state.request;
  try {
    const job = await api(`/api/jobs/${id}`);
    if (request !== state.request || state.job.id !== id) return;
    state.job = job;
    renderJob();
    if (job.status === "complete") {
      if (job.kind === "archive") {
        const archive = await api(`/api/jobs/${id}/archive`);
        if (request !== state.request || state.job.id !== id) return;
        $("archive-view").classList.remove("hidden");
        $("archive-view").replaceChildren(
          node("p", { text: archive.notice }),
          node("a", { href: `/api/jobs/${id}/download/archive_manifest.json`, text: "Download archive inventory" }),
          ...archive.members.map((member) => node("article", { className: "notice" }, [
            node("strong", { text: member.name }),
            node("p", { text: member.status + (member.error ? ": " + member.error : "") }),
            ...(member.job_id ? [node("button", { text: "Open document", onclick: () => openJob(member.job_id) })] : []),
          ])),
        );
        refreshJobs();
        return;
      }
      const result = await api(`/api/jobs/${id}/result`);
      if (request !== state.request || state.job.id !== id) return;
      state.result = result;
      $("source-heading-label").textContent = result.source_derivation?.kind === "cad_annotation_text_rendition" ? "Generated CAD text PDF" : result.source_derivation?.kind === "scan_image_pdf_wrapper" ? "Source image frames" : "Original source";
      renderResult();
      refreshJobs();
    } else if (["running", "queued"].includes(job.status)) {
      state.poll = setTimeout(pollJob, 1800);
    }
  } catch (e) {
    message(e.message);
  }
}
function renderResult() {
  const r = state.result;
  $("result-view").classList.remove("hidden");
  const metrics = [
    [r.summary.pages_processed, "pages parsed"],
    [r.summary.sections, "sections"],
    [r.summary.logical_tables, "tables"],
    [r.summary.warnings + r.summary.errors, "review findings"],
    [r.summary.chunks_blocked_for_qa, "blocked chunks"],
  ];
  $("metrics").replaceChildren(
    ...metrics.map(([v, l]) =>
      node("div", { className: "metric" }, [
        node("strong", { text: v }),
        node("span", { text: l }),
      ]),
    ),
  );
  $("section").replaceChildren(
    node("option", { value: "all", text: "All sections" }),
    ...r.sections.slice(1).map((s) =>
      node("option", {
        value: s.id,
        text: "  ".repeat(Math.min(5, s.level - 1)) + s.title,
      }),
    ),
  );
  $("page-count").textContent = `of ${r.pages.length}`;
  $("page-number").max = r.pages.length;
  renderContent();
  renderSource();
}
function inSection(id) {
  if (state.section === "all") return true;
  const byId = new Map(state.result.sections.map((s) => [s.id, s]));
  let section = byId.get(id);
  while (section) {
    if (section.id === state.section) return true;
    section = byId.get(section.parent_id);
  }
  return false;
}
function matches(text) {
  return (
    !state.search || text.toLowerCase().includes(state.search.toLowerCase())
  );
}
function selectSource(sources, element, finding) {
  state.selection = { sources: sources || [], element, finding };
  const source =
    sources?.find((s) => s.page && s.bbox) || sources?.find((s) => s.page);
  if (source) state.page = source.page;
  renderSource();
}
function sourceButton(sources, element, finding) {
  const pages = [
    ...new Set((sources || []).filter((s) => s.page).map((s) => s.page)),
  ];
  return node("button", {
    className: "source-button",
    text: pages.length ? `PDF page ${pages.join(", ")}` : "Native source",
    onclick: (e) => {
      e.stopPropagation();
      selectSource(sources, element, finding);
    },
  });
}
function renderSource() {
  if (!state.result) return;
  const r = state.result;
  const xml =
    state.selection?.sources.some((s) => s.coordinate_space === "xfa_xml") ||
    (r.pages.length > 0 && r.pages.every((p) => p.engine === "xfa_xml"));
  const unmapped =
    state.selection &&
    state.selection.sources.length > 0 &&
    !state.selection.sources.some((s) => s.page);
  const hasPages = r.pages.length > 0 && !xml && !unmapped;
  $("source-image").classList.toggle("hidden", !hasPages);
  $("no-preview").classList.toggle("hidden", hasPages);
  $("source-pages").replaceChildren();
  if (!hasPages) {
    $("source-pagination").textContent = "Printed numbering is unavailable for this source representation.";
    $("no-preview").textContent = xml
      ? "Partial XFA recovery: this text comes from embedded form XML. Conditional visibility, calculated values and Adobe form layout were not rendered. A PDF placeholder is not a preview of the filled form."
      : "This native document has source references without PDF page coordinates.";
    $("source-status").textContent = xml
      ? "Embedded form XML, unverified"
      : "Native document references";
    $("source-selection").textContent =
      state.selection?.sources
        .map((s) => s.native_ref)
        .filter(Boolean)
        .join(" · ") || "No physical page mapping";
    return;
  }
  state.page = Math.max(1, Math.min(r.pages.length, state.page));
  $("page-number").value = state.page;
  const query = new URLSearchParams();
  if (state.selection?.element) query.set("element", state.selection.element);
  if (state.selection?.finding) query.set("finding", state.selection.finding);
  $("source-image").classList.add("loading");
  $("source-image").src =
    `/api/jobs/${state.job.id}/page/${state.page}.png?${query}`;
  $("source-pages").replaceChildren(
    ...[
      ...new Set(
        (state.selection?.sources || [])
          .filter((s) => s.page)
          .map((s) => s.page),
      ),
    ].map((page) =>
      node("button", {
        className: "source-button",
        text: `PDF page ${page}`,
        onclick: () => {
          state.page = page;
          renderSource();
        },
      }),
    ),
  );
  const p = r.pages.find((p) => p.page === state.page);
  const numbering = p.numbering;
  const printed = numbering?.selected;
  $("source-pagination").textContent =
    `Physical PDF page ${p.page} · PDF label: ${p.pdf_label || p.label || "not supplied"} · Printed: ${printed ? `${printed.label} (${numbering.confidence}, unverified)` : numbering?.status || "not checked"}${numbering?.pdf_label_agrees === false ? " · Label conflict: review source" : ""}`;
  $("source-status").textContent =
    `${p.status} · ${p.engine || "no extraction"}${p.native_token_recall != null ? ` · native-token recall ${(p.native_token_recall * 100).toFixed(1)}%` : ""}`;
  $("source-selection").textContent = state.selection
    ? "Selected source region highlighted"
    : "Select extracted text or a table cell";
}
function more(total) {
  return total > state.limit
    ? node("button", {
        className: "button more",
        text: `Show more (${Math.min(state.limit, total)} of ${total} shown)`,
        onclick: () => {
          state.limit += 150;
          renderContent();
        },
      })
    : node("span");
}
function renderText() {
  const blocks = state.result.blocks.filter(
    (b) =>
      b.active &&
      !b.furniture &&
      b.raw_text &&
      inSection(b.section_id) &&
      matches(b.raw_text),
  );
  return [
    node("p", {
      className: "muted",
      text: `${blocks.length} text blocks. Click a block to inspect its source.`,
    }),
    ...blocks.slice(0, state.limit).map((b) =>
      node(
        "article",
        {
          className: "text-block",
          onclick: () => selectSource(b.sources, b.id),
        },
        [
          node("span", {
            className: "block-kind",
            text: b.kind.replaceAll("_", " "),
          }),
          node("div", {
            className: "section-path",
            text: b.section_path.join(" > "),
          }),
          node("p", { text: b.raw_text }),
          ...(b.attributes.formula_candidate
            ? [
                node("details", {}, [
                  node("summary", {
                    text: "Equation transcription candidate (unverified)",
                  }),
                  node("pre", { text: b.attributes.formula_candidate.latex }),
                  ...(b.attributes.formula_candidate.missing_source_numeric_literals
                    ? [node("p", {
                        text: "Source numeric literals missing from candidate: " +
                          b.attributes.formula_candidate.missing_source_numeric_literals.join(", "),
                      })]
                    : []),
                  node("p", {
                    className: "muted",
                    text: "Compare with the source image. Formula chunks are blocked for automatic Q/A.",
                  }),
                ]),
              ]
            : []),
          sourceButton(b.sources, b.id),
        ],
      ),
    ),
    more(blocks.length),
  ];
}
function renderTables() {
  const r = state.result;
  const cells = new Map(
    r.table_fragments.flatMap((t) => t.cells).map((c) => [c.id, c]),
  );
  const tables = r.tables.filter(
    (t) =>
      inSection(t.section_id) &&
      matches(t.caption + " " + t.rows.flat().join(" ")),
  );
  return [
    node("p", {
      className: "muted",
      text: `${tables.length} logical tables. Cells retain all fragment sources. Automatic joins remain unverified.`,
    }),
    ...tables.map((t) => {
      const table = node("table");
      table.append(
        node("thead", {}, [
          node(
            "tr",
            {},
            t.headers.map((h) => node("th", { text: h })),
          ),
        ]),
      );
      const body = node("tbody");
      t.rows.slice(0, state.limit).forEach((row, index) =>
        body.append(
          node(
            "tr",
            {},
            row.map((value, col) => {
              const ids = t.row_cell_ids[index][col];
              const sources = ids.flatMap((id) => cells.get(id)?.sources || []);
              return node("td", {
                text: value,
                tabindex: 0,
                title: "Inspect original cell",
                onclick: () => selectSource(sources, ids.join(",")),
                onkeydown: (e) => {
                  if (e.key === "Enter") selectSource(sources, ids.join(","));
                },
              });
            }),
          ),
        ),
      );
      table.append(body);
      const fragments = t.fragment_ids
        .map((id) => r.table_fragments.find((f) => f.id === id))
        .filter(Boolean);
      return node("article", { className: "table-card" }, [
        node("h3", { text: t.caption }),
        node("p", {
          className: "section-path",
          text: t.section_path.join(" > "),
        }),
        node("p", {
          className: "muted",
          text: `${t.rows.length} rows · ${t.headers.length} columns · ${t.fragment_ids.length} source fragments${t.joins.length ? " · tentative joins" : ""}`,
        }),
        ...fragments.map((f) =>
          sourceButton([{ page: f.page, bbox: f.bbox }], f.id),
        ),
        node("div", { className: "table-wrap" }, [table]),
        more(t.rows.length),
      ]);
    }),
  ];
}
function renderFindings() {
  const findings = state.result.findings.filter((f) =>
    matches(f.code + " " + f.message),
  );
  return [
    node("p", {
      className: "muted",
      text: `${findings.length} findings. A detected risk is separate from a reviewer-confirmed error. Acknowledging it does not certify the data.`,
    }),
    ...findings.slice(0, state.limit).map((f) => {
      const select = node(
        "select",
        { "aria-label": `Review status for ${f.code}` },
        ["open", "acknowledged", "confirmed_error", "false_positive"].map((v) =>
          node("option", { value: v, text: v.replaceAll("_", " ") }),
        ),
      );
      select.value = f.status;
      const note = node("textarea", {
        placeholder: "Optional review note",
        "aria-label": "Review note",
      });
      note.value = f.review_note || "";
      const saved = node("span", { className: "muted" });
      const persistReview = async () => {
        try {
          await api(`/api/jobs/${state.job.id}/findings/${f.id}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: select.value, note: note.value }),
          });
          f.status = select.value;
          f.review_note = note.value;
          saved.textContent = " Saved";
        } catch (e) {
          saved.textContent = e.message;
        }
      };
      select.addEventListener("change", persistReview);
      note.addEventListener("change", persistReview);
      return node("article", { className: "finding " + f.severity }, [
        node("h3", { text: f.code }),
        node("p", { text: f.message }),
        sourceButton(f.sources, null, f.id),
        ...(Object.keys(f.evidence).length
          ? [
              node("details", {}, [
                node("summary", { text: "Evidence" }),
                node("pre", { text: JSON.stringify(f.evidence, null, 2) }),
              ]),
            ]
          : []),
        node("div", {}, [select, saved]),
        note,
      ]);
    }),
    more(findings.length),
  ];
}
function renderImages() {
  const blocks = state.result.blocks.filter(
    (b) => b.active && b.attributes.image_file && inSection(b.section_id),
  );
  return [
    node("p", {
      className: "muted",
      text: "Source crops are retained for inspection. Chart values, handwriting and diagram meaning are unverified.",
    }),
    ...blocks.map((b) =>
      node("article", { className: "image-card" }, [
        sourceButton(b.sources, b.id),
        node("img", {
          src: `/api/jobs/${state.job.id}/${b.attributes.image_file}`,
          alt: "Retained source figure",
        }),
      ]),
    ),
  ];
}
function renderExports() {
  const exports = [
    ...(state.result.source_derivation?.kind === "cad_annotation_text_rendition" ? [
      ["source.pdf", "CAD annotation PDF", "Generated text pages. Layout and entity references identify the CAD source."],
      ["cad_manifest.json", "CAD source manifest", "Native annotations, original strings, layouts, entity handles, conversion diagnostics and artifact hashes."],
    ] : []),
    ...(state.result.source_derivation?.kind === "scan_image_pdf_wrapper" ? [
      ["source.pdf", "Scan frame PDF", "Lossless image wrapper. Each PDF page refers to the corresponding source image frame; the ZIP retains the original image and frame manifest."],
    ] : []),
    ["retrieval.jsonl", "Embedding and citation records", "Section passages and complete table rows with document titles, page citations, raw values and review gates."],
    ["retrieval_manifest.json", "Retrieval generation manifest", "Source digest, record counts and generation IDs for your indexing pipeline."],
    ["citations.jsonl", "Citation registry", "Exact extracted text ranges, original pages, headings and source references for validating answer citation IDs."],
    ["native_manifest.json", "Native Docling evidence", "Batch-safe native document IDs and original page maps. Full native structures are retained in the ZIP."],
    ["alternatives.json", "Visual alternatives", "Candidate tables, raw text, source regions and saved page selections."],
    [
      "extraction.zip",
      "Complete portable export",
      "JSON, Markdown, table CSVs, figure crops and saved review decisions.",
    ],
    [
      "document.json",
      "Structured document",
      "Sections, fragments, cells, spans, source references, parser cells and findings.",
    ],
    [
      "document.md",
      "Readable text and tables",
      "Convenient page-local export with source comments.",
    ],
    [
      "chunks.jsonl",
      "Contextual retrieval records",
      "Review state, raw values, source links, detected risks and a known-risk Q/A gate.",
    ],
    [
      "pagination.json",
      "Page numbering and evidence",
      "Physical pages, PDF labels, printed-number candidates, conflicts and numbering segments.",
    ],
    [
      "page_map.csv",
      "Page map spreadsheet",
      "One row per physical page with separately identified PDF and printed labels.",
    ],
    [
      "issues.json",
      "Extraction findings",
      "Machine-readable diagnostics and review statuses.",
    ],
  ];
  return [
    node("p", {
      className: "muted",
      text: "Every export is unverified. A chunk with blocked_for_qa=false has no detected blocking risk; that does not establish correctness.",
    }),
    ...exports.map(([file, title, description]) =>
      node("div", { className: "export-card" }, [
        node("div", {}, [
          node("strong", { text: title }),
          node("p", { text: description }),
        ]),
        node("a", {
          href: `/api/jobs/${state.job.id}/download/${file}`,
          download: file,
          text: "Download",
        }),
      ]),
    ),
  ];
}
function renderAlternatives() {
  const candidates = state.result.visual_candidates || [];
  return [
    node("p", { className: "muted", text: "Alternatives stay outside retrieval until selected. Selecting an alternative replaces the extracted content of its entire page. Check all page content, table header rows and values. Original extraction is retained in the export." }),
    ...candidates.map((candidate) => {
      const choices = { ...candidate.header_rows };
      const status = node("p", { className: "muted", text: `Physical page ${candidate.source.page} · ${candidate.status} · ${candidate.reasons.join(", ")}` });
      const note = node("textarea", { placeholder: "Source-review note", "aria-label": "Alternative review note" });
      note.value = candidate.review_note || "";
      async function save(decision) {
        try {
          await api(`/api/jobs/${state.job.id}/alternatives/${encodeURIComponent(candidate.id)}`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: decision, note: note.value, header_rows: choices }),
          });
          state.result = await api(`/api/jobs/${state.job.id}/result`);
          state.section = "all";
          state.selection = null;
          state.job.summary = state.result.summary;
          renderResult();
        } catch (e) { status.textContent = e.message; }
      }
      return node("article", { className: "table-card" }, [
        node("h3", { text: "Local vision page alternative" }), status,
        sourceButton([candidate.source]),
        ...candidate.tables.map((table) => {
          const grid = Array.from({length: table.num_rows}, () => Array(table.num_cols).fill(""));
          for (const cell of table.cells) {
            for (let r = cell.row; r < Math.min(table.num_rows, cell.row + cell.row_span); r++)
              for (let c = cell.col; c < Math.min(table.num_cols, cell.col + cell.col_span); c++)
                grid[r][c] = cell.raw_text;
          }
          const count = node("select", { "aria-label": "Number of header rows" },
            Array.from({length: Math.min(10, table.num_rows) + 1}, (_, i) => node("option", {value: i, text: `${i} header rows`}))) ;
          count.value = choices[table.id] ?? table.header_depth ?? 0;
          count.addEventListener("change", () => { choices[table.id] = Number(count.value); });
          const preview = node("table", {}, grid.slice(0, state.limit).map(row => node("tr", {}, row.map(v => node("td", {text: v})))));
          return node("div", {}, [node("label", {text: "Table headers: "}, [count]), node("div", {className: "table-wrap"}, [preview])]);
        }),
        node("details", {}, [node("summary", {text: "Alternative page text"}), node("pre", {text: candidate.blocks.filter(b => b.raw_text).map(b => b.raw_text).join("\n\n")})]),
        note,
        node("button", {className: "button", text: "Use this page alternative", onclick: () => save("accepted")}),
        node("button", {className: "button", text: "Keep primary page", onclick: () => save("rejected")}),
      ]);
    }),
  ];
}
function renderContent() {
  if (!state.result) return;
  $("tabs")
    .querySelectorAll("button")
    .forEach((b) => b.classList.toggle("active", b.dataset.tab === state.tab));
  const views = {
    text: renderText,
    tables: renderTables,
    findings: renderFindings,
    images: renderImages,
    exports: renderExports,
    alternatives: renderAlternatives,
  };
  const items = views[state.tab]();
  $("content").replaceChildren(...items);
  if (items.length <= 1)
    $("content").append(
      node("p", {
        className: "empty",
        text: "No matching content in this view.",
      }),
    );
}
$("file").addEventListener("change", () => {
  $("file-label").textContent =
    $("file").files[0]?.name || "Browse files up to 100 MB";
});
$("upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  message("");
  const file = $("file").files[0];
  if (!file) return;
  $("extract-button").disabled = true;
  try {
    const text = $("pages").value.trim();
    let pages = null;
    if (text) {
      pages = [];
      for (const piece of text.split(",")) {
        const part = piece.trim();
        if (!/^\d+(?:-\d+)?$/.test(part))
          throw new Error("Use physical page numbers such as 1,2,8-12");
        const [a, b] = part.split("-").map(Number);
        if (b != null && (b < a || b - a > 10000))
          throw new Error("Invalid page range");
        for (let n = a; n <= (b ?? a); n++) pages.push(n);
      }
    }
    const form = new FormData();
    form.append("file", file);
    form.append(
      "options",
      JSON.stringify({
        engine: $("engine").value,
        office_engine: $("office-engine").value,
        vision_fallback: $("vision-fallback").checked,
        formula_enrichment: $("formula-enrichment").checked,
        pages,
        verify_scans: $("verify").checked,
        page_number_ocr: $("page-number-ocr").checked,
      }),
    );
    form.append("password", $("password").value);
    const job = await api("/api/jobs", { method: "POST", body: form });
    $("password").value = "";
    await openJob(job.id);
  } catch (e) {
    message(e.message);
  } finally {
    $("extract-button").disabled = false;
  }
});
$("tabs").addEventListener("click", (e) => {
  if (e.target.dataset.tab) {
    state.tab = e.target.dataset.tab;
    state.limit = 150;
    renderContent();
  }
});
$("section").addEventListener("change", () => {
  state.section = $("section").value;
  state.limit = 150;
  renderContent();
});
$("search").addEventListener("input", () => {
  state.search = $("search").value;
  state.limit = 150;
  renderContent();
});
$("previous").addEventListener("click", () => {
  state.page--;
  renderSource();
});
$("next").addEventListener("click", () => {
  state.page++;
  renderSource();
});
$("page-number").addEventListener("change", () => {
  state.page = Number($("page-number").value) || 1;
  renderSource();
});
$("refresh").addEventListener("click", refreshJobs);
$("resume").addEventListener("click", async () => {
  try {
    const form = new FormData();
    form.append("password", $("password").value);
    await api(`/api/jobs/${state.job.id}/resume`, {
      method: "POST",
      body: form,
    });
    $("password").value = "";
    pollJob();
  } catch (e) {
    message(e.message);
  }
});
$("source-image").addEventListener("load", () =>
  $("source-image").classList.remove("loading"),
);
$("source-image").addEventListener("error", () => {
  $("source-status").textContent = "Source preview could not be loaded.";
});
refreshJobs();
api("/api/health").then(health => {
  $("vision-status").textContent = health.vision?.configured
    ? "Local vision is configured. Up to two uncertain pages will receive reviewable alternatives."
    : "Local vision is not configured. Configure the optional worker and cached model directories to enable alternatives.";
}).catch(() => {});
if (/^[0-9a-f]{32}$/.test(location.hash.slice(1)))
  openJob(location.hash.slice(1));
