# ChatLens OCR — shared core and future commercial development

Decision record (2026-12-04; development direction, not a release or license change).

- The free product is a complete, useful offline OCR application, not a crippled demo. Existing features and public source remain available. No artificial character/page/batch quotas, output restrictions, advertisements, watermarks, or intentional accuracy degradation.
- New shared recognition improvements are evaluated on technical merits. Do not reserve a necessary bug fix or baseline usability improvement solely to sell another edition.
- A separate future commercial product may build on a complete free baseline with genuinely additional technology and workflows that remove manual work. No name, price, payment flow, entitlement enforcement or license server is established by this decision.
- Preserve existing MIT-covered application code and required notices. Already published research cannot be treated as exclusive merely by changing a future product name. Keep new proprietary work separate from the public repository; third-party models, libraries and icon assets require their own distribution-rights review before commercial distribution.
- Current free release remains v0.5.0, candidate v0.5.1 RC3. The research JamoCNN and segmentation modules are not current released capabilities.
- Release quality: actual Windows frozen EXE, offline test, private real-image evaluation on held-out data, mode-specific CER and row/field completeness, literal critical-field preservation, batch/export/ROI regression, latency and memory. Report improvements and regressions separately. Synthetic results alone cannot justify a release. Do not use arbitrary new quotas or change free features in a commercial branch.
- Commercial quality: same input corpus and baseline, demonstrate material reduction in human correction steps/time for meaningful real workflows. Measure total task completion including review, not only isolated glyph accuracy. No commercial sale until the free baseline is useful and the additional technology has been demonstrated.
- No private screenshots, human transcripts, or proprietary future weights in public CI. No automatic publication; retain the fixed public release link and explicit verified promotion.
- First shared technical step: independently detected gap rescue, conservative agreement across geometric anchors and local OCR/model evidence. Research branch only. This is not a paid-exclusive feature.
