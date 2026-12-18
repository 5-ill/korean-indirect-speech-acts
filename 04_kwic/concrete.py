from collections import Counter
from itertools import groupby
from pathlib import Path
import json
import re

DEFAULT_OPENER = {
    '동행·공동 행동': re.compile(r'(?:나랑|저랑|나하고|같이|함께|우리(?:도|는)?|오늘|지금|내일|이따가?|주말에|둘이|셋이|나중에|다음에|한\s*번|이거|그거|저거|거기|그러면|그럼)[^.!?]{0,30}?(?:[가-힣]{1,9}(?:으러|러)\s*가|가|오|해\s*보|하|먹|놀|놀러\s*가|보|만나|자|시켜|마셔|마시|앉|탈|찾아\s*보|구해\s*보|입어\s*보|가\s*보|들러\s*보|보러\s*가|사러\s*가|먹으러\s*가|듣|걷|쉬|가겠|오겠)(?:자|ㄹ래|을래|ㄹ까|을까|래|까|나요|도록\s*하자)(?:요)?(?=[?!.\s]|$)|(?:갈래|올래|살래|놀래|볼래|먹을래|마실래|들을래|쉴래|앉을래|탈래|만날래|떡볶이\s*먹을까|만나자|놀자|먹자|헤어지자|갔다\s*오자)(?:요)?\s*[?!.]'),
    '구체적 행동 요청': re.compile(r'(?:좀\s*)?(?:해|빌려|바꿔|불러|가져다|들어|챙겨|올려|옮겨|내려|치워|가져와라|버려|도와|가져|기다려|연락해|데리러\s*와|구해|사\s*다|봐|찾아|빌려|내|보내|골라|알아봐|물어봐|데려다|가르쳐|소개해|설명해)\s*(?:주세요|줄래요?|줄\s*수\s*(?:있|없)|주실\s*수|주면\s*안|주실래요?|달라|주라|줘\s*봐|줘요?)(?![가-힣])|(?:한테|한번|한\s*번|지금|좀|이거|그거|이것|그것)\s*[^.!?]{0,14}?(?:갖고\s*와|기다려|기다리면\s*안\s*돼|사다\s*줘|빨리\s*와|들고\s*가|먼저\s*가|가져가|챙겨\s*가|앉아\s*봐|먹어\s*봐|가지\s*마|먹어\s*보실래|유지해\s*줘)(?:요)?\s*[.?!]'),
    '조언·권유': re.compile(r'(?:한번|한\s*번|같이|너도|언니도|오빠도|먹어|들어|봐|가|해|켜|바꿔|마셔|시켜|갔다|사|받아|타|입어)\s*[^.!?]{0,16}?(?:봐\s*봐|보면\s*어때|보는\s*(?:건|게)\s*어때|보는\s*것도\s*(?:좋|괜찮)|보세요|볼래|봐도\s*(?:좋|괜찮)|가\s*봐|해\s*봐|해도\s*되잖아|가지\s*그래)(?:요)?(?=[?!.\s]|$)'),
}
DEFAULT_REPLY = {
    '제약과 사정': re.compile(r'(?:(?:집|회사|학원|학교|병원|화장실|출근|등교|퇴근)(?:에|으로|을|를)?\s*(?:일찍\s*)?(?:가|하|들어가)(?:야|야지)|(?:일|수업|일정|약속|시험|업무|근무|모임|과제|숙제|계획|야근|당직)(?:이|도|은)?\s*(?:있|해야|해야\s*돼)|(?:하|일어나|가|듣|먹|내|보|나가|자|잡|마시|대비하|데리러\s*가|준비하|갚|챙기|올라가)야\s*(?:되|돼|하거든|하잖|해서|되는|될)|(?:너무|좀|아직|안|이제|는|가)\s*(?:일러|비싸|위험|멀어|멀고|바빠|바쁘|늦어|무거|피곤|부담|어렵|애매|곤란|힘들|귀찮|무서워|무섭)|(?:(?:시간|돈|여유|기운|자신|관심|생각|식욕|식사|재료|표|자리가|자리가?)(?:이|은|도)?\s*없|배(?:가)?\s*불|(?:벌써|이미|방금|아까|전에)\s*(?:먹|봤|했|샀|보냈|신청|갔|다녀|찾|정했)|먹고\s*왔|그날(?:은|엔)?\s*(?:좀|제가|내가)|(?:체질|알레르기|컨디션|값)(?:이|가)?\s*(?:안|좀|때문|있|맞|너무)))'),
    '유보·대안·사양': re.compile(r'(?:(?:저는|전|난|나는|나|저|저희)(?:는|도)?\s*(?:괜찮|그냥|됐|별로|됐|차라리|쉬|그럴\s*생각)|(?:이거|그거|저거|거기|이번)(?:는| 말고|보다는)\s*(?:좀|내가|다른|별로|차라리|굳이|음)|(?:아니|아|아유|아이고|저|글쎄)[., ]{1,4}(?:괜찮|됐|저는\s*좀|저는\s*별로|굳이|네가|난\s*좀)|(?:나중|다음(?:번)?|다음\s*주|다음\s*달)(?:에|엔|으로|으론)\s*(?:한다|하지|하자|하면|하는|볼|보면|봐|가|시켜|연락|먹|생각)|(?:고민|생각|상의|확인)(?:을|은|이)?\s*(?:좀\s*)?(?:해\s*(?:볼게|보고|봐야)|해\s*봐야)|시간\s*(?:될\s*때|나면|되면)|(?:다른|딴)\s*(?:데|거|날|곳|걸)\s*(?:가자|하자|먹자|볼래|해|가면)|(?:먼저|그냥)\s*(?:가세요|가라|가도|갈게|가야|가겠|집에)|(?:안\s*그래도|미안|죄송)\s*(?:한데|하지만|한데요|하긴|미안|죄송))'),
}
def run(root, sample, here, pilot_dialogues, preference=False):
    opener, reply = DEFAULT_OPENER, DEFAULT_REPLY
    if preference:
        opener = {
            '동행·식사 제안': re.compile(r'(?:갔다\s*올래|갔다\s*올까|언제\s*가자|갈래|갈까|올래|오자|와\s*볼래|만나자|만날래|만날까|같이\s*가|같이\s*하|하자|할래|할까|먹자|먹을래|먹을까|먹으러\s*가|한\s*끼\s*하|같이\s*먹|마시자|마실래|마실까|가\s*자고|사러\s*가|사\s*먹자|보자|보러\s*가|볼래|볼까|놀자|놀래|갈\s*생각\s*없|가\s*볼까)(?:요)?(?:\s*(?:잠깐|그럼|이거|같이|우리|한\s*번|괜찮아))?[.!?]|(?:우리|같이|지금|좀|한\s*번|너도|언니도|오빠도|나도|그럼|어때[^.!?])[^.!?]{0,26}?(?:가|와|사|보|하|타|먹어|마셔|쉬어|빌려|걸어|자|살아|옮겨|배워|앉아|신청해|만들어|듣고|읽어|입어|데려가|놀러\s*가|가서|나가서|보는|해\s*보는|먹는|하는|사는|가는|마시는|보러\s*가는|한잔|한\s*잔|받는)\s*(?:볼래|보자|볼까|보지\s*그래|보면\s*어때|보는\s*(?:건|게)\s*어때|게\s*어때|건\s*어때|게\s*낫지\s*않|도\s*좋|는\s*거\s*어때|어때)(?:요)?\s*[.!?]'),
            '구체적 행동 요청': re.compile(r'(?:좀\s*해|좀\s*주|좀\s*기다려|좀\s*더\s*|제발\s*)[^.!?]{0,16}?(?:줄래|주라|주세요|주면\s*(?:안|좋)|줄\s*수|주지|주겠|줘|해도|해|가|봐)(?:요)?\s*[.!?]|(?:나|저|여기|우리|이것|그것|이거|그거)(?:를|한테|도)?\s*[^.!?]{0,30}?(?:부탁해|부탁할게|해줄래|해\s*줄래|도와\s*줄래|주\s*실\s*래(?:요)?|갖고\s*와|같이\s*가|먹어\s*봐|빌려\s*줘|사\s*줘)(?:요)?\s*[.!?]'),
        }
        reply = {
            '선호·부담·대안': re.compile(r'(?:(?:별로|굳이|뭐\s*하러|왜)\s*(?:야|예요|네요|인데|끌리|당기|좋아|안\s*|그걸|가|자|해|그렇게|지금|그럼|싶|필요)|(?:별로|뭐\s*하러|굳이)\s*[.!?]|(?:저는|나는|난|전|저|나)\s*(?:그냥|아직|거기|그건|그거|그쪽은|오늘은|지금은|개인적으로|차라리|별로|혼자|다른\s*(?:데|거|날)|조금|웬만하면|일단|다음에)|(?:안\s*맞|안\s*좋아하|좋아하지\s*않|선호하지|별로\s*안|좋아하진\s*않|오래\s*걸리|필요\s*(?:가)?\s*없|그러기엔|그러면\s*(?:너무|쫌|좀)|그렇게까지|그건\s*(?:좀|너무)|그거는\s*(?:좀|너무)|꼭\s*해야|비용\s*(?:이)?\s*(?:좀|너무)|부담\s*(?:이|은)?\s*(?:돼|되|스러|스럽|갈)|생각(?:이|은)?\s*없|대신\s*(?:에|이거|그거|다른)|(?:뭐|좀|그냥)\s*좀\s*그렇|안\s*해도\s*될|다\s*음\s*에|한\s*번\s*생각해\s*보|생각\s*좀\s*해))'),
        }
    used = {r['dialogue_id'] for r in json.loads(sample.read_text(encoding='utf-8'))['selections']}
    used.update(pilot_dialogues)
    results = []
    for year in (2024, 2025):
        for file in sorted((root / str(year)).rglob('SD*.json')):
            book = json.loads(file.read_text(encoding='utf-8-sig'))
            kind = book.get('metadata', {}).get('category', '')
            if '독백' in kind:
                continue
            for doc in book['document']:
                if doc['id'] in used:
                    continue
                turns = []
                offset = 0
                for speaker, group in groupby(doc['utterance'], key=lambda u:u['speaker_id']):
                    rows = list(group)
                    turns.append([offset, offset+len(rows), speaker, ' '.join(u['form'].strip() for u in rows)])
                    offset += len(rows)
                for i, (p, q) in enumerate(zip(turns, turns[1:])):
                    ptx, qtx = p[3][-160:], q[3][:110]
                    rs = [(key,m) for key, pattern in reply.items() if (m:=pattern.search(qtx))]
                    if not rs: continue
                    ps = [(key,m) for key, pattern in opener.items() if (m:=pattern.search(ptx))]
                    if not ps: continue
                    a = max(m.end() for _,m in ps)
                    b = min(m.start() for _,m in rs)
                    score = 12 - (len(ptx)-a)/10 - b/13
                    if re.search(r'(?:라고|냐고|다고|자고|라며|하다|같은|그런\s*거)', ptx[a:]): score -= 8
                    if ps[0][0] == '구체적 행동 요청': score += 2
                    if re.search(r'^(?:좋아[.!]|좋지[.!]|응\s*좋아|당연하지|네,?\s*감사)', qtx): score -= 8
                    results.append(dict(year=year, dialogue=doc['id'], genre=kind, file=file.relative_to(root).as_posix(),
                                        previous=p, target=q, ps=[key for key,_ in ps], rs=[key for key,_ in rs],
                                        trigger=[m.group() for _,m in ps], hit=[m.group() for _,m in rs], score=score,
                                        following=turns[i+2][3][:230] if i+2 < len(turns) else ''))
    results.sort(key=lambda r: -r['score'])
    for i,r in enumerate(results,1): r['id'] = i
    output_name = 'preference_matches.json' if preference else 'concrete_matches.json'
    (here / output_name).write_text(json.dumps(results, ensure_ascii=False), encoding='utf-8')
    print(len(results), Counter(r['ps'][0] for r in results))
