# M2 계층 파싱 엔진 구현 계획

> **실행 지침:** 작업 단위로 순서대로 구현한다. 단계는 체크박스(`- [ ]`)로 추적한다. CLAUDE.md의 "새 마일스톤은 계획 승인 후 구현" 규칙에 따라 이 계획이 승인되기 전에는 코드를 쓰지 않는다.

**목표:** 피벗 사다리를 입력받아 구간 (레벨, u, v)마다 충격파·지그재그 해석 트리 목록을 만드는 `parse(ladder, params) -> Chart`를 구현한다.

**구조:** 레벨마다 구간 길이가 짧은 것부터 채우는 DP다. 한 구간의 해석은 (a) 같은 레벨 피벗으로 나눈 충격파(5분할)와 지그재그(3분할), (b) 레그 하나짜리 구간이면 원자 레그와 한 단계 아래 레벨의 같은 끝점 구간 해석으로 이루어진다. 조합 폭발은 비율 제한, 구간당 최대 레그 수, 칸당 상한 K로 제어한다.

**기술 스택:** Python 3.11+, 표준 라이브러리, 기존 `elliott.pivots`와 `elliott.rules`. 새 의존성 없음.

**설계서:** `docs/design.md` 4, 7, 12장. 승인된 M2 설계(채팅에서 합의한 1~6절)를 이 문서의 "정한 값" 절에 옮겼다.

## 전역 제약 (CLAUDE.md에서 그대로)

- 판정은 전부 결정론적 코드다. 난수와 LLM 판정을 넣지 않는다.
- 길이와 비율은 로그 가격으로 계산한다. `tol`은 로그 수익률 단위(0.05 = 약 5%)이고 위반을 완화하는 쪽으로만 작동한다.
- 하드 룰 경계값(정확히 닿음, 길이 동률)은 통과다.
- `Pivot.provisional`과 설계의 확정(M3 `confirm.py`)을 섞지 않는다.
- 시나리오 계산 코드는 줌 상태를 참조하지 않는다. 분석 타임프레임은 파라미터로 분리한다.
- 어떤 시점의 결과든 그 시점 이후 캔들을 보지 않고 계산할 수 있어야 한다.
- 테스트 먼저(실패 확인 후 구현). 상승과 하락(`mirror`), 가격 600배 스케일 불변성을 검증한다.
- 주석과 docstring은 한국어, 식별자는 영어. 커밋 메시지는 영어 conventional 형식. 새 의존성은 사용자에게 먼저 묻는다.
- 작업이 끝났다고 말하기 전에 `pytest -q`를 실제로 실행한다.

## 이 계획에서 새로 정한 값 (승인 시 함께 승인되며, 바꾸려면 사용자 확인이 필요하다)

1. **정정: 6피벗 동시 읽기는 성립하지 않는다.** 채팅 설계의 "같은 6개 피벗이 충격파와 지그재그(B파가 3레그)로 동시에 읽힌다"는 하드 룰상 불가능하다. 충격파는 4파 끝이 1파 끝 아래로 내려가지 못하는데, 지그재그의 B파(1파 끝에서 4파 끝까지 3레그)는 3번째 레그가 B파 시작점을 넘지 못해야 하므로 두 조건이 동시에 성립할 수 없다(30만 번 무작위 탐색에서도 0건). 같은 구간이 둘 이상으로 읽히는 사례는 7레그에서 나온다: 4파가 지그재그인 충격파와, A파가 충격파인 지그재그가 함께 성립한다(`PATHS['dual']`). 둘 다 별개의 해석으로 남긴다.
2. **홀수 레그 구간만 해석한다.** 피벗이 번갈아 나오므로 한 파동은 항상 홀수 개 레그다. 짝수 레그 구간은 칸이 없다.
3. **자식 문법.** 충격파의 1·3·5파는 `leg` 또는 `impulse`, 2·4파는 `leg` 또는 `zigzag`. 지그재그의 A·C파는 `leg` 또는 `impulse`, B파는 `leg` 또는 `zigzag`.
4. **레벨 간 분해는 레그 하나짜리 구간에서만 일어난다.** 레벨 L의 칸 (u, v)가 레그 하나(v = u+1)이면, 같은 두 피벗이 레벨 L-1에서 이루는 구간의 해석 중 `leg`가 아닌 것을 그 객체 그대로 칸에 추가한다(`level`은 원래 값 유지). 여러 레그 구간은 같은 레벨 피벗으로만 나눈다.
5. **`Wave.level`의 뜻.** `leg`는 만들어진 칸의 레벨, `impulse`/`zigzag`는 자식 경계가 되는 피벗이 속한 레벨(분할을 만든 칸의 레벨)이다.
6. **자식 조합 열거.** 한 경계 조합(예: 충격파 6피벗)에서 자식 해석을 고르는 조합은 각 자식 목록을 (순위, 구조 키) 순으로 정렬한 뒤 인덱스 합이 작은 순서(합이 같으면 사전순)로 열거하고, 경계 조합마다 최대 K개에서 멈춘다. 순위 함수의 값 자체는 쓰지 않으므로 어떤 순위 함수와도 결정론적으로 동작한다.
7. **기본 순위 함수는 임시값이다.** `default_rank(w) = (int(w.truncated_fifth or w.truncated_c), w.size)`. 동률은 `w.key`로 깨뜨린다. 점수화(M4)가 대체한다.
8. **형제 비율 제한 정의.** 한 분할의 모든 자식 파동의 로그 길이를 구해 `max/min <= sibling_ratio`이면 통과한다(경계값 통과, `None`이면 제한 없음). 자식 길이는 경계 피벗만으로 정해지므로 해석을 고르기 전에 검사한다.
9. **provisional 피벗은 기본으로 제외한다.** 각 레벨에서 `provisional=True`인 피벗을 파싱 전에 뺀다(`include_provisional=True`로 포함). 진행 꼬리는 M3 몫이다.
10. **`ParseParams.k`는 필수 인자다.** 실측 전에는 기본값을 정하지 않는다. 테스트는 값을 명시한다.
11. **피벗 식별은 `(i, kind)`다.** 같은 봉의 고가와 저가 피벗이 같은 `i`를 가질 수 있으므로 레벨 간 대응과 구조 키에 `kind`를 함께 쓴다.

