"""Builds the 1920x1080 title/explanation cards for the 3-minute demo video."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent / "cards"
OUT.mkdir(exist_ok=True)

W, H = 1920, 1080
BG = (11, 16, 32)
PANEL = (20, 28, 51)
LINE = (42, 54, 90)
TEXT = (232, 237, 247)
MUTED = (154, 168, 199)
ACCENT = (124, 196, 255)
GREEN = (61, 220, 151)

FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
MONO = "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.ttf"


def f(size: int, mono: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(MONO if mono else FONT, size)


def canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 18, H], fill=ACCENT)
    return img, d


def text(d, xy, s, size=44, color=TEXT, bold=False, mono=False, spacing=1.0):
    font = f(int(size), mono)
    stroke = 1 if bold else 0
    d.text(xy, s, font=font, fill=color, stroke_width=stroke, stroke_fill=color)
    return d


def para(d, xy, lines, size=44, color=TEXT, gap=1.45):
    x, y = xy
    for line in lines:
        d.text((x, y), line, font=f(int(size)), fill=color)
        y += int(size * gap)
    return y


# ------------------------------------------------------------------ 01 intro
def card_intro() -> None:
    img, d = canvas()
    d.text((150, 250), "다음수", font=f(150), fill=TEXT, stroke_width=3, stroke_fill=TEXT)
    text(d, (156, 430), "NEXT MOVE", size=38, color=ACCENT)
    text(d, (150, 520), "공고가 와도, 지금 할 일이 아니면 말을 걸지 않습니다.", size=52)
    text(d, (150, 600), "말을 걸 때는 지원 초안과 일정을 이미 만들어 둔 상태로 겁니다.", size=40, color=MUTED)
    d.line([150, 730, 1770, 730], fill=LINE, width=2)
    text(d, (150, 770), "2026 LangChain Personal Agent Hackathon · LangChain Deep Agents", size=34, color=MUTED)
    text(d, (150, 825), "이한상 (공백) · github.com/gongback-lab", size=34, color=MUTED)
    img.save(OUT / "01_intro.png")


# ------------------------------------------------------------------ 02 problem
def card_problem() -> None:
    img, d = canvas()
    text(d, (150, 130), "알림은 많은데, 쓸 만한 알림이 없습니다", size=64, bold=True)
    y = 270
    for s in [
        "같은 공고가 두 사이트에서 두 번 옵니다.",
        "재학생 전용이 섞여 있고, 이미 신청한 건이 다시 올라옵니다.",
        "사람이 매번 하는 판단은 늘 같습니다.",
    ]:
        text(d, (150, y), s, size=44)
        y += 78
    y += 30
    box = [150, y, 1770, y + 250]
    d.rounded_rectangle(box, 18, fill=PANEL, outline=LINE, width=2)
    text(d, (200, y + 34), "맞는 공고인가 · 본 적 있나 · 지금 할 일인가 · 준비할 게 뭔가", size=42, color=ACCENT)
    text(d, (200, y + 110), "다음수는 이 네 가지를 도구로 확인한 뒤에만 말을 겁니다.", size=42)
    text(d, (200, y + 180), "확인하지 못한 것은 확인하지 못했다고 씁니다.", size=34, color=MUTED)
    img.save(OUT / "02_problem.png")


# ------------------------------------------------------------------ 03 control
def card_control() -> None:
    img, d = canvas()
    text(d, (150, 130), "Deep Agents가 판단하고, 규칙이 확인합니다", size=64, bold=True)
    y = 260
    rows = [
        ("그래프", 'create_deep_agent(model, tools, interrupt_on={"request_approval": True})'),
        ("도구", "읽기 5개 (원문·장부·중복·프로필·과거 판단) + 쓰기 3개 (초안·승인·판단)"),
        ("검증", "모델이 쓴 판단을 policy가 다시 검증. 어긋나면 규칙을 채택하고 불일치를 근거에 남김"),
        ("통제", "접수는 승인 전 실행하지 않음. 거절은 기록하고 같은 건을 다시 묻지 않음"),
        ("기록", "trace.jsonl 에 입력·도구 호출·판단이 순서대로 남음"),
    ]
    for k, v in rows:
        d.rounded_rectangle([150, y, 1770, y + 118], 14, fill=PANEL, outline=LINE, width=2)
        text(d, (190, y + 34), k, size=34, color=ACCENT)
        text(d, (400, y + 32), v, size=33)
        y += 138
    img.save(OUT / "03_control.png")


# ------------------------------------------------------------------ 04 rubric
def card_rubric() -> None:
    img, d = canvas()
    text(d, (150, 110), "배점에 맞춘 자리", size=64, bold=True)
    head = [("심사 항목", 150), ("구현과 증거", 640)]
    y = 230
    for s, x in head:
        text(d, (x, y), s, size=32, color=MUTED)
    d.line([150, y + 52, 1770, y + 52], fill=LINE, width=2)
    y += 84
    rows = [
        ("실제 유용성 30", "지원 초안(.md)과 마감 일정(.ics)을 미리 만들어 둠 - runs/01/outbox"),
        ("판단 정확성 25", "관문 8개(policy.py). 중복·이미 신청·자격 미달에는 개입하지 않음 - 테스트 17개"),
        ("작업 완수 20", "Deep Agents 그래프에 도구 8개 연결, 장면 5건을 같은 도구로 재생"),
        ("개인화 15", "profile.yaml 한 값만 바꿔도 act/silent/defer가 갈림 - personalization_demo.py"),
        ("통제·추적 10", "승인 대기·거절 기록, trace.jsonl, 거절 뒤 재질문 없음"),
    ]
    for k, v in rows:
        text(d, (150, y), k, size=34, color=ACCENT)
        text(d, (640, y), v, size=31)
        y += 118
    img.save(OUT / "04_rubric.png")


# ------------------------------------------------------------------ 05 reproduce
def card_reproduce() -> None:
    img, d = canvas()
    text(d, (150, 130), "다시 돌려 보기", size=64, bold=True)
    y = 260
    cmds = [
        'pip install -e ".[dev]"',
        "PYTHONPATH=src python -m pytest -q            # 17 tests",
        "PYTHONPATH=src python -m nextmove.cli replay --all",
        "PYTHONPATH=src python demo/server.py 8765     # 이 화면",
    ]
    for c in cmds:
        d.rounded_rectangle([150, y, 1770, y + 86], 12, fill=PANEL, outline=LINE, width=2)
        d.text((190, y + 22), c, font=f(33, mono=True), fill=TEXT)
        y += 106
    y += 30
    text(d, (150, y), "모델 키가 있으면 같은 그래프를 그대로 실행합니다.", size=34, color=MUTED)
    text(d, (150, y + 50), "NEXTMOVE_MODEL=anthropic:claude-sonnet-4-5 python -m nextmove.cli deep scenarios/01_new_match.json", size=28, color=MUTED, mono=True)
    d.line([150, 930, 1770, 930], fill=LINE, width=2)
    text(d, (150, 960), "github.com/gongback-lab/next-move", size=40, color=ACCENT)
    img.save(OUT / "05_reproduce.png")


if __name__ == "__main__":
    card_intro()
    card_problem()
    card_control()
    card_rubric()
    card_reproduce()
    print("cards:", sorted(p.name for p in OUT.glob("*.png")))
