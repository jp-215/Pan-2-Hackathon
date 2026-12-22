"""Local mock renderer: turns the sim timeline into real MP4 clips.

This is a schematic PREVISUALIZATION of the simulation (stick figures on a
side-view beach), NOT PAN 2 output — every frame is watermarked accordingly.
It exists so the whole video pipeline (clip chaining, playback, monitor,
pre-render fallback) runs end to end before the hosted PAN 2 API is available,
and as the demo fallback if that instance is slow or down.

Frames are drawn with Pillow and piped raw to ffmpeg (libx264).
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .media import ffmpeg
from .species import SpeciesProfile

W, H = 704, 396
FPS = 24

SKY = (182, 220, 238)
SEA = (62, 140, 170)
SEA_LIGHT = (108, 178, 203)
SAND = (226, 205, 164)
SAND_WET = (205, 183, 146)
INK = (40, 55, 70)
RED = (179, 54, 54)
GREEN = (46, 125, 79)
AMBER = (179, 125, 30)

HORIZON = int(H * 0.42)
GROUND = int(H * 0.80)  # baseline the figures stand on


def _font(size: int):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)
    except OSError:
        return ImageFont.load_default(size)


F_HUD, F_SMALL, F_BIG = _font(15), _font(12), _font(22)


class _Scene:
    """Coordinate mapping + per-run constants for one branch."""

    def __init__(self, result: dict, species: SpeciesProfile):
        self.result = result
        self.species = species
        left = -species.start_distance_m - 4
        right = species.leave_scene_distance_m + 10
        self.scale = (W - 60) / (right - left)
        self.left = left
        self.rule_m = result["enforcement"]["rule_applied"]["min_distance_m"]
        self.shore_x = self.x(species.leave_scene_distance_m + 2)

    def x(self, world: float) -> int:
        return int(30 + (world - self.left) * self.scale)

    def row(self, t: float) -> dict:
        """Interpolated timeline row at sim time t."""
        tl = self.result["timeline"]
        dt = self.result["dt"]
        i = min(t / dt, len(tl) - 1)
        a, b = tl[int(i)], tl[min(int(i) + 1, len(tl) - 1)]
        f = i - int(i)

        def lerp(k):
            if a[k] is None or b[k] is None:
                return a[k] if a[k] is not None else b[k]
            return a[k] + (b[k] - a[k]) * f

        return {
            "t": t,
            "visitor_pos": lerp("visitor_pos"),
            "animal_pos": lerp("animal_pos"),
            "dog_pos": lerp("dog_pos"),
            "visitor_distance_m": lerp("visitor_distance_m"),
            "stress": lerp("stress"),
            "crowd": a["crowd"],
            "behavior": a["behavior"],
            "visitor_action": a["visitor_action"],
        }

    def current_event(self, t: float, window: float = 4.0):
        ev = [e for e in self.result["events"] if e["t"] <= t and t - e["t"] < window]
        return ev[-1]["text"] if ev else None


def _background(d: ImageDraw.ImageDraw, scene: _Scene, t: float):
    d.rectangle([0, 0, W, HORIZON], fill=SKY)
    d.rectangle([0, HORIZON, W, H], fill=SAND)
    d.rectangle([0, HORIZON, W, HORIZON + 14], fill=SEA)  # distant water strip
    # Shoreline wedge on the retreat side, with two animated wave arcs.
    d.polygon([(scene.shore_x, H), (W, HORIZON + 14), (W, H)], fill=SEA_LIGHT)
    for k in (0, 1):
        wob = int(6 * math.sin(t * 2.2 + k * 2.1))
        wx = scene.shore_x + 25 + k * 40 + wob
        d.arc([wx, GROUND - 10 + k * 14, wx + 56, GROUND + 10 + k * 14],
              200, 340, fill=(240, 248, 250), width=3)
    d.rectangle([0, GROUND + 26, W, H], fill=SAND_WET)


def _stick(d, x, y, color=INK, phase=0.0, walking=False, arm_up=False,
           bend=False, hat=None, small=False):
    """A ~34px stick figure standing on baseline y."""
    s = 0.72 if small else 1.0
    head_r = int(5 * s)
    top = y - int(34 * s)
    hx = x
    d.ellipse([hx - head_r, top, hx + head_r, top + 2 * head_r], outline=color, width=2)
    body_top = top + 2 * head_r
    body_bot = y - int(12 * s)
    if bend:
        d.line([hx, body_top, hx + int(10 * s), body_bot], fill=color, width=2)
        hx += int(10 * s)
    else:
        d.line([hx, body_top, hx, body_bot], fill=color, width=2)
    swing = int(5 * s * math.sin(phase * 9)) if walking else int(4 * s)
    d.line([hx, body_bot, hx - swing, y], fill=color, width=2)
    d.line([hx, body_bot, hx + swing, y], fill=color, width=2)
    ay = body_top + int(6 * s)
    if arm_up:
        d.line([hx, ay, hx + int(12 * s), ay - int(12 * s)], fill=color, width=2)
        d.rectangle([hx + int(10 * s), ay - int(17 * s), hx + int(15 * s), ay - int(9 * s)], fill=INK)
    else:
        d.line([hx, ay, hx + int(9 * s), ay + int(8 * s)], fill=color, width=2)
    d.line([x, ay, x - int(9 * s), ay + int(8 * s)], fill=color, width=2)
    if hat:
        d.rectangle([x - head_r - 2, top - 3, x + head_r + 2, top + 1], fill=hat)


def _animal(d, scene: _Scene, row: dict):
    sp = scene.species
    beh = row["behavior"]
    x = scene.x(row["animal_pos"])
    if beh == "left_scene":
        d.line([x - 60, GROUND + 6, scene.shore_x + 30, GROUND + 6], fill=(168, 148, 112), width=5)
        return
    body = [x - 34, GROUND - 20, x + 34, GROUND]
    d.ellipse(body, fill=(126, 126, 126), outline=(90, 90, 90))
    head_lift = {"resting": 0, "alert": 14, "moving_away": 8, "fleeing": 10, "defensive": 26}[beh]
    hx, hy = x - 34, GROUND - 10 - head_lift
    d.ellipse([hx - 11, hy - 11, hx + 11, hy + 11], fill=(126, 126, 126), outline=(90, 90, 90))
    if beh == "defensive":
        d.polygon([(hx - 10, hy + 2), (hx - 22, hy - 2), (hx - 10, hy + 8)], fill=RED)  # open mouth
    if beh in ("moving_away", "fleeing"):
        for k in range(3):
            d.line([x - 48 - k * 8, GROUND - 8 - k * 4, x - 40 - k * 8, GROUND - 8 - k * 4],
                   fill=(150, 150, 150), width=2)
    if scene.result["has_pup"] and beh != "fleeing":
        d.ellipse([x + 20, GROUND - 12, x + 46, GROUND], fill=(60, 60, 60))
    d.text((x - 20, GROUND + 8), beh.replace("_", " "), font=F_SMALL, fill=INK)


def _pup_alone(d, scene: _Scene):
    x = scene.x(0)
    d.ellipse([x + 20, GROUND - 12, x + 46, GROUND], fill=(60, 60, 60))
    d.text((x + 10, GROUND + 8), "pup, alone", font=F_SMALL, fill=RED)


def _people(d, scene: _Scene, row: dict, t: float):
    vx = scene.x(row["visitor_pos"])
    action = row["visitor_action"]
    walking = action in ("approach", "retreat")
    _stick(d, vx, GROUND, phase=t, walking=walking,
           arm_up=(action == "selfie"), bend=(action in ("touch", "feed")))
    d.text((vx - 18, GROUND + 8), scene.species.visitor_noun, font=F_SMALL, fill=INK)

    if scene.result["has_dog"]:
        if row["dog_pos"] is None:  # still leashed at the visitor's side
            dx = vx - 16
            d.line([vx, GROUND - 22, dx, GROUND - 8], fill=(120, 90, 60), width=1)
        else:
            dx = scene.x(row["dog_pos"])
        d.ellipse([dx - 10, GROUND - 10, dx + 10, GROUND], fill=(146, 100, 56))
        d.ellipse([dx - 15, GROUND - 14, dx - 5, GROUND - 4], fill=(146, 100, 56))
        d.line([dx + 9, GROUND - 9, dx + 16, GROUND - 16], fill=(146, 100, 56), width=2)

    for i in range(row["crowd"]):
        _stick(d, vx - 36 - i * 15, GROUND, color=(110, 125, 138),
               small=True, arm_up=(i % 3 == 0))

    arrived = any(e["type"] == "ranger" and e["actor"] == "ranger" and e["t"] <= t
                  for e in scene.result["events"])
    if arrived:
        _stick(d, 46, GROUND, color=GREEN, hat=GREEN)
        d.text((30, GROUND + 8), "ranger", font=F_SMALL, fill=GREEN)


def _buffer_line(d, scene: _Scene, row: dict):
    if row["behavior"] == "left_scene":
        return
    bx = scene.x(row["animal_pos"] - scene.rule_m)
    if bx < 10:
        return
    for y in range(HORIZON + 4, H - 6, 10):
        d.line([bx, y, bx, y + 5], fill=RED, width=1)
    d.text((bx - 34, HORIZON + 6), f"{scene.rule_m:g} m", font=F_SMALL, fill=RED)


def _hud(d, scene: _Scene, row: dict, t: float, clip_label: str):
    d.rectangle([8, 8, 268, 78], fill=(255, 255, 255, 220), outline=(210, 220, 228))
    d.text((16, 12), f"t = {t:4.1f}s   {clip_label}", font=F_HUD, fill=INK)
    d.text((16, 32), f"distance {max(row['visitor_distance_m'], 0):.1f} m   crowd {row['crowd']}",
           font=F_HUD, fill=INK)
    d.text((16, 52), "stress", font=F_SMALL, fill=INK)
    d.rectangle([62, 54, 212, 66], outline=(170, 180, 190))
    frac = max(0.0, min(row["stress"], 1.0))
    color = GREEN if frac < 0.3 else AMBER if frac < 0.6 else RED
    d.rectangle([62, 54, 62 + int(150 * frac), 66], fill=color)
    d.text((W - 232, 10), "SIM PREVIS — not PAN 2", font=F_HUD, fill=RED)
    ev = scene.current_event(t)
    if ev:
        d.rectangle([8, H - 30, W - 8, H - 8], fill=(255, 255, 255))
        d.text((16, H - 27), ev[:96], font=F_SMALL, fill=INK)


def _encode(dest: Path, frames) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest)],
        stdin=subprocess.PIPE,
    )
    for img in frames:
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed encoding {dest}")
    return dest


def render_clip(result: dict, species: SpeciesProfile, clip_start: float,
                clip_end: float, dest: Path) -> Path:
    scene = _Scene(result, species)
    label = f"clip {clip_start:g}–{clip_end:g}s"

    def frames():
        n = int((clip_end - clip_start) * FPS)
        for i in range(n):
            t = clip_start + i / FPS
            img = Image.new("RGB", (W, H))
            d = ImageDraw.Draw(img)
            row = scene.row(t)
            _background(d, scene, t)
            _buffer_line(d, scene, row)
            _animal(d, scene, row)
            if result["has_pup"] and row["behavior"] in ("fleeing", "left_scene"):
                _pup_alone(d, scene)  # the pup stays behind when the mother bolts
            _people(d, scene, row, t)
            _hud(d, scene, row, t, label)
            yield img

    return _encode(dest, frames())


def render_aftermath(result: dict, species: SpeciesProfile, dest: Path,
                     duration: float = 10.0) -> Path:
    scene = _Scene(result, species)
    fled = result["final"]["behavior"] in ("fleeing", "left_scene")
    reported = result["final"]["ranger_reported"]
    rest_row = {"visitor_pos": -species.start_distance_m, "animal_pos": 0.0, "dog_pos": None,
                "visitor_distance_m": species.start_distance_m, "stress": 0.0, "crowd": 0,
                "behavior": "resting", "visitor_action": "observe"}

    def frames():
        for i in range(int(duration * FPS)):
            t = i / FPS
            img = Image.new("RGB", (W, H))
            d = ImageDraw.Draw(img)
            _background(d, scene, t)
            if fled:
                d.line([scene.x(0) - 40, GROUND + 6, scene.shore_x + 30, GROUND + 6],
                       fill=(168, 148, 112), width=5)
                if result["has_pup"]:
                    _pup_alone(d, scene)
                if reported:
                    sx = scene.x(0) - 70
                    d.line([sx, GROUND, sx, GROUND - 34], fill=(120, 90, 60), width=3)
                    d.rectangle([sx - 32, GROUND - 56, sx + 32, GROUND - 32], fill=(248, 244, 232),
                                outline=(120, 90, 60))
                    d.text((sx - 27, GROUND - 53), "PROTECTED\nAREA CLOSED", font=F_SMALL, fill=RED)
                    _stick(d, sx - 50, GROUND, color=GREEN, hat=GREEN)
            else:
                _animal(d, scene, rest_row)
            d.text((16, 14), "HOURS LATER", font=F_BIG, fill=INK)
            d.text((W - 232, 10), "SIM PREVIS — not PAN 2", font=F_HUD, fill=RED)
            d.rectangle([8, H - 30, W - 8, H - 8], fill=(255, 255, 255))
            d.text((16, H - 27), result["ecology"]["hours"][:96], font=F_SMALL, fill=INK)
            yield img

    return _encode(dest, frames())


def render_entry(entry: dict, dest: Path) -> Path:
    """Render one caption entry produced by application_layer.prompts (the pipeline attaches
    the sim result and species to the entry as _result/_species)."""
    result, species = entry["_result"], entry["_species"]
    if entry["_clip_index"] == "aftermath":
        return render_aftermath(result, species, dest, duration=entry["duration_sec"])
    return render_clip(result, species, entry["_clip_start"], entry["_clip_end"], dest)