## 리뷰 포인트 (스펙이 침묵하지만 실사용에서 깨지기 쉬운 입력)

1. 빈 사다리, 피벗이 2개 미만인 레벨, 모든 피벗이 provisional인 레벨은 예외 없이 빈 칸 집합을 돌려준다 → Task 2.
2. 같은 봉에서 나온 고가·저가 피벗(같은 `i`, 다른 `kind`)을 레벨 간 대응이 혼동하지 않는다 → Task 5.
3. `tol`이 파싱 결과에 반영된다 (2파가 시작점을 살짝 넘는 경로가 `tol`로 통과) → Task 4.
4. `k=1`, `max_legs=1` 같은 극단 파라미터에서도 예외 없이 결정론적이다 → Task 7.
5. 해석 트리가 자기 모순이 없다: 자식은 서로 이어지고(끝점 = 다음 시작점), 부모 범위를 정확히 덮고, 자식 문법을 지킨다 → Task 8.

## 파일 구성

| 파일 | 작업 | 책임 |
|---|---|---|
| `src/elliott/rules.py` | 수정 | `ZigzagResult`, `check_zigzag` 추가 |
| `src/elliott/data.py`, `tests/test_data.py` | 수정 | `load_cached` 추가 (Task 9) |
| `src/elliott/parser.py` | 신규 | `Wave`, `ParseParams`, `CutStats`, `Chart`, `default_rank`, `enumerate_combos`, `parse` |
| `tests/helpers.py` | 수정 | `ladder`, `sig`, `chart_sig`, `PATHS` 추가 |
| `tests/test_rules.py` | 수정 | 지그재그 규칙 테스트 추가 |
| `tests/test_parser.py` | 신규 | 파서 테스트 |
| `scripts/probe_parse.py` | 신규 | 로컬 성능 측정 (사용자 컴퓨터에서 실행) |
| `docs/design.md`, `CLAUDE.md` | 수정 | 6장 표, 11장 M2 완료 기준, 12장 결정 로그, 현재 상태 갱신 |

## 합성 경로 (테스트 전반에서 공유, `tests/helpers.py`의 `PATHS`)

각 항목은 `(가격 목록, 임계값 튜플)`이고 `synth_path(prices)`(레그당 20봉)로 만든다. 마지막 가격은 직전 극값을 확정하는 되돌림이며 provisional 꼬리가 된다. 각 경로가 아래 피벗을 만드는 것을 계획 작성 시 M1 코드로 확인했다.

| 이름 | 가격 | 임계값 | 확정 피벗 수 (레벨별) |
|---|---|---|---|
| `basic` | 100, 130, 115, 175, 150, 200, 170 | (0.05,) | 6 |
| `w2zz` (2파가 지그재그) | 100, 160, 140, 150, 125, 240, 190, 260, 215 | (0.05,) | 8 |
| `nested` (3파가 하위 충격파) | 100, 160, 125, 150, 140, 185, 165, 240, 190, 270, 200 | (0.05, 0.2) | 10, 6 (레벨 1은 피벗 번호 0,1,2,7,8,9) |
| `zigzag` | 100, 140, 118, 165, 140 | (0.05,) | 4 |
| `zz_trunc` (C 절단) | 100, 140, 118, 135, 120 | (0.05,) | 4 |
| `dual` (7레그 이중 해석) | 100, 127.7, 119.3, 162.0, 143.4, 156.1, 144.9, 165.1, 150 | (0.05,) | 8 |

---

### Task 1: 지그재그 규칙

**Files:**
- Modify: `src/elliott/rules.py`
- Test: `tests/test_rules.py`

**Interfaces:**
- Consumes: `Pivot` (`pivots.py`).
- Produces:
  ```python
  @dataclass(frozen=True)
  class ZigzagResult:
      ok: bool
      violated: tuple[str, ...]   # 'alternation', 'waveB_retrace' 중 이 순서의 부분집합
      truncated_c: bool

  def check_zigzag(p: Sequence[Pivot], tol: float = 0.0) -> ZigzagResult
  ```
  `p`는 연속한 4피벗(A 시작, A 끝, B 끝, C 끝). `p[0].kind == 'L'`이면 상승 지그재그(A 상승, B 하락, C 상승), `'H'`이면 하락. 4개가 아니면 `ValueError`.

- [ ] **Step 1: 실패하는 테스트를 `tests/test_rules.py`에 추가**

