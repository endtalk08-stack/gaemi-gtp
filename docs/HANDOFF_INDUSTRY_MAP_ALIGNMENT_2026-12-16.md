# 업종맵 중앙 정렬·오른쪽 여백 작업 인수인계

- 작성일: 2026-12-16 (KST)
- 저장소: `endtalk08-stack/gaemi-gtp`
- 기준 브랜치: `main`
- 관련 PR: [#820](https://github.com/endtalk08-stack/gaemi-gtp/pull/820)
- 목적: 다음 작업자가 기존 업종맵 기능을 훼손하지 않고, 중앙 정렬 및 오른쪽 끝 여백 문제를 이어서 검증·마무리하도록 현재 상태와 범위를 명확히 전달한다.

## 1. 사용자가 요청한 최종 결과

업종맵 화면을 자세히 보면 지도 콘텐츠가 중앙에 정확히 맞지 않고 오른쪽에 약간의 빈 공간이 남는다.

요청은 다음과 같다.

1. 업종맵 전체가 중앙 영역에 정확히 맞도록 한다.
2. 좌우 여백이 불균형하지 않도록 한다.
3. 오른쪽 바깥쪽에 의도하지 않은 빈 공간이 남지 않게 한다.
4. 업종·종목 타일의 기존 시가총액 기반 크기와 순서는 유지한다.
5. 종목명, 등락률, 색상, 키워드, 데이터 수집/갱신 로직은 변경하지 않는다.
6. 모바일 레이아웃은 별도 문제를 확인하지 않는 한 기존 동작을 유지한다.

## 2. 관련 코드 위치

### 주요 구현
- `frontend/shell/left-market-sidebar/market-sidebar.js`
  - `renderIndustryMapFor()`: 업종맵 구성
  - `renderTreemap()`: 시가총액 기반 treemap 배치
  - `placeTreemapBox()`: 타일 위치·크기 적용
  - `TREEMAP_ASPECT`, `TREEMAP_MIN_WIDTH`, `TREEMAP_MIN_CAPS`: treemap 표시 조건 및 비율
  - `bindIndustryTreemapResize()`: 컨테이너 크기 변경 시 재렌더링

### 관련 스타일
- `frontend/shell/left-market-sidebar/market-sidebar.css`
  - `#marketIndustryMap`
  - `.industry-map-list`
  - `.industry-map-treemap`
  - `.industry-map-row`
  - `.industry-map-stocks`

### 관련 테스트
- `tests/test_sidebar_issue_sync.cjs`
- 배포 워크플로의 추가 정적 검사: `.github/workflows/gaemigtp-main-pages-news-production.yml`

## 3. PR #820에서 실제 변경된 내용

PR #820은 병합되었다.

- 병합 커밋: `64568322020ae75f42b2f946e12d7aafa67b10c1`
- PR 변경 파일 목록:
  - `frontend/shell/left-market-sidebar/market-sidebar.js`
  - `tests/test_sidebar_issue_sync.cjs`

핵심 변경은 treemap 타일의 외곽 여백 처리다. 기존에는 섹터 타일의 너비·높이에서 3px를 일괄 차감했다. 변경 후에는 오른쪽 또는 아래쪽 바깥 경계에 닿는 타일은 3px를 차감하지 않고, 내부 타일 사이의 3px 간격은 유지하도록 했다.

현재 main 코드의 관련 부분:

```js
// Keep the 3px gutters between sectors, but let the outermost
// sector touch the exact map edge (no artificial right/bottom margin).
const blockW = right - left - (right < width ? 3 : 0);
const blockH = bottom - top - (bottom < height ? 3 : 0);
```

주의: 이 변경은 외곽 타일 크기 계산을 조정한 것이다. 사용자가 말한 전체 지도 중앙 정렬까지 실제 화면에서 해결됐다고 단정하지 말 것. 브라우저에서 확인이 필요하다.

## 4. 테스트 및 배포 상태

### 확인된 사실
- PR #820: `main` 병합 완료.
- 첫 번째 GitHub Actions 실행(run ID `49726643582`): 검증 단계가 실패해 production 단계가 건너뛰어진 이력이 있다.
- 당시 실패 원인을 뉴스 테스트 문제로 추정했으나, 그 원인이 확정된 것은 아니다.
- 별도 테스트 실행 환경에서 워크플로의 Node 테스트 묶음을 재실행했을 때 160개 테스트가 모두 통과했다.
- 그 후 GitHub Actions의 실패했던 validate job 재실행을 요청했다.
- 재실행된 결과에서는 validate가 성공했고 production job이 시작된 것을 확인했다.

### 마지막으로 관찰한 배포 상태
- workflow run ID: `49726643582`
- validate: success
- preview: skipped (main push 배포이므로 정상적인 경로)
- production: 마지막 확인 시 `in_progress`
- 따라서 **운영 배포 완료 여부는 아직 확정하지 않는다.** GitHub Actions의 production job 완료 결과와 Cloudflare Pages 배포 기록을 확인해야 한다.

## 5. 다음 작업자가 반드시 할 일

1. GitHub Actions run `49726643582`의 최신 상태를 확인한다.
2. production job이 성공했는지, 실패했다면 어느 단계에서 실패했는지 확인한다.
3. 성공한 경우 Cloudflare Pages 프로젝트 `gaemigtp-main`의 production 배포가 커밋 `64568322020ae75f42b2f946e12d7aafa67b10c1`을 가리키는지 확인한다.
4. 실제 업종맵 화면을 넓은 데스크톱과 좁은 화면에서 확인한다.
5. 업종맵 바깥 경계가 중앙 컨테이너와 일치하는지, 오른쪽에 남는 여백이 있는지 확인한다.
6. 여전히 어긋나면 임의로 CSS padding을 제거하지 말고 다음을 비교한다.
   - `list.clientWidth`
   - treemap 계산에 쓰이는 `width`
   - 실제 `getBoundingClientRect().width`
   - 부모 컨테이너의 좌우 padding/border
   - `placeTreemapBox()`의 위치 계산 및 반올림
7. 원인이 확인된 뒤 최소 범위로 수정하고 회귀 테스트를 추가한다.

## 6. 변경 금지 / 범위 보호

사용자가 별도로 승인하지 않는 한 다음은 변경하지 않는다.

- 업종별·종목별 시가총액 계산 및 정렬
- 업종 구성 종목과 종목 수
- 키움/한국투자증권 시세 수집 경로
- 등락률 기준, 실시간 갱신, 종가 처리
- 타일 색상·등락률 색상 규칙
- 뉴스 키워드 및 업종맵 뉴스 연결
- 모바일 업종맵 별도 UI
- 좌·우 사이드바 및 중앙 위젯 레이아웃

특히 다른 작업(PR #818, #819)의 중앙 시장 위젯 배치 변경과 혼동하지 않는다. 이 인수인계는 **왼쪽 업종맵의 정렬/여백 문제만** 다룬다.

## 7. 완료 판정 기준

아래 조건을 모두 만족해야 완료로 보고한다.

- [ ] GitHub Actions production job 성공
- [ ] Cloudflare Pages production 배포 커밋 일치 확인
- [ ] 데스크톱에서 업종맵이 중앙 영역에 정확히 정렬됨
- [ ] 오른쪽 바깥 여백이 사라지거나 좌우가 의도한 대로 균등함
- [ ] 내부 업종 타일 사이 간격은 유지됨
- [ ] 시가총액 기반 타일 크기·순서 및 기존 데이터 표시가 유지됨
- [ ] 모바일 및 기존 업종맵 회귀 테스트 통과

## 8. 인수인계 메모

현재 main에는 PR #820 코드가 들어가 있다. 테스트 재실행에서 160개가 통과한 사실은 확인했지만, 이는 실제 운영 배포 성공이나 화면 정렬 완료를 의미하지 않는다. 다음 담당자는 배포 상태와 브라우저 렌더링을 각각 독립적으로 확인한 뒤 결과를 보고해야 한다.
