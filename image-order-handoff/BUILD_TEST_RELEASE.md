# 작업환경 / 빌드 / 검증 / 배포
Java 17, Gradle 8.11.1, AGP는 project/image-order-studio/build.gradle 실제 값, compileSdk 36, targetSdk 35, minSdk 26, Android Build Tools 35.0.0(서명), applicationId com.twobornot.imageorder. Linux GitHub Actions / Windows 로컬. Android SDK 및 Gradle 설치는 CI workflow 참고. 원본 저장소 구조 유지 시 project/ 루트에서:
```sh
gradle -p image-order-studio --no-daemon :app:assembleDebug :externalcaller:assembleDebug :externalcaller:assembleDebugAndroidTest
python3 image-order-studio/tests/release_source_checks.py
```
실제 원본 CI에는 순수 Java 테스트, Gradle retry, emulator matrix, Chrome 검사 등이 포함. source checks는 버전/문자열 고정 검사가 있어 정상 변경 시 테스트의 의미를 유지하며 함께 수정해야 함. 기존 test fixture/debug 전용 코드를 release에 넣지 않는다.
- 일반 E2E: .github/workflows/image-order-cross-app-qa.yml, tests/run-cross-app-qa.sh, API26~36. 27 x86, 나머지 x86_64 Google APIs. 독립 UID가 원본 접근 권한 없이 실제 반환 grant로 읽는지 검사.
- Chrome E2E: .github/workflows/image-order-chrome-qa.yml, tests/run-chrome-qa.sh; API34/35 Google Play emulator. 실제 Chrome, local HTTP multipart, 원본 SHA/name/MIME/order. strict test gate.
- RC: snapshot rc-v0.5.5에 image-order-rc.yml, tests/sign-candidate.sh 및 verify-candidate-upgrade.sh. unsigned release build 및 align; 공개판 인증서 비교. 로컬 동일 키 서명. apksigner verify --verbose --print-certs, zipalign -c; 공개판 설치 후 adb install -r RC, UID/firstInstallTime 동일, 실제 기동/URI grants/권한 검사. upgrade 검증 스크립트는 아직 실행 기록 없음.
- 공개 v0.5.4 (code10), RC v0.5.5 (code11), package/signing cert 고정. RC 공개하지 않음. 공개 tag/URL STATE.json에 있음.
- 서명 인증서 SHA256 STATE.json. 이전 RC 파일 hash STATE.json. 서명 키·암호·PAT·개인 이미지·로그 없음. 기존 개인 Library 암호화 키 보관 위치는 본문에 넣지 않음. 필요시 사용자가 안전하게 기존 인증서의 키를 제공할 수 있도록 안내, 임의 새 키 생성 금지. 키를 GitHub에 올리지 않는다. signing-tools snapshot은 공식 SDK 도구 export workflow 소스만 포함(도구 바이너리 없음).
- 서명된 RC APK 자체는 ZIP에 포함되지 않음. 사용자 보유 RC 또는 동일 cert로 새 빌드 시 검증. 서명 없이 실제 업데이트 가능이라고 주장 금지.
- CI/커밋 권한 확인. 연결 권한 불충분하면 로컬 git 적용/patch 또는 사용자 승인된 인증 설정 활용. Agent 사용 안 함. 신규 GitHub repo와 공개 릴리스는 아직 생성/변경하지 않음.
- 일반 workflow의 release job은 자동 공개 가능성이 있으므로 신규 repo에서 활성화하기 전 트리거/목적지/승인을 점검. 소스 복원 검증은 빌드/QA까지만.