```python
ZZ_CASES = [
    ([100, 140, 118, 165], (), False),
    ([100, 140, 100, 165], (), False),                          # B가 정확히 A 시작점
    ([100, 140, 95, 165], ('waveB_retrace',), False),
    ([100, 140, 118, 135], (), True),                           # C가 A 끝에 못 미침
    ([100, 140, 118, 140], (), False),                          # C가 A 끝에 정확히 닿음
]

@pytest.mark.parametrize('prices,violated,truncated', ZZ_CASES)
def test_zigzag_up_and_mirrored_down_give_same_result(prices, violated, truncated):
    for r in (check_zigzag(seq(prices, 'L')), check_zigzag(seq(mirror(prices), 'H'))):
        assert r.violated == violated and r.truncated_c == truncated
        assert r.ok == (violated == ())

def test_zigzag_tolerance_forgives_small_waveB_breach():
    prices = [100, 140, 99.5, 165]
    assert check_zigzag(seq(prices)).violated == ('waveB_retrace',)
    assert check_zigzag(seq(prices), tol=0.01).ok

def test_zigzag_non_alternating_or_wrong_direction_fails_alternation():
    same_kind = [pv(k, p, 'L') for k, p in enumerate([100, 140, 118, 165])]
    assert check_zigzag(same_kind).violated == ('alternation',)
    assert check_zigzag(seq([100, 90, 95, 120])).violated == ('alternation',)

def test_zigzag_requires_four_pivots():
    with pytest.raises(ValueError):
        check_zigzag(seq([100, 140, 118]))
```
임포트 줄에 `check_zigzag`를 추가한다.

- [ ] **Step 2: 실패 확인** — `pytest tests/test_rules.py -q` → `ImportError` (`check_zigzag` 없음).
- [ ] **Step 3: `check_impulse`와 같은 방식으로 구현.** 교대와 레그 방향 검사는 `check_impulse`의 `legs_ok` 식을 4피벗에 맞춰 쓰고, 교대 위반이면 `('alternation',)`로 즉시 반환한다. B 위반은 `s*(lp[2]-lp[0]) < -tol`, 절단은 `s*(lp[3]-lp[1]) < 0`이다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_rules.py -q` → 기존 11개와 새 테스트가 모두 통과.
- [ ] **Step 5: 커밋** — `git add src/elliott/rules.py tests/test_rules.py && git commit -m "feat: add zigzag rule check"`

---

### Task 2: 파서 뼈대와 레벨 0 레그 칸

**Files:**
- Create: `src/elliott/parser.py`, `tests/test_parser.py`
- Modify: `tests/helpers.py`

**Interfaces:**
- Consumes: `Pivot`, `build_ladder`, `synth_path`.
- Produces (`parser.py`):
  ```python
  RankFn = Callable[['Wave'], tuple]          # 작을수록 먼저 남는다

  @dataclass(frozen=True)
  class Wave:
      level: int
      pattern: str                            # 'leg' | 'impulse' | 'zigzag'
      start: Pivot
      end: Pivot
      children: tuple['Wave', ...] = ()
      truncated_fifth: bool = False
      truncated_c: bool = False
      size: int = ...                         # 자신 포함 노드 수 (생성 시 계산, compare=False)
      key: tuple = ...                        # (pattern, (start.i,start.kind), (end.i,end.kind), 자식 key들) (생성 시 계산, compare=False)

  def default_rank(w: Wave) -> tuple          # 결정 7

  @dataclass(frozen=True)
  class ParseParams:
      k: int
      sibling_ratio: float | None = None
      max_legs: int | None = None
      tol: float = 0.0
      allow_same_level_groups: bool = True
      include_provisional: bool = False
      rank: RankFn = default_rank

  @dataclass(frozen=True)
  class CutStats:
      ratio_rejected: int = 0     # 비율 제한으로 버려진 경계 조합 수
      legs_skipped: int = 0       # max_legs 초과로 건너뛴 구간 (u, v)의 수
      beam_dropped: int = 0       # K 초과로 버려진 해석 수 (경계 조합별 열거 상한으로 못 만든 조합은 세지 않는다)

  @dataclass(frozen=True)
  class Chart:
      ladder: tuple[tuple[Pivot, ...], ...]               # 파싱에 실제로 쓴 피벗 (provisional 제외 후)
      params: ParseParams
      cells: dict[tuple[int, int, int], tuple[Wave, ...]] # (level, u, v) → 해석, 비면 키 없음
      cuts: dict[int, CutStats]                           # 레벨별
      def interpretations(self, level: int, u: int, v: int) -> tuple[Wave, ...]   # 없으면 ()
      def all_waves(self) -> Iterator[Wave]               # 셀 키 오름차순, 셀 안 순서대로, 자식은 따라가지 않음

  def parse(ladder: Sequence[Sequence[Pivot]], params: ParseParams) -> Chart
  ```
  `ParseParams`는 `k >= 1`, `sibling_ratio is None or sibling_ratio >= 1`, `max_legs is None or max_legs >= 1`, `tol >= 0`이고 유한이어야 하며 아니면 `ValueError`.
- Produces (`tests/helpers.py`):
  ```python
  PATHS: dict[str, tuple[list[float], tuple[float, ...]]]   # 위 표
  def ladder(prices, thresholds) -> list[list[Pivot]]       # build_ladder(synth_path(prices), thresholds)
  def sig(w: Wave) -> tuple      # (pattern, level, start.i, end.i, truncated_fifth, truncated_c, 자식 sig들) — kind 제외
  def chart_sig(chart: Chart) -> dict   # {(level,u,v): tuple(sig(w) ...)}
  ```

- [ ] **Step 1: 실패하는 테스트** (`tests/test_parser.py`)

```python
import pytest
from helpers import PATHS, ladder, pv
from elliott.parser import ParseParams, parse

P = ParseParams(k=10)

def test_level0_single_leg_cells_are_legs():
    lad = ladder(*PATHS['basic'])
    chart = parse(lad, P)
    assert len(chart.ladder[0]) == 6                        # provisional 꼬리 제외
    for u in range(5):
        (w,) = chart.interpretations(0, u, u + 1)
        assert (w.pattern, w.level, w.children) == ('leg', 0, ())
        assert (w.start, w.end) == (chart.ladder[0][u], chart.ladder[0][u + 1])
    assert chart.interpretations(0, 0, 2) == ()             # 짝수 레그 구간은 칸이 없다

