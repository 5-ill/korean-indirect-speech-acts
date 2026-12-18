from collections import Counter
from itertools import groupby
from pathlib import Path
import hashlib
import json
import re

rules = {
    "동행·공동 행동": re.compile(r"(?:같이|함께|우리|한\s*번|이번에|오늘|다음에|이따|주말에|내일)(?:[^.!?]{0,42})?(?:가자|오자|하자|먹자|보자|놀자|만나자|타자|쉬자|(?:가|해|먹어|마셔|봐)\s*보(?:자|자고|면\s*어때)|갈래|올래|할래|먹을래|볼래|탈래|갈까|할까|먹을까|볼까)(?:요|요\s*그럼)?(?=[?!.\s]|$)|(?:갈래|올래|먹을래|마실래|같이\s*할래|볼래|갈까요|(?:가|해|먹어|마셔)\s*볼래)(?:요)?(?=[.!?]|$)"),
    "물건·행동 요청": re.compile(r"(?:빌려|가져(?:다)?|데려다|챙겨|구해|찾아|보내|갖다|골라|도와|바꿔|대신\s*해|사\s*다|사|알려|말해|보여|들려)\s*(?:줘|주라|줘요|주세요|줄래(?:요)?|주실\s*수|줄\s*수|줄래|줘\s*봐)|(?:뭐|이거|그거|저거|사진|핸드폰|가방|시간|이름|외투|물|불|전화|연락|주소|돈|카드|열쇠|정리|커피|한\s*잔|음식|보험|숙제)\s*(?:좀|한번)?\s*(?:줘|주라|주세요|주실래요|해\s*줘|해\s*볼래|주면\s*안)"),
    "조언·제안": re.compile(r"(?:가|해|오|먹어|봐|마셔|시켜|사|신청해|만들어|들어|받아|타|입어)\s*(?:보는\s*게\s*어때|보면\s*어때|봐\s*봐|봐요|보세요|봐도\s*좋|보는\s*건\s*어때)|(?:너도|당신도|선생님도|언니도|오빠도|형도|동생도|자기도|너는|당신은)\s*[^.!?]{0,32}?(?:한번\s*해\s*봐|가\s*봐|하는\s*게\s*어때|할래|하면\s*어때|보면\s*어때요)"),
    "발화 요청": re.compile(r"(?:말씀|설명|이야기|얘기|답변|소개|추천)(?:을|를|도|부터|나)?\s*(?:한번\s*)?(?:좀\s*)?(?:해\s*주(?:면|세요|실|시겠)|해\s*줄|해\s*줘|해\s*봐)|(?:말해|알려|설명해|추천해|얘기해)\s*(?:주실|줄\s*수|줘|주세요|줄래)"),
}
response = {
    "제약과 이유": re.compile(r"(?:바쁘|바빠|시간(?:이|은|도)?\s*없|(?:약속|일정|수업|근무|시험)(?:이|은|도)?\s*있|배(?:가)?\s*불|먹고\s*왔|이미\s*(?:먹|봤|갔|했|샀)|돈(?:이|은|도)?\s*없|컨디션|(?:몸|기분)이\s*좀|자신(?:이|은)?\s*없|(?:하는|가는|구하는|먹는)\s*게\s*(?:좀\s*)?힘들|없(?:어요|는데|거든|어서)|(?:너무|좀)\s*(?:힘들|어렵|멀|부담|곤란|비싸|귀찮|무섭|애매)|(?:오늘|지금|당장|그날)(?:은|엔)?\s*(?:좀|제가|내가)|(?:나는|전|저는|나|난)\s*(?:평일|주말|오늘|내일|일단)\b)"),
    "연기와 조건": re.compile(r"(?:다음에|다음엔|나중에|이따가|다음\s*주|나중엔|다른\s*날|시간\s*(?:되면|날\s*때)|기회(?:가|되면)?\s*(?:있으면|되면)|생각(?:을|은)?\s*(?:좀\s*)?해\s*볼게|봐\s*보고|보고\s*나서|좀\s*이따|좀\s*있다)"),
    "대안과 선호": re.compile(r"(?:차라리|대신|그거\s*말고|이거\s*말고|그것보다|거기\s*말고|나는\s*그냥|저는\s*그냥|그냥\s*(?:집|다른|다음|먼저)|먼저\s*(?:가겠|갈게|갈래|가야|갈\s*게)|별로\s*(?:안\s*)?(?:끌리|당기|좋아|관심|가고\s*싶|하고\s*싶)|별로(?:예요|야|인데|다[.])|(?:저는|전|나는|난)\s*[^.!?]{0,20}(?:가고\s*싶|먹고\s*싶|하고\s*싶|쉴래|있을래))"),
    "사양과 회피": re.compile(r"(?:괜찮(?:아요|습니다|아)[.!? ,]*$|아\s*괜찮|됐(?:어요|습니다|어)|굳이|(?:내가|나|난)\s*왜|꼭\s*(?:가야|해야|먹어야)|그걸\s*왜|그거는\s*좀|글쎄|그건\s*좀|(?:생각|기억)(?:이|은)?\s*(?:잘\s*)?안\s*나|잘\s*모르|모르겠)"),
    "직접성 재검토": re.compile(r"(?:못\s*(?:하|가|먹|보|들|오|마시)|안\s*(?:가|하|먹|보|들|오|마시)|싫(?:어요|어|습니다)|안\s*돼|어렵(?:죠|습니다|겠))"),
}

