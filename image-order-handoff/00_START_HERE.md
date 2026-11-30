# Image Order — Chat LLM 이관
기준일 2026-11-30. 프로젝트는 **미완료**. Chat LLM(Abacus.AI) 일반 채팅/신규 프로젝트, DeepSeek Flash 4.1 등 사용자가 선택한 모델, Agent Disabled 기준.
1. INITIAL_PROMPT_KO.md → STATE.json → TASKS.md → DECISIONS.md → HANDOFF.md → BUILD_TEST_RELEASE.md → EVIDENCE.md 순으로 읽는다.
2. project/image-order-studio의 실제 소스를 열고 project/.github/workflows를 확인한다. snapshots/에는 실험/RC 원본 Git snapshot ZIP을 별도로 보존한다. 같은 코드로 혼동하거나 전부 병합하지 않는다.
3. 기존 shared repo에 다른 프로젝트가 있으므로 신규 독립 Image Order GitHub 저장소를 사용자가 지정하면 거기에 복원한다. 기존 저장소를 삭제/초기화/덮어쓰기 하지 않는다. 저장소가 아직 없다면 지정된 연결의 허용 범위에서 생성하거나 사용자에게 필요한 최소 조치만 요청한다.
4. 인증은 기존 설정된 GitHub connector 또는 사용자가 별도 보안 설정한 인증 수단. 권한 부족 시 사실대로 보고. 비밀/키/토큰을 요청해 채팅 또는 저장소에 기록하지 않는다.
5. 최초 작업은 기존 소스 복원과 baseline 확인. 이후 TASKS.md의 P0 미해결 과제로 실제 개발. 사용자가 '진행'이라고만 해도 직전 상태에서 실제 코드/검증 수행.
6. 목적 고정, 구현 방법은 개선 가능. 새 APK를 만드는 것과 제품 성공을 구분. 기존 v0.5.4 공개판, v0.5.5 RC, package ID 및 기존 서명 유지. 공개 배포는 사용자 승인 전 금지.
7. 이관 ZIP의 소스 검증은 SHA256SUMS.txt와 함께 수행. 이관 시 신규 빌드 통과를 주장하지 않는다. 원본 소스와 문서 충돌 시 실제 코드/실제 CI 로그 우선.
