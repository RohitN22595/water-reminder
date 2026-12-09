"""Water Buddy - a tiny pixel character walks onto your desktop and reminds you to drink water.

    python water_buddy.py              # remind every 45 min
    python water_buddy.py --test       # first reminder after 3 seconds
    python water_buddy.py --every 30 --snooze 5 --scale 0.8 --walk 450

Run with `pythonw water_buddy.py` (or run_water_buddy.bat) for no console window.
Water-drop icon in the system tray: right-click for the menu,
double-click to call him now.

Design: the speech card is a glass of water. Its background is a moving wave
whose level is how much you've drunk today, and it rises when you drink.

Needs: PySide6, Pillow, numpy, scipy (see requirements.txt).
MIT License - made by Rohit N (IIT Guwahati) - https://codesmash.in/marketplace
"""
import argparse
import datetime as dt
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QIcon, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

import sprites

HERE = Path(__file__).resolve().parent
STATS = HERE / "stats.json"

FRAME_MS = 80                        # pose speed (GIF is 100 ms; a bit brisker walk)
WALK_IN_LOOP = [3, 4, 5, 6, 7]       # loops seamlessly while he walks in
WALK_IN_END = [8, 9, 10, 11]         # slows down, raises the bottle
HOLD = [11]                          # bottle raised: "drink with me!"
DRINK_START = list(range(12, 21))    # bottle up to the mouth
DRINK_LOOP = [17, 18, 19, 20, 19, 18]
TURN = [21]
WALK_OUT_LOOP = [22, 23, 24, 25]
STEP_PX = 21.0                       # GIF pixels he travels per frame while walking
BOTTLE = (15, 56, 80, 86)            # bottle box in the drinking frame (x0, y0, x1, y1)

DRINK_S = 1.0                        # how long he gulps
CHEER_S = 0.35                       # tiny beat for the +1 before he turns

ASK_LINES = [
    "Time for a water break.",
    "Hey, grab your bottle and take a few sips.",
    "Hydration check. When did you last drink?",
    "Your brain is mostly water. Top it up.",
    "Pause for a second and drink a glass of water.",
]
NAG_LINES = ["Still waiting on that sip.", "Water first, then back to work.",
             "Don't leave me hanging. Drink up."]
GOOD_LINES = ["Nice, that's one more.", "Refreshing. Keep it going.",
              "Hydrated and happy.", "That's how it's done."]

# ---- palette: sea water and foam
FOAM = QColor("#f6fbff")
INK = QColor("#08263d")
SUB = QColor("#557089")
AQUA = QColor("#16a2ff")
AQUA_DEEP = QColor("#0670d6")
WAVE_A = QColor(22, 162, 255, 62)
WAVE_B = QColor(22, 162, 255, 38)
LINE = QColor(8, 38, 61, 34)


def font(families, px, weight=QFont.Weight.Normal):
    f = QFont()
    f.setFamilies(families)
    f.setPixelSize(max(9, int(round(px))))
    f.setWeight(weight)
    return f


def count_text(n):
    if n == 0:
        return "No water yet today"
    return f"{n} glass{'es' if n != 1 else ''} today"


def ease_out_back(u):
    c = 1.70158
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


# ---------------------------------------------------------------- data
class Stats:
    def __init__(self):
        self.date, self.count = str(dt.date.today()), 0
        try:
            d = json.loads(STATS.read_text())
            if d.get("date") == self.date:
                self.count = int(d.get("count", 0))
        except Exception:
            pass

    def get(self):
        today = str(dt.date.today())
        if today != self.date:
            self.date, self.count = today, 0
        return self.count

    def add(self):
        self.get()
        self.count += 1
        self._save()

    def reset(self):
        self.count = 0
        self._save()

    def _save(self):
        STATS.write_text(json.dumps({"date": self.date, "count": self.count}))


