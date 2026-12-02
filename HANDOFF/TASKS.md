# TASKS — 2026-12-03

## 승인된 활성 개발
**SIMAN-V1514-SEARCH-R2** — 검색 결과 파편화 해소 + 관대한 검색 문법. main 및 공개 릴리스 발행은 금지, 후보 artifact만 생성.

## 이관 상태 (2026-11-28 완료분)
- [x] PDF to Image 2026-11-26 실제 브랜치/STATE/TASKS/CI/export/초기 프롬프트 비교
- [x] main의 development tree와 v1.5.13 빌드 commit 일치 검증
- [x] 공개 버전별/고정 릴리스 SHA digest 대조
- [x] 세 세션의 핵심 요구·실패·검증·현 상태와 원본 기록 보존
- [x] 이관 전용 브랜치의 실제 Windows CI 성공 (154개 원본 blob, Node 15종, EXE 설치·갱신, Chrome 실 E2E 및 후보 artifact)
- [x] CI 결과 및 run 46026757091을 STATE에 반영
- [x] Chat LLM 새 일반 대화에서 자료 및 권한 열람 확인 (2026-12-02, REST/PAT 실측 200)

## SIMAN-V1514-SEARCH-R2

- **사용자 요청:** ① 세션은 정상 로드되나 검색 결과가 파편화됨 → 온전히 복구되게 ② 100% 일치해야만 검색됨 → 와일드카드·검색필터 보완
- **승인 범위:** 검색 계층과 그 UI, 버전 표기, 설치 관리자 버전, CI/기준선. 수집기·저장 형식·확장 ID·설치 경로·배포 주소는 변경 금지.
- **수용 기준:** 대화 1건 = 카드 1장 그룹화 / 부분 기억으로도 검색(와일드카드·정규식·초성·퍼지·띄어쓰기 무시) / 제외 검색이 대화 단위로 동작 / 기존 저장 데이터 무손실 / CI 16개 스위트 및 앱 JS 구문 검사 통과
- **브랜치:** `siman-v1514/2026-12-03` (분기 기준 `bb6fdaadc598bf64278376e5cf9ba49c922c7a49`)
- **변경 파일:** `app/background.js`, `app/content.js`, `app/core.js`, `app/manifest.json`, `app/page.js`, `app/search.html`, `app/search.js`, `app/style.css`, `installer/SimanSetup.cs`
- **추가 파일:** `app/siman-update-1514.js`, `app/siman-update-1514.html`, `tests/v1514_autoapply.test.cjs`, `tests/v1514_deepseek_web.test.cjs`, `tests/v1514_grok_web.test.cjs`, `tests/v1514_search.test.cjs`, `RELEASE_NOTES_v1.5.14.md`, `HANDOFF/BASELINE_MANIFEST_v1514.json`
- **기준선:** `HANDOFF/BASELINE_MANIFEST_v1514.json` (161 blob / 개발 트리 89파일). v1.5.13 매니페스트는 역사 기록으로 불변 유지.
- **로컬 검증:** Node v24.22.1 — CI 16개 스위트 16/16 PASS, 앱 JS 19개 `node --check` 전건 PASS, `verify_baseline.py --manifest` PASS 161 blobs
- **CI run:** (미실행 → 실행 후 URL 기입)
- **실제 Chrome·Edge·실계정 검증:** 미완료
- **공개 발행 승인:** NO
- **미완료:** Windows CI 실행 및 로그 회수, 사용자 Chrome 실기 갱신 ACK 확인

## 남은 기술 문제 (미승인 신규 과제)
HANDOFF/06_NEXT_DEVELOPMENT_RISKS.md 참조.

## 다음 과제 기록 양식
Task ID / 사용자 요청 / 승인 범위 / 수용 기준 / 브랜치 / 원본 HEAD / 변경 파일 / 마지막 commit / CI run 및 실패 단계 / artifact+SHA / 실제 Chrome·Edge·실계정 검증 / 공개 발행 승인 YES·NO / 결과 / 미완료 / 다음 정확한 행동. STATE와 함께 갱신. 진행만 외치면 승인된 마지막 업무 재개.
