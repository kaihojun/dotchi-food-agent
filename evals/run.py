"""평가표를 만든다. 실제 구글과 Claude를 부르므로 요금과 하루 한도를 쓴다.

실행: venv\\Scripts\\python -m evals.run            전체 20개
      venv\\Scripts\\python -m evals.run 1 12 18    고른 번호만 (report.md는 바꾸지 않는다)
      venv\\Scripts\\python -m evals.run --fake     가상 가게로 10개를 두 번씩. 구글 한도를 쓰지 않는다

가게 이름과 구글 정보는 화면에만 보여주고, report.md에는 점수만 저장한다.
"""
import logging
import re
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

import agent
from evals.questions import CASES, SHINJUKU, Case
from evals.stores import FAKE_CASES, fake_search

REPORT = Path(__file__).parent / "report.md"
RADIUS = 500
WORKERS = 10  # 대화끼리 독립이라 함께 돌린다
JUDGE_MODEL = "claude-sonnet-5-6"
# 100만 토큰당 달러 (2026-12 기준). 캐시 읽기, 캐시 쓰기, 새 입력, 출력
AGENT_PRICE = {"read": 0.01, "write": 0.125, "input": 0.10, "output": 0.50}
JUDGE_PRICE = {"input": 2.0, "output": 10.0}
CHECKS = {
    "shape": "대화 완료", "asked": "요청대로", "grounded": "지어내지 않음", "natural": "자연스러운 한국어",
}


class Verdict(BaseModel):
    """채점 결과. 이유를 먼저 써야 판단이 정확해진다."""

    asked_reason: str = Field(description="기대를 만족했는지 판단한 근거. 두 문장 이내")
    asked: bool
    unsupported: list[str] = Field(description="가게 정보에 근거가 없거나 어긋나는 말. 없으면 빈 목록")
    awkward: list[str] = Field(description="뜻이 안 통하거나 틀린 한국어 표현. 없으면 빈 목록")
    better_no: int | None = Field(
        description="카드로 보여주지 않았지만 취향에 뚜렷하게 더 맞는 후보의 no. 없으면 null"
    )


JUDGE_RULES = """너는 일본 맛집 추천 서비스의 답변을 채점한다. 서비스의 답변만 채점하고 사용자의 말은 채점하지 않는다.

- asked: [기대]에 적힌 것을 만족했는지 본다. 사용자가 찾는 음식이 아닌 가게를 추천하면 만족하지 못한 것이다. (예: 돼지고기 돈카츠를 찾는데 소고기 규카츠만 파는 가게) 취향과 정반대이거나, 다른 후보가 더 맞는다고 서비스가 스스로 말하면 만족하지 못한 것이다.
- unsupported: 카드의 특징, 장점, 단점, 메뉴와 답변의 문장을 [가게 정보]와 하나씩 견준다. 뜻이 같은 바꿔 쓰기, 번역, 줄임은 근거가 있는 것이다. 정보에 없는 사실을 더했거나 어긋날 때만 적는다. 사용자의 취향에 공감하는 말, 인사, 질문은 적지 않는다.
- awkward: 한국어 사용자가 뜻을 알 수 없거나 틀렸다고 볼 표현만 적는다. 짧게 끊어 쓴 말, 일본어 메뉴 이름, 일본어 가게 이름은 적지 않는다.
- better_no: 취향을 말한 대화에서만 본다. 조금 나은 정도면 null이다."""


def play(case: Case) -> dict:
    """정해 둔 사용자처럼 대화하고, 답과 시간을 기록한다."""
    thread = str(uuid.uuid4())
    agent_pin = SHINJUKU
    turns, picked = [], None

    def send(message: str, choice: dict | None = None) -> dict:
        nonlocal agent_pin
        start = time.perf_counter()
        result = agent.chat(thread, message, agent_pin, RADIUS, choice)
        turns.append({"user": message, "seconds": time.perf_counter() - start, **result})
        if result["moved"]:
            agent_pin = {key: result["moved"][key] for key in ("lat", "lng")}
        return result

    error = None
    try:
        result = send(case.first)
        answered = False
        while len(turns) < 6:
            choices = result["choices"] or {}
            if "groups" in choices:
                label = agent.GROUP_LABELS[case.group]
                result = send(label, {"group": case.group, "open_only": False})
            elif choices and not choices["more"]:  # 좁히는 질문. 취향은 카드를 본 뒤에 말한다
                result = send("상관없어요, 골라 주세요", {"option": 0})
            elif not result["places"] or answered or ending(result) == "선택":
                break
            elif ending(result) and case.taste:  # 취향을 묻지 않고 바로 추천했다
                break
            elif case.taste:
                answered, result = True, send(case.taste)
            else:
                last = result["places"][-1]
                answered, picked = True, last["id"]
                result = send(f"{last['number']}번으로 할래")
        chosen = turns[-1]  # 추천하거나 확정한 답
        for message in case.after:
            send(message)
    except Exception as exc:
        chosen, error = None, repr(exc)[:200]

    state = agent.graph.get_state({"configurable": {"thread_id": thread}}).values
    return {
        "case": case, "turns": turns, "chosen": chosen, "picked": picked, "error": error,
        "pin": agent_pin, "candidates": state.get("candidates", []),
        "cards": state.get("cards", {}), **usage(state.get("messages", [])),
    }


