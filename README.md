# ToxiGuard VCC — Validation & CMC Review

VCC connects reference concentrations with actual sample preparation values and brings guideline-based validation checks together with CMC document review. Review calculations, adjust rules and acceptance limits, inspect document evidence, and download a combined review memo.

The visual workspace reuses NORA's original local character assets: a brief
greeting on the home page, a compact review companion, and a reading motion
during document extraction. The sidebar **Motion / 모션 효과** switch persists
across navigation, and reduced-motion preferences are respected. CTD summaries
use source-linked information summaries; source counts, extracted-field distributions,
preparation flows and validation result charts show their actual input scope.
Detailed text and source evidence remain available in closed panels. Counts and
motion never indicate completed review, regulatory approval or release status.

The opening illustration connects documents, an API/finished-product comparison
and source locations, with a dedicated layout for phones. **Replay evidence
flow / 근거 흐름 재생** restarts the brief animation; the sidebar motion switch
also pauses the character. The illustration describes the workflow without
inventing document results. Language, feedback and developer information are
available in the left sidebar on the opening page and every workspace.

Developer information displays **Young Lee**, **Founder in ToxiGuard-Platform
Noea** and **lyn0109@gmail.com**, as provided for public display, with the public
project GitHub profile. Optional top-level Streamlit secrets or environment variables
`VCC_DEVELOPER_NAME`, `VCC_DEVELOPER_ORG` and `VCC_DEVELOPER_EMAIL` replace the
displayed name, organization and valid contact email. Feedback opens the existing
Google Form in a new tab; opening the link does not send a response.

## Evidence and change tracking / 근거·변경 추적

Open **Evidence trace / 근거·변경 추적** from the landing page, workflow navigation,
or `?enter=1&page=trace&lang=ko`. This separate workspace starts blank and keeps
records in the current session. It does not turn the existing example tables
or extracted document candidates into confirmed evidence.

- **Method history:** record the method document, version, management system,
  effective date, laboratory/site, product, batch scope, development stage and
  previous version. Version links cannot form a cycle.
- **Analytical runs:** assign independent run IDs even for the same batch. Keep
  the reporting organization, laboratory, date, result basis and the method
  snapshot captured for that run. ND/BDL/BQL remain qualified observations with
  no numerical zero; a below-LOQ estimate is stored separately.
- **Conflict review:** retain each source's original excerpt, candidate value,
  units and applicability. Differences in the same subject/field/scope are
  linked to an explicit reviewer decision with cited source claims and a reason.
  Changing a linked method, run or source invalidates dependent reviews and
  decisions. Previous snapshots and decisions stay in the exported history.

Source confirmation is separate from the reviewer's recorded calculation check.
A changed method snapshot must be compared and explicitly updated before a new
linked confirmation or conflict decision. Source review is not method validation
or authorization for QC use. Download JSON and a bilingual Markdown memo; the
evidence section is also included in the combined review memo when records exist.
Only synthetic records are used by the regression checks.

The refreshed interface shares a navy/teal design, responsive navigation, and
finite entrance/connector animations. It honors `prefers-reduced-motion`, keeps
native keyboard-operable controls, and uses an embedded vector illustration
without external image requests. Narrow screens prioritize the workspace actions.

```bash
python scripts/validate_evidence_workbench.py
python scripts/validate_evidence_workbench_ui.py
```

**입력:** 시료 제조값, 시험 결과, 검토 기준, 제품 정보, DMF·CTD 원문·확인값

**결과:** 농도 계산, 밸리데이션 점검, 부족한 근거, 고객 질문, CTD 보완사항, 검토 메모

## Start with the review you need

- **성분별 기준·시험방법 / Standards and methods by ingredient** — search by ingredient or product to see all documented tests by country or region, with each source's method and criterion coverage. Product searches can show related drug-substance references under a separate scope. Open **기시법 검토 / Review methods and criteria** to compare up to two references or load an optional [Drugs@FDA data file](https://www.fda.gov/drugs/drug-approvals-and-databases/drugsfda-data-files) for additional US product identities.
- **문서 추출 / Document extraction** — read PDF, DOCX, XLSX or TXT and download TXT or JSON. PDF text and table cells retain page/row provenance. Image-only pages are recognized locally with automatic rotation; OCR values remain unverified candidates.
- **문서 검토 / Document review** — received documents, source excerpts, confirmed values, CTD evidence, P.5.6 rationale, and DMF linkage.
- **계산·밸리데이션 / Calculation and validation** — preparation values, reference concentrations, editable rules and limits, Q14, Q3D, and related-substance PDE/TDI checks.
- **검토 메모 / Review memo** — current inputs, calculations, guideline checks, client questions, and CTD actions in a downloadable memo.

The opening page gives document review, calculation/validation and analytical methods their own entry buttons, plus an output preview. Five workspace buttons provide analytical methods, document input, calculation/validation, document/evidence review, and the memo. Existing detailed screens remain available in the sidebar. English is the default; Korean remains available from the first screen and via `?lang=ko`.

The analytical workspace groups the test catalog into six selectable families and separates product identity, dose basis, method evidence, preparations and exports. Sample and reference preparation diagrams show original amounts, stock volumes, each aliquot/final-volume step and calculated concentrations only after the core validates the complete preparation. Potency, conversion and extraction assumptions remain visible above the diagrams; full equations and substitutions remain available. Input completion, source review and experimental support are distinct states, without an approval score. Per-value sources use a focused field editor, with a separate full-source table. Reports label unavailable daily mass or volume explicitly in Korean and English. The separate example document-review profile is collapsed on the analytical page.
Whole-matrix digestion preparations label total matrix mass and matrix concentration explicitly in diagrams, reports and Excel. Dilution edits reconcile before review states render; editor revisions consume additions, deletions and cleared values once so an invalidated review cannot remain visible in the same completed render.

