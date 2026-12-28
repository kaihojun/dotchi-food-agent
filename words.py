"""AI가 자주 틀리게 옮기는 일본어 메뉴 낱말의 뜻. 가게 설명에 나온 낱말만 골라 AI에게 준다."""
import re

MENU_WORDS = {
    # 생선, 해산물
    "縞ホッケ": "임연수어", "ホッケ": "임연수어", "のどぐろ煮干し": "말린 눈볼대", "のどぐろ": "눈볼대", "金目鯛": "금눈돔",
    "穴子": "붕장어", "うなぎ": "장어", "鰻": "장어", "鯛": "도미", "鮭": "연어", "サーモン": "연어",
    "鯖": "고등어", "さば": "고등어", "秋刀魚": "꽁치", "鰹": "가다랑어", "煮干し": "말린 멸치",
    "ししゃも": "열빙어", "牡蠣": "굴", "いくら": "연어알", "うに": "성게알", "明太子": "명란",
    "海老": "새우", "えび": "새우", "イカ": "오징어", "タコ": "문어", "ホタテ": "가리비", "キス": "보리멸",
    "刺身": "회", "大トロ": "참치 대뱃살", "中トロ": "참치 중뱃살", "赤身": "참치 붉은 살",
    # 고기
    "ロース": "등심", "ヒレ": "안심", "カルビ": "갈비", "ハラミ": "안창살", "牛タン": "우설",
    "ホルモン": "곱창", "もつ": "곱창", "せせり": "닭 목살", "つくね": "닭고기 완자", "ねぎま": "닭고기 파 꼬치",
    "手羽先": "닭 날개", "馬刺し": "말고기 육회", "唐揚げ": "닭튀김", "チャーシュー": "차슈", "角煮": "돼지고기 조림",
    # 면, 밥
    "油そば": "아부라소바", "まぜそば": "마제소바", "つけ麺": "츠케멘", "替え玉": "면 추가", "味玉": "맛달걀",
    "ワンタン": "완탕", "和え玉": "양념한 추가 면", "醤油": "간장", "味噌": "된장", "豚骨": "돼지 뼈 육수", "塩": "소금",
    "柚子": "유자", "餃子": "교자", "天丼": "튀김 덮밥", "かき揚げ": "채소·해산물 모둠튀김", "海鮮丼": "해산물 덮밥",
    "おにぎり": "주먹밥", "焼きおにぎり": "구운 주먹밥", "とろろ": "간 마", "だし巻き玉子": "일본식 달걀말이", "だし巻き卵": "일본식 달걀말이", "だし巻き": "일본식 달걀말이",
    "厚焼き玉子": "두툼한 달걀말이", "茶碗蒸し": "달걀찜",
    "ラーメン": "라멘", "そば": "소바", "うどん": "우동", "カレー": "카레", "丼": "덮밥", "鍋": "전골",
    "かつ": "카츠", "カツ": "카츠", "チーズ": "치즈", "辛": "매운", "玉子": "달걀",
    # 조리, 구성
    "炙り": "겉을 살짝 구운", "開き焼き": "반건조 구이", "開き": "반건조 구이", "煮付け": "조림", "煮込み": "조림", "盛り合わせ": "모둠", "五種盛り": "5종 모둠",
    "三種盛り": "3종 모둠", "定食": "정식", "御膳": "한상 차림", "厚切り": "두껍게 썬", "天ぷら": "튀김", "天麩羅": "튀김",
    "コロッケ": "크로켓", "もんじゃ": "몬자야키", "枝豆": "풋콩",
    # 디저트
    "わらび餅": "고사리떡", "大福": "찹쌀떡", "抹茶": "말차", "パフェ": "파르페", "プリン": "푸딩",
    "かき氷": "빙수", "あんみつ": "팥 디저트", "たい焼き": "붕어빵", "団子": "경단",
}


