# TASKS — 2026-12-12

## 승인된 활성 개발

없음. v1.5.18이 정식 릴리스로 발행되고 고정 배포 링크까지 v1.5.18로 교체되어, 승인된 활성 개발 과제는 모두 종료됐다. 남은 것은 사용자 실기 확인이다.

## 이전 과제

**SIMAN-V1518-BUILD-IDENTITY** — 완료·발행됨 (2026-12-12)

- **사용자 요청:** v1.5.17 실사용에서 남은 두 증상 — ① 대화 일부만 검색됨(원 대화와 싱크 불일치) ② 대화를 열어두면 검색이 실시간으로 갱신됨. 더불어 Grok 수집이 매 동기화마다 `Cannot read properties of undefined (reading 'sender')`로 죽는 문제.
- **승인 범위:** 수집·저장·검색 계층, 버전 표기, 설치 관리자 리비전, CI/기준선, 릴리스 노트. 확장 ID·설치 경로·고정 배포 주소·저장 데이터는 변경 금지.
- **수용 기준:** 두 세계(격리 월드·페이지 월드)가 하나의 빌드 정체성을 공유 / 페이지 월드에서 `chrome.runtime` 미사용 / 낡은 수집기는 교체 / 탭 새로고침은 논스로 검증 / 부모가 빠진 Grok 응답이 수집을 죽이지 않음 / 본문이 실제로 빠진 응답은 여전히 거부 / CI 22개 스위트 및 버전 일치 검사 통과
- **브랜치:** `siman-v1518/2026-12-11` (분기 기준 `a1a86f83`)
- **코드 commit:** `6aeee4d293b40ae8029f86e243ee36f87206cff8`
- **기준선 commit:** `8dd34ca6e690de1ebb8469455eaf6f75248ca181`
- **게이트 수정 commit:** `2f89ae917c0e2b22695e28cf8458bc54d578519b` (브랜치 HEAD)
- **변경 파일:** `app/core.js`, `app/page.js`, `app/content.js`, `app/search.js`, `app/grok-web.js`, `app/manifest.json`, `app/search.html`, `installer/SimanSetup.cs`, `.github/workflows/siman-handoff-ci.yml`
- **추가 파일:** `tests/v1518_version.test.cjs`, `RELEASE_NOTES_v1.5.18.md`, `HANDOFF/BASELINE_MANIFEST_v1518.json`
- **기준선:** `HANDOFF/BASELINE_MANIFEST_v1518.json` — v1.5.18 코드 커밋 트리에서 생성. 173 blob / 개발 트리 `c3a8a454`. v1.5.13~v1.5.17 기록은 그대로 보존.
- **CI 실패 2건과 원인:** `48823346678`(`6aeee4d2`)과 `48823498190`(`8dd34ca6`) 모두 4단계 버전 일치 검사에서 실패. 게이트가 원문을 그대로 세는데 `search.js` 245번 줄 주석 `// v1.5.18: chrome.tabs.reload() resolves before the new document exists...`가 두 번째 호출로 잡혔다. 실제 호출부는 253번 줄 한 곳뿐이다.
- **수정 내용:** 게이트를 주석 인식형으로 바꿨다. `/* */` 블록을 먼저 제거하고 `//`로 시작하는 줄은 세지 않는다. `page.js`의 `getManifest().version` 검사에도 같은 처리를 넣었다. 바뀐 파일은 CI 워크플로우 하나(23,424 → 23,667바이트)이고 소스는 한 바이트도 건드리지 않아 173 blob 기준선이 그대로 유효하다.
- **CI run:** `48843669169` — **success** (전 단계)
  - https://github.com/sangkukzoa-ctrl/assets/actions/runs/48843669169
  - 기준선 PASS 173 exact Git blobs / 22개 스위트 PASS / 버전 일치 게이트 PASS / EXE 컴파일·최초 설치·제자리 갱신·사용자 파일 보존·반복 갱신(확장 파일 39개) / Chrome for Testing v1.5.13→v1.5.18 동일 ID 백그라운드 ACK / artifact `Siman-Handoff-v1.5.18-Windows-CI` (726,917 bytes, id 16555600354)
