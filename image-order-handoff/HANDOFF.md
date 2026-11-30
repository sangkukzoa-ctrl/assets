# Image Order 상세 인수인계서
## 1. 프로젝트 목적 및 현황
Android 이미지 다중 첨부가 선택 순서와 다르게 전달되는 문제를 해결하기 위한 일반 유틸리티. 사용자 요구는 순서 선택에 더해 원본 파일명, 해상도, 색, 바이트, MIME 및 메타데이터 그대로 전달하는 것. 기존 앱/사이트의 첨부 버튼에서 시작하며 최초 선택창에서 완료해야 한다. 앱을 먼저 열고 공유하는 방식이나 특정 브라우저의 우회 경로로 제품 목적을 대체하지 않는다. PROJECT_GOAL_KO.md에 사용자 요구 원문 취지 및 작업 규칙이 있다. 현재 완성 상태 아님.

## 2. 소스 및 브랜치
원본 shared repository sangkukzoa-ctrl/assets, 경로 image-order-studio/. 기준 branch image-order/dev-v2 @ 1c816634b0b20b690fdff89b134ef70b38454448. 이관 project/는 이 정확한 Git tree에서 추출. snapshots/는 독립 실험 소스 및 workflow를 기준 SHA로 따로 담음. 공개 릴리스 브랜치 image-order-studio/release, 고정 tag image-order-beta. 원래 개발 브랜치 image-order-studio/dev는 역사상 경로. 새 저장소로 이동할 때 workflows의 branch/path를 새 repo 구조에 맞춰 조정할 수 있으나 공개 릴리스 자동 교체 job은 비활성 상태로 유지. 기존 shared repo와 릴리스에 영향을 주지 말 것.

- image-order/dev-v2: 1c816634b0b20b690fdff89b134ef70b38454448
- image-order/rc-v0.5.5: f553bb8ef552d49a7b0e1e6e73e5cefc08f49548
- image-order/native-entry-qa: 47ea7d015ec8ad6eb7735de11b722bd96bfc11f9
- image-order/direct-picker-qa: a83a44479b9d0ab9c5e12ec64b2e2f11e6759662
- image-order/system-order-qa: 8d60c8a75e8f3035c59df09ec462db2416dd3822
- image-order/host-integration-qa: e6a354ef673384201fceb92cad553158f49dead1
- image-order/signing-tools: 41188976bca619fc419acd13a94def18a8876208

## 3. 제품 구조
- NativeGalleryActivity: launcher 및 GET_CONTENT/PICK 직접 외부 요청. MediaStore 조회, 사진/앨범, LinkedHashMap으로 실제 누른 순서, 재선택 및 상태 복원, MIME/max limit. launchFromHome은 공유, 외부 요청은 RESULT_OK ClipData. API34+ partial media permission 포함. 권한 거부 fallback은 플랫폼 picker 또는 legacy chooser; 현재 fallback 원본 파일명 보장 불가.
- MediaIntentResult: ordered URI/ClipData, single data URI 및 MIME, FLAG_GRANT_READ_URI_PERMISSION; share ACTION_SEND/SEND_MULTIPLE 및 EXTRA_STREAM. 변환 안 함.
- MainActivity/OriginalImageProvider/OriginalDelivery/ImageMimePolicy/PickerDecision/SequenceLedger: 기존 공유/import 호환, URI 및 MIME 처리, 원본 byte stream 보호. 실제 코드가 우선.
- OrderedDocumentsProvider/SafDocumentIds: SAF root Image Order (Files), 원본 접근. 일반 SAF 파일 목록 자체는 선택 순서 보장 아님. DocumentsUI가 동일 package provider와 app handler를 합쳐 표시할 수 있음.
- OrderTileService 및 권한 선언: main manifest 참고. 본체 인터넷/접근성 권한 없음. debug fixture는 release에 미포함.
- externalcaller: 독립 UID, 사진 권한 없이 실제 결과 grant 검증. loopback HTTP server는 테스트 전용. WebView/Chrome 실제 업로드 검증 별개.
- tests/: 순수 Java, source gates, CI shell scripts. GitHub CI transcript에서 실제 테스트 class, start/completion, JUnit OK, skip/failure 없음 및 결과 증거 확인.