## Public ingredient and product lookup

VCC searches its sourced catalog first. When a name has no local match, it sends
the search term to [Drugs@FDA](https://open.fda.gov/apis/drug/drugsfda/) and can
use [NLM RxNorm](https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.findRxcuiByString.html)
to identify ingredients. These sources provide identity and regulatory links.
The criteria and method views display details supplied by their cited documents.

If the live FDA API is unavailable, VCC searches the two unchanged FDA tables in
`data/drugsatfda-2019-07-02.zip` and labels every result as historical. The tables
are from the [FDA openFDA repository’s July 2019 archive](https://github.com/FDA/openfda/blob/00d287604ab53a84a75bb0840f04b1d0c189052a/openfda/drugsfda/tests/drugsatfda.zip).

To enable [MFDS drug product lookup](https://www.data.go.kr/data/15095677/openapi.do),
set `VCC_MFDS_SERVICE_KEY` in the app environment or as a top-level Streamlit
Community Cloud secret. It enables Korean product-name and supported
ingredient-name queries within MFDS's published coverage.

## Examples and session behavior

This is an editable prototype **started from example data**, including the Naltrexone product profile, document statuses, specification values, and test results. It does not start an empty production project. Replace examples with project evidence before relying on the draft. Sample provenance is shown in the workspace and exported memo.

Native navigation preserves the current session. Product context, saved source tables, calculation inputs, and review data survive page and language changes. The app does not provide a persistent project store: download the memo before refreshing or ending the session.

Readiness scores and review gates are internal rule-based summaries of user inputs. They are not regulatory assessments, compliance certification, or approval probabilities. Uploaded PDF, DOCX, XLSX and TXT documents can be read locally to identify review-topic evidence; the app does not generate AI conclusions.

## Detailed review tools

### Document alerts / 문서 위험 사전 경고

Open **문서 검토** and import the source documents. The alert panel precedes the review tabs. Select an item to see the original passage, potential impact and follow-up question. The separate alert memo and CTD memo include source locations. CTD JSON includes supporting excerpts, the detection method and extraction coverage.

- Rule checks use existing same-row comparisons, filtered identity conflicts and scoped CTD gap mentions. Unverified OCR values stay out of numerical decisions.
- The experimental local model screens every extracted text or table unit, including material outside the selected CTD checklist. It uses character TF-IDF and cosine nearest-neighbour classification with synthetic Korean and English examples, counterexamples, a similarity threshold, a separation margin and wording filters. Only the fixed example model is cached globally. Customer documents are never used for training.
- The model identifies wording about validation gaps, stability changes, investigations and delayed evidence. It cannot estimate incident probabilities. False matches and misses are possible, especially across line breaks or in unfamiliar wording. Review applicability, OCR and omitted pages against the original.
- Each ML category counts once per extracted unit. Counts continue after the first 30 examples per category shown in the panel and exports. Regression checks use synthetic inputs. Run `python scripts/validate_document_risk.py` to check the flow.

### CTD reading desk

When the source is a clinical trial protocol, **CTA 임상시험계획 검토 / CTA protocol review**
shows the planned allocation, visits, endpoints, statistical methods, consent
and safety procedures. Compare the stated enrollment target with one unambiguous
plan table. Each sequence is counted once. The confidence level is a design
parameter. This screen does not estimate treatment effects or adverse event rates.
Select **계획 요약 저장** for the offline report. The JSON key is `protocol_summary`.
For mixed imports, use **CTD 품질 / CTA 시험계획** to switch between the two views.
For multiple protocols, select a source file. Other versions, amendments and IBs
remain separate. Review prompts follow [ICH E6(R3), Appendix B](https://database.ich.org/sites/default/files/ICH_E6%28R3%29_Step4_FinalGuideline_2025_0106.pdf#page=68).

Open `?enter=1&page=ctd&lang=ko` or choose **CTD 요약·누락 검토**. Import up to
10 PDF, DOCX, XLSX or TXT files (20 MB each, 100 MB total), or explicitly select
files already registered in document intake. Files remain in the current server
session and are not sent to an external AI service. PDFs are read up to 120 pages
per file; split larger dossiers. Extraction and review bounds are shown as partial
coverage. Image-only pages are recognized automatically with local OCR, including
rotated scans; recognized values retain an explicit source-verification label.

When Module 3 tables are recognized, **CTD 품질 심사 요약 / CTD quality review**
shows the specifications, individual batch results, between-batch variation,
stability trends, and sources for one CTD file at a time. **품질 요약 저장**
saves a self-contained HTML report. Print the report to include every view.
The JSON export carries the same data under `quality_summary`. A missing
section in an excerpt does not establish a gap in the full dossier. Observed
trends are descriptive and do not establish shelf life. The layout follows
[ICH M4Q(R1), sections 2.3.P.5 and 2.3.P.8](https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf).

For CTD and CTA quality files, the first tab compares substance/API and finished-product controls in a compact
matrix of up to ten test areas. Select either side to follow its criterion,
reported result and source location. Original tests, methods, units, reporting
bases and batch/time-point records remain individually selectable in closed
details; unassigned controls remain separate. A searchable full source table is
also available. The seven-category overview is under Document summary.
Selecting a summary area now shows concrete component amounts, specifications,
methods, batch results, storage conditions, study details and safety statements
with their own document and source location. Up to six highlights open first;
full field values, source-ordered section summaries and exact evidence are in
closed details. API/product scope, planned/reported context, OCR flags and linked
unit headers remain separate. Summary text and downloads do not reduce clinical
treatment periods to product shelf life or infer process order from keywords.
Long values are preserved up to 4,000 characters, with explicit limits for the
4,000-fact reading projection; the full document inventory remains available.
All document data adds a source-complete inventory of tables, prose and large
embedded-figure text, grouped into ingredients/origin, excipients, formulations,
manufacturing, physical/in-process controls, quality, dissolution and packaging.
Original table cells, repeated metadata and OCR candidates remain traceable.
Select a figure to compare its unverified text with a local crop of the original.

The **Document summary** tab's **CTD key results** dashboard turns the imported evidence into
four selectable views: quality, equivalence, stability and shelf life. Quality
keeps drug-substance and drug-product results separate and plots a criterion band
only when the source's units and reporting basis permit comparison. Stability
plots reported results by batch, test, condition and source table; blank future
time points stay blank. The longest observed time point is shown separately from
an explicitly proposed or stated shelf life. Drug-substance retest periods remain
separate from drug-product shelf life. No expiry date is calculated from a study
duration. Bioequivalence confidence intervals, reported study conclusions,
dissolution profiles and reported f2 values keep their distinct meanings. Missing
evidence and OCR values awaiting source verification remain visible. Source
locators are available in closed details, and the structured review export includes
the dashboard data.

The comparison keeps different source criteria separate. Blank, planned and OCR
values are not treated as confirmed results. Source connections animate only
where the selected record contains the required evidence. Self-contained SVG
images preserve chart geometry through Streamlit's HTML sanitiser; finite motion
respects both the app toggle and the operating system's reduced-motion preference.

The same reading desk accepts CTA quality dossiers and Investigator's Brochures.
Document families are identified from body evidence; filenames are hints. IB
local chapter numbers are retained as source numbers rather than CTD modules.
IB and protocol documents open the summary tab first. Their detailed reading views organise product/composition, pharmacology, ADME, toxicology, human
experience, safety, storage and development plans. Full statement units and
source locators remain linked, with planned studies and literature contexts
distinguished. Change tables/forms remain supporting documents and do not feed
automatic result comparisons or determine the current IB version. Legacy DOC
and protected SYMDOCX require a readable PDF or standard DOCX export.
Explicit trial-plan sections provide source-linked fields for study identity,
design, population, arms, dosing, eligibility, endpoints, safety monitoring,
stopping rules and statistical plans. CTA quality documents do not acquire
clinical fields merely because of their filename. Empty plan fields do not
become clinical-data deficiency claims. Unresolved wrapped toxicology tables
remain available for column verification instead of generating guessed NOAELs.

Structure references: [ICH E6(R3), Appendices A/B](https://www.ema.europa.eu/en/documents/scientific-guideline/ich-e6-r3-guideline-good-clinical-practice-gcp-step-5_en.pdf),
[21 CFR 312.23](https://www.ecfr.gov/current/title-21/chapter-I/subchapter-D/part-312/subpart-B/section-312.23),
and [EMA investigational-product quality documentation](https://www.ema.europa.eu/en/documents/scientific-guideline/guideline-requirements-chemical-and-pharmaceutical-quality-documentation-concerning-investigational-medicinal-products-clinical-trials-revision-2_en.pdf).
Topic coverage is a reading aid, not regulatory completeness or clinical safety.

Negated, corrected, planned or criterion-only confidence-interval wording is
retained as an unresolved candidate instead of a measured interval. Unestablished
or unsupported periods remain in the evidence table and are excluded from the
shelf-life timeline. Reference-standard, reagent, excipient and packaging periods
are separate from medicinal-product periods. OCR in a linked table header or
context keeps the combined record unverified.

Interpretation references: [FDA Q1E](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q1e-evaluation-stability-data),
[FDA M13A](https://www.fda.gov/media/165049/download), and
[FDA dissolution testing](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/dissolution-testing-immediate-release-solid-oral-dosage-forms).
These references do not replace the applicable product, dosage-form or regional
requirements.

The desk extracts explicitly labelled product information, preserves source and
file order, offers structured section digests and opens the underlying
section. It maps identified body evidence to ICH M4(R4)/M4Q(R1), separately from
TOCs, QOS, headings and cross-references. The selected scope determines which
items are relevant to the evidence-gap search; an unidentified item is not a
regulatory missing-document determination. Application type, region and
applicability still need reviewer confirmation. M4Q(R2) draft is not mixed into
the R1 tree.

Explicit same-row criterion/result tables retain raw text and locators. Numeric
range graphics require compatible explicit units and reporting bases; ND,
qualifiers, missing data, ambiguous locations and incomplete rows remain pending.
Numeric comparisons are not release or OOS decisions. Export a readable source
summary and review memo or the structured JSON, before ending the session.

Document analysis now opens with structured summaries and visual data. Section
cards organise identified topics, explicit conditions, table results and review
signals, with source-order navigation and comparison graphics. These are local,
rule-based summaries of identified information. They do not infer experimental
results from narrative numbers. Original paragraphs, table excerpts and source
details remain in closed evidence panels; the original extracted data is kept
for inspection and structured export.

The **Product and key information** view extracts source-labelled product and
ingredient information, separates drug-substance controls from drug-product
controls, and retains criterion-only rows without inventing results. Nonclinical
records keep study ID, species, route, duration, dose units, reported NOAEL/LOAEL,
findings and outcome together, with planned/unperformed/partial states separate.
Issue-resolution cards link explicitly stated issues, suspected or stated
causes, actions, evidence references and reported outcomes. An uploaded filename
match remains unverified and does not close an issue. Values, field-level
provenance and original evidence stay inspectable in closed source panels.
The same structured view is available in general document analysis. No human
safe dose, PDE/MRSD, clinical safety conclusion or resolution probability is
derived from these records.

The **Document comparison** tab keeps two selected documents side by side.
Product identity, substance/product controls, toxicology records and issue
evidence can be compared with document, batch and time-point context. Missing
on both sides stays unidentified. Matching wording is not equivalence or
compliance. Comparisons and selected items survive domain changes; replay uses
brief animation with a reduced-motion fallback.

Word outline headings and explicit table-grid spans/vertical merges preserve
legacy dossier structure without inventing ICH section codes. Stability tables
retain AS/S, batch and time-point labels, including blank final intervals.
Unlinked criteria and results remain unassessed. Up to 1,000 table records are
shown; split duplicate or larger sets by document when this bound is reached.
Summary rows and detailed toxicology tables are evidence records, not a count
of independent experiments. Analysis and exports are reused only inside the
current session and cleared with the dossier.

The landing page's **VCC feature guide** shows each workspace's input, review
and output in a compact visual flow and opens the selected feature directly.

- Client CTD intake and product context
- DMF / CTD source excerpts, confirmed values, and editable document application logic
- CTD 3.2.S / 3.2.P evidence map
- P.5.6 specification rationale and DMF-to-drug-product linkage
- Sample preparation and validation checks by test item
- Editable validation results, rules (`between`, `gte`, `lte`, `info`), and acceptance limits
- Existing Q14 checklist status, related-substance PDE/TDI concentration application, and Q3D route / Core 7 / Full 24 / individual PDE checks
- Client questions, CTD update directions, and downloadable review memo

The existing review tools and regulatory reference tables remain available alongside the explicit analytical-method workspace. Native navigation preserves sessions; Korean table headers have unique reverse mappings, and each extension is applied once per imported app module.

## Run Locally

```bash
python3 -m pip install -r requirements.txt
python3 -m streamlit run streamlit_app.py --server.port 8518
```

Then open:

```text
http://localhost:8518
```

## Feedback via Google Forms

The app includes the VCC feedback form as its default responder link:
https://docs.google.com/forms/d/e/1FAIpQLSc5V5laQEjbhBbtV2rl4XtT2w61mW3Ng_Yo4lVlOLkIH8EbVQ/viewform?usp=publish-editor

To use a different form, set `FEEDBACK_FORM_URL` to the HTTPS `forms.gle` or
`docs.google.com/forms/.../viewform` URL. Use an environment variable or, on
Streamlit Community Cloud, add the following to the app's Secrets settings:

```toml
FEEDBACK_FORM_URL = "https://docs.google.com/forms/d/e/YOUR_FORM_ID/viewform"
```

For local development, the same setting can go in the ignored
`.streamlit/secrets.toml`. Restart the app after changing configuration.
A feedback button appears on the landing page and the workspace sidebar,
in Korean or English. It opens the form in a new tab; review data and uploaded
files are not automatically sent to the form. With no override, the default
VCC form is used; an invalid override hides the button. Google Forms stores responses; enable accepting responses there
and verify its respondent access settings before sharing the app.

Suggested questions: overall satisfaction (1–5), feature used, issue or
improvement request, reproduction steps, and optional contact email.

## GitHub Target

Suggested repository name:

```text
lyn0109-Toxi/ToxiGuard-VCC
```

This folder is GitHub-ready. For exact publish commands, see `GITHUB_PUBLISH.md`.

Streamlit Cloud entrypoint:

```text
streamlit_app.py
```

## Validate

```bash
python3 scripts/validate_calculations.py
python3 scripts/validate_ver3.py
python3 scripts/validate_vcc_sidebar.py
```

The validation suite also exercises edited acceptance criteria and Q14 status, Q3D scope / route / dose / individual PDE, and PDE/TDI concentration application across page and test-item changes.

## Boundary

This is a decision-support prototype. It does not replace expert CMC, regulatory, analytical, toxicology, clinical, legal, or quality review.

## Telmisartan × NORA case study

The landing page and detailed view selector include the isolated Telmisartan
case (`?enter=1&page=case&case=telmisartan&strategy=dual`). Import a NORA case
JSON to preserve edited commercial assumptions; the link alone opens defaults.
The packet is size-limited, validated for strategy/period/region/currency, and
recalculated rather than trusting embedded results.

Document reviews start unverified and experimental results are blank. Editable
preparation examples reuse `calculate_sample_prep`; result/limit examples reuse
`evaluate_rule`. Preparation Pass does not establish method validation. Case
records are separate from the existing project's profiles and tables.

The model and source snapshot match NORA. Configure `NORA_APP_URL` for a local
paired preview; the default public return link needs the corresponding NORA
update. Run `python scripts/validate_telmisartan.py` in addition to the existing
checks. Inputs remain session-scoped; export the memo or JSON before leaving.

## Customer DMF / CTD file receipt

Open **자료 입력 → 섹션별 파일 접수** (or the same tab in source-document
input). Select a section and register one or more PDF, DOCX, XLSX, TXT, DOC or
XLS files. A combined document can be explicitly linked to several sections.
The inventory covers DMF administrative access and S.1–S.7; CTD 1, 2,
3.2.S.1–S.7, 3.2.P.1–P.8, 4 and 5. This supported catalog is not a complete
submission checklist or a determination of applicability. CTD section names
follow the [ICH CTD organization](https://admin.ich.org/page/ctd) and
[M4Q quality sections](https://database.ich.org/sites/default/files/M4Q_Q%26As_R1_Q%26As.pdf).

Sections with no registered file display **정보없음**. File receipt starts as
**검토대기** and does not establish content review, Ready/Verified evidence,
guideline compliance or validation completion. Existing examples, source
excerpts, calculation inputs and review tables remain separate. Registering,
reassigning or removing a file never calls the evidence-application action.

**추가자료 요청** automatically lists missing sections and allows a reviewer to
add clarification requests, owners, due dates and priorities. Marking a section
**해당없음** requires an explanation in the UI and removes it from requests.
Download the CSV request list or customer request document; the combined review
memo also contains the actual file inventory and requests. No messages are sent
to customers automatically.

Files are held only in the current Streamlit session on the VCC server, with no
application disk write, shared cache or external extraction service. They may
be lost on refresh, disconnect or restart. Keep original documents separately;
request exports and the review memo do not contain the original files. Limits
are 20 MiB per file, 100 MiB and 50 unique files per session. Signature/container
checks are format checks, not malware scanning or document-content validation.
Identical bytes are stored once and their section links are combined.

Run the existing checks plus:

```bash
python scripts/validate_document_intake.py
python scripts/validate_document_upload_ui.py
```

These use synthetic documents to check receipt/request transitions, file
limits, CSV escaping, section reassignment/removal, atomic batch registration,
language/page persistence and isolation from existing review data.

## CTD document insights

Register a document in **자료 입력 → 섹션별 파일 접수 / Files by section**,
then open **문서 분석 / Document insights**. The selected file is analysed
automatically. PDF text, DOCX paragraphs and table rows, XLSX stored cell values,
and UTF-8/UTF-16 TXT are supported. Legacy DOC and XLS remain receipt-only.
Excel formulas are not recalculated and external workbook links are not fetched.

The review map shows explicitly labelled drug/product name candidates,
CTD section codes, and a chart of source-text blocks containing keywords for
identity/composition, manufacture, specifications, methods/validation,
impurities, stability, packaging, nonclinical and clinical review. Select a
topic to see its source excerpts and PDF page, DOCX table/row/cell or paragraph,
XLSX sheet/cell, or TXT line location.
Original excerpts are preserved across language changes. Download the extracted
text and evidence map as JSON for further review.

These are rule-based candidates, not verified values or a completeness score.
Unlabelled drug names may not be detected; keywords may occur in headings,
tables of contents or negated statements. No match does not prove a missing
section. Extraction never updates product profiles, file-section assignments,
review status, acceptance criteria or validation results.

Scanned PDF pages use local Tesseract (English/Korean) on Linux; `packages.txt`
installs the OCR engine and language data. macOS uses local Apple Vision when
Tesseract is unavailable. OCR does not require an external AI service or a second
upload. Encrypted or damaged documents show an explanation. PDF table rows keep
page/table/cell provenance and blank cells. OCR numbers are displayed as candidates
requiring source review, without an automatic within/outside specification judgment.
Native PDF cells also retain their original line breaks, merged-cell spans and
line bounding boxes. **전체 문서 데이터 / All document data** automatically
organises explicit API/material roles, origin relationships, excipient grades and
suppliers, typical material properties, formulations, batch inputs, manufacturing
steps, process conditions, IPC, physical properties and dissolution profiles.
The same view is available in document extraction and document insights.
Development formulas and general material references retain their original scope.
Adjacent-page headers require matching document/version and physical column
geometry. Ambiguous layouts remain candidates in source navigation.

Quality cells containing several child tests or explicit dissolution durations
are split only when original line positions prove the alignment of criteria and
both batch-result columns. The first test catalogue then shows those child tests;
the original compound controls are retained in exported analysis. Dissolution
plots preserve actual time columns, explicit blanks, labelled mean/SD and
reported pair-level f2. Blank cells are never shifted, filled or plotted as zero;
the app makes no automatic equivalence or release decision. Raw evidence stays
in closed panels. Structured values and all source blocks are included in the
session JSON export; structured-field counts do not imply document completeness.
Processing is bounded to 120 PDF pages, 300,000 text characters, 2,000 blocks,
with a PDF recognition budget of 420 seconds (460-second worker timeout). Other
formats retain the 18-second worker timeout. Partial results list unread or pending
pages; an OCR-recovered page is not treated as absent evidence. Parsing runs in
a disposable local process with memory/CPU limits; documents are not sent to
external AI services. Results are held only in the same session as uploaded
files and cleared from the analysis cache when files are removed.

```bash
python scripts/validate_document_insights.py
```

## Source trace, versions and applicability

In **Versions and source trace**, record the actual document/method version,
source system (LIMS, QC RDM, DMF or supplier), source identifier, effective date,
applicable product, batch scope, lifecycle stage and reviewer. Initial records
are unconfirmed. Confirmation requires explicit source and scope metadata;
current-product matching also needs the current batch and stage in the sidebar.
Final approval is available as a lifecycle stage.

Select two registered files and use **Compare versions** to see removed, added
and replaced extracted text with source locations. The selected document is
treated as the later version only by your choice. Version labels are not
automatically sorted, and text comparison does not assess regulatory or
manufacturing impact. Partial extraction and shortened displays are labelled;
formatting, images, formula changes without stored-value changes and unextracted
content need separate inspection.

From **Document insights**, select a topic and link an excerpt to a review
record. Record the checked value, confirmation status, change-impact note,
CTD action location, additional information, owner and due date. Confirmed
records require confirmed document applicability and an explicit reviewer.
Changing document metadata or withdrawing document confirmation invalidates
linked evidence confirmation, retaining the original version snapshot.
Source-linked requests appear in Information requests and the review memo.
Trace and diff records can be downloaded as JSON; memo exports preserve source
wording. Removing a file clears its derived trace and comparison records.

## Calculation basis and dosage-form review

Calculation screens show the mass/volume units, stock and dilution steps,
and correction formula. Use either one as-is purity/potency factor or a
dry-basis purity factor multiplied by (1 − moisture fraction); water is never
applied twice. Record CoA/method source, version, page/table/cell, applicable
product/batch/method, reference/correction basis, recovery formula and whether
the report states r or R². Sources start unconfirmed and edits require reviewer
reconfirmation. Product, batch, API, dosage form, strength, route or stage changes
also invalidate existing confirmation, even when switching directly to the memo;
the prior calculation context and source record are retained for review.
These records are included in the memo.

Solution units such as mg/mL, ug/mL and ng/mL are converted for comparison.
Product-mass units such as ug/g or ambiguous ppm require a separate conversion
basis and stay Info rather than being treated as solution concentrations.
The existing nitrosamine example now correctly reports about 30 ng/mL and Hold,
instead of a mislabeled 0.03 ng/mL passing example. Numerical gates do not
confirm source evidence.

**Dosage-form checklist** offers oral nonsterile, injectable/sterile and other
review scopes. A suggested template requires reviewer confirmation. The oral
scope omits sterility, endotoxin and container-integrity prompts; form-specific
applicability still needs review. Items start unconfirmed, reviewed entries need
source and notes, and Not applicable needs a reason. Owner and due date are
exported with the current product/batch checklist. Example evidence tables
remain independent and are not converted into actual findings by this feature.

```bash
python scripts/validate_document_trace.py
python scripts/validate_calculation_basis.py
python scripts/validate_dosage_checklist.py
```

Files and review records are still session-scoped. These features do not add a
persistent project database, company authentication or an approval of a public
hosting environment for confidential company documents. Use company-approved
processing and hosting settings before applying real company materials.

## Analytical methods / 분석법 작업공간

Open **Analytical methods** or `?enter=1&page=method&lang=en` (Korean: `lang=ko`).
This workspace starts blank. Its product inputs are separate from the existing
example-based document-review profile; the legacy tables are preserved. The
fictional tablet demo replaces only this workspace and is labelled unvalidated
with sources pending.

- Separate API, excipient, starting material and finished-product inputs; maximum
  daily API dose, dosage-unit strength, whole product mass/volume, daily dosage
  units, density where needed, and analytical sample amount.
- Multiple selection from 18 test categories and custom tests. Selection does not
  establish applicability. Each method records purpose, scope, source/version/
  location, specification, procedure/preparation, SST, verification/validation
  plans and experimental evidence. Per-value provenance is editable.
- Independent sample/reference calculations show original inputs and units,
  nominal analyte mass, as-is or dry-basis potency, analyte conversion, explicit
  extraction assumption, stock and serial aliquot/final-volume substitutions.
  As-is potency ignores saved water; whole-matrix digestion mass cannot receive
  analyte potency corrections. No universal concentration is recommended.
- Calculation review, source verification and experimental support are separate.
  Relevant input, method/source/scope or product-context changes invalidate
  reviews. Restoring old inputs does not restore a review.
- A compendial baseline can proceed with **DMF unreviewed**. Supplier comparison
  exposes pending evidence and textual differences without declaring equivalence.
- Exposure conversion requires an entered, source-specific allowance and an
  explicit API, whole-product or material daily-mass denominator. Liquid mass
  requires density. Conflicting API dose and strength × daily units block the
  API-dose conversion. General TTC is never inserted for nitrosamines. Whole-
  matrix preparations can independently derive J.
- Korean/English Markdown reports, JSON snapshots and Excel workbooks with
  editable inputs and linked formulas are downloadable. Excel recalculates
  formula cells; app calculation snapshots support comparison. Review records
  apply to the exported snapshot and need renewed review after workbook edits.
  The analytical report is appended to the existing memo.

**한국어:** 원료와 완제 입력, 일일 API 용량과 완제 전체 질량, 검액과 표준액
계산을 각각 구분합니다. 시험항목 선택·입력 완료·원문 확인·실험 근거 확인은
서로 다른 상태입니다. DMF 미검토 상태에서도 공정서 기초안을 진행할 수 있으며,
근거가 없는 공정서 시험법·한도·권장 농도를 생성하지 않습니다.

Q14 **Defined** alone now remains **Review**. The compatible **Pass** value is
retained only for explicit source review with document/version/location/scope/
reviewer and a matching input snapshot; it is not validation or QC approval.
Edits and product-context changes withdraw confirmation. Q14's minimal approach
remains valid; formal ATP documentation, DoE and MODR are not universal requirements.
Q2(R2) final validation guidance differs from Q6 specifications and Q3/M7 impurity
controls. See [Q14 final guidance](https://www.ema.europa.eu/en/documents/scientific-guideline/ich-q14-guideline-analytical-procedure-development-step-5-revision-1_en.pdf)
§2.1 and §3, and [Q2(R2) final guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q2r2-validation-analytical-procedures).

```bash
python scripts/validate_analytical_workspace.py
```

This check covers the fictional 400 mg API/day, 1.2 g product/day, 100 ug/mL
sample and 99.5 ug/mL reference, mass/volume units, density, serial dilutions,
invalid inputs, independent/stale reviews, bilingual navigation, repeated custom
tests, partially filled dilutions, text-formula protection and independent
evaluation of exported Excel formulas.

## Review studio / 검토 스튜디오

Open **Review studio** or `?enter=1&page=studio&lang=ko`. The studio has four
topic cards and five focused steps: observe, connect sources, test hypotheses,
assess impact and keep the review record. Presentation mode reduces visual
clutter; evidence connections have a finite replay and respect reduced motion.

Configure a local case packet outside the repository:

```bash
VCC_REVIEW_CASE_PATH="/absolute/private/case_data.json" python -m streamlit run streamlit_app.py
```

Case data, optional story/causal-review JSON and source preview images stay
outside the code bundle. With no configured case, the studio starts empty. It
does not create fictional product results. Reported cells and actual analytical
runs remain distinct. The studio bypasses legacy illustrative product profiles.

Value choices, verification evidence, impact assessments and investigation
closure have separate states. Provisional selection never closes an inquiry.
Changed packet inputs make dependent records stale. Download a memo or JSON
packet to retain work; a packet can be resumed against the same case version.
Reviewer entries record a review and do not authenticate QA approval.

The workspace overview shows saved checks, stale evidence and the next review
step for each topic. Topic navigation remembers its last step; hypothesis,
source-page and batch filters stay selected when returning. Add competing
hypotheses with their own discriminating evidence. Closed investigations can
be reopened with a reason while retaining their closure history. Memo exports
support all topics or the current topic and use readable review language.

```bash
python scripts/validate_review_case_data.py
python scripts/validate_review_investigations.py
python scripts/validate_review_report.py
python scripts/validate_review_workspace.py
python scripts/validate_review_studio_ui.py
```

## Cited method defaults and validation Excel import

The analytical workspace opens in a compact setup view. Enter Telmisartan and
choose KP to load identification, assay, related substances and loss on drying
together. The setup keeps titrimetric assay preparation separate from the LC
impurity procedure and retains cited conditions, nominal calculations and
per-value provenance. Detailed editing, preparation calculations and source
review are expandable; the Advanced workspace toggle retains the complete
editor and its existing workflows. User edits and deliberately cleared values
survive setup reloads.

Method search includes a drug-substance / finished-product criteria comparison.
Ingredient and product searches now open the same compact comparison and source
settings graphic. Product identity candidates lead to ingredient references;
the default view prefers cited methods over identity-only brand records. General
tablet references require an exact active-ingredient set and a compatible form.
Single-ingredient and combination products remain separate, and a source preview
does not establish a brand's approved specification. Source and test selections
carry into the method workspace only after the reviewer opens that source.
The product test menu covers all compatible retained sources, so an assay-only
public definition no longer conceals identification, related substances,
dissolution, uniformity, appearance or disintegration evidence. Missing tablet
tests appear separately as Q6A planning candidates with blank criteria.
Additional WHO references retain their cited editions; the public 2017 USP
Telmisartan bulletin and dated FDA combination methods are labelled reference
sources. Conditional procedures and dissolution Tests 1/2/3 require an explicit
choice. Their media, analytes, sampling times, criteria and exact chapter
locators stay separate. No unselected variant is prefilled as an active recipe.
Starting a review from a selected reference keeps its material, jurisdiction,
edition and reporting basis. Matched source values populate empty method fields
as draft defaults. Existing entries and reviewer applicability decisions remain
separate from those defaults. A different review target opens a new workspace
and retains the previous workspace in the session archive.

The validation page accepts `.xlsx` and `.xls` result tables. Recognised experimental
worksheets open directly as a concentration/response scatterplot with a fitted
regression line, optional residuals, slope, intercept and R². Sheet and set
selectors keep the view compact; raw cells and cached workbook metrics are
available in closed details. Blank SOP templates remain pending. Fits use paired
literal numeric cells from the same experimental block; ambiguous or formula-only
points are held. R² alone is not a validation acceptance decision.

Recognised experimental blocks also provide accuracy recovery distributions,
precision replicate plots with sample SD/RSD, robustness changes against the
recorded baseline, and LOD/LOQ graphics. Choose a characteristic and data group
within the worksheet. Concentration levels, analytes, units and experimental
groups stay separate. Formula results remain source snapshots; independent
calculations use compatible literal inputs and retain their cell evidence.
Estimated detection/quantitation limits are distinguished from experimental
confirmation values. Missing data remain visible as waiting, and the graphics
do not create acceptance rules or validation approval.

Both horizontal calibration blocks and labelled vertical concentration/response
tables are recognised. The compact evidence journey connects source inputs,
independent calculations, explicit source criteria and review items. Its replay
button repeats the finite animation without changing data. Source-defined
limits appear beside the plot as comparison bands; outside and held comparisons
remain visible separately. Analytes, concentration units and experimental
confirmation versus estimated limits stay distinct. Empty optional template
slots are separated from incomplete records when the source's preparation plan
supports that distinction.

The workbook coverage view retains unrecognised sheets and identifies additional
source sections outside the automatic method-performance calculation scope.
Summary sheets, preparation plans, sample exposure calculations and individual
dissolution-vessel results are not certified by the six-characteristic graphics.
Workbook formulas, saved verdicts and caches are preserved rather than executed.
Selecting a worksheet, characteristic or group never applies its preview to the
editable result table; that still requires the explicit mapping action.

Supported final-sample sections open a separate **COA summary** before the method
validation tab. It shows assay, individual impurities, dissolution media and
trace-analyte sample records against source-linked specifications or explicitly
labelled converted exposure limits. The compact table retains individual sample
ranges without averaging away an exceedance; different sources, units, analytes
and batch identifiers remain separate. Dissolution is summarized by time-point
coverage, with each time-point result and RSD retained in the sample evidence.
Recovery limits do not become assay product specifications, and RSD variability
limits do not become dissolution Q or equivalence acceptance criteria.

The supported calculations independently use source literals for standard
potency/water correction, single-point assay, declared impurity RRF/CF paths,
cumulative sampling corrections and trace exposure conversions. Missing product
specifications, reporting-range or LOQ qualification gaps, absent vessel results
and missing conversion inputs remain held. Below-LOD, below-LOQ and above-range
records remain distinct rather than becoming zeroes. A COA summary is a source
review draft; it does not issue a certificate or confirm batch release, and it
does not execute arbitrary Excel formulas or treat saved approval cells as
evidence of release.

The validation workspace uses an original transparent PNG atlas for the six
navigation categories, a flat summary strip and compact chart controls.
PNG illustrations carry no experimental data. Source-derived plots and units
remain live, while saved workbook verdicts and formula snapshots are available
inside the closed source-evidence section. Category art and source connections
use finite entrance animations and respect the motion toggle and reduced-motion
preference. Artwork and its generation prompt are in `assets/validation/README.md`.

For other layouts, open the manual result mapping, choose the sheet, header and
columns, inspect the preview, then apply it to the selected test. Import retains
the original cells, units, file hash and scope. Missing
criteria are not inherited from the app's example values. Formula caches are
snapshots requiring review; the app does not execute workbook formulas or
macros. Imported criteria become informational when the product/batch context
changes.

For headerless or multi-block Excel worksheets, choose **Direct cell block**,
declare the start/end rows and map explicit column letters. The optional cell
coordinate identifier is provenance, not a sample or analytical run ID.
Selected merged cells remain blocked rather than guessed. Blank rows inside an
explicit range remain blank; formula snapshots stay informational.

### CTD stability coverage and conditional shelf-life review

In **Document summary → Stability results / Shelf life**, source-linked
long-term, accelerated and stress evidence is presented on a compact timeline.
Solid reported observations, a dashed conditional rule ceiling and document-stated
periods remain separate. Latest reported observation and the common coverage
across the selected batches and attributes are labelled independently.

The hypothetical rule ceiling uses the latest linked long-term observation:
for example, 9 months of long-term data can illustrate an 18-month ceiling
after explicit synthetic-product and storage selection. Missing future test
points or an initial-only attribute do not turn that latest observation into
zero. Candidate qualification separately uses the applicable common coverage
and all evidence gates. An illustrative 18-month ceiling does not establish
an 18-month candidate when tests, schedules or criteria remain unverified.
Explicit qualitative criteria/results are assessed as qualitative evidence;
they do not require invented numeric units.

The default view does not assign a shelf life. Review product/storage class,
matching product/strength/formulation/pack scope, source locations and the
stability prerequisites in the closed review section. Unassigned study roles
can be mapped with their source evidence. Additional documents require an
explicit same-product link; contradictory scopes stay blocked. Original source
locations and missing evidence remain available in a closed details panel.

The standard room-temperature synthetic-product envelope follows ICH Q1E:
`min(2 × L, L + 12 months)`, subject to the applicable data-evaluation branch.
The reduced branch and refrigerated scope use `min(1.5 × L, L + 6 months)`.
The MFDS new-drug initial route additionally requires 12-month long-term,
6-month accelerated and stress results, with a 24-month ceiling. Biological,
frozen, other MFDS application categories and significant-change cases need
separate review. A conditional candidate is a reviewed guideline ceiling, not
a regression prediction or a verified regulatory approval. OCR, observed
failures, incomplete criteria and missing scope evidence cannot be cleared by
checkboxes alone. Continued long-term confirmation is required.

References: [FDA Q1E](https://www.fda.gov/media/71722/download),
[ICH Q1 final, 17 November 2026](https://database.ich.org/sites/default/files/ICH_Q1_Step4_FinalGuideline_2026_1711.pdf),
[MFDS stability standard](https://www.law.go.kr/admRulLsInfoP.do?admRulSeq=2100000189416).
ICH Step 4 and regional implementation are recorded separately. This is VCC's
source-linked implementation summary; ICH does not endorse this software.

The current review and its source rationale are included in CTD memo/JSON
exports. Document replacement invalidates prior confirmations. Timeline motion
finishes once and respects the app motion preference and reduced-motion setting.
