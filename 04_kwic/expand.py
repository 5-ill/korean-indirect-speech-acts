from collections import Counter
from itertools import groupby
from pathlib import Path
import json
import re


seeking = {
    "요청": r"(?:해\s*(?:주(?:세?요|실래요|실\s*수\s*있(?:어|나|을까|나요))|줘(?:\s*봐|요)?|줄래(?:요)?|줄\s*수\s*있(?:어|을까|니))|\b부탁(?:해|드려|할게|합니다)|(?:좀\s*)?(?:알려|말해|보여|들려|빌려|가져다|보내|골라|설명해|찾아|도와|사다|얘기해)\s*(?:줘|주(?:라|세요|실래|면)|줄래)|(?:좀\s+)?(?:기다려|쉬어|들어|먹어|앉아|와|가|줘|주라|해\s*봐|봐\s*봐)(?:\s*(?:봐|달라|주라|요))?\s*[.!?]*$)",
    "제안·권유": r"(?:우리|같이|함께|그러면|그럼|차라리|한\s*번|일단|이따|오늘|내일|주말|가서|나가서|좀|다시)\s*[가-힣\s,]{0,36}?(?:가자|오자|하자|먹자|보자|가\s*보자|해\s*보자|사자|쉬자|시켜\s*보자|만나자|놀자|탈래(?:요)?|갈래(?:요)?|할래(?:요)?|먹을래(?:요)?|마실래(?:요)?|볼래(?:요)?|사러\s*갈까(?:요)?|갈까(?:요)?|할까(?:요)?|먹을까(?:요)?|보러\s*갈까(?:요)?|만날까(?:요)?)(?=\s|[.,!?]|$)|(?:갈래|올래|볼래|먹을래|마실래|해\s*볼래|나갈래|갈까|해\s*볼까|먹을까|시킬까|마실까|볼까|갈\s*수\s*있어)(?:요)?\s*[?!.]*$",
    "행동 촉구": r"(?:가\s*봐|해\s*봐|말해\s*봐|얘기해\s*봐|들어\s*봐|먹어\s*봐|해\s*보세요|얘기해\s*보세요|(?:해|가|오|먹어|봐)\s*보는\s*게\s*어때|(?:해|가|오|먹어)\s*보면\s*어때)(?:요)?(?:\s|[.,!?]|$)",
}
reply = {
    "사정 설명": r"(?:(?:지금|오늘|내일|요즘|이번|당장|이미|나|저|난|저는)\s*.{0,23}?(?:시간(?:이|은|도)?\s*없|(?:약속|일정|일|수업|근무|시험)(?:이|은|도)?\s*있|바쁘|바빠|배가?\s*불|먹고\s*왔|이미\s*먹|이미\s*봤|돈(?:이|은|도)?\s*없|기억(?:이|은|도)?\s*(?:안\s*나|없))|(?:시간(?:이|은|도)?\s*없|약속(?:이|은|도)?\s*있|배(가)?\s*불|이미\s*(?:먹|봤|했)|바빠서|돈(?:이|은|도)?\s*없|기억(?:이|은|도)?\s*안\s*나|없어요|없는데|없어서|없어[., !?]|먹고\s*왔|해\s*본\s*적(?:이|은|도)?\s*없|안\s*해\s*봐서))",
    "곤란 표현": r"(?:좀\s*(?:어렵|힘들|곤란|애매|부담|벅차)|어려울\s*것\s*같|힘들\s*것\s*같|(?:하기|가기|먹기|보기가|말하기)(?:는|가|도)?\s*(?:좀\s*)?(?:어렵|힘들|곤란|부담)|잘\s*모르(?:겠|잖)|생각(?:이|은)?\s*(?:잘\s*)?안\s*나)",
    "시점 변경": r"(?:(?:다음(?:에|엔|번에|번엔)|나중(?:에|엔)|이따(?:가|는)?|좀\s*있다가|다른\s*날|내일|다음\s*주(?:에|로)?)\s*(?:다시\s*)?(?:해|하자|할|하겠|가자|갈|가도|가면|먹|보자|볼|봐|사|봐도|얘기|말하|만나|만날|물어보|줄게|드릴)|(?:다음에|나중에)\s*[.!?]*$|(?:오늘|지금|이번)(?:은|엔)?\s*좀\s*[.!?]*$)",
    "다른 선택": r"(?:차라리|그\s*대신|대신|그거\s*말고|이거\s*말고|그것보다|그거보다|그거\s*보다는|(?:나|난|저|저는)\s*.{0,24}?(?:그냥\s*(?:있|갈|가겠|쉴|쉬|먹|할|하겠|보)|먼저\s*(?:갈|가겠|가야|가볼)|(?:다른\s*거|딴\s*거)\s*(?:먹|하|할|보고|보|살|사고)))",
    "사양 관용 표현": r"(?:(?:아[,.]?\s*)?(?:저는|전|난|나는|저|나)?\s*(?:괜찮아요|괜찮습니다|괜찮아|됐어요|됐습니다|됐어)[.,!?\s]*$|(?:저는|전|난|나는)\s*괜찮(?:아|아요|습니다|은데)|굳이\s*안|아유[,.]?\s*괜찮)",
    "직접성 재검토": r"(?:못\s*(?:가|먹|하|보|마시|들|오)|안\s*(?:갈|할|먹을|마실|볼|갈래|할래|먹을래|가겠|하겠)|싫(?:어|어요|습니다)|필요\s*없|안\s*돼(?:요)?)",
}
patterns1 = {name: re.compile(pat) for name, pat in seeking.items()}
patterns2 = {name: re.compile(pat) for name, pat in reply.items()}
reporting = re.compile(r"(?:라고|냐고|다고|대서|라면서|라길래|라더라|자고|자구|래서|거든\s*(?:말|얘기))")
filler = re.compile(r"^(?:[\s.,!?~…]+|(?:어|응|아|음|예|네|맞아|그치|그래|웃음)\b)+$")
strong_request = re.compile(r"주세?요|주실|줘(?:\s*봐|요)?[.?!]*$|줄래|줄\s*수|갈래|할래|가자|먹자|하자|갈까|먹을래|부탁|봐\s*봐")
opinion_request = re.compile(r"어떻(?:게)?\s*생각|느낀\s*점|어떤\s*생각|무슨\s*생각|좋아하는\s*거|좋아하는\s*게")