def test_include_provisional_keeps_the_tail():
    chart = parse(ladder(*PATHS['basic']), ParseParams(k=10, include_provisional=True))
    assert len(chart.ladder[0]) == 7

@pytest.mark.parametrize('lad', [
    [], [[]], [[pv(0, 100, 'L')]],
    [[pv(0, 100, 'L'), pv(10, 130, 'H', provisional=True)]],
    [[pv(0, 100, 'L', provisional=True), pv(10, 130, 'H', provisional=True)]],
])
def test_empty_or_tiny_ladders_give_empty_charts_without_error(lad):
    chart = parse(lad, P)
    assert list(chart.all_waves()) == []

@pytest.mark.parametrize('kw', [dict(k=0), dict(k=10, sibling_ratio=0.5), dict(k=10, max_legs=0),
                                dict(k=10, tol=-0.1), dict(k=10, tol=float('nan'))])
def test_params_are_validated(kw):
    with pytest.raises(ValueError):
        ParseParams(**kw)
```
위 목록은 칸이 하나도 안 생기는 입력만 모았다. 정상 피벗 2개면 레그 칸 하나가 생기므로 여기에 넣지 않는다.

- [ ] **Step 2: 실패 확인** — `pytest tests/test_parser.py -q` → `ModuleNotFoundError: elliott.parser`.
- [ ] **Step 3: 구현.** `Wave`의 `size`와 `key`는 `__post_init__`에서 `object.__setattr__`로 채운다. `parse`는 (1) 레벨마다 provisional 제외, (2) 레벨 L의 피벗 → 위치 사전 `{(i, kind): index}`를 만들고, (3) 레벨 0부터 구간 길이 `m = 1, 3, 5, ...`(≤ 피벗 수-1, ≤ `max_legs`) 순서로 칸을 채우는 틀을 갖춘다. 이 작업에서는 `m == 1`의 원자 레그 칸과 정렬·K 절단(`sorted(key=(rank(w), w.key))[:k]`)만 구현하고 나머지는 이후 작업이 채운다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_parser.py -q` → 모두 통과.
- [ ] **Step 5: 커밋** — `git add src/elliott/parser.py tests/test_parser.py tests/helpers.py && git commit -m "feat: add parser skeleton with level-0 leg cells"`

---

### Task 3: 같은 레벨 지그재그 분할

**Files:** Modify `src/elliott/parser.py`, `tests/test_parser.py`

**Interfaces:**
- Consumes: Task 1 `check_zigzag`, Task 2 `Wave`/`parse`.
- Produces: `parse`가 `m >= 3` 칸에 `pattern == 'zigzag'` 해석을 만든다. 경계 `(u, a, b, v)`는 세 구간 `(u,a) (a,b) (b,v)`의 레그 수가 모두 홀수여야 하고, `allow_same_level_groups=False`이면 모두 1이어야 한다. 자식 문법은 결정 3. 해석의 `children`은 A, B, C 순서의 `Wave` 3개, `truncated_c`는 `check_zigzag` 결과. `level`은 칸의 레벨.

- [ ] **Step 1: 실패하는 테스트**

```python
def test_zigzag_is_parsed_with_three_leg_children():
    chart = parse(ladder(*PATHS['zigzag']), P)
    (w,) = chart.interpretations(0, 0, 3)
    assert w.pattern == 'zigzag' and w.level == 0 and not w.truncated_c
    assert [c.pattern for c in w.children] == ['leg'] * 3

def test_truncated_c_is_flagged_but_kept():
    (w,) = parse(ladder(*PATHS['zz_trunc']), P).interpretations(0, 0, 3)
    assert w.pattern == 'zigzag' and w.truncated_c

def test_waveB_beyond_A_start_gives_no_zigzag():
    prices = [100, 140, 95, 165, 140]                       # B가 A 시작점 아래로
    assert parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 3) == ()

def test_a_single_leg_is_never_read_as_zigzag_or_impulse():
    chart = parse(ladder(*PATHS['zigzag']), P)
    assert [w.pattern for w in chart.interpretations(0, 0, 1)] == ['leg']
```

- [ ] **Step 2: 실패 확인** — `pytest tests/test_parser.py -q -k zigzag` → 첫 두 테스트가 `ValueError: not enough values to unpack`.
- [ ] **Step 3: 구현.** 경계 조합 → 규칙 검사(`check_zigzag`, `tol`) → 자식 칸(`cells[(L, ·, ·)]`)에서 허용 패턴만 걸러 비어 있지 않은지 확인 → 후보 `Wave` 생성(이 작업에서는 자식 조합을 단순히 첫 해석끼리만 묶어도 되며 Task 7에서 `enumerate_combos`로 교체한다). 후보는 칸 단위로 모아 정렬·K 절단한다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_parser.py -q`.
- [ ] **Step 5: 커밋** — `git commit -am "feat: parse zigzag spans at the same level"`

---

### Task 4: 같은 레벨 충격파 분할

**Files:** Modify `src/elliott/parser.py`, `tests/test_parser.py`

**Interfaces:**
- Consumes: M1 `check_impulse`, Task 3의 분할 틀.
- Produces: `m >= 5` 칸에 `pattern == 'impulse'` 해석. 경계 `(u,a,b,c,d,v)`의 다섯 구간 레그 수가 모두 홀수(`allow_same_level_groups=False`이면 모두 1). `children`은 1~5파 순서. `truncated_fifth`는 `check_impulse` 결과.

- [ ] **Step 1: 실패하는 테스트**

```python
from elliott.synth import mirror