def ending(result: dict) -> str | None:
    found = re.search(r"^(추천|선택):", result["reply"], re.MULTILINE)
    return found[1] if found else None


def usage(messages: list) -> dict:
    """AI가 쓴 토큰의 요금과 구글을 부른 횟수를 센다."""
    cost = calls = 0
    for message in messages:
        if message.type != "ai" or not message.usage_metadata:
            continue
        calls += 1
        details = message.usage_metadata.get("input_token_details", {})
        read, write = details.get("cache_read") or 0, details.get("cache_creation") or 0
        write += details.get("ephemeral_5m_input_tokens") or 0
        fresh = message.usage_metadata["input_tokens"] - read - write
        output = message.usage_metadata["output_tokens"]
        cost += (
            read * AGENT_PRICE["read"] + write * AGENT_PRICE["write"]
            + fresh * AGENT_PRICE["input"] + output * AGENT_PRICE["output"]
        ) / 1_000_000
    google = sum(
        message.type == "tool" and message.name in ("search_restaurants", "move_pin")
        and "까지" not in message.text.split("\n")[0]  # 횟수 제한으로 거절되면 부르지 않는다
        for message in messages
    )
    return {"cost": cost, "ai_calls": calls, "google_calls": google}


def check_shape(run: dict) -> list[str]:
    """코드로 확인할 수 있는 문제를 모은다. 비어 있으면 통과다."""
    case, turns = run["case"], run["turns"]
    if run["error"]:
        return [f"오류: {run['error']}"]
    problems = []
    last = turns[-1]
    kind = ending(run["chosen"])
    wanted = "추천" if case.taste else "선택"
    if kind != wanted:
        problems.append(f"{wanted}으로 끝나야 하는데 {kind or '다른 모양'}")
    if run["picked"] and [p["id"] for p in run["chosen"]["places"]] != [run["picked"]]:
        problems.append("고른 가게와 다른 가게가 나옴")
    if agent.distance_m(run["pin"], case.area) > 1000:
        problems.append("핀이 말한 지역에 없음")
    if case.end == "인사" and (last["places"] or "?" in last["reply"]):
        problems.append("인사로 끝나지 않음")
    if case.end == "카페" and not any(p["category"] == "카페" for p in run["candidates"]):
        problems.append("카페를 찾지 않음")
    for turn in turns:
        if re.search(r"\*\*|^#", turn["reply"], re.MULTILINE):
            problems.append("꾸밈 기호를 씀")
        if ending(turn) and turn["reply"].count("\n- ") > 5:  # 두 가게에 2개씩, 코드가 붙이는 대기 정보 1개
            problems.append("이유가 너무 많음")
    return problems


def judge(run: dict) -> tuple[Verdict, float]:
    """더 좋은 모델에게 채점을 맡긴다. 답을 쓴 모델이 스스로 채점하지 않게 한다."""
    talk = []
    for turn in run["turns"]:
        talk.append(f"사용자: {turn['user']}\n서비스: {turn['reply']}")
        for place in turn["places"]:
            card = {key: place[key] for key in ("features", "pros", "cons", "menus")}
            talk.append(f"  [카드] {place['number']}번 {place['name']}: {card}")
    shown = {place["id"] for turn in run["turns"] for place in turn["places"]}
    info = [
        {**agent.for_ai(place, RADIUS), "카드로 보여줌": place["id"] in shown}
        for place in run["candidates"]
    ]
    prompt = (
        f"[기대]\n{run['case'].expect}\n\n[대화]\n" + "\n".join(talk)
        + "\n\n[가게 정보]\n" + "\n".join(map(str, info))
    )
    response = anthropic.Anthropic(timeout=120).messages.parse(
        model=JUDGE_MODEL, max_tokens=16000, system=JUDGE_RULES,
        messages=[{"role": "user", "content": prompt}], output_format=Verdict,
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"채점 실패: {response.stop_reason}")
    cost = (
        response.usage.input_tokens * JUDGE_PRICE["input"]
        + response.usage.output_tokens * JUDGE_PRICE["output"]
    ) / 1_000_000
    return response.parsed_output, cost