def one_line(text):
    return " ".join(text.split())

def run(ROOT, SAMPLE, HERE, pilot_dialogues):
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    excluded = {x["dialogue_id"] for x in sample["selections"]}
    excluded.update(pilot_dialogues)
    metadata = Counter()
    matches = []
    for year in (2024, 2025):
        for path in sorted((ROOT / str(year)).rglob("SD*.json")):
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            for doc in data["document"]:
                dialogue = doc["id"]
                if dialogue in excluded:
                    metadata[f"{year}_excluded"] += 1
                    continue
                genre = data.get("metadata", {}).get("category", "")
                if "독백" in genre or len({u["speaker_id"] for u in doc["utterance"]}) < 2:
                    metadata[f"{year}_monologue"] += 1
                    continue
                metadata[f"{year}_dialogues"] += 1
                raw = doc["utterance"]
                metadata[f"{year}_utterances"] += len(raw)
                turns = []
                index = 0
                for speaker, group in groupby(raw, key=lambda u: u["speaker_id"]):
                    block = list(group)
                    text = " ".join(one_line(u["form"]) for u in block)
                    turns.append((index, index + len(block), speaker, text))
                    index += len(block)
                for i, target in enumerate(turns[1:], 1):
                    previous = turns[i - 1]
                    target_text = target[3][:235]
                    previous_text = previous[3][-250:]
                    rs = [(key, hit) for key, p in patterns2.items() if (hit := p.search(target_text))]
                    if not rs or (len(rs) == 1 and rs[0][0] == "직접성 재검토"):
                        continue
                    ps = [(key, hit) for key, p in patterns1.items() if (hit := p.search(previous_text))]
                    if not ps:
                        continue
                    score = 0
                    if strong_request.search(previous_text):
                        score += 3
                    if previous_text.strip().endswith("?"):
                        score += 1
                    if "?" in previous_text[-35:]:
                        score += 1
                    if any(key in ("사정 설명", "시점 변경", "곤란 표현", "사양 관용 표현") for key, _ in rs):
                        score += 2
                    if len(previous_text) < 125:
                        score += 1
                    if len(target_text) < 115:
                        score += 1
                    if not reporting.search(previous_text[-55:]):
                        score += 2
                    if not reporting.search(target_text[:110]):
                        score += 1
                    if opinion_request.search(previous_text):
                        score -= 2
                    if len(target_text) <= 3 or len(previous_text) <= 4:
                        continue
                    if "다른 선택" == rs[0][0] and rs[0][1].group() in ("차라리", "대신"):
                        score -= 1
                    if any(k == "직접성 재검토" for k, _ in rs):
                        score -= 1
                    matches.append({
                        "year": year, "dialogue": dialogue, "genre": genre,
                        "file": path.relative_to(ROOT).as_posix(),
                        "previous": [*previous[:3], previous[3]],
                        "target": [*target[:3], target[3]],
                        "ps": [k for k, _ in ps],
                        "rs": [k for k, _ in rs],
                        "trigger": [m.group().strip() for _, m in ps],
                        "hit": [m.group().strip() for _, m in rs],
                        "score": score,
                        "following": turns[i + 1][3][:230] if i + 1 < len(turns) else "",
                    })
    matches.sort(key=lambda r: (-r["score"], r["year"], r["dialogue"], r["target"][0]))
    seen = Counter()
    for r in matches:
        seen[r["dialogue"]] += 1
        r["same_dialogue_rank"] = seen[r["dialogue"]]
    matches.sort(key=lambda r: (r["same_dialogue_rank"] > 2, -r["score"], r["year"], r["dialogue"], r["target"][0]))
    for i, row in enumerate(matches, 1):
        row["id"] = i
    (HERE / "nikl_matches.json").write_text(json.dumps([dict(metadata), matches], ensure_ascii=False), encoding="utf-8")
    print(metadata, len(matches), Counter(r["score"] for r in matches), Counter(r["rs"][0] for r in matches), len(seen))