def test_basic_impulse_is_parsed_exactly_once():
    (w,) = parse(ladder(*PATHS['basic']), P).interpretations(0, 0, 5)
    assert w.pattern == 'impulse' and (w.start.i, w.end.i, w.level) == (0, 100, 0)
    assert [c.pattern for c in w.children] == ['leg'] * 5 and not w.truncated_fifth

def test_impulse_with_zigzag_wave2_at_the_same_level():
    ws = parse(ladder(*PATHS['w2zz']), P).interpretations(0, 0, 7)
    imp = [w for w in ws if w.pattern == 'impulse']
    assert len(imp) == 1
    assert [c.pattern for c in imp[0].children] == ['leg', 'zigzag', 'leg', 'leg', 'leg']

def test_rule_breaking_paths_give_no_impulse():
    for prices in ([100, 130, 95, 175, 150, 200, 170], [100, 140, 120, 150, 142, 200, 170],
                   [100, 130, 115, 175, 125, 200, 170]):
        ws = parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 5)
        assert all(w.pattern != 'impulse' for w in ws)

def test_truncated_fifth_is_flagged():
    prices = [100, 130, 115, 175, 150, 170, 140]            # 5파가 3파 끝에 못 미침
    (w,) = [w for w in parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 5) if w.pattern == 'impulse']
    assert w.truncated_fifth

def test_tol_is_applied_to_hard_rules():
    prices = [100, 130, 99.5, 175, 150, 200, 170]           # 2파가 시작점을 약간 넘음
    assert not any(w.pattern == 'impulse' for w in parse(ladder(prices, (0.05,)), P).interpretations(0, 0, 5))
    chart = parse(ladder(prices, (0.05,)), ParseParams(k=10, tol=0.01))
    assert any(w.pattern == 'impulse' for w in chart.interpretations(0, 0, 5))

@pytest.mark.parametrize('f', [mirror, lambda p: [x * 600 for x in p]])
def test_basic_impulse_is_mirror_and_scale_invariant(f):
    prices, thr = PATHS['basic']
    (w,) = parse(ladder(f(prices), thr), P).interpretations(0, 0, 5)
    assert w.pattern == 'impulse' and [c.pattern for c in w.children] == ['leg'] * 5
```
`test_tol...`의 첫 단언은 5레그 칸에 지그재그만 있어도 통과해야 하므로 `pattern != 'impulse'`로 쓴다.

- [ ] **Step 2: 실패 확인** — `pytest tests/test_parser.py -q -k "impulse or tol"`.
- [ ] **Step 3: 구현.** Task 3의 분할 틀을 5분할로 일반화한다. 경계 조합 열거는 파리티 제약(각 구간 홀수)으로 후보를 줄이고 `max_legs`가 있으면 구간 길이도 그 안에서만 본다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_parser.py -q`.
- [ ] **Step 5: 커밋** — `git commit -am "feat: parse impulse spans at the same level"`

---

### Task 5: 레벨 간 분해 (중첩)

**Files:** Modify `src/elliott/parser.py`, `tests/test_parser.py`

**Interfaces:**
- Consumes: Task 2의 `{(i, kind): index}` 위치 사전.
- Produces: 레벨 L ≥ 1의 레그 하나 칸 `(L, u, u+1)`에, 레벨 L-1에서 같은 두 피벗 `(i, kind)`가 이루는 칸의 해석 중 `pattern != 'leg'`인 것을 그대로(같은 객체) 추가한다. 레벨 L-1에 두 피벗 중 하나라도 없으면(제외된 provisional 등) 분해는 없다.

- [ ] **Step 1: 실패하는 테스트**

```python
def test_coarse_leg_decomposes_into_a_finer_impulse():
    chart = parse(ladder(*PATHS['nested']), ParseParams(k=50))
    assert [p.i // 20 for p in chart.ladder[1]] == [0, 1, 2, 7, 8, 9]
    ws = chart.interpretations(1, 2, 3)                    # 125 -> 240
    assert sorted(w.pattern for w in ws) == ['impulse', 'leg']
    assert {w.level for w in ws if w.pattern == 'impulse'} == {0}

def test_two_level_nested_impulse_wave3_is_a_lower_level_impulse():
    chart = parse(ladder(*PATHS['nested']), ParseParams(k=50))
    nested = [w for w in chart.interpretations(1, 0, 5)
              if w.pattern == 'impulse' and w.children[2].pattern == 'impulse']
    assert len(nested) == 1
    w = nested[0]
    assert w.level == 1 and w.children[2].level == 0
    assert [c.pattern for c in w.children[2].children] == ['leg'] * 5
    assert w.children[2].start.price == pytest.approx(125) and w.children[2].end.price == pytest.approx(240)

def test_decomposition_never_adds_duplicate_legs():
    chart = parse(ladder(*PATHS['nested']), ParseParams(k=50))
    assert [w.pattern for w in chart.interpretations(1, 0, 1)] == ['leg']

def test_pivots_sharing_a_bar_index_are_matched_by_kind():
    # 같은 봉(i=10)의 고가 130과 저가 115가 모두 피벗이다. 레벨 1은 H(i=10)에서 시작한다.
    fine = [pv(0, 100, 'L'), pv(10, 130, 'H'), pv(10, 115, 'L'), pv(20, 125, 'H'), pv(30, 105, 'L'), pv(40, 140, 'H')]
    chart = parse([fine, [fine[1], fine[4]]], P)
    ws = chart.interpretations(1, 0, 1)                    # 130(H, i=10) -> 105(L, i=30)
    assert sorted(w.pattern for w in ws) == ['leg', 'zigzag']
    zz = next(w for w in ws if w.pattern == 'zigzag')
    assert zz.start is fine[1] and zz.children[0].end is fine[2]   # i만으로 찾았다면 L(i=10)과 혼동된다
```
`kind`를 무시하고 `i`로만 위치를 찾으면 시작 피벗이 `fine[2]`로 잘못 잡혀 지그재그가 만들어지지 않으므로 이 테스트가 실패한다.