# 채팅 탭에 쓰는 음식 종류. 메뉴 낱말로는 옮길 수 없는 것만 적는다
FOOD_NAMES = {
    "寿司": "초밥", "すし": "초밥", "鮨": "초밥", "焼肉": "야키니쿠", "居酒屋": "이자카야", "とんかつ": "돈카츠",
    "焼き鳥": "야키토리", "焼鳥": "야키토리", "お好み焼き": "오코노미야키", "たこ焼き": "타코야키",
    "もんじゃ焼き": "몬자야키", "すき焼き": "스키야키", "しゃぶしゃぶ": "샤부샤부", "海鮮": "해산물",
    "もつ鍋": "모츠나베", "天丼": "텐동", "天ぷら": "텐푸라", "牛丼": "규동", "オムライス": "오므라이스",
    "ハンバーグ": "함바그", "ハンバーガー": "햄버거", "ピザ": "피자", "パスタ": "파스타", "洋食": "양식",
    "カフェ": "카페", "喫茶店": "카페", "デザート": "디저트", "スイーツ": "디저트", "パン": "빵", "パン屋": "빵집",
}


def food_name(food: str) -> str | None:
    """검색에 쓴 일본어 음식을 한국어로 옮긴다. 모르는 말이면 None."""
    food = food.strip()
    if re.fullmatch(r"[가-힣\s]+", food):
        return food
    # "カフェ デザート"처럼 여러 낱말이면 아는 첫 낱말을 쓴다
    names = (FOOD_NAMES.get(word) or translate(word) for word in [food, *food.split()])
    return next(filter(None, names), None)


_WORD = re.compile("|".join(sorted(map(re.escape, MENU_WORDS), key=len, reverse=True)))


def translate(name: str) -> str | None:
    """아는 낱말만으로 된 메뉴 이름은 코드가 옮긴다. 모르는 말이 섞여 있으면 None."""
    rest = _WORD.sub("", name)
    if not _WORD.search(name) or re.sub(r"[\sのと・]", "", rest):
        return None
    return " ".join(MENU_WORDS[word] for word in _WORD.findall(name))


# 정해진 오타. 가게 설명에 앞의 일본어가 있을 때만 고친다 (빈칸이면 늘 고친다)
TYPOS = [("", "모둥", "모둠"), ("馬刺", "마사시", "말고기 육회")]