- **로그 접근 교훈:** 이전에 401이 났던 것은 토큰 권한이 아니라 리다이렉트 처리였다. `actions/runs/{id}/logs`를 `allow_redirects=False`로 받아 302의 `Location`을 인증 헤더 없이 다시 요청하면 로그 ZIP이 내려온다.
- **공개 발행:** 완료 (2026-12-12)
  - 정식 릴리스 `siman-v1.5.18` — release id `478646170`, prerelease 아님, 태그 대상 `2f89ae91`
  - 고정 링크 `siman-beta` — release id `440039369`, 기존 자산 6개 삭제 후 v1.5.18 자산 6개 재업로드, 제목 `(v1.5.18)`로 갱신. 태그는 종전과 같이 `7a893401`(2026-11-10)을 그대로 둔다.
  - 자산: `SimanSetup.exe` `1195f1d5…`(204,288), `Siman-Windows.zip` `236dfdfd…`(185,135), `Siman_SOURCE.zip` `048559d8…`(269,700), `Siman_WEBSTORE.zip` `885f561b…`(124,982), `SHA256SUMS-LATEST.txt`(333), `BETA_RELEASE_NOTES.md`(3,520)
  - 웹스토어 ZIP 내 `manifest.json` = 1.5.18 (파일 38개) 확인
  - 고정 링크에서 익명 다운로드해 `Siman-Windows.zip`·`SimanSetup.exe` 크기·해시 일치 확인
- **실기 확인 대기:** 설치 후 `setup.log`의 `BROWSER RELOADED:` ACK, 확장 ID 연속성, 로컬 아카이브 보존, 그리고 실제 기록에서 ① 일부만 나오는 문제 ② 실시간 검색 문제가 사라졌는지. 남아 있으면 `SEARCH_SUBMIT`·`SEARCH_RESULT`·`RECORD_OVERWRITE` 줄을 확인한다.
- **다음 후보:** ChatLLM 301건 고착, ChatGPT 429 백오프, 결과 상한 100건 미표시, 부팅 직후 첫 검색 0건, 정확 일치 기본값.

## 이전 과제


**SIMAN-V1517-SYNC-RESYNC** — 완료·발행됨 (2026-12-06)

- **사용자 요청:** ① 대화의 일부만 검색됨(원 대화와 싱크 불일치) ② 대화를 열어두면 검색이 실시간으로 갱신됨. 두 문제가 v1.5.16에서도 남아 있음. 로그로 판별이 안 되면 다음 패치에서 판별 가능한 로그를 출력할 것.
- **승인 범위:** 수집·저장·검색 계층, 고급 설정 UI, 버전 표기, 설치 관리자 리비전, 진단 로그, CI/기준선, 릴리스 노트. 확장 ID·설치 경로·고정 배포 주소·저장 데이터는 변경 금지.
- **수용 기준:** 완료 판정이 실제 메시지 수와 일치 / 조각 충돌 시 재수집 표시 / 강제 재수집 동작 / 대화 탭 자동 캡처 60초·백그라운드 정지 / 수집 종료 후 자동 재검색 없음 / 로그에 검색 이벤트 기록(질의 원문 제외) / CI 21개 스위트 및 앱 JS 구문 검사 통과
- **브랜치:** `siman-v1517/2026-12-05` (분기 기준 `949a4195`)
- **변경 파일:** `app/content.js`, `app/manifest.json`, `app/page.js`, `app/search.html`, `app/search.js`, `app/store.js`, `installer/SimanSetup.cs`, `.github/workflows/siman-handoff-ci.yml`
- **추가 파일:** `tests/v1517_sync.test.cjs`, `RELEASE_NOTES_v1.5.17.md`, `HANDOFF/BASELINE_MANIFEST_v1517.json`
- **기준선:** `HANDOFF/BASELINE_MANIFEST_v1517.json` — v1.5.17 커밋 트리에서 생성. 171 blob / 개발 트리 `30200778`. v1.5.13~v1.5.16 기록은 그대로 보존.
- **마지막 commit:** `768c4c11111787c535715a71e8337b096a9793ca` (README 수정 `92b3e5b7`, 매니페스트 재생성 `768c4c11`; 그 이전 코드 `c8725f75`, 기준선 `e9f17cd5`, 상태 기록 `a9a1469a`)
- **CI run:** `47612028615` — **success** (2026-12-06T05:13:38Z, 11단계 전건 success)
  - https://github.com/sangkukzoa-ctrl/assets/actions/runs/47612028615
  - 기준선 PASS 171 exact Git blobs / 21개 스위트 PASS / EXE 컴파일·최초 설치·제자리 갱신·사용자 파일 보존·반복 갱신(확장 파일 39개) / Chrome for Testing v1.5.13→v1.5.17 동일 ID 백그라운드 ACK / 후보 artifact만, 발행 없음