- [ ] **Step 2: 실패 확인** — `pytest tests/test_parser.py -q -k "coarse or nested or sharing or decomposition"`.
- [ ] **Step 3: 구현.** 레벨 L-1의 칸 구성이 끝난 뒤 레벨 L을 채우므로 조회만 하면 된다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_parser.py -q`.
- [ ] **Step 5: 커밋** — `git commit -am "feat: decompose coarse legs through lower-level interpretations"`

---

### Task 6: 가지치기 제한 (비율, 구간당 최대 레그, 묶음 허용)

**Files:** Modify `src/elliott/parser.py`, `tests/test_parser.py`

**Interfaces:**
- Consumes: `ParseParams.sibling_ratio`, `.max_legs`, `.allow_same_level_groups`; `CutStats`.
- Produces: 결정 8의 비율 검사(경계 조합 단계, 규칙 검사보다 먼저), `max_legs` 초과 구간 건너뛰기, 두 카운터를 `Chart.cuts[level]`에 기록.

- [ ] **Step 1: 실패하는 테스트**

```python
def test_sibling_ratio_rejects_disproportionate_impulses():
    lad = ladder(*PATHS['basic'])              # 자식 로그 길이의 max/min ≈ 3.42
    assert any(w.pattern == 'impulse' for w in parse(lad, ParseParams(k=10, sibling_ratio=4.0)).interpretations(0, 0, 5))
    chart = parse(lad, ParseParams(k=10, sibling_ratio=3.0))
    assert not any(w.pattern == 'impulse' for w in chart.interpretations(0, 0, 5))
    assert chart.cuts[0].ratio_rejected >= 1

def test_max_legs_skips_long_spans():
    lad = ladder(*PATHS['w2zz'])
    chart = parse(lad, ParseParams(k=10, max_legs=3))
    assert chart.interpretations(0, 0, 7) == () and chart.interpretations(0, 1, 4) != ()
    assert chart.cuts[0].legs_skipped >= 1

def test_groups_off_requires_single_leg_children():
    lad = ladder(*PATHS['w2zz'])
    chart = parse(lad, ParseParams(k=10, allow_same_level_groups=False))
    assert chart.interpretations(0, 0, 7) == ()           # 2파가 3레그 묶음이라 불가
    assert [w.pattern for w in chart.interpretations(0, 1, 4)] == ['zigzag']   # 3레그 지그재그 자체는 가능
    assert [w.pattern for w in parse(ladder(*PATHS['basic']), ParseParams(k=10, allow_same_level_groups=False)).interpretations(0, 0, 5)] == ['impulse']
```

- [ ] **Step 2: 실패 확인** — 비율과 `max_legs` 테스트가 실패한다(제한이 아직 없음).
- [ ] **Step 3: 구현.** 카운터는 레벨별 가변 사전으로 모았다가 `CutStats`로 굳힌다. `legs_skipped`는 해당 레벨에서 `max_legs`보다 긴 홀수 구간 (u, v)의 총수다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_parser.py -q`.
- [ ] **Step 5: 커밋** — `git commit -am "feat: add sibling ratio, max legs and group toggle to the parser"`

---

### Task 7: 빔과 자식 조합 열거, 순위 함수 주입

**Files:** Modify `src/elliott/parser.py`, `tests/test_parser.py`

**Interfaces:**
- Produces: `enumerate_combos(sizes: Sequence[int], limit: int) -> list[tuple[int, ...]]` — 각 자식 목록의 길이 `sizes`에 대해 인덱스 튜플을 (인덱스 합, 사전순)으로 최대 `limit`개 돌려준다. `parse`는 경계 조합마다 이 열거로 자식 해석을 고르고 칸마다 `params.rank` 순위 정렬 후 상위 K개를 남긴다. `CutStats.beam_dropped`에 버려진 해석 수를 센다.

- [ ] **Step 1: 실패하는 테스트**

```python
from elliott.parser import enumerate_combos

def test_enumerate_combos_orders_by_index_sum_then_lexicographic():
    assert enumerate_combos((2, 3), 4) == [(0, 0), (0, 1), (1, 0), (0, 2)]
    assert len(enumerate_combos((2, 3), 99)) == 6
    assert enumerate_combos((), 5) == [()]

def test_k1_keeps_the_best_ranked_interpretation_and_counts_the_cut():
    chart = parse(ladder(*PATHS['dual']), ParseParams(k=1))
    (w,) = chart.interpretations(0, 0, 7)
    assert w.pattern == 'impulse'                          # 순위 동률, key로 'impulse' < 'zigzag'
    assert chart.cuts[0].beam_dropped >= 1

def test_injected_rank_changes_which_interpretation_survives():
    lad = ladder(*PATHS['nested'])
    simple = parse(lad, ParseParams(k=1)).interpretations(1, 0, 5)[0]
    rich = parse(lad, ParseParams(k=1, rank=lambda w: (-w.size,))).interpretations(1, 0, 5)[0]
    assert simple.children[2].pattern == 'leg' and rich.children[2].pattern == 'impulse'

def test_k2_keeps_both_wave3_readings_in_the_nested_cell():
    ws = parse(ladder(*PATHS['nested']), ParseParams(k=2)).interpretations(1, 0, 5)
    assert sorted(w.children[2].pattern for w in ws) == ['impulse', 'leg']

def test_extreme_params_do_not_raise_and_are_deterministic():
    lad = ladder(*PATHS['nested'])
    for p in (ParseParams(k=1, max_legs=1), ParseParams(k=1), ParseParams(k=1, sibling_ratio=1.0)):
        assert parse(lad, p).cells == parse(lad, p).cells
```
마지막 케이스의 `dual`에서 두 해석의 크기가 모두 9로 같음을 계획 작성 시 확인했다(충격파 읽기: 1+1+1+1+4+1, 지그재그 읽기: 1+6+1+1).

