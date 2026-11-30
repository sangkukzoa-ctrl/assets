# 작업 재개 지점
## P0 — 미완료, 최우선
- [ ] 기존 baseline 복원 및 동일 환경 빌드/테스트. 이관만으로 기능 완료 아님.
- [ ] 실제 최초 첨부 호출의 가능한 계약을 분리: GET_CONTENT takeover, PICK_IMAGES(implicit/explicit), AndroidX fallback, embedded/system/OEM picker, 자체 UI. 현재 기기 실제 action 미확인.
- [ ] 기기 연결이 어려운 상황에서도 가능할 공식 API/OEM 문서/실험을 조사하고, 실효성 있는 신규 접근만 테스트. 이미 확인한 priority 0 제한, 기본 picker ordered extra A/B, Chrome 하위 경로를 재시험하는 것으로 진척을 대체하지 않는다.
- [ ] 기존 시스템 picker를 이용할 때 파일명 손실/원본 보존 제한 및 권한 거부 fallback을 구분. 원본 이름을 추정하거나 새로 생성하지 말 것.
- [ ] 일반 APK의 공개 API로 불가능한 경우 그 사실을 명시하고, OS/OEM/호스트 협력과 일반 설치판 범위를 구별. 사용자가 승인하지 않은 루팅, 시스템 보호 해제, 접근성 자동화, 앱 변조를 기본 해법으로 도입하지 않는다.
- [ ] 실제 기기 자료 확보 가능해질 때 최초 요청 유형만 진단. 사용자의 연결 불가 조건 존중. 전체 버그 보고서/개인 사진을 요구하지 않는다.
- [ ] 최종 실기기: GPT/Chat LLM/네이버 대표 직접 사진 첨부, 동일 선택 UI/순서/원본/실제 서버 순서, 설치/업데이트 검수. 실제 수신 앱이 재정렬할 수 있음을 구별.
## P1 — 유지
- [x] GET_CONTENT/PICK의 협력/호환 호출, ordered ClipData, 별도 UID 권한 및 원본 반환 기존 검증.
- [ ] 권한 거부/부분 접근에서 원본 이름·메타데이터·순서의 신뢰 수준을 명확히 처리. 기존 대체 동작 삭제는 사용자 승인 또는 명확한 제품 결정 후.
## P2 — 별도, P0 대체 금지
- [x] Chrome 113/124 실제 HTTP, native-entry 별도 실험 4/4.
- [ ] native-entry의 SAF root 비노출 효과/기존 grant 회귀 확인 후 병합 여부 결정. Claude만을 제품 목표로 삼지 말 것.
## 별도 협력 옵션
- [x] host integration debug signer 2/2. 외부 앱 채택, production cert 경로와 readResult API 추가 검증은 미완료. 일반 앱 자동 연동 아님.
## 배포
- [ ] 기존 서명으로 RC 업데이트 설치/기능 검증. 공개 v0.5.4 유지, 사용자 확인/승인 전 릴리스 갱신 금지.