def load_frames(scale: float, dpr: float):
    """Return list of (QPixmap, torso_x) and the frame size, all in logical pixels."""
    paths = sprites.build()
    out = []
    for p in paths:
        im = Image.open(p).convert("RGBA")
        a = np.asarray(im)[..., 3] > 0
        ys, _ = np.nonzero(a)
        top, bot = ys.min(), ys.max()
        band = a[top + int((bot - top) * 0.25): top + int((bot - top) * 0.55)]
        torso = float(np.nonzero(band)[1].mean())
        w, h = im.size
        big = im.resize((max(1, round(w * scale * dpr)), max(1, round(h * scale * dpr))),
                        Image.NEAREST)
        qi = QImage(big.tobytes(), big.width, big.height, big.width * 4,
                    QImage.Format.Format_RGBA8888).copy()
        pm = QPixmap.fromImage(qi)
        pm.setDevicePixelRatio(dpr)
        out.append((pm, torso * scale))
    w, h = Image.open(paths[0]).size
    return out, w * scale, h * scale


def drop_path(cx, top, h):
    """Water-drop outline, `h` tall, tip at (cx, top)."""
    w = h * 0.72
    p = QPainterPath()
    p.moveTo(cx, top)
    p.cubicTo(cx + w * 0.1, top + h * 0.28, cx + w / 2, top + h * 0.42, cx + w / 2, top + h * 0.64)
    p.arcTo(QRectF(cx - w / 2, top + h * 0.28, w, h * 0.72), 0, -180)
    p.cubicTo(cx - w / 2, top + h * 0.42, cx - w * 0.1, top + h * 0.28, cx, top)
    return p


def drop_icon(size=64):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = drop_path(size / 2, size * 0.06, size * 0.9)
    g = QLinearGradient(0, 0, 0, size)
    g.setColorAt(0, AQUA)
    g.setColorAt(1, AQUA_DEEP)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawPath(path)
    p.setBrush(QColor(255, 255, 255, 150))
    p.drawEllipse(QRectF(size * 0.36, size * 0.5, size * 0.1, size * 0.18))
    p.end()
    return pm


def tool_window(w: QWidget):
    w.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                     | Qt.WindowType.Tool | Qt.WindowType.NoDropShadowWindowHint)
    w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def wave_path(rect: QRectF, level: float, phase: float, amp: float, freq: float):
    """Area below a sine wave inside rect; level 0..1 = empty..full."""
    y = rect.bottom() - rect.height() * level
    p = QPainterPath()
    p.moveTo(rect.left(), rect.bottom())
    steps = 28
    for i in range(steps + 1):
        x = rect.left() + rect.width() * i / steps
        p.lineTo(x, y + math.sin(phase + i / steps * math.tau * freq) * amp)
    p.lineTo(rect.right(), rect.bottom())
    p.closeSubpath()
    return p


def soft_shadow(p: QPainter, r: QRectF, radius: float, k: float):
    p.setPen(Qt.PenStyle.NoPen)
    for i, a in enumerate((24,)):
        g = (i + 1) * 2.2 * k
        p.setBrush(QColor(4, 20, 36, a))
        p.drawRoundedRect(r.adjusted(-g * 0.5, g * 0.4, g * 0.5, g * 1.2), radius + g, radius + g)


