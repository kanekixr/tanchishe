#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""贪吃蛇 · Neon Snake —— Tkinter 桌面版。

P1: WASD   P2: 方向键   空格: 暂停   R: 重开   Esc: 菜单   1/2: 模式
"""

from __future__ import annotations

import json
import math
import os
import random
import struct
import sys
import time
import tkinter as tk

try:
    import winsound
except Exception:  # 非 Windows 下静音
    winsound = None

# ---------------------------------------------------------------- 常量
COLS, ROWS, CELL = 28, 20, 30
BOARD_W, BOARD_H = COLS * CELL, ROWS * CELL
PAD = 60
HUD_H = 118
FOOT_H = 74
WIN_W = BOARD_W + PAD * 2
WIN_H = HUD_H + BOARD_H + FOOT_H
SPEED = 0.115

FONT = "Microsoft YaHei UI"
MONO = "Consolas"

C_BG = "#050b16"
C_BOARD = "#071322"
C_GRID = "#0a1a2c"
C_TEXT = "#d7ecff"
C_MUTED = "#63809b"
C_GOLD = "#ffd94a"

P_COLORS = {
    0: {"body": "#22e3ff", "head": "#b6fbff", "glow": "#0a4b5e", "dim": "#0d5568"},
    1: {"body": "#ff3ea5", "head": "#ffc4e3", "glow": "#5c0f36", "dim": "#7a1247"},
}

DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
OPP = {"up": "down", "down": "up", "left": "right", "right": "left"}


def data_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


BEST_FILE = os.path.join(data_dir(), "highscore.json")


def load_best():
    try:
        with open(BEST_FILE, "r", encoding="utf-8") as fh:
            return int(json.load(fh).get("best", 0))
    except Exception:
        return 0


def save_best(value):
    try:
        with open(BEST_FILE, "w", encoding="utf-8") as fh:
            json.dump({"best": int(value)}, fh)
    except Exception:
        pass


def hexmix(a, b, t):
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def rrect(cv, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
           x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def neon_text(cv, x, y, text, font, fill, glow, **kw):
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
        cv.create_text(x + dx, y + dy, text=text, font=font, fill=glow, **kw)
    return cv.create_text(x, y, text=text, font=font, fill=fill, **kw)


# ---------------------------------------------------------------- 音效
class Sfx:
    def __init__(self):
        self.ok = winsound is not None
        self.wavs = {}
        if self.ok:
            try:
                self.wavs = {
                    "start": self._make([(523, 70), (659, 70), (784, 120)]),
                    "eat": self._make([(880, 55), (1318, 90)]),
                    "pause": self._make([(660, 60), (440, 90)]),
                    "over": self._make([(523, 100), (392, 130), (262, 220)]),
                }
            except Exception:
                self.ok = False

    @staticmethod
    def _make(seq, sr=22050, vol=0.30):
        frames = bytearray()
        for freq, ms in seq:
            n = int(sr * ms / 1000)
            for i in range(n):
                t = i / sr
                env = min(1.0, i / 150.0, (n - i) / 400.0)
                s = 0.62 if math.sin(2 * math.pi * freq * t) >= 0 else -0.62
                frames += struct.pack("<h", int(s * env * vol * 32767))
        data = bytes(frames)
        return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE"
                + b"fmt " + struct.pack("<I", 16)
                + struct.pack("<HHIIHH", 1, 1, sr, sr * 2, 2, 16)
                + b"data" + struct.pack("<I", len(data)) + data)

    def play(self, key):
        if not self.ok or key not in self.wavs:
            return
        try:
            winsound.PlaySound(self.wavs[key],
                               winsound.SND_MEMORY | winsound.SND_ASYNC
                               | winsound.SND_NODEFAULT)
        except Exception:
            pass


# ---------------------------------------------------------------- 逻辑
class Player:
    def __init__(self, pid, cells, facing):
        self.pid = pid
        self.cells = cells
        self.facing = facing
        self.pending = facing
        self.alive = True
        self.score = 0


class Game:
    def __init__(self, best=0):
        self.best = best
        self.mode = 1
        self.players = []
        self.food = (0, 0)
        self.state = "menu"
        self.winner = ""
        self.tick = 0

    def start(self, mode):
        self.mode = mode
        y1 = ROWS // 2 - 2
        y2 = ROWS // 2 + 1
        p1 = Player(0, [(6, y1), (5, y1), (4, y1)], "right")
        self.players = [p1]
        if mode == 2:
            self.players.append(Player(1, [(21, y2), (22, y2), (23, y2)], "left"))
        self.food = self._spawn_food()
        self.state = "playing"
        self.winner = ""
        self.tick = 0

    def _occupied(self):
        return {cell for p in self.players for cell in p.cells}

    def _spawn_food(self):
        taken = self._occupied()
        free = [(x, y) for y in range(ROWS) for x in range(COLS) if (x, y) not in taken]
        return random.choice(free) if free else (0, 0)

    def turn(self, pid, direction):
        p = self.players[pid]
        if p.alive and direction != OPP[p.facing]:
            p.pending = direction

    def step(self):
        if self.state != "playing":
            return None
        for p in self.players:
            if p.alive and p.pending != OPP[p.facing]:
                p.facing = p.pending

        heads, eats = {}, {}
        for p in self.players:
            dx, dy = DIRS[p.facing]
            hx, hy = p.cells[0]
            heads[p.pid] = (hx + dx, hy + dy)
            eats[p.pid] = heads[p.pid] == self.food

        occupied = set()
        for p in self.players:
            body = p.cells if eats[p.pid] else p.cells[:-1]
            occupied |= set(body)

        dead = set()
        for p in self.players:
            hx, hy = heads[p.pid]
            if not (0 <= hx < COLS and 0 <= hy < ROWS):
                dead.add(p.pid)
            elif (hx, hy) in occupied:
                dead.add(p.pid)
        if len(self.players) == 2 and heads[0] == heads[1]:
            dead |= {0, 1}

        if dead:
            for p in self.players:
                p.alive = p.pid not in dead
            self.state = "over"
            self._settle()
            return "die"

        for p in self.players:
            p.cells.insert(0, heads[p.pid])
            if eats[p.pid]:
                p.score += 10
            else:
                p.cells.pop()
        self.tick += 1
        if any(eats.values()):
            self.food = self._spawn_food()
            return "eat"
        return None

    def _settle(self):
        if self.mode == 2 and len(self.players) == 2:
            a, b = self.players
            if a.alive != b.alive:
                self.winner = "P1 获胜" if a.alive else "P2 获胜"
            elif a.score > b.score:
                self.winner = "P1 获胜"
            elif b.score > a.score:
                self.winner = "P2 获胜"
            else:
                self.winner = "平局"
        else:
            self.winner = "游戏结束"


# ---------------------------------------------------------------- 界面
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        try:
            self.tk.call("tk", "scaling", 1.0)
        except Exception:
            pass
        self.title("贪吃蛇 · Neon Snake")
        self.configure(bg=C_BG)
        self.resizable(False, False)
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x, y = max(0, (sw - WIN_W) // 2), max(0, (sh - WIN_H) // 2 - 24)
        self.geometry(f"{WIN_W}x{WIN_H}+{x}+{y}")

        try:
            self.iconbitmap(resource_path("snake.ico"))
        except Exception:
            pass

        self.sfx = Sfx()
        self.best = load_best()
        self.game = Game(self.best)
        self.anim = 0.0
        self._last = time.monotonic()

        self.canvas = tk.Canvas(self, width=WIN_W, height=WIN_H, bg=C_BG,
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.build_static()
        self.draw_ui()
        self.bind("<KeyPress>", self.on_key)

        self.after(30, self.loop)
        self.after(80, self.canvas.focus_set)

        auto = os.environ.get("NEON_SNAKE_AUTOSTART")
        if auto in ("1", "2"):
            self.after(400, lambda: self.start(int(auto)))

        shot = os.environ.get("NEON_SNAKE_SHOT")
        if shot:
            delay = int(os.environ.get("NEON_SNAKE_SHOT_DELAY", "1200"))
            self.after(delay, lambda: self._save_shot(shot))

    def _save_shot(self, path):
        try:
            from PIL import ImageGrab
            x, y = self.winfo_rootx(), self.winfo_rooty()
            w, h = self.winfo_width(), self.winfo_height()
            img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
            img.save(path)
            g = self.game
            info = [
                "state=%s mode=%s tick=%s best=%s" % (g.state, g.mode, g.tick, self.best),
                "root=%s,%s size=%s,%s" % (x, y, w, h),
                "env=%r" % {k: v for k, v in os.environ.items() if k.startswith("NEON")},
            ]
            with open(path + ".info", "w", encoding="utf-8") as fh:
                fh.write("\n".join(info))
        finally:
            self.after(150, self.destroy)

    # ---- 静态层
    def build_static(self):
        cv = self.canvas
        cv.delete("static")
        rnd = random.Random(7)
        for _ in range(90):
            sx = rnd.uniform(8, WIN_W - 8)
            sy = rnd.uniform(8, WIN_H - 8)
            if PAD - 20 < sx < PAD + BOARD_W + 20 and HUD_H - 20 < sy < HUD_H + BOARD_H + 20:
                continue
            r = rnd.choice([1, 1, 1, 2])
            cv.create_oval(sx, sy, sx + r, sy + r, fill=rnd.choice(["#0d2438", "#123049", "#183c58"]),
                           outline="", tags="static")

        x0, y0 = PAD, HUD_H
        x1, y1 = x0 + BOARD_W, y0 + BOARD_H
        for p, color in ((14, "#071a2b"), (9, "#0c2c47"), (4, "#134a70")):
            rrect(cv, x0 - p, y0 - p, x1 + p, y1 + p, 20 + p, outline=color, width=2, fill="",
                  tags="static")
        rrect(cv, x0, y0, x1, y1, 14, fill=C_BOARD, outline="#123a5a", width=2, tags="static")

        for i in range(1, COLS):
            gx = x0 + i * CELL
            cv.create_line(gx, y0 + 5, gx, y1 - 5, fill=C_GRID, tags="static")
        for j in range(1, ROWS):
            gy = y0 + j * CELL
            cv.create_line(x0 + 5, gy, x1 - 5, gy, fill=C_GRID, tags="static")

        neon_text(cv, PAD, 34, "N E O N   S N A K E", (MONO, 17, "bold"),
                  "#63f2ff", "#0a3b4a", anchor="w", tags="static")
        cv.create_text(PAD, 60, text="贪吃蛇 · 桌面版", font=(FONT, 9),
                       fill=C_MUTED, anchor="w", tags="static")

        cv.create_text(WIN_W / 2, HUD_H + BOARD_H + 34,
                       text="P1  W A S D          P2  ↑ ← ↓ →          空格 暂停          R 重开          Esc 菜单",
                       font=(FONT, 10), fill=C_MUTED, tags="static")

    # ---- 动态层
    def render(self):
        cv = self.canvas
        cv.delete("dyn")
        self.anim = time.monotonic()
        self.draw_hud()
        g = self.game
        if g.state != "menu":
            self.draw_food()
            for p in g.players:
                self.draw_snake(p)
        cv.tag_raise("ui")

    def draw_hud(self):
        cv = self.canvas
        right = WIN_W - PAD
        best_x = right - 104
        self._chip(best_x, 18, 104, "最高分", self.best, C_GOLD)
        p2_x = best_x - 10 - 90
        p1_x = p2_x - 10 - 90
        p1 = self.game.players[0] if self.game.players else None
        self._chip(p1_x, 18, 90, "P1", p1.score if p1 else 0, P_COLORS[0]["body"])
        if self.game.mode == 2 and len(self.game.players) == 2:
            self._chip(p2_x, 18, 90, "P2", self.game.players[1].score,
                       P_COLORS[1]["body"])

    def _chip(self, x, y, w, label, value, color):
        cv = self.canvas
        rrect(cv, x, y, x + w, y + 46, 10, fill="#081424", outline="#16344d", width=1, tags="dyn")
        cv.create_text(x + 14, y + 23, text=label, anchor="w", font=(FONT, 9, "bold"),
                       fill=color, tags="dyn")
        cv.create_text(x + w - 12, y + 23, text=str(value), anchor="e",
                       font=(MONO, 16, "bold"), fill="#f2fbff", tags="dyn")

    def _cell_xy(self, cx, cy):
        return PAD + cx * CELL, HUD_H + cy * CELL

    def draw_snake(self, p):
        cv = self.canvas
        cs = P_COLORS[p.pid]
        n = max(1, len(p.cells))
        for i, (cx, cy) in enumerate(p.cells):
            x, y = self._cell_xy(cx, cy)
            if i == 0:
                fill = cs["head"]
            else:
                fill = hexmix(cs["body"], cs["dim"], min(0.5, i / n * 0.9))
                if i >= n - 2:
                    fill = hexmix(cs["body"], cs["dim"], 0.55)
            rrect(cv, x + 1, y + 1, x + CELL - 1, y + CELL - 1, 9,
                  outline=cs["glow"], width=5, fill="", tags="dyn")
            rrect(cv, x + 3, y + 3, x + CELL - 3, y + CELL - 3, 7,
                  fill=fill, outline="", tags="dyn")

        hx, hy = p.cells[0]
        x, y = self._cell_xy(hx, hy)
        dx, dy = DIRS[p.facing]
        ccx, ccy = x + CELL / 2 + dx * 5, y + CELL / 2 + dy * 5
        sx, sy = -dy * 6, dx * 6
        for sgn in (1, -1):
            ex, ey = ccx + sx * sgn, ccy + sy * sgn
            cv.create_rectangle(ex - 2.5, ey - 2.5, ex + 2.5, ey + 2.5,
                                fill="#04121c", outline="", tags="dyn")
            cv.create_rectangle(ex - 1.5, ey - 1.5, ex + 0.5, ey + 0.5,
                                fill="#dffbff", outline="", tags="dyn")

    def draw_food(self):
        fx, fy = self.game.food
        x, y = self._cell_xy(fx, fy)
        cx, cy = x + CELL / 2, y + CELL / 2
        pulse = 1.0 + 0.07 * math.sin(self.anim * 5.0)
        r = 8.5 * pulse
        cv = self.canvas
        cv.create_polygon(cx, cy - r - 6, cx + r + 6, cy, cx, cy + r + 6, cx - r - 6, cy,
                          outline="#3f6a0a", width=3, fill="", tags="dyn")
        cv.create_polygon(cx, cy - r, cx + r, cy, cx, cy + r, cx - r, cy,
                          fill="#b8ff3c", outline="#e9ffb0", tags="dyn")
        cv.create_polygon(cx, cy - r * 0.42, cx + r * 0.42, cy, cx, cy + r * 0.42, cx - r * 0.42, cy,
                          fill="#f2ffcf", outline="", tags="dyn")

    # ---- 覆盖层
    def draw_ui(self):
        cv = self.canvas
        cv.delete("ui")
        g = self.game
        if g.state == "menu":
            self._menu()
        elif g.state == "paused":
            self._paused()
        elif g.state == "over":
            self._over()
        cv.tag_raise("ui")

    def _dim(self):
        self.canvas.create_rectangle(PAD, HUD_H, PAD + BOARD_W, HUD_H + BOARD_H,
                                     fill="#02060e", outline="", stipple="gray75", tags="ui")

    def _panel(self, cx, cy, w, h):
        cv = self.canvas
        x0, y0 = cx - w / 2, cy - h / 2
        rrect(cv, x0 - 6, y0 - 6, x0 + w + 6, y0 + h + 6, 26,
              outline="#0b2d45", width=2, fill="", tags="ui")
        rrect(cv, x0, y0, x0 + w, y0 + h, 22, fill="#081422",
              outline="#123a58", width=1, tags="ui")
        return x0, y0

    def _menu(self):
        cv = self.canvas
        self._dim()
        cx, cy = PAD + BOARD_W / 2, HUD_H + BOARD_H / 2
        self._panel(cx, cy, 520, 320)
        cv.create_text(cx, cy - 118, text="N E O N   S N A K E", font=(MONO, 12, "bold"),
                       fill="#2b8fb0", tags="ui")
        neon_text(cv, cx, cy - 70, "贪 吃 蛇", (FONT, 40, "bold"),
                  "#eefaff", "#0e5a6e", tags="ui")
        cv.create_text(cx, cy - 24, text="经典模式 · 撞墙即死 · 吃一颗长一节",
                       font=(FONT, 10), fill=C_MUTED, tags="ui")

        by = cy + 24
        bw, bh, gap = 160, 48, 14
        for label, color, mode in (("单人游戏", P_COLORS[0]["body"], 1),
                                   ("双人游戏", P_COLORS[1]["body"], 2)):
            bx = (cx - gap / 2 - bw / 2) if mode == 1 else (cx + gap / 2 + bw / 2)
            bx -= bw / 2
            tag = "btn%d" % mode
            item = rrect(cv, bx, by, bx + bw, by + bh, 12, fill="#0a1a2b",
                         outline=color, width=2, tags=("ui", tag))
            txt = cv.create_text(bx + bw / 2, by + bh / 2, text=label,
                                 font=(FONT, 12, "bold"), fill="#eaf8ff", tags=("ui", tag))
            self._bind_button(tag, item, txt, mode)
            cv.create_text(bx + bw / 2, by + bh + 17, text="按 %d" % mode,
                           font=(FONT, 8), fill=C_MUTED, tags="ui")

        cv.create_text(cx, cy + 116, text="P1 WASD   ·   P2 方向键   ·   空格 暂停   ·   R 重开",
                       font=(FONT, 9), fill=C_MUTED, tags="ui")
        cv.create_text(cx, cy + 141, text="最高分  %d" % self.best,
                       font=(FONT, 10, "bold"), fill=C_GOLD, tags="ui")

    def _bind_button(self, tag, item, txt, mode):
        cv = self.canvas

        def enter(_):
            cv.itemconfigure(item, fill="#0f2b40")
            cv.itemconfigure(txt, fill="#ffffff")
            cv.config(cursor="hand2")

        def leave(_):
            cv.itemconfigure(item, fill="#0a1a2b")
            cv.itemconfigure(txt, fill="#eaf8ff")
            cv.config(cursor="")

        cv.tag_bind(tag, "<Enter>", enter)
        cv.tag_bind(tag, "<Leave>", leave)
        cv.tag_bind(tag, "<Button-1>", lambda _e: self.start(mode))

    def _paused(self):
        cv = self.canvas
        self._dim()
        cx, cy = PAD + BOARD_W / 2, HUD_H + BOARD_H / 2
        self._panel(cx, cy, 400, 190)
        neon_text(cv, cx, cy - 46, "已 暂 停", (FONT, 26, "bold"),
                  "#eaf8ff", "#0e5a6e", tags="ui")
        cv.create_text(cx, cy + 6, text="空格 / P  继续", font=(FONT, 11), fill=C_TEXT, tags="ui")
        cv.create_text(cx, cy + 38, text="R 重新开始      Esc 返回菜单",
                       font=(FONT, 10), fill=C_MUTED, tags="ui")

    def _over(self):
        cv = self.canvas
        self._dim()
        cx, cy = PAD + BOARD_W / 2, HUD_H + BOARD_H / 2
        self._panel(cx, cy, 460, 250)
        g = self.game
        title = g.winner if g.mode == 2 else "游戏结束"
        color = C_TEXT
        if g.mode == 2:
            color = P_COLORS[0]["body"] if title.startswith("P1") else (
                P_COLORS[1]["body"] if title.startswith("P2") else C_TEXT)
        neon_text(cv, cx, cy - 56, title, (FONT, 30, "bold"), color, "#123a58", tags="ui")

        if g.mode == 2:
            line = "P1  %d      P2  %d" % (g.players[0].score, g.players[1].score)
        else:
            line = "得分  %d" % g.players[0].score
        cv.create_text(cx, cy + 2, text=line, font=(MONO, 15, "bold"), fill="#f2fbff", tags="ui")
        cv.create_text(cx, cy + 34, text="最高分  %d" % self.best,
                       font=(FONT, 10), fill=C_GOLD, tags="ui")
        cv.create_text(cx, cy + 72, text="R  再来一局        Esc  返回菜单",
                       font=(FONT, 10), fill=C_MUTED, tags="ui")

    # ---- 控制
    def start(self, mode):
        self.game.start(mode)
        self._last = time.monotonic()
        self.draw_ui()
        self.sfx.play("start")

    def _steer(self, pid, key):
        self.game.turn(pid, {
            "w": "up", "a": "left", "s": "down", "d": "right",
            "up": "up", "down": "down", "left": "left", "right": "right",
        }[key])

    def on_key(self, ev):
        k, kl = ev.keysym, ev.keysym.lower()
        g = self.game
        if k == "Escape":
            if g.state != "menu":
                g.state = "menu"
                self.draw_ui()
                self.sfx.play("pause")
            return
        if kl == "r":
            if g.state in ("playing", "paused", "over"):
                self.start(g.mode)
            return

        if g.state == "menu":
            if kl in ("1", "space", "return", "kp_enter"):
                self.start(1)
            elif kl == "2":
                self.start(2)
            elif kl in ("w", "a", "s", "d", "up", "down", "left", "right"):
                self.start(1)
                self._steer(0, kl)
            return

        if g.state == "playing":
            if kl in ("space", "p"):
                g.state = "paused"
                self.draw_ui()
                self.sfx.play("pause")
            elif kl in ("w", "a", "s", "d"):
                self._steer(0, kl)
            elif kl in ("up", "down", "left", "right"):
                self._steer(1 if g.mode == 2 else 0, kl)
        elif g.state == "paused":
            if kl in ("space", "p"):
                g.state = "playing"
                self._last = time.monotonic()
                self.draw_ui()
                self.sfx.play("start")
        elif g.state == "over":
            if kl in ("space", "return", "kp_enter"):
                self.start(g.mode)

    def after_over(self):
        top = max(p.score for p in self.game.players)
        if top > self.best:
            self.best = top
            self.game.best = top
            save_best(top)
        self.sfx.play("over")
        self.draw_ui()

    def loop(self):
        g = self.game
        now = time.monotonic()
        if g.state == "playing" and now - self._last >= SPEED:
            res = g.step()
            self._last = now
            if res == "eat":
                self.sfx.play("eat")
            elif res == "die":
                self.after_over()
        self.render()
        self.after(25, self.loop)


# ---------------------------------------------------------------- 自检
def selftest():
    g = Game(0)
    g.start(1)
    assert g.state == "playing" and len(g.players[0].cells) == 3
    p = g.players[0]
    hx, hy = p.cells[0]
    g.food = (hx + 1, hy)
    assert g.step() == "eat" and p.score == 10 and len(p.cells) == 4
    g.turn(0, "left")
    g.food = (0, 0)
    g.step()
    assert p.cells[0] == (hx + 2, hy), p.cells

    g2 = Game(0)
    g2.start(1)
    g2.players[0].cells = [(COLS - 1, 5), (COLS - 2, 5), (COLS - 3, 5)]
    g2.players[0].facing = g2.players[0].pending = "right"
    g2.food = (0, 0)
    assert g2.step() == "die" and g2.players[0].alive is False

    g3 = Game(0)
    g3.start(1)
    g3.players[0].cells = [(5, 5), (5, 6), (6, 6), (6, 5)]
    g3.players[0].facing = g3.players[0].pending = "down"
    g3.food = (0, 0)
    assert g3.step() == "die"

    g4 = Game(0)
    g4.start(2)
    g4.players[0].cells = [(10, 9), (9, 9)]
    g4.players[0].facing = g4.players[0].pending = "right"
    g4.players[1].cells = [(11, 9), (12, 9)]
    g4.players[1].facing = g4.players[1].pending = "left"
    g4.food = (0, 0)
    assert g4.step() == "die" and not g4.players[0].alive and not g4.players[1].alive
    assert g4.winner == "平局"

    g5 = Game(0)
    g5.start(1)
    assert g5.food not in set(g5.players[0].cells)

    g6 = Game(0)
    g6.start(1)
    g6.state = "paused"
    before = list(g6.players[0].cells)
    assert g6.step() is None and g6.players[0].cells == before

    print("SELFTEST OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("neon.snake.desktop")
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
    App().mainloop()


if __name__ == "__main__":
    main()