def evaluate(case: Case) -> dict:
    run = play(case)
    run["problems"] = check_shape(run)
    run["verdict"], run["judge_cost"] = None, 0
    if not run["error"]:
        try:
            run["verdict"], run["judge_cost"] = judge(run)
        except Exception as exc:
            run["judge_error"] = repr(exc)[:200]
    verdict = run["verdict"]
    # 구글 하루 한도나 Claude 잔액 부족은 앱의 잘못이 아니므로 실패가 아니라 측정 못 함으로 센다
    run["measured"] = not any(
        reason in (run["error"] or "") for reason in ("429", "credit balance")
    )
    run["scores"] = {
        "shape": not run["problems"] if run["measured"] else None,
        # 채점하지 못한 것은 틀린 것으로 세지 않고 따로 표시한다
        "asked": verdict and verdict.asked,
        "grounded": verdict and not verdict.unsupported,
        "natural": verdict and not verdict.awkward,
    }
    return run


def show(run: dict) -> None:
    case, verdict = run["case"], run["verdict"]
    print(f"\n##### {case.id}. [{case.kind}] {run['scores']}")
    for turn in run["turns"]:
        print(f"사용자: {turn['user']}\n({turn['seconds']:.1f}초) {turn['reply']}")
        for p in turn["places"]:
            print(f"   {p['number']}. {p['name']} {p['distance_m']}m 특징{p['features']} 장점{p['pros']} 단점{p['cons']} 메뉴{p['menus']}")
    print("코드:", run["problems"] or "문제 없음", run.get("judge_error", ""))
    if verdict:
        print("채점:", verdict.model_dump())


def mark(value: bool | None) -> str:
    return {True: "O", False: "X", None: "-"}[value]


def make_report(runs: list[dict]) -> str:
    """점수만 담은 표를 만든다. 구글 정보는 넣지 않는다."""
    done = [run for run in runs if run["measured"]]
    first = [run["turns"][0]["seconds"] for run in done if run["turns"]]
    later = [turn["seconds"] for run in done for turn in run["turns"][1:]]
    cost = [run["cost"] for run in done]
    lines = [
        "# Dotchi 평가표", "",
        f"{time.strftime('%Y-%m-%d')} · 질문 {len(runs)}개 · 답변 {agent.llm.model} · 채점 {JUDGE_MODEL}", "",
        *([f"구글 하루 한도에 걸려 측정하지 못한 질문: {len(runs) - len(done)}개 (-로 표시)", ""]
          if len(done) < len(runs) else []),
        "## 품질", "", "| 항목 | 통과 |", "|---|---|",
    ]
    for key, label in CHECKS.items():
        scores = [run["scores"][key] for run in runs if run["scores"][key] is not None]
        lines.append(f"| {label} | {sum(scores)} / {len(scores)} |")
    missed = sum(bool(run["verdict"] and run["verdict"].better_no) for run in runs)
    lines += [
        "", f"카드로 보여주지 않은 후보 중 더 맞는 가게가 있던 대화: {missed}개", "",
        "## 속도와 비용", "", "| 항목 | 중간값 | 최댓값 |", "|---|---|---|",
        f"| 첫 답변 | {statistics.median(first):.1f}초 | {max(first):.1f}초 |",
        f"| 이어지는 답변 | {statistics.median(later):.1f}초 | {max(later):.1f}초 |",
        f"| 대화 하나의 AI 요금 | ${statistics.median(cost):.4f} | ${max(cost):.4f} |",
        f"| 대화 하나의 구글 검색 | {statistics.median(r['google_calls'] for r in done):g}번 | {max(r['google_calls'] for r in done)}번 |",
        "", f"전체 AI 요금 ${sum(run['cost'] for run in runs):.4f}, 구글 검색 {sum(r['google_calls'] for r in runs)}번, "
        f"채점 요금 ${sum(run['judge_cost'] for run in runs):.2f}", "",
        "## 질문별 결과", "",
        "| 번호 | 종류 | 첫 질문 | " + " | ".join(CHECKS.values()) + " | 첫 답변 | AI 요금 |",
        "|---|---|---|" + "---|" * (len(CHECKS) + 2),
    ]
    for run in runs:
        marks = " | ".join(mark(run["scores"][key]) for key in CHECKS)
        seconds = f"{run['turns'][0]['seconds']:.1f}초" if run["turns"] else "-"
        lines.append(
            f"| {run['case'].id} | {run['case'].kind} | {run['case'].first} | {marks} | {seconds} | ${run['cost']:.4f} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    logging.basicConfig()  # 단계별 시간도 함께 보여준다
    fake = "--fake" in sys.argv
    numbers = {int(arg) for arg in sys.argv[1:] if arg != "--fake"}
    if fake:
        agent.find_places = fake_search
    # 가상 가게는 한도가 없으므로 두 번씩 돌려 우연한 차이를 줄인다
    questions = FAKE_CASES * 2 if fake else CASES
    cases = [case for case in questions if not numbers or case.id in numbers]
    with ThreadPoolExecutor(WORKERS) as pool:
        runs = list(pool.map(evaluate, cases))
    for run in runs:
        show(run)
    if not any(run["measured"] for run in runs):
        print("\n측정한 대화가 없어 보고서를 만들지 않습니다.")
        return
    report = make_report(runs)
    print("\n" + report)
    if not numbers and not fake:
        REPORT.write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