def _is_typo(piece: str, word: str) -> bool:
    """"츠케멸"처럼 한 글자만 다르고 그 글자의 첫소리는 같은지 본다."""
    different = [(a, b) for a, b in zip(piece, word) if a != b]
    if len(different) != 1 or not re.fullmatch(r"[가-힣]+", piece):
        return False
    a, b = ((ord(letter) - ord("가")) // 588 for letter in different[0])
    # 첫소리가 ㅇ(11번)이면 "연어알"과 "연어와"처럼 조사일 수 있어 고치지 않는다
    return a == b != 11


def fix_typos(text: str, source: str) -> str:
    """AI가 잘못 쓴 음식 이름을 고친다. source는 가게 이름과 설명이고, 거기 있는 말은 건드리지 않는다."""
    for hint, wrong, right in TYPOS:
        if hint in source and wrong not in source:
            text = text.replace(wrong, right)
    # 짧은 말은 다른 음식과 헷갈리므로 세 글자부터 본다
    known = {
        word for japanese, korean in MENU_WORDS.items() if japanese in source or korean in source
        for word in korean.split() if re.fullmatch(r"[가-힣]{3,}", word)
    }
    for word in sorted(known):
        for start in range(len(text) - len(word) + 1):
            piece = text[start:start + len(word)]
            if _is_typo(piece, word) and piece not in source and piece not in MENU_WORDS.values():
                text = text[:start] + word + text[start + len(word):]
    return text


def menu_words(description: str) -> dict[str, str]:
    """가게 설명에 나온 낱말의 뜻만 고른다. "縞ホッケ"처럼 긴 말이 있으면 짧은 말은 뺀다."""
    found = [word for word in MENU_WORDS if word in description]
    return {
        word: MENU_WORDS[word] for word in found
        if not any(word != other and word in other for other in found)
    }


# 가게 글에 흔히 쓰는 말의 앞 두 글자. 설명에 없어도 진짜 있는 말로 본다
COMMON_WORDS = set(
    "있어 있고 있는 있습 없어 없고 없는 없습 않아 않고 않는 좋아 좋고 좋습 많아 많고 많은 적어 적고 적은 "
    "원하 원한 즐기 즐길 즐겨 먹기 먹는 먹을 먹어 마시 마실 고른 골라 고릅 받는 받습 파는 팔아 만든 만들 "
    "쓰는 써서 넣은 넣어 올린 올려 곁들 함께 같이 직접 바로 따로 매일 오래 늦게 늦은 일찍 새벽 아침 오전 오후 "
    "심야 하루 오늘 내일 당일 계절 한정 추가 변경 조절 무료 유료 할인 포함 별도 가격 금액 비용 예산 "
    "세트 정식 단품 코스 요리 안주 반찬 토핑 국물 육수 양념 소스 고기 해물 해산 생선 채소 야채 과일 계란 달걀 "
    "소고 돼지 닭고 새우 조개 치즈 버터 우유 커피 디저 케이 음료 맥주 사케 와인 하이 식사 간식 "
    "매운 매워 매콤 달콤 단맛 짠맛 신맛 맛이 맛을 맛있 향이 향을 식감 두툼 두꺼 얇은 굵은 가는 작은 작고 크고 큰 "
    "뜨거 따뜻 시원 차가 구운 구워 튀긴 튀김 볶은 볶음 찐 삶은 조린 조림 숙성 수제 자가 "
    "카운 테이 개별 칸막 창가 야외 실내 흡연 금연 화장 계단 엘리 주차 입구 건물 지하 층에 역에 근처 가까 "
    "혼자 혼밥 단체 가족 아이 어린 친구 연인 외국 관광 현지 단골 방문 입장 퇴점 회전 줄서 줄이 붐벼 한산 "
    "서비 친절 응대 영어 한국 일본 메뉴 태블 자판 식권 셀프 포장 테이 배달 와이 콘센 노트 전원 충전 전용 "
    "비슷 다른 같은 특히 주로 모두 일부 약간 조금 매우 아주 확인 문의 주의 미리 사전 필수 권장 추천 제한 "
    "매력 특징 장점 단점 갖춰 갖춘 위치 규모 소규 대형 소형 개방 오픈 음악 활기 시끌 캐주 세련 "
    "휠체 유아 의자 전화 온라 인터 신용 교통 큐알 "
    "나누 나눠 싶을 싶은 싶어 이야 대화 모임 느긋 천천 빠르 빨리 금방 오래 머물 쉬기 앉아 앉을 서서 "
    "이며 길어 길게 길고 길 많습 않습 있으 받으 생길 생기 늘릴 늘려 앉기 대체 먹습 넘게 동네 모든 내어 사용 보이 과정 조리 곳입 알려 듬뿍 살짝 옛날 "
    "기다 고르 재미 즐거 만족 인상 여유 편안 편하 분위 느낌 공간 자리 좌석 가게 식당 손님 직원 주인 사장 종류 다양 선택 양이 양도 맵기 단계 "
    "넉넉 푸짐 든든 간단 가능 어렵 어려 쉽게 편리 불편".split()
)
# "맛을"처럼 한 글자 낱말에 조사가 붙은 모양
_PARTICLES = "을를이가은는도에의로와과만"


def _starts_alike(word: str, others: set[str]) -> bool:
    """"매운"과 "매워"처럼 말끝만 바뀌었는지 본다. 첫 글자와 둘째 글자의 첫소리가 같아야 한다."""
    def head(two: str) -> tuple[str, int]:
        return two[0], (ord(two[1]) - ord("가")) // 588

    return head(word) in {head(other) for other in others}


def unknown_words(line: str, source: str) -> list[str]:
    """설명에도 없고 흔히 쓰는 말도 아닌 낱말을 찾는다. AI가 잘못 만든 말일 수 있다."""
    squashed = re.sub(r"\s", "", source)
    known = {word[:2] for word in re.findall(r"[가-힣]{2,}", source)}
    return [
        word for word in re.findall(r"(?<![\d가-힣])[가-힣]{2,}", line)
        if word[:2] not in squashed
        and word[:2] not in COMMON_WORDS
        and not (len(word) == 2 and word[1] in _PARTICLES)
        and not _starts_alike(word, known)
    ]
