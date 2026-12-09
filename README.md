# 나의 생명의삶 QT — 자동 동기화 개인 웹앱

매일 한국시간 오전 6시경 GitHub Actions가 두란노 생명의삶 오늘의 본문(개역개정)을 가져오고, Gemini API로 묵상 가이드(배경·핵심 어구·관련 성구·묵상·질문·기도)를 생성해 `data/qt_data.json`에 저장한 뒤 GitHub Pages 웹앱에 자동 반영하는 개인용 QT 프로젝트입니다.

## 설치 및 배포 방법 (5분 완성)

1. **GitHub 저장소 생성 및 업로드**
   - GitHub에서 새 저장소(예: `my-qt-app`)를 만들고, 이 폴더의 모든 파일(`index.html`, `scripts/`, `data/`, `.github/`, `requirements.txt`)을 업로드(push)합니다.

2. **Gemini API 키 등록 (무료 티어 사용 가능)**
   - [Google AI Studio](https://aistudio.google.com/)에서 Gemini API 키를 발급받습니다.
   - GitHub 저장소의 **Settings → Secrets and variables → Actions → New repository secret**으로 이동해 다음 이름으로 저장합니다.
     - Name: `GEMINI_API_KEY`
     - Secret: 발급받은 API 키

3. **GitHub Pages 활성화**
   - 저장소의 **Settings → Pages**로 이동합니다.
   - **Build and deployment → Source**에서 `Deploy from a branch`를 선택하고, Branch를 `main` / `/ (root)`로 지정한 뒤 **Save**를 누릅니다.
   - 잠시 후 발급되는 `https://<내아이디>.github.io/my-qt-app/` 주소로 접속해 스마트폰 홈 화면에 추가하면 앱처럼 사용할 수 있습니다.

4. **첫 수동 실행 테스트**
   - 저장소의 **Actions** 탭 → **Daily Living Life QT Sync** → **Run workflow**를 누르면 즉시 오늘자 본문과 묵상 가이드가 `data/qt_data.json`에 생성됩니다.
   - 이후에는 매일 새벽 자동으로 실행됩니다.

## 주의사항
- 개인 묵상용 프로젝트로 설계되었습니다. 개역개정 성경 본문의 저작권은 대한성서공회에, 생명의삶 콘텐츠 저작권은 두란노에 있으므로, 외부 공개 배포 시 저작권 정책을 확인해 주세요.
- 내 묵상 노트는 브라우저 `localStorage`에 저장되며, **묵상 기록** 탭의 백업 내보내기/복원 기능으로 JSON 파일로 보관할 수 있습니다.