- **직전 실패 2건과 원인:** `47547469011`은 첫 코드 커밋에 기준선 매니페스트가 없어 1단계에서 실패(예상된 실패). `47547526920`은 `v155_archive_integrity` 회귀 — 부분 캡처가 검증된 완료 기록을 강등했다.
- **최종 수정 내용:** ① `store.js merge()` — 낮은 등급 출처(visited-dom) 또는 스스로 부분임을 밝힌 캡처는 기대 메시지 수로 검증된 완료 기록을 강등하지 못한다. 이런 캡처는 `needsResync`를 세우지 않고 무시한다. ② `expected` 계산과 재수집 해제는 같은 등급 이상의 캡처만 반영한다. ③ `v1514_deepseek_web`·`v1514_grok_web` — 기대 버전을 `manifest.json`에서 읽고 `chrome.runtime.getManifest` 스텁을 넣어, 하드코딩 `1.5.15` 대신 page.js의 버전 계약을 검증한다.
- **실제 Chrome·Edge·실계정 검증:** 미완료 (사용자 실기 확인 대기)
- **발행 전 발견·수정:** CI 산출물 `Siman-Handoff-Windows.zip` 안의 `README_INSTALL_BETA.txt`가 아직 "심안(心眼) v1.5.15 Beta"로 시작하고 본문에도 v1.5.15·Beta 표기가 남아 있었다. CI가 `source/README_INSTALL_BETA.txt`를 그대로 복사하기 때문에 코드만 고쳐서는 따라오지 않는 파일이다. 제목에서 버전·Beta 표기를 빼고 "새 코드가 자동 덮어써집니다", "공개판, 무료 배포"로 정리했다. 버전 숫자를 다시 박지 않아 같은 지연이 재발할 여지를 없앴다. 파일명은 CI 경로와 ZIP 레이아웃이 참조하므로 유지했다.
- **중간 실패 1건(예상된 실패):** `47640617252` (`92b3e5b7`) — README만 고치고 기준선 매니페스트를 아직 재생성하지 않은 커밋이라 3단계 기준선 검증에서 멈췄다. 매니페스트를 맞춘 `768c4c11`에서 전건 통과했다. 이 실패는 설계대로 동작한 것이며 코드 결함이 아니다.
- **재검증 CI run:** `47640650354` — **success** (11단계 전건, 21개 스위트 PASS, 171 blob 기준선 PASS)
  - https://github.com/sangkukzoa-ctrl/assets/actions/runs/47640650354
  - 산출물 재다운로드 후 `HANDOFF-CANDIDATE-SHA256.txt` 5줄과 실제 파일 해시 전건 일치 확인. ZIP 내 README에서 `1.5.15` 0회·`Beta` 0회 확인.
- **공개 발행:** 완료 (2026-12-06)
  - 정식 릴리스 `siman-v1.5.17` — release id `471155575`, prerelease 아님, 대상 커밋 `768c4c11`
  - 고정 링크 `siman-beta` — release id `440039369`, 기존 자산 6개 삭제 후 v1.5.17 자산 6개 재업로드, 제목 `(v1.5.17)`로 갱신. 태그는 종전과 같이 `7a893401`(2026-11-10)을 그대로 둔다.
  - 자산: `SimanSetup.exe` `af2c9930…`, `Siman-Windows.zip` `2553e390…`, `Siman_SOURCE.zip` `be5b7706…`, `Siman_WEBSTORE.zip` `41b12f4a…`, `SHA256SUMS-LATEST.txt`, `BETA_RELEASE_NOTES.md`
  - 두 릴리스의 자산 digest 동일. 고정 링크에서 익명 다운로드해 크기·해시 일치 확인.
