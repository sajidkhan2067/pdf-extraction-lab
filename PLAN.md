# Implementation and validation plan

1. Collect only actual published MedTech PDFs from regulator, manufacturer and
   trial-registry sources. Keep source URLs, hashes, download failures and edition
   groups. Do not fill gaps with generated PDFs.
2. Inspect every source page and record which pages receive structured extraction.
   Parse short documents fully and selected contiguous groups in long documents.
   Include full clinical-protocol, SSCP and dense multi-page schedule cases.
3. Preserve raw parser output, original blocks, cells, spans and physical sources.
   Keep all derivations separate from the evidence they depend on.
4. Reconstruct section scope across batches and use conservative continuation
   evidence for logical tables. Show ambiguity and provenance limits explicitly.
5. Compare independent native grid and rendered OCR evidence. Require agreement
   before supported repairs. Mark known severe risks in retrieval exports.
6. Read original public pages for selected facts. Preserve counterexamples such
   as missing table structure, OCR noise, false tables and incomplete headings.
7. Exercise upload, source highlighting, review persistence and exports in the
   Python API and browser. Run unit checks without generated PDF fixtures.
8. Produce the source package, reproducible corpus manifest, coverage catalogue
   and report. Retain observed failures and unvalidated patterns in the delivery.

The 100 public PDFs do not establish coverage of the user's private templates.
The finite catalogue is not a proof that every PDF corner-case is solved. No
processing success, confidence score or text-token comparison is promoted to
a universal accuracy claim.
