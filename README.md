# 한국어 일상 대화의 간접 거절

이 연구는 한국어 일상 대화에서 이유 설명, 대안 제시, 응답 연기가 어떤 문맥에서 간접 거절로 해석되는지 살펴본다. 모델 판정은 연구자의 담화 분석을 보조하는 자료로 사용했다.

**자료 출처:** 국립국어원 모두의 말뭉치 일상대화 말뭉치 2024, 2025

## 연구 흐름

1. 연도별 2,000개씩 총 4,000개 전사 발화를 선정했다. 각 발화를 같은 화자의 연속 발화 구간으로 확장하고 중복을 제거해 1,078개 대상 묶음(2024년 502개, 2025년 576개)을 구성했다.
2. GPT-6.1 Sol과 Claude Sonnet 5.5에 같은 대상 묶음과 직전 발화 최대 20개를 제공했다. 네 가지 레이블(직접 거절, 간접 거절, 거절 아님, 판정 보류) 가운데 하나를 판정하도록 했다.
3. 한 모델이라도 간접 거절이라고 판정한 14건 전부와 두 모델이 모두 거절 아님이라고 판정한 대상에서 무작위로 뽑은 386건을 연구자가 검토했다. 최종 레이블은 간접 거절 8건, 거절 아님 392건이다. 이 표본의 수치를 전체 말뭉치로 일반화할 수는 없다.
4. 어절 2·3그램과 용례 색인(KWIC)으로 유사한 표현의 거절·비거절 맥락을 대조했다.

## 재현 방법

Python 3.10 이상. 표준 라이브러리만 사용한다. 원시·정제 말뭉치, 표본 명세, 주석, 모델 응답, KWIC 결과는 배포하지 않는다. 아래 `../private/`는 저장소 밖의 로컬 작업 폴더를 뜻한다. 자료 및 모델 API를 사용할 권한을 먼저 확인한다.

- **본실험 표집 시드 `20261119`**: 동결된 상위 표본에서 연도당 2,000개를 뽑을 때 사용했다. 같은 상위 표본, 그 순서, 예비실험 제외 목록과 말뭉치 버전이 필요하다. 시드만으로 원래 표본을 복원할 수 없다. `select_refusal_sample.py`는 상위 후보 표본을 만드는 도구로, 기본값은 연도별 4,000개와 시드 `20261116`이다. 이미 보관한 상위 표본 또는 본실험 표본이 있다면 그것을 우선 사용한다.
- **검토 표집 시드 `20261120`**: 두 모델이 모두 거절 아님으로 분류한 대상을 연도·대화 ID·시작 발화 번호 순으로 정렬하고 비복원 추출하는 데 사용했다. 두 모델 로그와 같은 레이블이 있어야 같은 검토 표본을 얻는다.
- 세부 설정은 [재현 설정](configs/experiment.v3.json)을 참고한다. 시드는 표집용이며 API 응답이나 인간 주석의 동일성을 보장하지 않는다.

```sh
# 합성 데이터와 모의 API만 사용하는 테스트
python -m unittest -v test_refusal_api_turns

# 동결된 상위 표본에서 본실험 표본을 다시 만들 때만 실행
python run_refusal_api_main.py ../private/source_sample.json ../private/sample.json --total 4000 --seed 20261119

# 발화 묶음 생성 및 입력 검증 (API 호출 없음)
python run_refusal_api_turns.py ../private/corpus --source-sample ../private/sample.json --pilot-exclusions ../private/pilot_targets.jsonl --output ../private/v3
```

모델 실행이 필요하면 `OPENAI_API_KEY`와 `ANTHROPIC_API_KEY`를 환경 변수로 설정하고 마지막 명령에 `--execute`를 추가한다. 이 옵션은 대상 발화와 맥락을 모델 제공자에게 전송하며 비용이 발생한다. 예비실험 제외 파일은 한 줄에 한 대상의 `year`, `dialogue_id`, `target` 필드를 가진 JSONL이다. 발화 ID를 포함한 모든 입력과 출력은 저장소 밖에 보관한다.

```sh
python build_api_review_400.py --run ../private/v3 --review-total 400
# 연구자가 검토 후 확정한 최종 주석을 사용 (판정 변경을 자동으로 적용하지 않음)
python recalculate_review.py ../private/final-review.json ../private/v3 ../private/analysis
python analyze_corpus.py ../private/corpus ../private/v3 ../private/analysis ../private/kwic
```

---

# Indirect Refusals in Everyday Korean Conversation

This study examines when explanations, alternatives, and postponements function as indirect refusals in Korean conversation. Model decisions complement, rather than replace, the researcher's discourse analysis.

**Data source:** 국립국어원 모두의 말뭉치 일상대화 말뭉치 2024, 2025

## Study workflow

1. The initial sample comprised 4,000 transcription rows, 2,000 per year. Expanding each row to its maximal consecutive same-speaker span and deduplicating the spans yielded 1,078 targets (502 from 2024 and 576 from 2025).
2. GPT-6.1 Sol and Claude Sonnet 5.5 received the same target span and up to 20 preceding transcription rows. The four possible labels were direct refusal, indirect refusal, non-refusal, and abstention.
3. The researcher reviewed all 14 spans labeled indirect refusal by at least one model and a random sample of 386 spans labeled non-refusal by both. The final human labels were 8 indirect refusals and 392 non-refusals. This sample does not support corpus-wide estimates.
4. Eojeol-based bigrams and trigrams and keyword-in-context (KWIC) analysis were used to compare similar forms in refusal and non-refusal contexts.

## Reproduction

Use Python 3.10 or later; only the standard library is required. Corpus files, prepared data, manifests, annotations, model outputs, and KWIC results are not distributed. The commands below assume inputs and outputs are kept in a local `../private/` directory outside the checkout. Confirm authorization to use the data and APIs before running the experiment.

- **Main sampling seed `20261119`:** Used to draw 2,000 rows per year from the frozen upstream sample. Exact reproduction requires the upstream sample and its ordering, the pilot exclusion list, and the same corpus version. The seed alone cannot recover the original sample. The upstream helper `select_refusal_sample.py` defaults to 4,000 rows per year and seed `20261116`; prefer an already frozen upstream or main sample when available.
- **Review sampling seed `20261120`:** Used to sample without replacement from model-agreed non-refusals, sorted by year, dialogue ID, and target start number. Reproducing the exact review selection also requires the same model labels.
- See the [experiment configuration](configs/experiment.v3.json). The seeds control sampling, not model output or human annotations.

```sh
# Tests use synthetic inputs and mocked API calls
python -m unittest -v test_refusal_api_turns

# Only if rebuilding the main sample from the frozen upstream sample
python run_refusal_api_main.py ../private/source_sample.json ../private/sample.json --total 4000 --seed 20261119

# Build and validate target spans locally; no API calls
python run_refusal_api_turns.py ../private/corpus --source-sample ../private/sample.json --pilot-exclusions ../private/pilot_targets.jsonl --output ../private/v3
```

To run the models, set `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` as environment variables and add `--execute` to the last command. This sends the target utterances and preceding context to the model providers and incurs charges. The pilot exclusion JSONL contains one record per target with `year`, `dialogue_id`, and `target`. Keep all inputs and outputs, including dialogue identifiers, outside the repository.

```sh
python build_api_review_400.py --run ../private/v3 --review-total 400
# Use final human-reviewed labels; the script does not apply case-specific decisions
python recalculate_review.py ../private/final-review.json ../private/v3 ../private/analysis
python analyze_corpus.py ../private/corpus ../private/v3 ../private/analysis ../private/kwic
```