- [ ] **Step 2: 실패 확인** — `ImportError: enumerate_combos`.
- [ ] **Step 3: 구현.** 각 자식 목록은 이미 (순위, key) 순으로 정렬돼 있다. 인덱스 합 층마다 후보를 만들고 합당 사전순으로 정렬해 한도까지 자른다. Task 3·4의 임시 "첫 해석끼리 묶기"를 이 열거로 교체한다.
- [ ] **Step 4: 통과 확인** — `pytest tests/test_parser.py -q`.
- [ ] **Step 5: 커밋** — `git commit -am "feat: add beam pruning with deterministic combination enumeration"`

---

### Task 8: 이중 해석, 불변성, 정합성 전수 검사

**Files:** Modify `tests/test_parser.py`, (필요 시) `src/elliott/parser.py`

**Interfaces:** 이 작업은 새 공개 이름을 만들지 않는다. 앞선 작업의 결과를 통합 검증하며, 실패하면 원인 작업의 코드를 고친다(버그는 재현하는 테스트를 먼저 추가).

- [ ] **Step 1: 테스트 추가**

```python
import numpy as np
from helpers import bars, chart_sig
from elliott.pivots import build_ladder

BIG = ParseParams(k=50)

def test_same_span_keeps_both_impulse_and_zigzag_readings():
    ws = parse(ladder(*PATHS['dual']), BIG).interpretations(0, 0, 7)
    assert sorted(w.pattern for w in ws) == ['impulse', 'zigzag']
    imp = next(w for w in ws if w.pattern == 'impulse')
    zz = next(w for w in ws if w.pattern == 'zigzag')
    assert [c.pattern for c in imp.children] == ['leg', 'leg', 'leg', 'zigzag', 'leg'] and imp.children[3].truncated_c
    assert [c.pattern for c in zz.children] == ['impulse', 'leg', 'leg'] and zz.children[0].truncated_fifth

@pytest.mark.parametrize('name', list(PATHS))
def test_mirror_and_600x_scale_give_identical_structure(name):
    prices, thr = PATHS[name]
    base = chart_sig(parse(ladder(prices, thr), BIG))
    assert base                                            # 비어 있으면 검증이 비는 것
    assert chart_sig(parse(ladder(mirror(prices), thr), BIG)) == base
    assert chart_sig(parse(ladder([x * 600 for x in prices], thr), BIG)) == base

@pytest.mark.parametrize('name', list(PATHS))
def test_parse_is_deterministic_and_has_no_duplicate_interpretations(name):
    lad = ladder(*PATHS[name])
    a, b = parse(lad, BIG), parse(lad, BIG)
    assert a.cells == b.cells and list(a.all_waves()) == list(b.all_waves())
    for ws in a.cells.values():
        assert len({w.key for w in ws}) == len(ws)

def _check_tree(w, tol=0.0):
    """트리 정합성과 하드 룰을 Wave 객체만으로 독립 재검사한다."""
    assert w.size == 1 + sum(c.size for c in w.children)
    if w.pattern == 'leg':
        assert w.children == ()
        return
    assert w.children[0].start == w.start and w.children[-1].end == w.end
    for a, b in zip(w.children, w.children[1:]):
        assert a.end == b.start
    s = 1 if w.start.kind == 'L' else -1
    lp = [w.start.log_price] + [c.end.log_price for c in w.children]
    if w.pattern == 'impulse':
        assert len(w.children) == 5
        assert all(c.pattern in ('leg', 'impulse') for c in w.children[0::2])
        assert all(c.pattern in ('leg', 'zigzag') for c in w.children[1::2])
        l1, l3, l5 = abs(lp[1] - lp[0]), abs(lp[3] - lp[2]), abs(lp[5] - lp[4])
        assert s * (lp[2] - lp[0]) >= -tol and l3 + tol >= min(l1, l5) and s * (lp[4] - lp[1]) >= -tol
        assert w.truncated_fifth == (s * (lp[5] - lp[3]) < 0)
    else:
        assert len(w.children) == 3
        assert all(c.pattern in ('leg', 'impulse') for c in (w.children[0], w.children[2]))
        assert w.children[1].pattern in ('leg', 'zigzag')
        assert s * (lp[2] - lp[0]) >= -tol
        assert w.truncated_c == (s * (lp[3] - lp[1]) < 0)
    for c in w.children:
        _check_tree(c, tol)

def test_random_walk_trees_are_consistent_and_obey_hard_rules():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(11).normal(0, 0.01, 4000)))
    chart = parse(build_ladder(bars(close), (0.02, 0.04, 0.08)), ParseParams(k=5, max_legs=9))
    n = 0
    for w in chart.all_waves():
        _check_tree(w)
        n += w.pattern != 'leg'
    assert n > 0                                           # 0이면 길이나 seed를 늘려 검증이 비지 않게 한다

def test_no_future_leak_prefix_of_data_gives_prefix_of_chart():
    close = 100 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, 3000)))
    thr, p = (0.02, 0.05), ParseParams(k=5, max_legs=9)
    full = parse(build_ladder(bars(close), thr), p)
    part = parse(build_ladder(bars(close[:2000]), thr), p)
    assert part.cells
    for key, ws in part.cells.items():
        assert full.cells[key] == ws
```