## 4. 실제 사용자 검수 기록
v0.5.5 서명 RC 설치 후 GPT 앱/Chat LLM 앱/네이버 리뷰에서 기존 시스템 형태의 선택창만 뜸. 사진/앨범 탭, 접근 안내, 직장 프로필 전환, Browse/overflow 없음(제공 스크린샷 관측). 정확한 action은 아직 모름. Chrome Claude 파일 또는 사진 선택 버튼 → 작업 선택(카메라/캠코더/파일) → Files → DocumentsUI. 사용자는 후속에 Image Order 항목이 보이지만 누르면 기대한 갤러리가 아닌 화면이라고 보고. 병합된 SAF root를 클릭했을 가능성은 가설, 확인되지 않음. 혼합 UI는 4개 사례 중 하나이고 일반 이미지 첨부가 우선. 기존 v0.5.5 실사용 실패로 기록. 사진 및 화면 원본은 개인 정보 때문에 이관본에 없음.

## 5. 시도한 기술과 결과
- 일반 GET_CONTENT/PICK: 여러 API 별도 UID와 원본 반환 검증 성공. 기존 시험은 명시적/협력 호출이 포함되므로 자동 전역 연동 성공 아님.
- Chrome113/124 실제 업로드: Browse→DocumentsUI→별도 merged app 실행→갤러리→HTTP. 실제 파일명/MIME/SHA256/order 검증 성공. 최신 사용자 Chrome과 최초 호출 자동 노출은 다름.
- native-entry-qa: SAF root를 숨기되 provider/authority 유지, Image Order native handler 표시 분리; Chrome 4/4. 기존 grant 영향 미확인. main에 병합 안 함.
- direct-picker-qa: debug alias로 ACTION_PICK_IMAGES priority 1000 선언, 별도 UID 비고정 implicit 호출. 실제 일반0 시스템100, API33~36 모두 system first picker. 첫 CI는 shell enable 권한 오류로 미실행, 수정 후 4/4 P0_BLOCKED. 단순 등록 접근 종료.
- system-order-qa: ordered extra 미설정/true, Android15/16 기본 시스템 picker 3개 선택 순서 동일 4/4. mixed PNG/JPEG/WebP 5개 해제·재선택 후 HTTP는 3/4 계측 완료, 원본 이름 0/15 유지, bytes/MIME/order는 일치. API36 기본 모드 마지막 선택 수 검사 실패. 숫자 ID+확장자 파일명은 실제 관측과 AOSP 구현에서 확인. 실제 사용 앱 업로드 경로 아님. 이 실험은 종료.
- host-integration-qa: cooperative host helper, 사용자 opt-in과 기존 서명 검증, 미동의/불일치 기존 request 유지. debug cert로 실제 cross-UID 테스트 Android15/16 성공. production cert 실설치 경로, helper readResult 직접 검증 등은 미완료. 외부 앱 개발자 채택 필요. main 미병합.
- diagnostics v2: Windows self-test 및 ZIP 패키징 성공, 기기 실사용 미검증. 사용자가 현재 PC와 연결 불가. Wi-Fi ADB/기기 버그 보고서 대안 논의했으나 강제하지 않고 사용자 없는 연구 계속 가능하다고 합의. 실제 action 증거 미확보 상태가 재개 지점.

## 6. 향후 개발
목표는 고정, 방법은 자유. 실제 최초 요청에 영향을 미치는 공개 계약을 분리하고 신규 가치가 있는 접근을 검증. 일반 APK가 다른 앱의 호출 extra/명시적 컴포넌트를 수정할 공개 API는 현재 미확보. 호스트 앱 지원/OS OEM 수준 지원과 일반 APK를 구분. CloudMediaProvider는 이미지 소스 공급자; 선택 UI/반환 순서 제어는 확인되지 않음. DPC 기본 처리 기능은 관리기기용이며 일반 제품 해법 아님. 접근성 서비스 재도입, 보안 기능 비활성화, 강제 앱 변경을 임의 결정하지 않는다. 다른 앱 내부 정렬은 앱 협력 없이는 통제하지 못할 수 있음. 불가능한 제약을 사실대로 명시하고 대안을 사용자와 구분한다. 단순히 실패한 테스트를 다시 돌리거나 협력 앱 테스트를 범용 합격으로 표시 금지.

## 7. 참고 자료
제품의 PROJECT_GOAL_KO.md, DEVELOPMENT_STATUS_KO.md 전체는 project/ 내 원본. 실험별 추가 기록은 snapshots/ 내 동일 경로. EVIDENCE.md는 실제 확인된 CI와 실패 구분의 요약. 공식 API: https://developer.android.com/reference/android/provider/MediaStore ; https://developer.android.com/reference/androidx/activity/result/contract/ActivityResultContracts.PickMultipleVisualMedia ; https://developer.android.com/reference/android/app/admin/DevicePolicyManager ; AOSP MediaProvider PhotoPickerActivity, PickerDbFacade 및 DocumentsUI RootsFragment는 기존 개발 기록 링크 참조. 구체 API는 필요한 시점에 최신 공식 소스를 재확인.
