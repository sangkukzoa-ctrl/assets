# ChatLens OCR v0.5.1 — public beta (Windows x64)

**Published:** 2026-12-10 · **Developer:** 2bornot · © 2026 2bornot · MIT License for original application source.

**Release page:** https://github.com/sangkukzoa-ctrl/assets/releases/tag/chatlens-v0.5.1
**Fixed download:** https://github.com/sangkukzoa-ctrl/assets/releases/tag/chatlens-beta
**Build run:** https://github.com/sangkukzoa-ctrl/assets/actions/runs/46408929045
**Publish run:** https://github.com/sangkukzoa-ctrl/assets/actions/runs/48537188867
**Source:** `f39266d68ad3513f019001aef1080c41c9da85a0`

## 변경 사항

- 어두운 배경 패널의 문단 판독 추가. 독립 검증 12장에서 오류 673 → 144 (약 79% 감소), CER 42.8% → 9.2%.
- 밝은 화면과 기존 코퍼스는 출력 유지. 144장 대조에서 퇴행 0장, 모드 변경 0장.
- 기존 오프라인 OCR, 일괄 판독, 선택영역, TXT/JSON, 디버그 기능 유지.

## 검증

- 144장 대조 게이트(공개 30 + 스트레스 84 + 어두운 패널 30): 퇴행 0, 개선 9장(전부 어두운 패널 구조), 오류가 늘어난 행 0, 모드 변경 0.
- 개인 GT 166장 회귀: 166/166 처리, 실패 0, 채점 143장, 완전일치 3장, 빈 이미지 오검출 0.
- 가중 리터럴 CER **0.514945** (29,563 edits / 57,410 ref chars).

## 명시하지 않는 것

- **전체 인식률 향상을 주장하지 않습니다.** 개인 GT 166장 가중 리터럴 CER 51.49%는 v0.5.0-rc.4(51.49%)·v0.4.25(51.56%)와 사실상 같습니다. 이번 릴리스의 실질 가치는 어두운 화면 판독 개선입니다.
- 개인 GT 측정에 쓰인 EXE는 같은 소스에서 개인 리포에 재빌드한 것으로, 배포 바이너리와 바이트 동일하지 않습니다. PyInstaller 출력은 재현 가능하지 않습니다.
- Windows Authenticode 코드서명은 **미적용**입니다. 알 수 없는 게시자/SmartScreen 경고가 나타날 수 있습니다.

## 아티팩트

| 파일 | 크기 | SHA256 |
|---|---|---|
| ChatLensOCR.exe | 309,798,123 | `2b4872f15f164ee8d520ee0e2549e3f3eb8276948ecbf03062034a0d2df76811` |
| ChatLensOCR-Windows-x64.zip | 308,673,315 | `c8cac0373614a1620ee8d039779f1bd30ebbf2ed739dd615c626ca6157c33692` |
| BETA_RELEASE_NOTES.md | 1,974 | `9571a0b9538a49adf3852eabda67b578b0b9f9a45bfef105b828ad075df56a5f` |
| RELEASE_VERIFICATION.json | 2,140 | `541c704a922bf7a7c29d0fac5c091301803fab28799396f845ca566f757829e6` |
| SHA256SUMS-LATEST.txt | 176 | `d778041ccd22d417f28504e57f6e3ad89b998659386cd15cdf44413d345c26c5` |
| ChatLensOCR_SOURCE.zip | 229,051 | `652e92be4f5b8d45a0251de9e41ca5dc179136ce4cef76e6b3ad5fb14d18eddc` |

이전 공개본(v0.5.0)은 `chatlens-v0.5.0-public-archive-20261210`에 5개 파일 그대로 보존되어 있습니다.

---

# ChatLens OCR v0.4.6 — 8/8 release candidate, not public stable

**Developer and copyright:** 2bornot · © 2026 2bornot · MIT License for original application source.

**Verified Windows build:** https://github.com/sangkukzoa-ctrl/assets/actions/runs/42464851957

Final QA improvements: Locate unreadable speech bubbles from the result pane (button or Ctrl+G); edit transcription and save TXT; preserve original recognized JSON together with optional user-corrected text in `user_edited_full_txt`; present release-ready general UI wording.

All 1–8 regression tests, Windows executable offline self-test, metadata and SHA256 verification passed. The manually verified Kakao benchmark remains **14/16**, with unresolved small-glyph `오잉` and `퉤`. The full 34-screenshot transcription ground truth is not complete. Authenticode signing is **not yet configured**; GitHub attestation is not a Windows code-signing certificate.

**Decision:** usable 8/8 release candidate (Actions artifact), public stable release deferred pending quality and signing. Full report: [Final QA](CHATLENS_V046_FINAL_QA.md).

---

# ChatLens OCR v0.4.1 — Field-test build

**Developer:** 2bornot · **Copyright © 2026 2bornot** · MIT License for original application source.

Updates from v0.4.0:
- Clear 2bornot developer attribution in the UI and Windows EXE version information.
- About panel with developer, copyright and MIT license.
- Dedicated LICENSE, privacy, third-party notices and code signing policy documentation.
- Additional synthetic regression tests and release metadata checks.
- Continues the existing OCR modes, batch features, exports and debug log workflow.

**Code signing policy:** https://github.com/sangkukzoa-ctrl/assets/blob/chatlens-v0410-field-test/ChatLensOCR/CODE_SIGNING_POLICY.md

**Signing:** Free signing by SignPath.io, certificate by SignPath Foundation has **not yet been approved or configured**. This field-test release remains explicitly unsigned unless a valid Authenticode signature is independently verified. GitHub provenance attestation is not a Windows publisher signature.

---

# ChatLens OCR v0.4.1 | Windows x64

무료 오프라인 스크린샷 OCR 프로그램입니다. Windows용 독립 EXE에 한국어·영어·일본어 인식 엔진을 포함합니다.

**변경사항**
- 범용 OCR 우선 UI: 이미지 열기/붙여넣기, 선택·일괄 분석, 유형/언어, TXT·JSON 내보내기.
- 파판14 서버 옵션을 해당 전용 모드로 분리. 기존 카카오톡/파판14 분석, 이미지 언로드, 직업·스티커 학습 유지.
- 상품 목록에서 2~7열·다중 행의 개별 상품카드를 찾아 독립적으로 OCR하여 상품정보 열 혼합 완화.
- 다중 이미지 분석 결과의 선택 이미지 오버레이 대응 및 선택 영역 OCR 수정.
- 테스트 결과 내보내기, 상세 디버그 로그 복사/저장, 이미지 단위 오류 격리 유지.
- GitHub Actions 윈도우 자체검사, SHA256, 빌드 출처 증명. 서명 여부는 릴리스 표시를 확인하세요.

**사용 방법:** ZIP을 풀고 `ChatLensOCR_v0.4.1.exe`를 실행한 다음 이미지를 불러와 **선택 분석** 또는 **전체 이미지 분석**을 선택하세요. 네트워크 연결이나 Python 설치는 필요하지 않습니다.

**Notes (English):** Offline screenshot OCR for Korean, English and Japanese. Modes: General, shopping catalog, KakaoTalk, Final Fantasy XIV and Explorer. Includes batch processing, crop selection, TXT/JSON export, and copyable debug logs. Windows x64; no Python installation needed.

**서명:** GitHub의 빌드 출처 증명(Sigstore attestation)은 Windows Authenticode 코드서명과 별개입니다. 게시된 릴리스에서 'unsigned preview'로 표시된 경우 실행파일은 코드서명되지 않았습니다.