- **실기 확인 대기:** 설치 후 `setup.log`의 `BROWSER RELOADED:` ACK, 확장 ID 연속성, 로컬 아카이브 보존, 그리고 실제 기록에서 ① 일부만 나오는 문제 ② 실시간 검색 문제가 사라졌는지. 남아 있으면 `SEARCH_SUBMIT`·`SEARCH_RESULT`·`RECORD_OVERWRITE` 줄을 확인한다.

## 승인된 활성 개발
없음. v1.5.17이 정식 릴리스로 발행되고 고정 배포 링크까지 v1.5.17로 교체되어, 승인된 활성 개발 과제는 모두 종료됐다. 남은 것은 사용자 실기 확인이다.

**SIMAN-V1516-SEARCH-FIX** — 완료 (2026-12-05) — 레이아웃 태그 평문 변환, 죽은 참조 제거, 검색 순위·구문 일치 필터, 보이지 않는 문자·정규식 공백 처리. CI success, 정식 릴리스 발행, 고정 링크 교체 완료.

**SIMAN-V1515-SEARCH-PERF** — 완료 (2026-12-03) — 입력 중 검색 제거(Enter/버튼 트리거), 수집 중 자동 재검색 제거, 미리보기 생성 순서 개선. CI success, 정식 릴리스 발행, 고정 링크 교체 완료.

**SIMAN-V1514-SEARCH-R2** — 코드·CI·릴리스 완료, 사용자 실기 확인 대기 — 검색 결과 파편화 해소 + 관대한 검색 문법.

## SIMAN-V1516-SEARCH-FIX

- **사용자 요청:** ① 본문에 ChatLLM 레이아웃 태그가 그대로 노출됨 ② `<Cite>` 같은 죽은 참조가 남음 ③ `준법 정신`을 쳤을 때 `정신질환자의`·`세부 기준 법`이 섞여 올라옴 ④ 띄어쓰기 무시가 가끔 무시되지 않음
- **승인 범위:** 검색·표시 계층과 그 UI, 버전 표기, 설치 관리자 리비전, CI/기준선, 릴리스 노트. 수집기·저장 형식·확장 ID·설치 경로·배포 주소는 변경 금지.
- **수용 기준:** 레이아웃 태그가 읽히는 문장으로 변환됨 / 코드 블록 보존 / 죽은 참조 제거 / 경계·인접 신호로 순위 개선 / 「구문 일치만」 필터 동작 / 보이지 않는 문자·엄격 띄어쓰기·정규식 공백 처리 / 저장 데이터 무손실 / CI 20개 스위트 및 앱 JS 구문 검사 통과
- **브랜치:** `siman-v1516/2026-12-04` (분기 기준 `573996c55ad9c06636187f4fabe2264fc266d6e2`)
- **변경 파일:** `app/background.js`, `app/content.js`, `app/core.js`, `app/manifest.json`, `app/page.js`, `app/search.html`, `app/search.js`, `app/style.css`, `installer/SimanSetup.cs`, `tests/v1514_autoapply.test.cjs`, `tests/v1515_autoapply.test.cjs`, `.github/workflows/siman-handoff-ci.yml`
- **추가 파일:** `tests/v1516_plaintext.test.cjs`, `tests/v1516_ranking.test.cjs`, `tests/v1516_spacing.test.cjs`, `RELEASE_NOTES_v1.5.16.md`, `HANDOFF/BASELINE_MANIFEST_v1516.json`
- **기준선:** `HANDOFF/BASELINE_MANIFEST_v1516.json` (169 blob / 개발 트리 97파일). v1.5.13·v1.5.14·v1.5.15 매니페스트는 역사 기록으로 불변 유지.
- **설치 관리자:** R13 유지 (AppVersion 1.5.16)
- **CI 이력:**
  - commit `474bda26` — **failure**. `v1516_spacing.test.cjs`가 엄격 띄어쓰기 결과를 `['sp']`로 단정했다. 엔진은 두 토큰을 각각 포함한 메시지를 모두 반환하는 것이 맞으므로 기대값을 `ALL`로 넓혔다. 구문 필터 자체는 바로 뒤 `exactOnly`·`phrase` 단정이 계속 검증한다.
  - commit `42264ea4` — **failure**. 같은 단정, 같은 수정.
  - `47484565074` (commit `929f8a2c`) — **success** (11/11). 20개 Node 회귀 스위트, Windows 설치·갱신 E2E, Chrome 수명주기 전건 통과. 기준선 169 blob PASS. artifact `Siman-Handoff-v1.5.16-Windows-CI` (702,986 bytes, id 15917009550).