- [ ] **Step 2: 실행해 결과 확인** — `pytest tests/test_parser.py -q`. 통과하면 다음으로 간다. 실패하면 원인 작업의 코드를 고치되 먼저 그 실패를 재현하는 가장 작은 테스트를 추가한다. `test_no_future_leak...`가 실패하면 파서가 아니라 `pivots.py`의 인과성(접두 일치)을 먼저 의심하고 `pivots` 테스트로 재현한다.
- [ ] **Step 3: 전체 검증** — `pytest -q` → 기존 35개에 이 마일스톤 테스트를 더한 전체가 통과. 개수를 기록한다.
- [ ] **Step 4: 커밋** — `git commit -am "test: verify parser invariance, consistency, hard rules and no look-ahead"`

---

### Task 9: 로컬 성능 측정 스크립트

**Files:** Create `scripts/probe_parse.py`

**Interfaces:**
- Consumes: `elliott.data` (`clean`, 캐시 읽기), `build_ladder`, `parse`, `ParseParams`.
- Produces: `main(argv=None) -> None` — 인자 `--k`, `--ratio`, `--max-legs`, `--thresholds`(쉼표 구분 로그 수익률), `--cache`(기본 `data_cache`), `--synthetic N`(캐시 대신 길이 N의 무작위 보행 사용). 출력: 레벨별 피벗 수, 칸 수, 해석 수, `CutStats` 세 값, 레벨별·전체 경과 초.

- [ ] **Step 1: `load_cached`를 먼저 테스트로 만든다.** I/O는 `data.py`에만 둔다는 규약에 따라 캐시 읽기를 `data.py`에 `load_cached(timeframe: str = ANALYSIS_TIMEFRAME, symbol: str = SYMBOL, cache_dir: Path = Path('data_cache')) -> pd.DataFrame`로 추가한다(`fetch_ohlcv_all`이 쓰는 캐시 파일명과 같은 규칙, 파일이 없으면 `FileNotFoundError`). 테스트는 `test_data.py`에 `fetch_ohlcv_all`로 캐시를 만든 뒤 `load_cached`가 같은 프레임을 돌려주는지, 없는 캐시에서 예외가 나는지 두 가지다. 그 다음 스크립트를 쓴다.
- [ ] **Step 2: 합성 데이터로 동작 확인** — `python scripts/probe_parse.py --synthetic 20000 --k 5 --max-legs 9`가 오류 없이 레벨별 표를 출력한다.
- [ ] **Step 3: 사용자 로컬 실행 안내** — 사용자가 `python scripts/probe_bitstamp.py`(캐시 생성)와 `python scripts/probe_parse.py --k ... `의 출력을 붙여 준다. 이 스크립트는 네트워크 없이 캐시만 읽는다.
- [ ] **Step 4: 커밋** — `git add scripts/probe_parse.py && git commit -m "chore: add local parse timing probe"`

---

### Task 10: 실측 후 값 확정과 문서 갱신 (사용자 실측 결과가 필요하다)

**Files:** Modify `docs/design.md`, `CLAUDE.md`, (확정값에 따라) `src/elliott/pivots.py`, `src/elliott/parser.py`

이 작업은 사용자가 `probe_bitstamp.py`와 `probe_parse.py`의 출력을 가져온 뒤에 한다. 그 전에는 코드 변경 없이 문서 부분(Step 2)만 먼저 해도 된다.

- [ ] **Step 1: 값 확정(실측 필요).** 실측으로 `DEFAULT_THRESHOLDS`, K, `sibling_ratio`, `max_legs`를 정하고 `DEFAULT_PARSE_PARAMS`를 `parser.py`에 추가한다. 값은 실데이터가 맞았는지가 아니라 "15분봉 전체를 10분 안에 처리하고 해석 수가 읽을 수 있는 규모인가"로만 정한다(CLAUDE.md: 실데이터로 규칙을 튜닝하지 않는다). 바뀐 값은 `docs/design.md` 12장에 결정으로 기록한다.
- [ ] **Step 2: 문서 갱신.**
  - `docs/design.md` 6장 표: `parser.py`를 `[M2 완료]`로, 11장 M2 완료 기준을 "합성 패턴을 정확히 찾고, 무작위 데이터에서 하드 룰 위반 해석 0건, 15분봉 전체 역사를 사용자 컴퓨터에서 10분 이내 처리"로 바꾸고 상태를 갱신한다.
  - 12장 결정 로그에 이 계획의 "새로 정한 값" 1~11을 옮긴다(1번 정정 포함).
  - `CLAUDE.md`: 구조 절에 `parser`를 M2 완료로, 현재 상태와 테스트 개수를 갱신한다.
- [ ] **Step 3: 최종 검증** — `pytest -q`를 실행해 통과 개수를 확인하고, `probe_parse.py` 실측 수치(시간, 해석 수, `CutStats`)를 사용자에게 보고한다.
- [ ] **Step 4: 커밋** — `git commit -am "docs: record M2 decisions and mark parser complete"`

---

## 자체 검토 결과

- **설계 대응:** DP 구조(Task 2~5), 가지치기(6~7), 규칙(1, 3, 4), 인터페이스(2), 검증 목록(8~9), 실측 후 값(10)이 모두 작업으로 대응된다.
- **합의와 달라진 점은 결정 1(6피벗 동시 읽기 불가, 7레그로 정정) 하나다.** 나머지 결정 2~11은 합의된 설계를 작업으로 옮기며 구현 수준에서 정한 값이다.
- **알려진 위험:** 코드의 첫 구현은 레벨 L 칸마다 경계 조합을 순회하므로 `max_legs` 없이는 느릴 수 있다. Task 9에서 측정하고, 느리면 `Wave.key` 계산과 경계 조합 열거를 먼저 최적화한다.
