"""Streamlit Cloud entrypoint for ToxiGuard-VCC."""

import app
from validation_extension import apply_validation_extension
from analytical_workspace_ui import apply_analytical_workspace
from analytical_workspace import BUILD
from evidence_workbench_ui import apply_evidence_workbench


apply_validation_extension(app)
apply_analytical_workspace(app)
apply_evidence_workbench(app)
CLOUD_ENTRYPOINT_BUILD = BUILD
# Keep CTD releases visible to the Cloud entrypoint file watcher.
CLOUD_CTD_OUTCOMES_BUILD = "compact-review-validation-2026-12-12.1"
CLOUD_METHOD_LOOKUP_BUILD = "amlodipine-api-product-links-2026-12-14.1"
CLOUD_VALIDATION_GRAPHICS_BUILD = "validation-coa-summary-2026-12-14.1"
CLOUD_VALIDATION_PNG_DESIGN_BUILD = "validation-png-design-2026-12-13.1"
CLOUD_STABILITY_PROJECTION_BUILD = "ctd-stability-projection-2026-12-14.2-nine-month"
CLOUD_REGULATORY_DOCUMENT_BUILD = "smpc-assessment-source-scope-2026-12-14.1"
CLOUD_DOCUMENT_SUMMARY_BUILD = "detailed-source-field-summaries-2026-12-14.1"
CLOUD_LANDING_SIDEBAR_BUILD = "landing-evidence-scene-sidebar-2026-12-14.1"
CLOUD_FULLNAME_BUILD = "visible-vcc-fullname-2026-12-14.1"
CLOUD_RISK_SCREEN_BUILD = "document-alerts-2.4-request-outcome-review-2"
CLOUD_CTD_QOS_BUILD = "ctd-quality-review-2026-12-20.1"
CLOUD_CTA_PLAN_BUILD = "cta-protocol-review-2026-12-20.1"
CLOUD_PAIRED_STABILITY_BUILD = "ly01-paired-stability-2026-12-20.1"
CLOUD_REGULATORY_BASIS_BUILD = "vcc-evidence-2026-12-31.1"

app.main()