def run(root, sample, here, pilot_dialogues):
    excluded = {r["dialogue_id"] for r in json.loads(sample.read_text(encoding="utf-8"))["selections"]}
    excluded.update(pilot_dialogues)
    [stats, prior] = json.loads((here / "nikl_matches.json").read_text(encoding="utf-8"))
    prior_ids = {(r["dialogue"], r["target"][0]): r["id"] for r in prior}
    results = []
    for year in (2024, 2025):
        for path in sorted((root / str(year)).rglob("SD*.json")):
            book = json.loads(path.read_text(encoding="utf-8-sig"))
            kind = book.get("metadata", {}).get("category", "")
            for doc in book["document"]:
                dialogue = doc["id"]
                if dialogue in excluded or "독백" in kind:
                    continue
                turns = []
                n = 0
                for speaker, grouped in groupby(doc["utterance"], key=lambda r: r["speaker_id"]):
                    rows = list(grouped)
                    turns.append([n, n + len(rows), speaker, " ".join(x["form"].strip() for x in rows)])
                    n += len(rows)
                for i, previous in enumerate(turns[:-1]):
                    target = turns[i+1]
                    text = target[3][:150]
                    if len(text) < 4:
                        continue
                    r = [(tag, m) for tag, pattern in response.items() if (m := pattern.search(text))]
                    if not r:
                        continue
                    lead = previous[3][-200:]
                    p = [(tag, m) for tag, pattern in rules.items() if (m := pattern.search(lead))]
                    if not p:
                        continue
                    if all(k == "직접성 재검토" for k, _ in r):
                        continue
                    # Raise cues in the response opening and near the end of the initiating turn.
                    strongest = max(m.end() for _, m in p)
                    earliest = min(m.start() for k, m in r if k != "직접성 재검토")
                    rank = (3 if len(lead)-strongest < 22 else -3) + (3 if earliest < 28 else -2)
                    rank += 5 if p[0][0] in ("동행·공동 행동", "조언·제안") else (2 if p[0][0] == "물건·행동 요청" else -3)
                    if re.search(r"(?:라고|냐고|다고|자고|자구|라며)", lead[strongest:]):
                        rank -= 6
                    if text.startswith(("좋아.", "좋지.", "응. 그럼", "네. 제가", "그럼.", "당연", "그래 좋아")):
                        rank -= 6
                    if len(text) == 150:
                        rank -= 1
                    row = {"year": year, "dialogue": dialogue, "genre": kind, "file": path.relative_to(root).as_posix(),
                           "previous": previous, "target": target, "ps": [k for k, _ in p], "rs": [k for k, _ in r],
                           "trigger": [m.group() for _, m in p], "hit": [m.group() for _, m in r],
                           "score": rank, "existing": prior_ids.get((dialogue, target[0])),
                           "following": turns[i+2][3][:250] if i+2 < len(turns) else ""}
                    results.append(row)
    results.sort(key=lambda r: (-r["score"], hashlib.sha256(f'{r["dialogue"]}:{r["target"][0]}'.encode()).digest()))
    for i, r in enumerate(results, 1):
        r["id"] = i
    (here / "targeted_matches.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    print(len(results), Counter(x["ps"][0] for x in results), Counter(x["score"] for x in results))