- **공개 발행 승인:** 사용자 지시에 따라 **정식 릴리스**로 발행하고 고정 배포 링크 `siman-beta` 자산도 v1.5.16으로 교체. main 불변.
- **릴리스:** https://github.com/sangkukzoa-ctrl/assets/releases/tag/siman-v1.5.16 (id 470075791, prerelease=false, 자산 5개)
- **고정 링크 교체:** `siman-beta` (id 440039369) 기존 자산 6종 삭제 후 v1.5.16 자산 6종 업로드, 본문·제목을 v1.5.16으로 교체.
- **익명 다운로드 검증:** `siman-beta` 4종 + `siman-v1.5.16` `SimanSetup.exe` 전건 SHA-256 일치.
- **미완료:** 사용자 실제 Chrome에서 v1.5.16 설치 후 `setup.log`의 `BROWSER RELOADED:` 확인, 확장 ID·로컬 아카이브 보존 확인 / 실제 기록으로 순위·구문 일치 필터 품질 평가 / 블로그 게시

## SIMAN-V1515-SEARCH-PERF

- **사용자 요청:** 글자 입력 중 검색이 아니라, 다 입력한 뒤 검색 버튼 또는 Enter로 검색되게 하고 메모리 관리를 개선
- **승인 범위:** 검색 트리거·결과 렌더링·미리보기 생성 순서, 버전 표기, 설치 관리자 리비전, CI/기준선, 사용자 문서. 수집기·저장 형식·확장 ID·설치 경로·배포 주소는 변경 금지.
- **수용 기준:** 키 입력마다 검색이 돌지 않음 / Enter·버튼으로만 검색 / 한글 조합 중 Enter 오작동 없음 / 수집 중 자동 재검색 없음 / 검색 결과 내용은 v1.5.14와 동일 / CI 17개 스위트 및 앱 JS 구문 검사 통과
- **브랜치:** `siman-v1514/2026-12-03` (기준 HEAD `748fca7a84`)
- **변경 파일:** `app/background.js`, `app/content.js`, `app/core.js`, `app/manifest.json`, `app/page.js`, `app/search.html`, `app/search.js`, `installer/SimanSetup.cs`, `README_INSTALL_BETA.txt`, `tests/v1514_deepseek_web.test.cjs`, `tests/v1514_grok_web.test.cjs`, `tests/v1514_search.test.cjs`
- **추가 파일:** `app/siman-update-1515.js`, `app/siman-update-1515.html`, `tests/v1515_autoapply.test.cjs`, `RELEASE_NOTES_v1.5.15.md`, `HANDOFF/BASELINE_MANIFEST_v1515.json`
- **기준선:** `HANDOFF/BASELINE_MANIFEST_v1515.json` (165 blob / 개발 트리 93파일). v1.5.13·v1.5.14 매니페스트는 역사 기록으로 불변 유지.
- **설치 관리자:** R12 → R13
- **CI 이력:**
  - `47084064133` (commit `4340761a3c`) — **failure**. 기준선 165 blob PASS, 패키징 PASS, 14개 스위트 PASS 후 `v1514_autoapply.test.cjs`가 라이브 manifest 버전을 1.5.14로 단정해 실패. 단정값을 1.5.15로 수정(픽스처 1.5.7/1.5.14는 유지)하고 재실행.
  - `47084361082` — **failure**. v1.5.14 자동 적용 핸드셰이크 회귀. `search.js`의 허용 버전이 `1.5.15`만 받아, 이미 설치된 v1.5.14 설치 관리자가 보내는 `version=1.5.14` 요청이 조용히 무시됐다. `APPLY_VERSIONS`를 `['1.5.14','1.5.15']`로 넓히고 매니페스트를 재생성해 해결.
  - `47087882346` (commit `22491f80`) — **success** (11/11). 17개 Node 회귀 스위트와 Windows E2E 전건 통과.
  - `47088285597` (commit `4b35455e`) — **success** (11/11). 릴리스 노트·블로그 원고·BLOGGER_INSTRUCTIONS를 v1.5.15 기준으로 갱신한 최종 빌드. artifact `Siman-Handoff-v1.5.15-Windows-CI` (676,011 bytes, id 15709906802).