# ---------------------------------------------------------------- the buddy
class Buddy(QWidget):
    def __init__(self, args):
        super().__init__()
        tool_window(self)
        self.setMouseTracking(True)
        self.args = args
        self.stats = Stats()

        screen = QApplication.primaryScreen()
        self.area = screen.availableGeometry()
        k = self.k = args.scale
        self.frames, self.fw, self.fh = load_frames(k, screen.devicePixelRatio())

        self.f_msg = font(["Segoe UI Variable Display", "Segoe UI"], 15.5 * k, QFont.Weight.DemiBold)
        self.f_sub = font(["Bahnschrift", "Segoe UI"], 12.5 * k)
        self.f_btn = font(["Segoe UI Variable Text", "Segoe UI"], 12.5 * k, QFont.Weight.DemiBold)

        span = max(max(t, self.fw - t) for _, t in self.frames)
        self.card_w, self.card_h = 318 * k, 148 * k
        self.W = int(max(2 * span + 10, self.card_w + 40 * k))
        self.card_top = 10 * k
        self.head_room = 30 * k                       # space for the happy hop
        self.feet_y = self.card_top + self.card_h + 16 * k + self.head_room + self.fh
        self.H = int(self.feet_y + 14 * k)
        self.setFixedSize(self.W, self.H)
        self.ground_y = self.area.y() + self.area.height() - self.H

        right = self.area.x() + self.area.width()
        self.stand_x = right - args.walk * k
        self.offscreen_x = right + span + 10
        self.x = self.offscreen_x

        self.mode = "hidden"
        self.cur = HOLD[0]
        self.seq, self.t0, self.motion, self.on_done = HOLD, 0.0, None, None
        self.card = 0.0                # 0 hidden .. 1 shown (animated)
        self.card_target = 0.0
        self.card_from = 0.0
        self.card_t0 = 0.0
        self.loop_after = None
        self.card_hcur = self.card_h
        self.msg, self.status = "", ""
        self.show_buttons = False
        self.hover = self.press = None
        self.btn_rects = {}
        self.level = self.level_target = self.progress()
        self.phase = 0.0
        self.particles = []
        self.fx_t0 = 0.0
        self.last = time.perf_counter()
        self.nags = 0

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.next_timer = QTimer(self)
        self.next_timer.setSingleShot(True)
        self.next_timer.timeout.connect(self.remind_now)
        self.nag_timer = QTimer(self)
        self.nag_timer.setSingleShot(True)
        self.nag_timer.timeout.connect(self.nag)
        self.warm_up()

    def warm_up(self):
        """Draw every UI state once off-screen so Windows loads the fonts now.
        Without this the first card takes ~0.5 s to appear (font loading stall)."""
        pm = QPixmap(self.W, self.H)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.msg, self.status, self.show_buttons, self.card = ASK_LINES[0], "filling up", True, 1.0
        self.draw_card(p)
        self.particles = [dict(kind="text", text="+1", x=10, y=10, vx=0, vy=0, r=0, life=0, ttl=1)]
        self.draw_particles(p)
        p.end()
        self.msg, self.status, self.show_buttons, self.card = "", "", False, 0.0
        self.particles, self.btn_rects = [], {}

    def progress(self):
        # no daily limit: the water just rises a little with every glass, never 'full'
        return 0.22 + 0.55 * (1 - 0.82 ** self.stats.get())

    # ------------- scheduling
    def schedule(self, seconds):
        self.next_timer.start(int(seconds * 1000))
        self.next_at = dt.datetime.now() + dt.timedelta(seconds=seconds)
        print(f"[water buddy] next reminder at {self.next_at:%H:%M:%S}", flush=True)
        self.tray.refresh()

    # ------------- animation core (60 fps position/effects, 10 fps poses)
    def play(self, seq, then=None, motion=None, loop_after=None):
        """seq plays once then calls `then`, or loops. loop_after: list looped after seq."""
        self.seq, self.t0, self.on_done, self.motion = seq, time.perf_counter(), then, motion
        self.loop_after = loop_after

    def tick(self):
        now = time.perf_counter()
        dt_s, self.last = min(0.05, now - self.last), now
        el = now - self.t0
        n = int(el * 1000 / FRAME_MS)
        if self.loop_after and n >= len(self.seq):
            la = self.loop_after
            self.cur = la[(n - len(self.seq)) % len(la)]
        elif self.on_done is None:
            self.cur = self.seq[n % len(self.seq)]
        else:
            self.cur = self.seq[min(n, len(self.seq) - 1)]
        moving_done = True
        if self.motion:
            x0, x1, start, dur = self.motion
            u = min(1.0, max(0.0, (el - start) / dur))
            self.x = x0 + (x1 - x0) * u
            moving_done = u >= 1.0

        # card pop / water level / waves / particles
        ct = min(1.0, (now - self.card_t0) / (0.26 if self.card_target else 0.18))
        self.card = ease_out_back(ct) if self.card_target else (1 - ct) * self.card_from
        self.level += (self.level_target - self.level) * min(1.0, dt_s * 2.2)
        self.phase += dt_s * 2.4
        want_h = self.card_h if self.show_buttons else self.card_h - 48 * self.k
        self.card_hcur += (want_h - self.card_hcur) * min(1.0, dt_s * 9)
        self.step_particles(dt_s)
        if self.mode == "drink" and random.random() < dt_s * 9:
            self.emit_bubble()

        nx, ny = int(round(self.x - self.W / 2)), self.ground_y
        if (nx, ny) != (self.pos().x(), self.pos().y()):
            self.move(nx, ny)
        self.update()
        if self.on_done and n >= len(self.seq) and moving_done:
            fn, self.on_done = self.on_done, None
            self.seq = [self.cur]
            fn()

    def set_card(self, shown: bool):
        if shown and self.card_target and self.card > 0.9:
            self.card_t0 = time.perf_counter() - 0.25      # small bounce on text change
            return
        self.card_from = self.card
        self.card_target = 1.0 if shown else 0.0
        self.card_t0 = time.perf_counter()

    # ------------- particles
    def sprite_origin(self):
        _, torso = self.frames[self.cur]
        return self.W / 2 - torso, self.feet_y - self.fh

    def emit_bubble(self):
        ox, oy = self.sprite_origin()
        k = self.k
        x0, y0, x1, y1 = BOTTLE
        self.particles.append(dict(
            kind="bubble", x=ox + random.uniform(x0, x1) * k, y=oy + random.uniform(y0, y1) * k,
            vx=random.uniform(-10, 10) * k, vy=random.uniform(-55, -30) * k,
            r=random.uniform(2.0, 4.2) * k, life=0.0, ttl=random.uniform(0.7, 1.1)))

    def burst(self):
        ox, oy = self.sprite_origin()
        cx, cy = self.W / 2, oy + 6 * self.k
        for i in range(16):
            a = i / 16 * math.tau + random.uniform(-0.15, 0.15)
            sp = random.uniform(90, 160) * self.k
            self.particles.append(dict(
                kind=random.choice(["drop", "spark"]), x=cx, y=cy,
                vx=math.cos(a) * sp, vy=math.sin(a) * sp - 60 * self.k,
                r=random.uniform(4, 7) * self.k, life=0.0, ttl=random.uniform(0.8, 1.2),
                rot=random.uniform(0, 360)))
        self.particles.append(dict(kind="text", text="+1", x=cx + 34 * self.k, y=cy - 10 * self.k,
                                   vx=0, vy=-38 * self.k, r=0, life=0.0, ttl=1.3))

    def step_particles(self, dt_s):
        alive = []
        for q in self.particles:
            q["life"] += dt_s
            if q["life"] >= q["ttl"]:
                continue
            q["x"] += q["vx"] * dt_s
            q["y"] += q["vy"] * dt_s
            if q["kind"] in ("drop", "spark"):
                q["vy"] += 260 * self.k * dt_s
                q["rot"] = q.get("rot", 0) + 220 * dt_s
            alive.append(q)
        self.particles = alive

    # ------------- states
    def remind_now(self):
        if self.mode != "hidden":
            return
        self.next_timer.stop()
        self.mode = "walk_in"
        dist = self.offscreen_x - self.stand_x
        n = max(len(WALK_IN_END) + 2, math.ceil(dist / (STEP_PX * self.k)))
        body = n - len(WALK_IN_END)
        seq = (WALK_IN_LOOP * (body // len(WALK_IN_LOOP) + 1))[:body] + WALK_IN_END
        self.x = self.offscreen_x
        self.card = self.card_target = 0.0
        self.card_from = 0.0
        self.show_buttons = False
        self.level = self.level_target = self.progress()
        self.particles = []
        self.play(seq, then=self.ask, motion=(self.offscreen_x, self.stand_x, 0.0,
                                              len(seq) * FRAME_MS / 1000))
        self.last = time.perf_counter()
        self.tick()
        self.show()
        self.timer.start(15)
        QApplication.beep()

    def ask(self):
        self.mode = "ask"
        self.msg = random.choice(ASK_LINES)
        self.status = ""
        self.show_buttons = True
        self.set_card(True)
        self.play(HOLD)
        self.nags = 0
        self.nag_timer.start(self.args.nag * 1000)

    def nag(self):
        if self.mode != "ask":
            return
        self.nags += 1
        self.msg = random.choice(NAG_LINES)
        self.set_card(True)
        QApplication.beep()
        if self.nags < 3:
            self.nag_timer.start(self.args.nag * 1000)

    def drank(self):
        if self.mode != "ask":
            return
        self.nag_timer.stop()
        self.mode = "drink"
        self.stats.add()
        self.show_buttons = False
        self.msg = "Glug, glug, glug..."
        self.status = "filling up"
        self.set_card(True)
        self.level_target = self.progress()          # wave rises while he drinks
        self.play(DRINK_START, loop_after=DRINK_LOOP)
        QTimer.singleShot(int(DRINK_S * 1000), self.celebrate)

    def celebrate(self):
        self.mode = "cheer"
        self.loop_after = None
        self.msg = random.choice(GOOD_LINES)
        self.status = ""
        self.set_card(True)
        self.fx_t0 = time.perf_counter()
        self.burst()
        self.play(HOLD)
        self.tray.refresh()
        QTimer.singleShot(int(CHEER_S * 1000), lambda: self.leave(self.args.every * 60))

    def snooze(self, minutes=None):
        if self.mode != "ask":
            return
        self.nag_timer.stop()
        minutes = minutes or self.args.snooze
        self.mode = "snooze"
        self.show_buttons = False
        self.msg = f"Okay, I'll be back in {minutes} minutes."
        self.status = ""
        self.set_card(True)
        QTimer.singleShot(800, lambda: self.leave(minutes * 60))

    def leave(self, next_in):
        self.mode = "walk_out"
        self.show_buttons = False
        self.set_card(False)
        dist = self.offscreen_x - self.x
        n = max(2, math.ceil(dist / (STEP_PX * 1.1 * self.k)))
        seq = TURN + (WALK_OUT_LOOP * (n // len(WALK_OUT_LOOP) + 1))[:n]
        turn_s = FRAME_MS / 1000

        def gone():
            self.timer.stop()
            self.hide()
            self.mode = "hidden"
            self.schedule(next_in)
        self.play(seq, then=gone, motion=(self.x, self.offscreen_x, turn_s, n * FRAME_MS / 1000))

    # ------------- drawing
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        k, now = self.k, time.perf_counter()

        # body motion: gulping bob while drinking, two happy hops when cheering
        dy, sx, sy = 0.0, 1.0, 1.0
        if self.mode == "drink":
            t = now - self.t0
            dy = -abs(math.sin(t * math.pi * 2.2)) * 3 * k
            sy = 1 + math.sin(t * math.pi * 4.4) * 0.012
        elif self.mode == "cheer":
            t = now - self.fx_t0
            if t < 1.0:
                hop = abs(math.sin(t * math.pi / 0.5))
                dy = -hop * 22 * k
                squash = max(0.0, 1 - hop * 4) * (1 - t)
                sx, sy = 1 + 0.06 * squash, 1 - 0.07 * squash

        # ground shadow shrinks while he's in the air
        lift = min(1.0, -dy / (22 * k)) if dy < 0 else 0.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, int(60 * (1 - 0.5 * lift))))
        p.drawEllipse(QPointF(self.W / 2, self.feet_y - 4 * k), 58 * k * (1 - 0.3 * lift), 8 * k)

        pm, torso = self.frames[self.cur]
        p.save()
        p.translate(self.W / 2, self.feet_y + dy)
        p.scale(sx, sy)
        p.drawPixmap(QPointF(-torso, -self.fh), pm)
        p.restore()

        self.draw_particles(p)
        if self.card > 0.01 and self.msg:
            self.draw_card(p)
        p.end()

    def draw_particles(self, p):
        k = self.k
        for q in self.particles:
            a = 1 - q["life"] / q["ttl"]
            if q["kind"] == "bubble":
                p.setPen(QPen(QColor(255, 255, 255, int(230 * a)), max(1.0, 1.2 * k)))
                p.setBrush(QColor(120, 205, 255, int(120 * a)))
                p.drawEllipse(QPointF(q["x"], q["y"]), q["r"], q["r"])
            elif q["kind"] == "drop":
                p.save()
                p.translate(q["x"], q["y"])
                p.rotate(math.degrees(math.atan2(q["vy"], q["vx"])) + 90)
                p.setOpacity(a)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(AQUA)
                p.drawPath(drop_path(0, -q["r"] * 1.6, q["r"] * 2.4))
                p.restore()
            elif q["kind"] == "spark":
                p.save()
                p.translate(q["x"], q["y"])
                p.rotate(q["rot"])
                p.setOpacity(a)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ffffff"))
                r = q["r"]
                star = QPainterPath()
                star.moveTo(0, -r)
                for i in range(1, 8):
                    rr = r if i % 2 == 0 else r * 0.32
                    ang = i * math.pi / 4 - math.pi / 2
                    star.lineTo(math.cos(ang) * rr, math.sin(ang) * rr)
                star.closeSubpath()
                p.drawPath(star)
                p.restore()
            elif q["kind"] == "text":
                p.setOpacity(a)
                p.setFont(font(["Bahnschrift SemiBold", "Bahnschrift"], 22 * k))
                p.setPen(QColor(4, 20, 36, 160))
                p.drawText(QPointF(q["x"] + 1.5 * k, q["y"] + 1.5 * k), q["text"])
                p.setPen(QColor("#ffffff"))
                p.drawText(QPointF(q["x"], q["y"]), q["text"])
                p.setOpacity(1.0)

    def draw_card(self, p):
        k = self.k
        s = max(0.0, self.card)
        w, h = self.card_w, self.card_hcur
        cx = self.W / 2
        bottom = self.card_top + self.card_h          # tail stays put, card shrinks upward
        rect = QRectF(cx - w / 2, bottom - h, w, h)
        rad = 18 * k

        p.save()
        p.setOpacity(min(1.0, s))
        # grow from the tail point (just above his head)
        tip = QPointF(cx, rect.bottom() + 12 * k)
        p.translate(tip)
        p.scale(0.82 + 0.18 * s, 0.82 + 0.18 * s)
        p.translate(-tip)

        shape = QPainterPath()
        shape.addRoundedRect(rect, rad, rad)
        tail = QPainterPath()
        tail.moveTo(cx - 11 * k, rect.bottom() - 1)
        tail.quadTo(cx - 2 * k, rect.bottom() + 6 * k, cx, rect.bottom() + 13 * k)
        tail.quadTo(cx + 2 * k, rect.bottom() + 6 * k, cx + 11 * k, rect.bottom() - 1)
        tail.closeSubpath()
        shape = shape.united(tail)

        soft_shadow(p, rect, rad, k)
        p.setPen(QPen(LINE, max(1.0, 1.2 * k)))
        p.setBrush(FOAM)
        p.drawPath(shape)

        # water inside the card = today's progress
        p.save()
        p.setClipPath(shape)
        fill = QRectF(rect.left(), rect.top(), rect.width(), rect.height() + 13 * k)
        lvl = 0.06 + 0.86 * self.level
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(WAVE_B)
        p.drawPath(wave_path(fill, lvl + 0.02, self.phase * 0.8 + 1.7, 4.5 * k, 1.3))
        p.setBrush(WAVE_A)
        p.drawPath(wave_path(fill, lvl, self.phase, 3.5 * k, 1.0))
        p.restore()

        pad = 18 * k
        x = rect.left() + pad
        inner_w = w - 2 * pad
        # message
        p.setFont(self.f_msg)
        p.setPen(INK)
        msg_rect = QRectF(x, rect.top() + 14 * k, inner_w, 46 * k)
        p.drawText(msg_rect, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                   | int(Qt.TextFlag.TextWordWrap), self.msg)

        # today's count (no limit)
        n = self.stats.get()
        py = rect.top() + 72 * k
        ih = 14 * k
        cheer_t = time.perf_counter() - self.fx_t0
        pop = 1 + 0.5 * math.sin(cheer_t / 0.5 * math.pi) if self.mode == "cheer" and cheer_t < 0.5 else 1.0
        p.save()
        p.translate(x + ih * 0.36, py + ih / 2)
        p.scale(pop, pop)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(AQUA)
        p.drawPath(drop_path(0, -ih / 2, ih))
        p.restore()
        p.setFont(self.f_sub)
        p.setPen(SUB)
        label = count_text(n)
        if self.status:
            label += f"  ·  {self.status}"
        p.drawText(QRectF(x + ih + 6 * k, py - 2 * k, inner_w, ih + 4 * k),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), label)

        # buttons
        self.btn_rects = {}
        if self.show_buttons:
            by, bh = rect.bottom() - 16 * k - 34 * k, 34 * k
            primary = QRectF(x, by, 136 * k, bh)
            secondary = QRectF(primary.right() + 10 * k, by, inner_w - 136 * k - 10 * k, bh)
            self.draw_button(p, primary, "I drank water", True, "drank")
            self.draw_button(p, secondary, f"Remind me in {self.args.snooze} min", False, "snooze")
            # store rects in widget coordinates (undo the pop transform; card is ~1 when clickable)
            self.btn_rects = {"drank": primary, "snooze": secondary}
        p.restore()

    def draw_button(self, p, r, label, primary, key):
        k = self.k
        hover, down = self.hover == key, self.press == key
        rr = r.translated(0, 1 * k if down else (-1 * k if hover else 0))
        rad = r.height() / 2
        if primary:
            if not down:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(6, 112, 214, 70 if hover else 45))
                p.drawRoundedRect(rr.adjusted(1 * k, 3 * k, -1 * k, 4 * k), rad, rad)
            g = QLinearGradient(rr.topLeft(), rr.bottomLeft())
            top = AQUA.lighter(112) if hover else AQUA
            g.setColorAt(0, top.darker(108) if down else top)
            g.setColorAt(1, AQUA_DEEP.darker(110) if down else AQUA_DEEP)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(rr, rad, rad)
            p.setPen(QPen(QColor(255, 255, 255, 90), max(1.0, 1 * k)))
            p.drawLine(QPointF(rr.left() + rad, rr.top() + 1.2 * k), QPointF(rr.right() - rad, rr.top() + 1.2 * k))
            p.setPen(QColor("#ffffff"))
        else:
            p.setPen(QPen(QColor(8, 38, 61, 60 if hover else 38), max(1.0, 1.2 * k)))
            p.setBrush(QColor(255, 255, 255, 235 if hover else 200))
            p.drawRoundedRect(rr, rad, rad)
            p.setPen(INK)
        p.setFont(self.f_btn)
        p.drawText(rr, Qt.AlignmentFlag.AlignCenter, label)

    # ------------- input
    def _hit(self, pos):
        if self.card < 0.95:
            return None
        for key, r in self.btn_rects.items():
            if r.contains(pos):
                return key
        return None

    def mouseMoveEvent(self, e):
        h = self._hit(e.position())
        if h != self.hover:
            self.hover = h
            self.setCursor(Qt.CursorShape.PointingHandCursor if h else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.press = self._hit(e.position())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            h = self._hit(e.position())
            was, self.press = self.press, None
            if h and h == was:
                self.hover = None
                self.setCursor(Qt.CursorShape.ArrowCursor)
                self.drank() if h == "drank" else self.snooze()
        elif e.button() == Qt.MouseButton.RightButton:
            self.tray.menu.popup(e.globalPosition().toPoint())

    def leaveEvent(self, _):
        self.hover = None


# ---------------------------------------------------------------- tray icon + menu
class Tray(QObject):
    def __init__(self, buddy: Buddy):
        super().__init__(buddy)
        self.b = buddy
        m = QMenu()
        m.addAction("Remind me now", buddy.remind_now)
        m.addAction("Next reminder at...", self.say_next)
        m.addSeparator()
        m.addAction("+1 glass (drank without reminder)", self.plus_one)
        m.addAction("Reset today's count", self.reset)
        m.addSeparator()
        m.addAction("Quit Water Buddy", QApplication.quit)
        self.menu = m

        self.icon = QSystemTrayIcon(QIcon(drop_icon(64)))
        self.icon.setContextMenu(m)
        self.icon.activated.connect(self._activated)
        self.icon.show()

    def _activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.b.remind_now()

    def refresh(self):
        self.icon.setToolTip(f"Water Buddy: {count_text(self.b.stats.get())}")

    def say_next(self):
        t = getattr(self.b, "next_at", None)
        if t and self.b.mode == "hidden":
            self.icon.showMessage("Water Buddy", f"Next water break at {t:%I:%M %p}",
                                  QIcon(drop_icon(64)), 4000)

    def plus_one(self):
        self.b.stats.add()
        self.refresh()

    def reset(self):
        self.b.stats.reset()
        self.refresh()


INSTANCE_KEY = "water-buddy-single-instance"


def take_over_single_instance(app):
    """Only one Water Buddy at a time: a new launch asks the old one to quit."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_KEY)
    if sock.waitForConnected(300):
        sock.write(b"quit")
        sock.flush()
        sock.waitForBytesWritten(300)
        sock.waitForDisconnected(2000)
        time.sleep(0.3)
    QLocalServer.removeServer(INSTANCE_KEY)
    server = QLocalServer(app)
    server.listen(INSTANCE_KEY)

    def on_conn():
        c = server.nextPendingConnection()
        c.waitForReadyRead(500)
        if bytes(c.readAll().data()).startswith(b"quit"):
            app.quit()
    server.newConnection.connect(on_conn)
    app._instance_server = server


def build_app(args):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    take_over_single_instance(app)
    buddy = Buddy(args)
    buddy.tray = Tray(buddy)
    buddy.schedule(3 if args.test else args.every * 60)
    return app, buddy


def main():
    ap = argparse.ArgumentParser(description="Tiny desktop water reminder")
    ap.add_argument("--every", type=float, default=45, help="minutes between reminders (default 45)")
    ap.add_argument("--snooze", type=int, default=5, help="snooze minutes (default 5)")
    ap.add_argument("--scale", type=float, default=0.8, help="character size (default 0.8)")
    ap.add_argument("--walk", type=float, default=240, help="how far he walks onto the screen")
    ap.add_argument("--nag", type=int, default=90, help="seconds before nagging again if ignored")
    ap.add_argument("--test", action="store_true", help="first reminder after 3 seconds")
    app, _ = build_app(ap.parse_args())
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
