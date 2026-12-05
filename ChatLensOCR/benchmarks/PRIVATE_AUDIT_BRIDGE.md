# Private-local row audit bridge v2

Research utilities only; do not upload private images, CSVs, prior transcripts, output or reference text to GitHub. The existing recovery ZIP schema has not been inspected in this environment; this tool accepts explicit exported CSVs and does not claim automatic compatibility with that ZIP.

Input CSV headers (UTF-8/BOM supported):
- geometry.csv: id,file,sha256,x0,y0,x1,y1,group
- reference.csv: id,reference
- baseline.csv (optional): id,sha256,x0,y0,x1,y1,group,baseline

Coordinates are integer half-open boxes in original image pixels. File paths are relative to root. Original SHA256 must be recorded from the existing ledger, not invented from a substitute image. Exact reference and baseline IDs, SHA and rectangle matching are required. Baseline results must be for the same crop, not full-screen transcripts or independently trimmed crops. Do not infer coordinates or silently discard unsupported crops.

Run from ChatLensOCR/benchmarks with the pinned local Python environment and existing Tesseract executable/language files. No network calls in the scripts:
```
python private_audit_bridge_v2.py convert --geometry geometry.csv --reference reference.csv --baseline baseline.csv --root originals --dest inputs
python offline_row_audit_v1.py recognize --manifest inputs/geometry.json --root originals --exe PATH_TO_TESSERACT --tessdata PATH_TO_TESSDATA --lang kor --output audit
python private_audit_bridge_v2.py verify --manifest inputs/geometry.json --root originals --out audit --ledger seal.json
python private_audit_bridge_v2.py compare --manifest inputs/geometry.json --root originals --out audit --reference inputs/reference.json --baseline inputs/baseline.json --ledger seal.json --dest comparison.json
```

Specify language and scale to match the existing baseline wherever possible. Preserve literal references. The comparison reports individual regressions and literal exactness (including non-Hangul Japanese and Unicode symbols), not only total errors. Sealing is an integrity check against later accidental edits, not a signature or proof of origin. A different OCR engine may change results; record version and hashes. This is not an EXE or whole-screen test. All actual private source files remain local.