- **공개 발행 승인:** 사용자 지시(2026-12-03)에 따라 프리릴리즈가 아닌 **정식 릴리스**로 발행하고, 고정 배포 링크 `siman-beta`의 자산도 v1.5.15로 교체. main은 불변.
- **릴리스:** https://github.com/sangkukzoa-ctrl/assets/releases/tag/siman-v1.5.15 (id 467604280, prerelease=false, 자산 5개)
- **고정 링크 교체:** `siman-beta` (id 440039369) 기존 자산 6종 삭제 후 v1.5.15 자산 6종 업로드, 본문·제목을 v1.5.15로 교체, prerelease=false로 전환. 태그는 그대로.
- **익명 다운로드 검증:** `siman-beta` 4종 + `siman-v1.5.15` 4종 전건 SHA-256 일치. 고정 링크의 `Siman_WEBSTORE.zip` 안 `manifest.json` = 1.5.15.
- **미완료:** 사용자 실제 Chrome에서 v1.5.15 설치 후 `setup.log`의 `BROWSER RELOADED:` 확인, 확장 ID·로컬 아카이브 보존 확인 / 실제 기록으로 검색 R2 품질(초성·퍼지 오탐률) 평가 및 기본값 조정 / 블로그 게시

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
- **CI run:** `46935213018` — **success** (2026-12-02T17:58:40Z 시작, 11단계 전건 success)
  - https://github.com/sangkukzoa-ctrl/assets/actions/runs/46935213018
  - commit `d1ce11f332b71e1f579ad8d3540554c726aa1971`, artifact `Siman-Handoff-v1.5.14-Windows-CI` (663,063 bytes)
  - 기준선 PASS 161 exact Git blobs / 16 스위트 PASS / EXE 컴파일·최초 설치·제자리 갱신·사용자 파일 보존·반복 갱신(확장 파일 37개) / Chrome for Testing v1.5.13→v1.5.14 동일 ID 백그라운드 ACK / 후보 artifact만, 발행 없음
- **실제 Chrome·Edge·실계정 검증:** 미완료
- **공개 발행 승인:** 버전별 릴리스 `siman-v1.5.14`만 발행(prerelease). 고정 Beta `siman-beta`는 v1.5.13 유지.
- **릴리스:** https://github.com/sangkukzoa-ctrl/assets/releases/tag/siman-v1.5.14 (id 467459551, 자산 5개, 익명 다운로드 HTTP 200 및 SHA-256 일치 확인)
- **미완료:** 사용자 실제 Chrome에서 v1.5.14 설치 후 `setup.log`의 `BROWSER RELOADED:` 확인, 확장 ID·로컬 아카이브 보존 확인 / 실제 기록으로 검색 R2 품질(초성·퍼지 오탐률) 평가 및 기본값 조정

## 남은 기술 문제 (미승인 신규 과제)
HANDOFF/06_NEXT_DEVELOPMENT_RISKS.md 참조.

## 다음 과제 기록 양식
Task ID / 사용자 요청 / 승인 범위 / 수용 기준 / 브랜치 / 원본 HEAD / 변경 파일 / 마지막 commit / CI run 및 실패 단계 / artifact+SHA / 실제 Chrome·Edge·실계정 검증 / 공개 발행 승인 YES·NO / 결과 / 미완료 / 다음 정확한 행동. STATE와 함께 갱신. 진행만 외치면 승인된 마지막 업무 재개.