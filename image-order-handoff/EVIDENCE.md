# 검증 근거 (확인된 CI 및 미검증 분리)
GitHub run 링크 prefix https://github.com/sangkukzoa-ctrl/assets/actions/runs/
| run | 결과 및 범위 |
|---|---|
| 45664554476 | API26~36 11/11 independent Android E2E |
| 45791982467 | dev-v2 병합 후 Android E2E 11/11 |
| 45780368542 / 45791982393 (retry 2) | Chrome 실제 HTTP 4/4 |
| 46153481848 | 최종 dev-v2 직후 Chrome workflow success (job 상세 별도 확인 권장) |
| 45950093506 | native-entry-qa 4/4 |
| 46011175857 | 직접 호출 실험 준비 실패: shell cannot change component state |
| 46019982406 | 4/4 실제 계측 성공, 모두 P0_BLOCKED (priority system100 / ordinary0) |
| 46022349051 | 잘못된 이전 테스트 실행, 녹색 CI 무효 |
| 46030180212 | 실제 SystemOrderContractTest 4/4: 4→1→5, bytes/MIME 일치 |
| 46037507005 | 이름 불일치 3건 및 UI 식별 실패 1건 |
| 46039867731 | workflow 문법 오류, 실행 없음 |
| 46039933167 | 3/4 계측: 4→5→1→2→3 서버 일치, 원본 이름 0/15. API36 false tap count 실패 |
| 46152465168 | host integration 2/2: optedIn/optOut/untrusted checks 및 외부 앱 실제 원본 선택 |
| 46153481868 | Windows diagnostic parser/privacy self-test PASS, ZIP artifact 15266711762 |
| 45806065155 | unsigned RC artifact 15110340536, 서명 전 |
| 45810925119 | SDK signing tools export artifact 15112871861 |

RC 기존 로컬 서명 검증 v2/v3, cert/hash/package/version/금지 권한 통과. 실제 설치 사용자가 확인했으나 업데이트 설치 동일 UID/firstInstallTime 별도 미실행. 기존 앱 3개 최초 연동 실패. 최신 실기기 Chrome, 실제 외부 서버 처리 및 실제 Android action 미확인. P0 합격 없음. 실험 성공 기록을 제품 합격으로 표시하지 않음. 전체 GitHub 원본 개발 기록은 각 snapshot의 DEVELOPMENT_STATUS_KO.md에 있다.
