"""Compose the lock-screen wallpaper: two-column game grid plus wordmark footer."""
from __future__ import annotations

import calendar
import math
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFilter

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

from . import assets, background
from .config import Config
from .espn import (
    Game,
    games_in_month,
    load_games,
    logo_urls,
    next_month_with_games,
    season_for,
    season_record,
)

SS = 2  # supersample factor; rounded rects alias badly at 1x

Run = Dict[str, object]


class _Canvas:
    """Draws in final-image coordinates onto a supersampled RGBA overlay."""

    def __init__(self, size: Tuple[int, int], ss: int = SS):
        self.ss = ss
        self.layer = Image.new("RGBA", (size[0] * ss, size[1] * ss), (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.layer)

    def font(self, size: float, weight: str = "heavy"):
        return assets.load_font(int(round(size * self.ss)), weight)

    def text_width(self, text: str, font, tracking: float = 0.0) -> float:
        return assets.tracked_width(font, text, tracking * self.ss) / self.ss

    def text_boxed(self, center, text, font, fill, box_w, box_h):
        """Set a line to exactly box_w by box_h, centred on `center`.

        Lines of different character counts cannot share a height and a width
        at the type's own proportions, so each one is drawn and then fitted to
        the box. Every line on the chip then has identical dimensions.
        """
        if not text:
            return
        s = self.ss
        bw, bh = max(1, int(round(box_w * s))), max(1, int(round(box_h * s)))
        pad = int(round(font.size * 0.6)) + 8
        w0 = int(assets.tracked_width(font, text, 0)) + 2 * pad
        h0 = int(font.size * 2.4) + 2 * pad
        tmp = Image.new("RGBA", (max(w0, 8), max(h0, 8)), (0, 0, 0, 0))
        assets.draw_tracked(ImageDraw.Draw(tmp), (pad, h0 / 2.0), text, font,
                            fill, tracking_px=0.0, anchor="lc")
        bb = tmp.getbbox()
        if not bb:
            return
        tmp = tmp.crop(bb).resize((bw, bh), Image.LANCZOS)
        self.layer.alpha_composite(
            tmp, (int(round(center[0] * s - bw / 2.0)),
                  int(round(center[1] * s - bh / 2.0))))

    def ink_box(self, text: str, font):
        """The tight box around a line's painted marks, in layout space.

        font.getbbox is the LAYOUT box, which for horizontal text is the
        advance, not the ink -- FRI's getbbox measured 70.0 where the letters
        actually painted 64.0. The glyph mask's own bbox is the ink, offset
        by the layout box's origin to put the two in the same coordinates.
        """
        key = (getattr(font, "path", ""), font.size, text)
        hit = _INK_BOX.get(key)
        if hit is not None:
            return hit
        try:
            gb = font.getbbox(text)
            mb = font.getmask(text).getbbox()
            box = (gb[0], gb[1], gb[2], gb[3]) if not mb else (
                gb[0] + mb[0], gb[1] + mb[1], gb[0] + mb[2], gb[1] + mb[3])
        except Exception:
            box = None
        _INK_BOX[key] = box
        return box

    def ink_width(self, text: str, font, tracking: float = 0.0) -> float:
        """The width of the marks themselves, not of the advance.

        Side bearings differ per glyph, so FRI's ink is narrower than its
        advance while 02's is not. Squaring on the advance leaves the type
        looking unequal against a rule drawn to that advance.
        """
        if not text:
            return 0.0
        box = self.ink_box(text, font)
        if box is None:
            return self.text_width(text, font, tracking)
        return (box[2] - box[0]
                + tracking * self.ss * (len(text) - 1)) / self.ss

    def ink_vspan(self, text: str, font):
        """Where a line's ink starts and ends vertically, about its anchor.

        Drawn with a centre anchor, a line is centred on the font's line box,
        not on its own marks -- so FRI and 27 sit different distances from a
        rule placed on the geometric middle between them.
        """
        box = self.ink_box(text, font)
        if box is None:
            return 0.0, 0.0
        # draw_tracked's "c" anchor already centres a line on its own ink,
        # so the marks run half their height either side of the anchor.
        half = (box[3] - box[1]) / 2.0
        return -half / self.ss, half / self.ss

    def ink_offset(self, text: str, font, tracking: float = 0.0) -> float:
        """How far the ink's middle sits from the middle of the advance.

        Text is placed on its advance width, but the ink inside that advance
        is not always centred in it -- a 1 carries wide side bearings, so a
        date like 11 reads a couple of pixels left of the day above it.
        """
        if not text:
            return 0.0
        box = self.ink_box(text, font)
        if box is None:
            return 0.0
        x0, x1 = box[0], box[2]
        tr = tracking * self.ss
        n = len(text) - 1
        adv = assets.tracked_width(font, text, tr)
        return ((x0 + x1 + tr * n) / 2.0 - adv / 2.0) / self.ss

    def rounded_rect(self, box, radius, fill=None, outline=None, width=1.0):
        s = self.ss
        self.draw.rounded_rectangle(
            [box[0] * s, box[1] * s, box[2] * s, box[3] * s],
            radius=int(round(radius * s)), fill=fill, outline=outline,
            width=max(1, int(round(width * s))),
        )

    def line(self, p0, p1, fill, width):
        s = self.ss
        self.draw.line([p0[0] * s, p0[1] * s, p1[0] * s, p1[1] * s],
                       fill=fill, width=max(1, int(round(width * s))))

    def arc(self, box, start, end, fill, width):
        s = self.ss
        self.draw.arc([box[0] * s, box[1] * s, box[2] * s, box[3] * s],
                      start, end, fill=fill, width=max(1, int(round(width * s))))

    def rect(self, box, fill):
        s = self.ss
        self.draw.rectangle([box[0] * s, box[1] * s, box[2] * s, box[3] * s], fill=fill)

    def text(self, xy, text, font, fill, tracking=0.0, anchor="lc",
             stroke_width=0.0, stroke_fill=None):
        s = self.ss
        return assets.draw_tracked(
            self.draw, (xy[0] * s, xy[1] * s), text, font, fill,
            tracking_px=tracking * s, anchor=anchor,
            stroke_width=stroke_width * s, stroke_fill=stroke_fill,
        ) / s

    def paste_centered(self, img: Image.Image, center, width: float) -> float:
        s = self.ss
        im = assets.fit_width(img, width * s)
        self.layer.alpha_composite(
            im, (int(round(center[0] * s - im.width / 2.0)),
                 int(round(center[1] * s - im.height / 2.0))))
        return im.height / float(s)

    def flatten_onto(self, base: Image.Image) -> Image.Image:
        small = self.layer.resize(base.size, Image.LANCZOS)
        out = base.convert("RGBA")
        out.alpha_composite(small)
        return out.convert("RGB")


# --- run-based line layout -------------------------------------------------
# A "line" is a sequence of runs (text or colour swatch) laid out left to right
# and centred as a unit, so every chip's contents sit centred in their zone.

def _text_run(c: _Canvas, text: str, size: float, fill, tracking: float = 0.0,
              gap: float = 0.0, stroke: float = 0.0, stroke_fill=None,
              fixed_gap: bool = False, weight: str = "heavy") -> Run:
    font = c.font(size, weight)
    return {"kind": "text", "text": text, "font": font, "fill": fill,
            "tracking": tracking, "gap": gap, "stroke": stroke,
            "stroke_fill": stroke_fill, "fixed_gap": fixed_gap,
            "w": c.text_width(text, font, tracking)}


def _badge_run(c: _Canvas, letter: str, size: float, radius: float, fill, text_fill,
               font_size: float, gap: float = 0.0, fixed_gap: bool = False) -> Run:
    """A filled rounded square with a letter knocked out of it."""
    return {"kind": "badge", "text": letter, "size": size, "radius": radius,
            "fill": fill, "text_fill": text_fill, "font": c.font(font_size),
            "gap": gap, "fixed_gap": fixed_gap, "w": size}


def _swatch_run(width: float, height: float, fill, gap: float = 0.0) -> Run:
    return {"kind": "swatch", "h": height, "fill": fill, "gap": gap, "w": width}


def _runs_width(runs: Sequence[Run]) -> float:
    if not runs:
        return 0.0
    return sum(float(r["w"]) for r in runs) + sum(float(r["gap"]) for r in runs[:-1])


def _fit(factory: Callable[[float], List[Run]], size: float, max_w: float,
         floor: float) -> List[Run]:
    """Build a line, shrinking the type if it would overflow its zone."""
    runs = factory(size)
    total = _runs_width(runs)
    if total > max_w > 0:
        return factory(size * max(floor, max_w / total))
    return runs


def _justify(c: _Canvas, runs: List[Run], target: float) -> List[Run]:
    """Stretch a line to `target` width by opening up its letter-spacing.

    Used to make the date line and the result line exactly the same width, so
    they align flush on both edges instead of each centring independently.
    """
    natural = _runs_width(runs)
    if not runs or natural >= target:
        return runs
    # A run marked fixed_gap keeps its trailing space untouched. The W/L badge
    # uses this: otherwise every bit of slack pools into the single gap after a
    # one-glyph run and the badge drifts away from the score it belongs to.
    stretch = [i for i in range(len(runs) - 1) if not runs[i].get("fixed_gap")]
    gaps = sum(len(str(r["text"])) - 1 for r in runs if r["kind"] == "text")
    gaps += len(stretch)
    if gaps <= 0:
        return runs
    extra = (target - natural) / gaps
    for i, r in enumerate(runs):
        if r["kind"] == "text":
            r["tracking"] = float(r["tracking"]) + extra
            r["w"] = c.text_width(str(r["text"]), r["font"], float(r["tracking"]))
        if i in stretch:
            r["gap"] = float(r["gap"]) + extra
    return runs


def _draw_runs(c: _Canvas, cx: float, cy: float, runs: Sequence[Run],
               align: str = "center") -> None:
    x = cx if align == "left" else cx - _runs_width(runs) / 2.0

    # Sit every run on one baseline. Centring each on its own ink instead makes
    # runs drift apart vertically - "SUN," carries a descending comma while
    # "3/1" has a slash reaching higher, so they end up at different heights.
    top = bot = None
    for r in runs:
        if r["kind"] != "text":
            continue
        font = r["font"]
        asc = font.getmetrics()[0]
        bb = font.getbbox(str(r["text"]))
        t, b = (bb[1] - asc) / float(c.ss), (bb[3] - asc) / float(c.ss)
        top = t if top is None else min(top, t)
        bot = b if bot is None else max(bot, b)
    baseline = cy - (top + bot) / 2.0 if top is not None else cy

    for i, r in enumerate(runs):
        if r["kind"] == "text":
            c.text((x, baseline), r["text"], r["font"], r["fill"],
                   tracking=float(r["tracking"]), anchor="ls",
                   stroke_width=float(r.get("stroke", 0.0)),
                   stroke_fill=r.get("stroke_fill"))
        elif r["kind"] == "badge":
            sz = float(r["size"])
            c.rounded_rect((x, cy - sz / 2.0, x + sz, cy + sz / 2.0),
                           float(r["radius"]), fill=r["fill"])
            c.text((x + sz / 2.0, cy), str(r["text"]), r["font"], r["text_fill"],
                   anchor="mc")
        else:
            hh, ww = float(r["h"]), float(r["w"])
            c.rect((x, cy - hh / 2.0, x + ww, cy + hh / 2.0), fill=r["fill"])
        x += float(r["w"]) + (float(r["gap"]) if i < len(runs) - 1 else 0.0)


def _fmt_date(g: Game):
    """Weekday and date as separate runs, so the gap between them is tunable
    rather than being whatever a space character happens to measure."""
    return (g.start_local.strftime("%a").upper() + ",",
            g.start_local.strftime("%-m/%-d"))


def _fmt_date_style(g: Game, style: str) -> str:
    """One-line date. The month is the same on every chip of a given
    wallpaper, so dropping it is an option worth having."""
    wd = g.start_local.strftime("%a").upper()
    if style == "nocomma":
        return "%s %s" % (wd, g.start_local.strftime("%-m/%-d"))
    if style == "dayonly":
        return "%s, %s" % (wd, g.start_local.strftime("%-d"))
    if style == "nameless":
        return g.start_local.strftime("%-m/%-d")
    if style == "mini":
        # One letter where it is unambiguous, two where it is not.
        short = {"MON": "M", "TUE": "T", "WED": "W", "THU": "TH",
                 "FRI": "F", "SAT": "SA", "SUN": "SU"}[wd]
        return "%s, %s" % (short, g.start_local.strftime("%-m/%-d"))
    return "%s, %s" % (wd, g.start_local.strftime("%-m/%-d"))


def _fmt_time(g: Game) -> str:
    return g.start_local.strftime("%-I:%M %p").upper()


def _chip_lines(c: _Canvas, g: Game, cfg: Config, w: float, h: float, scale: float = 1.0):
    """The four lines of runs in a chip, built at a given type scale.

    Type is sized from chip height, but the zones it has to fit in are sized
    from chip width. When a month's chips are tall relative to their width the
    two disagree, so the scale is solved once per month (see _type_scale) and
    applied to every chip, keeping type identical across the grid.
    """
    lay, pal = cfg.layout, cfg.palette
    boost = lay.pill_text_boost if cfg.marker == "pill" else 1.0

    ds = h * lay.date_size * scale * boost
    weekday, datestr = _fmt_date(g)
    top_left = [_text_run(c, weekday, ds, pal.text, tracking=ds * lay.date_tracking,
                          gap=ds * lay.date_gap),
                _text_run(c, datestr, ds, pal.text, tracking=ds * lay.date_tracking)]

    s = h * lay.time_size * scale * boost
    if g.completed and g.won is not None:
        bs = h * lay.badge_size * scale
        bot_left = [_badge_run(c, "W" if g.won else "L", bs, bs * lay.badge_radius,
                               pal.badge_fill, pal.badge_text, bs * lay.badge_font,
                               gap=s * lay.result_gap, fixed_gap=True)]
        if cfg.show_scores and g.score_line:
            bot_left.append(_text_run(c, g.score_line, s, pal.text, weight="light"))
    elif g.state == "in":
        bot_left = [_text_run(c, "LIVE", s, pal.live, tracking=s * 0.06,
                              gap=s * lay.result_gap, fixed_gap=True)]
        if g.team_score is not None and g.opp_score is not None:
            bot_left.append(_text_run(c, "%d-%d" % (g.team_score, g.opp_score), s,
                                      pal.text_dim, weight="light"))
    else:
        bot_left = [_text_run(c, _fmt_time(g), s, pal.text, weight="light")]

    accent = pal.gold if g.is_home else pal.purple
    if cfg.marker in ("pill", "tag"):
        return top_left, bot_left, None, []
    ts = h * lay.team_size * scale
    team = lambda fill: [_text_run(c, g.opponent, ts, fill,
                                   tracking=ts * lay.team_tracking, weight="light")]

    if cfg.marker == "tint":
        # Colour carries home/away on its own; no word, no swatch.
        return top_left, bot_left, None, team(accent)
    if cfg.marker == "stripe":
        # Home/away moves to a stripe on the chip edge.
        return top_left, bot_left, None, team(pal.text)
    if cfg.marker == "dot":
        return (top_left, bot_left,
                [_swatch_run(h * lay.dot_w * scale, h * lay.dot_h * scale, accent)],
                team(pal.text))

    top_right = [_text_run(c, "vs" if g.is_home else "at", h * lay.vs_size * scale,
                           pal.text, tracking=h * lay.vs_size * scale * lay.vs_tracking,
                           gap=h * lay.dot_gap * scale),
                 _swatch_run(h * lay.dot_w * scale, h * lay.dot_h * scale, accent)]
    return top_left, bot_left, top_right, team(pal.text)


def _tag_metrics(c: _Canvas, cfg: Config, h: float, games: Sequence[Game]):
    """(width, height, letter size) for this month's team tags.

    Sized once for the month so every tag is identical and they form a column.
    A circle is a fixed diameter with the code scaled to fit inside it; a pill
    grows to whatever the widest code needs.
    """
    lay = cfg.layout
    if cfg.marker != "tag":
        return 0.0, 0.0, 0.0

    if lay.tag_shape == "circle":
        d = h * lay.tag_circle                      # the coloured face
        outer = d + 2.0 * d * (lay.tag_ring_contrast + lay.tag_ring_white)
        size = d * lay.tag_letter
        font = c.font(size)
        tr = size * lay.tag_tracking
        widest = max((c.text_width(g.opponent, font, tr) for g in games), default=0.0)
        room = d * lay.tag_fit
        if widest > room > 0:
            size *= room / widest          # shrink the code to sit inside the circle
        return outer, outer, size

    th = h * lay.tag_h
    size = th * lay.tag_letter
    font = c.font(size)
    tr = size * lay.tag_tracking
    widest = max((c.text_width(g.opponent, font, tr) for g in games), default=0.0)
    return widest + th * lay.tag_pad * 2.0, th, size


def _tag_width(c: _Canvas, cfg: Config, h: float, games: Sequence[Game]) -> float:
    return _tag_metrics(c, cfg, h, games)[0]


def _zones(cfg: Config, w: float, tag_w: float = 0.0):
    lay = cfg.layout
    pad = w * lay.pad_x_ratio
    half = w * lay.zone_gap / 2.0
    if cfg.marker == "tag":
        # Text block runs from the left padding to just short of the tag.
        right = w * lay.tag_right_pad
        return (pad, w - right - tag_w - w * lay.tag_gap, w - pad, w - pad)
    if cfg.marker == "pill":
        # One text block; the pill occupies the right edge and is drawn directly.
        pill = w * lay.pill_w + w * lay.pill_gap
        return (pad, w - pad - pill, w - pad, w - pad)
    split = lay.split if cfg.marker == "vs" else lay.split_compact
    lz0 = pad + (w * lay.stripe_w * 1.6 if cfg.marker == "stripe" else 0.0)
    lz1 = w * split - half
    rz0, rz1 = w * split + half, w - pad
    return (lz0, lz1, rz0, rz1)


def _vertical_scale(c: _Canvas, cfg: Config, h: float) -> float:
    """Largest type scale the chip's height allows before the two lines
    collide with each other or with the chip's top and bottom edges."""
    lay = cfg.layout
    cap = lambda f, txt: (f.getbbox(txt)[3] - f.getbbox(txt)[1]) / float(c.ss)
    cap_d = cap(c.font(h * lay.date_size), "SUN")
    cap_s = cap(c.font(h * lay.time_size, "light"), "128")
    if cap_d <= 0 or cap_s <= 0:
        return 1.0
    limits = [
        (lay.line1_y - lay.chip_vpad) * h / (cap_d / 2.0),
        ((1.0 - lay.chip_vpad) - lay.line2_y) * h / (cap_s / 2.0),
        ((lay.line2_y - lay.line1_y) - lay.line_min_gap) * h / (cap_d / 2.0 + cap_s / 2.0),
    ]
    return max(0.2, min(limits))


def _line_target(c: _Canvas, cfg: Config, w: float, h: float,
                 games: Sequence[Game], scale: float, tag_w: float,
                 season: Optional[Sequence[Game]] = None) -> float:
    """The single width every line in the month is set to.

    Anchored to a reference date string so a light month and a heavy one look
    the same, and widened only if some real line is longer than the reference
    (October's "WED, 10/21" is), since lines can be spread but not squeezed.
    """
    lay = cfg.layout
    lz0, lz1, _, _ = _zones(cfg, w, tag_w)

    ds = h * lay.date_size * scale
    ref = lay.ref_line.split()
    font = c.font(ds)
    tracking = ds * lay.date_tracking
    target = sum(c.text_width(part, font, tracking) for part in ref)
    target += ds * lay.date_gap * max(0, len(ref) - 1)

    # Measured across this month only. A season-wide measure made every short
    # date stretch to reach the season's longest ("MON, 10/27"), which read as
    # broken spacing; within one month the dates are near-identical already.
    top = bot = 0.0
    for g in games:
        tl, bl, _, _ = _chip_lines(c, g, cfg, w, h, scale)
        top = max(top, _runs_width(tl))
        bot = max(bot, _runs_width(bl))
    if lay.justify_per_role:
        # Each line matches the same line on every other chip. Forcing the two
        # lines in a chip to match each other instead would make "7:00 PM"
        # stretch to the width of "WED, 10/21" - nearly double - which is what
        # reads as broken spacing.
        return (min(max(target, top), lz1 - lz0), min(bot, lz1 - lz0))
    target = max(target, top, bot)
    return (min(target, lz1 - lz0), min(target, lz1 - lz0))


def _type_scale(c: _Canvas, cfg: Config, w: float, h: float, games: Sequence[Game],
                tag_w: float = 0.0) -> float:
    """Largest uniform type scale that fits both the zone widths and the chip
    height. Deliberately allowed above 1.0: without that the glyphs stay at
    their nominal size and any spare width is absorbed as letter-spacing
    instead, which reads as loose text rather than big text.
    """
    lz0, lz1, rz0, rz1 = _zones(cfg, w, tag_w)
    lw, rw = lz1 - lz0, rz1 - rz0
    scale = _vertical_scale(c, cfg, h)
    for g in games:
        tl, bl, tr, br = _chip_lines(c, g, cfg, w, h, 1.0)
        left = max(_runs_width(tl), _runs_width(bl))
        right = max(_runs_width(tr or []), _runs_width(br))
        if left > 0:
            scale = min(scale, lw / left)
        if right > 0:
            scale = min(scale, rw / right)
    return scale


def _ink_height(c: _Canvas, runs: Sequence[Run]) -> float:
    """Tallest drawn ink in a line, in final pixels."""
    top = bot = 0.0
    for r in runs:
        if r["kind"] == "text":
            bb = r["font"].getbbox(str(r["text"]))
            h = (bb[3] - bb[1]) / float(c.ss)
        elif r["kind"] == "badge":
            h = float(r["size"])
        else:
            h = float(r["h"])
        top = min(top, -h / 2.0)
        bot = max(bot, h / 2.0)
    return bot - top


def _mark_slot(c: _Canvas, cfg: Config, tsz: float, letter: Optional[str] = None):
    """The W/L's font and the width the result line reserves for it.

    A badge reserves its disc's diameter rather than the glyph's width, and
    sets the letter smaller to leave a rim. Both the width solvers and the
    draw go through here, so a line is measured exactly as it is drawn.

    Bare, the slot is that chip's own letter when one is named, and the wider
    of W and L otherwise. The solvers want the wider, so the month's target
    clears the worst case; the draw wants the real one, because reserving W's
    width for an L left the loss lines starting a glyph short of the wins.
    """
    lay = cfg.layout
    badge = lay.played_badge if lay.played_style == "mark" else "none"
    if badge != "none":
        # The letter is sized off the disc, not off the date, so resizing the
        # badge keeps the rim around the letter the same.
        slot = tsz * lay.played_badge_size
        msz = slot * lay.played_badge_letter
        mfont = assets.font_file(lay.logo_mark_font, int(round(msz * c.ss))) or c.font(msz)
    else:
        msz = tsz * lay.logo_mark_size
        mfont = assets.font_file(lay.logo_mark_font, int(round(msz * c.ss))) or c.font(msz)
        slot = (c.text_width(letter, mfont, 0) if letter
                else max(c.text_width("W", mfont, 0), c.text_width("L", mfont, 0)))
    return badge, mfont, slot, msz


def _logo_type_scale(c: _Canvas, cfg: Config, w: float, h: float, games) -> float:
    """One type size for every chip in the month.

    Each chip used to solve its own size against its own spare width, so a team
    with a wider crest zone, or simply a longer date, ended up a different size
    from its neighbour. Taking the tightest chip and applying it to all of them
    keeps the grid even.
    """
    lay = cfg.layout
    worst = 1.0
    base = h * (lay.logo_bare_type if lay.logo_bare else lay.logo_type)
    font = c.font(base)
    for g in games:
        zone = lay.crest_tune.get(g.opponent.upper(), {}).get("zone", lay.logo_bare_zone)
        room = w * (1.0 - zone - lay.logo_bare_gap_l - lay.logo_bare_gap_r)
        top = _fmt_date_style(g, cfg.date_format)
        if g.completed and g.won is not None:
            _, _, slot, _ = _mark_slot(c, cfg, base)
            w_bot = slot + base * lay.logo_mark_gap + c.text_width(g.score_line, font, 0)
        else:
            if g.state == "in":
                bot = "LIVE"
            else:
                bot = (g.start_local.strftime("%-I%p") if lay.time_compact
                       and g.start_local.minute == 0
                       else g.start_local.strftime("%-I:%M%p")).upper()
            w_bot = c.text_width(bot, font, 0)
        widest = max(c.text_width(top, font, 0), w_bot)
        if widest > 0 and room > 0:
            worst = min(worst, room / widest)
    return worst


def _logo_line_width(c: _Canvas, cfg: Config, g: Game, h: float, font, scale: float) -> float:
    """Natural width of a chip's wider line, before any justification."""
    lay = cfg.layout
    top = _fmt_date_style(g, cfg.date_format)
    if g.completed and g.won is not None:
        tsz = h * lay.logo_bare_type * scale
        _, _, slot, _ = _mark_slot(c, cfg, tsz)
        bot = slot + tsz * lay.logo_mark_gap + c.text_width(g.score_line, font, 0)
    elif g.state == "in":
        bot = c.text_width("LIVE", font, 0)
    else:
        txt = (g.start_local.strftime("%-I%p") if lay.time_compact
               and g.start_local.minute == 0
               else g.start_local.strftime("%-I:%M%p")).upper()
        bot = c.text_width(txt, font, 0)
    return max(c.text_width(top, font, 0), bot)


def _logo_line_target(c: _Canvas, cfg: Config, h: float, games, scale: float) -> float:
    """One width for every text block in the month.

    Justifying each chip to its own longer line left the blocks ragged against
    each other: a chip with a short date and a long score came out a different
    width from its neighbour. The month's widest line sets the width for all.
    """
    font = c.font(h * (cfg.layout.logo_bare_type if cfg.layout.logo_bare
                       else cfg.layout.logo_type) * scale)
    return max((_logo_line_width(c, cfg, g, h, font, scale) for g in games), default=0.0)


ACCENT_STYLES = ("accent", "accentdeep", "accentblock", "accenttint", "accentgrad")


def _mix(col, k: float, toward=(0, 0, 0)):
    """Blend a colour toward another, keeping its alpha."""
    return tuple(int(round(col[i] * k + toward[i] * (1.0 - k))) for i in range(3)) + \
        ((col[3],) if len(col) > 3 else (255,))


def _luma(col) -> float:
    return 0.2126 * col[0] + 0.7152 * col[1] + 0.0722 * col[2]


def _ink_on(col, pal):
    """Black on a light body, white on a dark one. Gold and purple sit either
    side of the line, so one rule covers home and away both."""
    return pal.badge_text if _luma(col) > 110 else pal.text


_INK_BOX: dict = {}
_CENTROID: dict = {}


def _ink_centroid(im: Image.Image, key: str):
    """Where a mark's ink actually balances, against its own middle.

    Returned as fractions of the mark's width and height. Centring the
    bounding box centres the artwork's extremes, not its weight -- a mark
    whose mass sits to one side still reads off-centre on the chip.
    """
    if key in _CENTROID:
        return _CENTROID[key]
    a = im.convert("RGBA").getchannel("A")
    w, h = a.size
    step = max(1, min(w, h) // 220)
    a = a.resize((max(1, w // step), max(1, h // step)), Image.BILINEAR)
    px = a.load()
    sw, sh = a.size
    sx = sy = tot = 0.0
    for y in range(sh):
        for x in range(sw):
            v = px[x, y]
            if v > 8:
                sx += x * v
                sy += y * v
                tot += v
    out = (0.0, 0.0) if not tot else (sx / tot / sw - 0.5, sy / tot / sh - 0.5)
    _CENTROID[key] = out
    return out


def _type_span(lay, split_m, w: float):
    """Where the type actually ends on each side, chip-relative.

    The crest has always been placed against the ZONE edges, which are not
    where the letters stop: the left block paints 64px in an 89px zone and
    the right one 85px in a 93px zone, so the air between the type is not
    centred on the chip. Measuring the span itself is what makes the black
    either side of a mark equal.
    """
    (llo, lhi), (rlo, rhi) = _split_zones(lay, w)
    ml = (split_m or {}).get("L") or {}
    tar = ml.get("tar") or 0.0
    if not tar:
        return lhi, rlo
    lcx, rcx = (llo + lhi) / 2.0, (rlo + rhi) / 2.0
    if lay.split_mirror_width:
        inner = (rhi - rlo) * (1.0 - 2.0 * lay.split_pad)
        want = min(tar * lay.split_mirror_gain, inner)
    else:
        want = tar
    return lcx + tar / 2.0, rcx - want / 2.0


def _split_sides(lay):
    """How far in from each side of the chip the crest's window starts.

    Normally that is each block's own zone. But with the mark pinned to the
    chip's centre, a right block wider than the left would crop it
    lopsidedly, so there the tighter side sets both.
    """
    sl, sr = lay.split_left, lay.split_right
    if lay.split_solo:
        # Nothing sits on the right any more, so the crest takes that space
        # instead of centring on the chip and crowding the day and date.
        return sl, lay.split_solo_right
    if lay.split_crest_centre == "chip":
        sl = sr = max(sl, sr)
    return sl, sr


def _split_zones(lay, w: float):
    """Each block's own space, inset from the chip's edge.

    The zones used to run right out to the border, so a block centred in its
    zone sat hard against the side of the chip.
    """
    ins = w * lay.split_inset
    insr = w * (lay.split_inset if lay.split_inset_right < 0
                else lay.split_inset_right)
    return (ins, w * lay.split_left), (w * (1.0 - lay.split_right), w - insr)


def _split_tokens(g: Game, lay) -> dict:
    """What each token in a split mode stands for, for one game."""
    tip = (g.start_local.strftime("%-I%p") if lay.time_compact
           and g.start_local.minute == 0
           else g.start_local.strftime("%-I:%M%p")).upper()
    done = g.completed and g.won is not None
    return {
        "DAY":    g.start_local.strftime("%a").upper(),
        "DATE":   g.start_local.strftime("%-m/%-d"),
        "MON":    g.start_local.strftime("%b").upper(),
        "NUM":    (g.start_local.strftime("%d") if lay.split_pad_num
                   else g.start_local.strftime("%-d")),
        "MONDAY": g.start_local.strftime("%b %-d").upper(),
        "DOTTED": g.start_local.strftime("%-m.%-d"),
        "D1":     g.start_local.strftime("%a")[0].upper(),
        "TIME":   tip,
        "HOUR":   (g.start_local.strftime("%-I")
                   if lay.time_compact and g.start_local.minute == 0
                   else g.start_local.strftime("%-I:%M")),
        "MERID":  g.start_local.strftime("%p").upper(),
        "MIN":    g.start_local.strftime("%M"),
        "HR":     g.start_local.strftime("%-I"),
        "COLONM": ":" + g.start_local.strftime("%M"),
        "VSAT":   "VS" if g.is_home else "AT",
        "HA":     "H" if g.is_home else "A",
        # PST and PDT both read as PT: the daylight letter is noise here.
        "TZ":     ((g.start_local.strftime("%Z") or "PT").upper()[:1] + "T")
                  if len(g.start_local.strftime("%Z") or "") >= 2 else "PT",
        "OPP":    lay.crest_label_code.get(g.opponent.upper(),
                                           g.opponent.upper()),
        "WL":     ("W" if g.won else "L") if done else "",
        "SCORE":  (g.score_line or "") if done else "",
        "US":     str(g.team_score) if done and g.team_score is not None else "",
        "THEM":   str(g.opp_score) if done and g.opp_score is not None else "",
    }


def _split_lines(mode: str, tok: dict):
    """A mode's lines, each keeping the index of the slot it came from."""
    parts = [p for p in mode.split("|") if p != "~"]
    return [(i, " ".join(tok.get(t, t) for t in p.split()).strip())
            for i, p in enumerate(parts)]


def _split_metrics(c: _Canvas, cfg: Config, col_w: float, chip_h: float,
                   games, scale: float):
    """One type size per slot for the whole month.

    Each chip used to solve its own size, so a chip reading WED 3 grew the 3
    a long way to match WED while a chip reading FRI 27 barely grew the 27:
    the date came out a different size on every row. Solving across every
    game fixes one size per slot, and the per-chip tracking still squares a
    block's two lines to a single width.
    """
    lay = cfg.layout
    if not lay.chip_split or not games:
        return None
    (llo, lhi), (rlo, rhi) = _split_zones(lay, col_w)
    base = chip_h * lay.split_date_size * scale
    inner_l = (lhi - llo) * (1.0 - 2.0 * lay.split_pad)
    inner_r = (rhi - rlo) * (1.0 - 2.0 * lay.split_pad)
    done = [g for g in games if g.completed and g.won is not None]
    out = {}
    sides = (("L",  lay.split_left_mode,    inner_l, games),
             ("R",  lay.split_right_mode,   inner_r, games),
             ("Rp", lay.split_right_played, inner_r, done or games))
    if lay.split_square == "rows":
        # One size per row, shared by both blocks, so the top line of the left
        # block and the top line of the right are the same height and sit on
        # the same level. Sizing each line to a common width instead makes the
        # day a different size on every chip -- FRI is narrower than MON, so
        # it has to be set larger to reach the same width -- and that is what
        # leaves WED sitting lower than 7:00.
        base = chip_h * lay.split_date_size * scale
        parts = [t for t in lay.split_ref_left.split("|") if t]
        sz0 = base
        f0 = c.font(sz0)
        while max(c.ink_width(t, f0, 0) for t in parts) > inner_l and sz0 > 4:
            sz0 *= 0.96
            f0 = c.font(sz0)
        nat0 = [c.ink_width(t, f0, 0) for t in parts]
        T = min(max(nat0) * lay.split_box_scale, inner_l, inner_r)
        row_sz = [sz0 * min(T / n, lay.split_square_cap) if n > 0 else sz0
                  for n in nat0]
        for key, mode, inner, pool in sides:
            n_slot = len([p for p in mode.split("|") if p != "~"])
            szs = [row_sz[min(i, len(row_sz) - 1)] for i in range(n_slot)]
            rows = [dict(_split_lines(mode, _split_tokens(g, lay)))
                    for g in pool]
            for i in range(n_slot):
                sz = szs[i]
                while sz > 4 and max([c.ink_width(r.get(i, ""), c.font(sz), 0)
                                      for r in rows] or [0.0]) > inner:
                    sz *= 0.96
                szs[i] = sz
            out[key] = {"sz": szs, "tar": 0.0, "base": base,
                        "square": "rows", "block_w": T}
        if lay.split_rows_track:
            # Every line letterspaced out to the rule's width. The row is
            # first shrunk until its widest string fits, so no line is ever
            # tightened -- MON sets the size and FRI spreads to meet it.
            for i in range(2):
                sz = min([o["sz"][i] for o in out.values()
                          if len(o["sz"]) > i] or [base])
                def _w(sz):
                    return max([c.ink_width(r.get(i, ""), c.font(sz), 0)
                                for key, mode, inner, pool in sides
                                for r in [dict(_split_lines(mode,
                                          _split_tokens(g, lay)))
                                          for g in pool]] or [0.0])
                while sz > 4 and _w(sz) > T:
                    sz *= 0.97
                for o in out.values():
                    if len(o["sz"]) > i:
                        o["sz"][i] = sz
            for o in out.values():
                o["tar"] = T
                o["square"] = "track"
        return out
    if lay.split_square == "box":
        # The reference pair's block is the box every other block fills.
        base = chip_h * lay.split_date_size * scale
        parts = [t for t in lay.split_ref_left.split("|") if t]
        sz0 = base
        f0 = c.font(sz0)
        while max(c.text_width(t, f0, 0) for t in parts) > inner_l and sz0 > 4:
            sz0 *= 0.96
            f0 = c.font(sz0)
        nat0 = [(c.ink_width(t, f0, 0) if lay.split_box_fit == "chip"
                 else c.text_width(t, f0, 0)) for t in parts]
        T = min(max(nat0) * lay.split_box_scale, inner_l, inner_r)
        ref_sz = [sz0 * min(T / n, lay.split_square_cap) if n > 0 else sz0
                  for n in nat0]
        if lay.split_box_fit == "even":
            # One type size for every line: identical heights and identical
            # stroke weight, with each line's own width left alone. Forcing
            # the widths to match as well means scaling the type, which reads
            # as stretched.
            even = base * lay.split_box_scale
            for key, mode, inner, pool in sides:
                n_slot = len([p for p in mode.split("|") if p != "~"])
                out[key] = {"sz": [even] * n_slot, "tar": 0.0, "base": base,
                            "square": "even", "block_w": T}
            return out
        if lay.split_box_fit == "scale":
            bh = chip_h * lay.split_box_h
            for key, mode, inner, pool in sides:
                n_slot = len([p for p in mode.split("|") if p != "~"])
                out[key] = {"sz": [base] * n_slot, "tar": T, "base": base,
                            "square": "scale", "block_w": T, "block_h": bh}
            return out
        fbase = c.font(base)
        for key, mode, inner, pool in sides:
            n_slot = len([p for p in mode.split("|") if p != "~"])
            rows = [dict(_split_lines(mode, _split_tokens(g, lay)))
                    for g in pool]
            meas = (c.ink_width if lay.split_box_fit == "chip"
                    else c.text_width)
            nat = [max([meas(r[i], fbase, 0) for r in rows
                        if r.get(i)] or [0.0]) for i in range(n_slot)]
            szs = []
            for i in range(n_slot):
                if lay.split_roles and i < len(ref_sz):
                    szs.append(ref_sz[i])          # the pair's sizes outright
                elif (key == "L" and i == 0 and lay.split_day_free
                      and ref_sz):
                    szs.append(ref_sz[0])          # the day keeps one size
                elif (key == "R" and lay.split_time_big and i < len(ref_sz)):
                    szs.append(ref_sz[1 - i] if len(ref_sz) > 1 else ref_sz[0])
                elif nat[i] > 0:
                    szs.append(base * min(T / nat[i], lay.split_square_cap))
                else:
                    szs.append(base)
            # Scores keep the box's width for their rule, but are not
            # tracked out to it: a two-digit score would come out as 9 8.
            fit = "chip" if (lay.split_box_fit == "chip"
                             and key != "Rp") else "box"
            out[key] = {"sz": szs, "tar": 0.0 if key == "Rp" else T,
                        "base": base, "square": fit, "block_w": T,
                        "ref": [t for t in lay.split_ref_left.split("|") if t]}
        return out
    if lay.split_square == "block":
        # One width per block: the large line fills it, the small line sits
        # centred under it. Setting every line to the width instead forces
        # the short ones to letterspace (2 7, 9 8), and makes PM larger than
        # 7:00 because it has fewer characters to spend the width on.
        base = chip_h * lay.split_date_size * scale
        f0 = c.font(base)
        want = {"L": lay.split_size_left, "R": lay.split_size_right,
                "Rp": lay.split_size_played_sq}
        T = min(inner_l, inner_r) * lay.split_square_w
        for key, mode, inner, pool in sides:
            n_slot = len([p for p in mode.split("|") if p != "~"])
            rows = [dict(_split_lines(mode, _split_tokens(g, lay)))
                    for g in pool]
            nat = [max([c.text_width(r[i], f0, 0) for r in rows
                        if r.get(i)] or [0.0]) for i in range(n_slot)]
            names = [p.strip() for p in want[key].split("|")]
            big = [i for i in range(n_slot)
                   if i < len(names) and names[i] == "big" and nat[i] > 0]
            big_nat = max([nat[i] for i in big] or [n for n in nat if n > 0]
                          or [1.0])
            big_sz = base * min(T / big_nat, lay.split_square_cap)
            szs = []
            for i in range(n_slot):
                if i in big:
                    szs.append(big_sz)
                else:
                    szs.append(base * min(1.0, T / nat[i]) if nat[i] > 0
                               else base)
            out[key] = {"sz": szs, "tar": 0.0, "base": base,
                        "square": "block", "block_w": T}
        return out
    if lay.split_square in ("month", "chip"):
        # One width for every line, so both blocks and both rules come out the
        # same size. In "month" each slot keeps one size all month and the
        # narrow lines track out to the width; in "chip" each line is sized to
        # the width instead, which letterspaces nothing but lets the day
        # change size between chips.
        base = chip_h * lay.split_date_size * scale
        f0 = c.font(base)
        nat = {}
        for key, mode, inner, pool in sides:
            n_slot = len([p for p in mode.split("|") if p != "~"])
            rows = [dict(_split_lines(mode, _split_tokens(g, lay)))
                    for g in pool]
            nat[key] = [max([c.text_width(r[i], f0, 0) for r in rows
                             if r.get(i)] or [0.0]) for i in range(n_slot)]
        wide = {"L": inner_l, "R": inner_r, "Rp": inner_r}
        if lay.split_square_scope == "both":
            t_of = {k: min(inner_l, inner_r) for k in wide}
        else:
            t_of = dict(wide)
        for key, mode, inner, pool in sides:
            T = t_of[key]
            szs = []
            for n0 in nat[key]:
                k = (T / n0) if n0 > 0 else 1.0
                szs.append(base * min(k, lay.split_square_cap))
            out[key] = {"sz": szs, "tar": T, "base": base,
                        "square": lay.split_square}
        return out
    pat = {"R": lay.split_size_right, "Rp": lay.split_size_played}
    refs = {"L": lay.split_ref_left, "R": lay.split_ref_right, "Rp": ""}
    for key, mode, inner, pool in sides:
        ref = refs[key]
        n_slot = len([p for p in mode.split("|") if p != "~"])
        if ref:
            # Sized off one named pair rather than the month's extremes.
            # Solving from the maxima sized the date against the widest day
            # of the month, so a two-digit date came out far larger than it
            # does on the pair this was designed around.
            rows = [{i: t for i, t in enumerate(ref.split("|")[:n_slot])}]
        else:
            rows = [dict(_split_lines(mode, _split_tokens(g, lay)))
                    for g in pool]
        def _widest(fnt, slot=None):
            ws = [c.text_width(r[i], fnt, 0) for r in rows
                  for i in range(n_slot)
                  if (slot is None or i == slot) and r.get(i)]
            return max(ws) if ws else 0.0
        def _fit(slot):
            sz = base
            f = c.font(sz)
            while _widest(f, slot) > inner and sz > 4:
                sz *= 0.96
                f = c.font(sz)
            return sz, f
        want = pat.get(key, "")
        if want and "L" in out and out["L"]["sz"]:
            # Sized off the left block's own pair, so both sides of the chip
            # carry the same two sizes. Each line is then shrunk if its own
            # content will not fit the zone at that size.
            lo, hi = min(out["L"]["sz"]), max(out["L"]["sz"])
            names = [p.strip() for p in want.split("|")][:n_slot]
            szs = []
            for i in range(n_slot):
                s0 = hi if (i < len(names) and names[i] == "big") else lo
                while s0 > 4 and _widest(c.font(s0), i) > inner:
                    s0 *= 0.96
                szs.append(s0)
            out[key] = {"sz": szs, "tar": 0.0}
            continue
        if not ref:
            # No reference pair: each line is simply fitted on its own. Growing
            # one line to match the other's width is what turned a W into a
            # 78px letter over a 32px score.
            out[key] = {"sz": [_fit(i)[0] for i in range(n_slot)], "tar": 0.0}
            continue
        sz, f = _fit(None)
        nat = [_widest(f, i) for i in range(n_slot)]
        filled = [n for n in nat if n > 0]
        tar = max(filled) if (lay.split_date_match and len(filled) > 1) else 0.0
        szs = []
        for n0 in nat:
            grow = (min(tar / n0, lay.split_date_grow)
                    if n0 > 0 and tar > n0 else 1.0)
            szs.append(sz * grow)
        out[key] = {"sz": szs, "tar": tar}
    return out


def _draw_chip_logo(c: _Canvas, box, g: Game, cfg: Config, scale: float = 1.0,
                    line_target: float = 0.0, is_today: bool = False,
                    split_m: dict | None = None) -> None:
    """Stacked card, drawn to the proportions measured off the reference."""
    lay, pal = cfg.layout, cfg.palette
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    rad = h * lay.logo_radius
    bw = h * lay.logo_border
    off = h * lay.logo_offset
    accent = pal.gold if g.is_home else pal.purple
    crest_at = None          # where the mark landed, for the W/L over it

    played = g.completed and g.won is not None
    # A game underway can drop its text entirely and put the crest in the
    # middle of the chip, so the one in progress reads differently from the
    # fixtures around it without a word being needed.
    crest_only = g.state == "in" and lay.live_style.startswith("crest")
    split = lay.chip_split
    centre_crest = crest_only or split
    style = lay.played_style if played else "none"
    # Home or away stops mattering once the game is over: the cling comes off
    # and the result's own colour carries the chip instead.
    show_accent = not (played and not lay.played_accent)

    # Today's game. Every treatment is one named style, so only one is ever
    # live and the rest cost nothing.
    ts = lay.today_style if is_today else "none"
    ps = lay.today_plate if is_today else "none"
    if ps != "none" and not lay.today_plate_cling:
        # The plate is carrying home/away now, so the corner cling would be
        # saying it twice - the same trade the accent fills make.
        show_accent = False
    if lay.crest_label_accent:
        # Board-wide: every plate carries it, so no chip keeps a cling.
        show_accent = False
    if ts in ACCENT_STYLES:
        # The body is now carrying home/away, so the corner cling would be
        # saying it twice.
        show_accent = False
    # "focus" works the other way round: today is left alone and the other
    # chips still to come are veiled back, so today is what is left at full
    # strength.
    fade_other = (lay.today_style == "focus" and not is_today and not played)

    if ts == "glow":
        # A soft gold bloom under the chip. Drawn into its own layer and
        # blurred, so it reads as light off the chip rather than a second
        # outline round it.
        ss = c.ss
        r = h * lay.today_glow
        gl = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(gl).rounded_rectangle(
            [(x0 - r * 0.45) * ss, (y0 - r * 0.45) * ss,
             (x1 + r * 0.45) * ss, (y1 + r * 0.45) * ss],
            radius=int(round((rad + r * 0.45) * ss)),
            fill=tuple(pal.gold[:3]) + (int(round(255 * lay.today_glow_alpha)),))
        gl = gl.filter(ImageFilter.GaussianBlur(r * ss * 0.5))
        c.layer.alpha_composite(gl)
    elif ts == "halo":
        # The sticker-stack offset stroke, in gold: a second card peeking out
        # from behind this one.
        ho = h * lay.today_halo
        c.rounded_rect((x0 + ho, y0 + ho, x1 + ho, y1 + ho), rad,
                       fill=None, outline=pal.gold, width=bw)

    if lay.logo_accent == "gap" and show_accent:
        # Colour fills the whole offset shape; the chip then masks all of it
        # except the band showing past the chip's bottom and right edges.
        c.rounded_rect((x0 + off, y0 + off, x1 + off, y1 + off), rad, fill=accent)
    elif lay.logo_stack:
        c.rounded_rect((x0 + off, y0 + off, x1 + off, y1 + off), rad,
                       fill=None, outline=pal.chip_border, width=bw)

    quiet = style in ("quiet", "both", "mark", "dimlogo", "bar")
    invert = style == "invert"
    ghost = style == "ghost"
    # the result's own colour: gold for a win, purple for a loss. The bar and
    # cling sit against white or the photo, so they take the deep purple; the
    # W/L sits on the chip's own black and takes the lifted one.
    won_col = pal.gold if g.won else pal.purple
    ink_col = pal.gold if g.won else pal.loss_ink
    txt_col = pal.chip_fill if invert else pal.text
    keyline = pal.chip_border
    if quiet:
        k = lay.played_keyline
        keyline = tuple(int(round(v * k)) for v in pal.chip_border[:3]) + (255,)
    fill = None if ghost else (pal.chip_border if invert else pal.chip_fill)
    if ts == "keyline":
        keyline = pal.gold
    elif ts == "fill":
        fill = lay.today_fill
    elif ts == "invert":
        fill, txt_col = pal.gold, pal.badge_text
    elif ts in ACCENT_STYLES:
        if ts == "accentdeep":
            body = _mix(accent, lay.today_accent_mix)
        elif ts == "accenttint":
            # Laid over the chip's own black rather than replacing it, so the
            # colour reads as a tint of the board's own material.
            body = _mix(accent, lay.today_accent_tint,
                        toward=pal.chip_fill[:3])
        else:
            body = accent
        if lay.today_accent_ink == "white":
            # Held white on purple and gold both. A light accent is mixed
            # back toward black first, or the white has nothing to sit on.
            if _luma(body) > 110 and lay.today_accent_light_mix < 1.0:
                body = _mix(body, lay.today_accent_light_mix)
            txt_col = pal.text
        else:
            txt_col = _ink_on(body, pal)
        fill = body
        if ts == "accentblock":
            # The white border goes too: the chip becomes one solid shape.
            keyline = body
    c.rounded_rect((x0, y0, x1, y1), rad,
                   fill=fill, outline=keyline, width=bw)
    if ts == "accentgrad":
        # The colour deepens away from the bottom-right, so it still reads as
        # having come from the corner the cling used to sit in.
        ss = c.ss
        far = _mix(accent, lay.today_accent_grad, toward=pal.chip_fill[:3])
        gw, gh = 64, 64
        ramp = Image.new("RGBA", (gw, gh))
        pix = ramp.load()
        for gy in range(gh):
            for gx in range(gw):
                t = ((gx / (gw - 1.0)) + (gy / (gh - 1.0))) / 2.0   # 0 at top-left
                pix[gx, gy] = _mix(accent, t, toward=far[:3])
        ramp = ramp.resize((int(round((x1 - x0) * ss)), int(round((y1 - y0) * ss))),
                           Image.BILINEAR)
        gm = Image.new("L", c.layer.size, 0)
        ImageDraw.Draw(gm).rounded_rectangle(
            [x0 * ss, y0 * ss, x1 * ss, y1 * ss], radius=int(round(rad * ss)), fill=255)
        glay = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
        glay.paste(ramp, (int(round(x0 * ss)), int(round(y0 * ss))))
        glay.putalpha(ImageChops.multiply(glay.getchannel("A"), gm))
        c.layer.alpha_composite(glay)
        # The border was covered by the ramp; put it back.
        c.rounded_rect((x0, y0, x1, y1), rad, fill=None, outline=keyline, width=bw)
    if quiet and lay.played_hairline > 0:
        # A hairline standing in for the keyline, which stays dark. It sits
        # where that keyline's INNER edge would be rather than on the chip's
        # outer edge: an upcoming chip measures its black from the inside of
        # an 11px band, so a line on the outer edge left 14px between itself
        # and the crest where the chip beside it had 4.
        hw = h * lay.played_hairline
        ins = (bw - hw) if lay.played_hairline_inset else 0.0
        c.rounded_rect((x0 + ins, y0 + ins, x1 - ins, y1 - ins),
                       max(0.0, rad - ins),
                       fill=None, outline=pal.chip_border, width=hw)

    if lay.logo_accent == "gap" and show_accent:
        # White keyline back on top, so the colour reads as a band between the
        # chip's own border and that stroke.
        c.rounded_rect((x0 + off, y0 + off, x1 + off, y1 + off), rad,
                       fill=None, outline=pal.chip_border, width=bw)

    def _corner():
        """The home/away cling: a band of colour in the bottom-right corner.

        The chip border and the offset stroke are circles about different
        centres, so no single arc follows both: sized to the 45 degree gap it
        overshoots at the ends, sized to the ends it leaves the outer line
        bare at 45. Build the run from the boundaries instead - inside the
        outermost stroke's outer edge, outside the chip border's inner edge -
        keeping only the bottom-right corner of that band.
        """
        ss = c.ss
        tmp = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
        td = ImageDraw.Draw(tmp)
        ox = off if lay.logo_stack else 0.0
        # On a played chip the band matches that chip's hairline, so the colour
        # reads as part of the same thinner frame rather than a leftover.
        aw = (h * lay.played_hairline
              if (quiet and lay.played_accent_hairline) else bw)
        if ox == 0.0:
            # The band replaces a stroke this function's caller already drew on
            # the chip's own bounds, so draw it with the identical call and it
            # lands on that stroke exactly. The grow-and-erase path below has to
            # bleed past both edges to cover antialiasing, and a fixed bleed is
            # a rounding error against the 11px border but a third again on
            # either side of a 1.5px hairline - which put the colour wider than
            # the line it was meant to be part of, and outside the chip's edge.
            td.rounded_rectangle(
                [x0 * ss, y0 * ss, x1 * ss, y1 * ss],
                radius=int(round(rad * ss)), outline=accent,
                width=max(1, int(round(aw * ss))))
        else:
            # Offset shape: the band spans two rounded rects about different
            # centres, so it has to be built by subtraction.
            bleed = 0.6                  # cover antialiasing on both edges
            td.rounded_rectangle(
                [(x0 + ox - bleed) * ss, (y0 + ox - bleed) * ss,
                 (x1 + ox + bleed) * ss, (y1 + ox + bleed) * ss],
                radius=int(round((rad + bleed) * ss)), fill=accent)
            inner = aw + bleed           # erase BEYOND the stroke, not into it
            td.rounded_rectangle(
                [(x0 + inner) * ss, (y0 + inner) * ss,
                 (x1 - inner) * ss, (y1 - inner) * ss],
                radius=int(round(max(0.0, rad - inner) * ss)), fill=(0, 0, 0, 0))
        # Keep the bottom-right corner only.
        ccx, ccy = (x1 - rad) * ss, (y1 - rad) * ss
        td.rectangle([0, 0, ccx, tmp.size[1]], fill=(0, 0, 0, 0))
        td.rectangle([0, 0, tmp.size[0], ccy], fill=(0, 0, 0, 0))
        c.layer.alpha_composite(tmp)

    # A played chip's cling can wait until after the veil, so the one spot of
    # colour keeps its strength while everything round it recedes.
    corner = lay.logo_accent == "corner" and show_accent
    late_corner = corner and played and lay.played_accent_over_dim
    if corner and not late_corner:
        _corner()

    if crest_only and lay.live_style == "crest_cursive":
        # The word laid right across the chip in a script face, behind the
        # mark, so a game in progress is signalled by the chip itself rather
        # than by a line of type where the time would be.
        ss = c.ss
        lf = assets.font_file(lay.live_cursive_font,
                              int(round(h * lay.live_cursive_size * ss)))
        if lf is not None:
            band = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
            ImageDraw.Draw(band).text(
                ((x0 + w / 2.0) * ss, ((y0 + y1) / 2.0) * ss),
                lay.live_cursive_word, font=lf, anchor="mm",
                fill=tuple(pal.chip_border[:3])
                     + (int(round(255 * lay.live_cursive_alpha)),))
            keep = Image.new("L", c.layer.size, 0)
            ImageDraw.Draw(keep).rounded_rectangle(
                [(x0 + bw) * ss, (y0 + bw) * ss, (x1 - bw) * ss, (y1 - bw) * ss],
                radius=int(round(max(0.0, rad - bw) * ss)), fill=255)
            band.putalpha(ImageChops.multiply(band.getchannel("A"), keep))
            c.layer.alpha_composite(band)

    # The disc, unless the crest is standing on its own.
    bare = lay.logo_bare
    d = h * (lay.logo_bare_size if bare else lay.logo_disc)
    # Centre the mark on its own zone. A fixed fraction of the chip put the
    # teams given a wider zone off centre inside it, so their marks sat further
    # right than everyone else's.
    zone_f = lay.crest_tune.get(g.opponent.upper(), {}).get("zone", lay.logo_bare_zone)
    # A finished game can mirror the chip, so the eye sorts played from upcoming
    # before reading a word of it.
    swap = bare and lay.logo_swap_played and g.completed and g.won is not None
    if swap:
        bare_cx, lean = 1.0 - zone_f / 2.0, -lay.logo_bare_dx
    else:
        bare_cx, lean = zone_f / 2.0, (0.0 if lay.logo_bare_flush else lay.logo_bare_dx)
    dcx, dcy = x0 + w * (bare_cx if bare else lay.logo_disc_cx), (y0 + y1) / 2.0
    if lay.logo_accent == "ring":
        # Home/away reads as a colour ring around the disc.
        od = d + 2.0 * h * lay.logo_ring_w
        c.rounded_rect((dcx - od / 2.0, dcy - od / 2.0, dcx + od / 2.0, dcy + od / 2.0),
                       od / 2.0, fill=accent)
    as_disc = None if bare else lay.crest_as_disc.get(g.opponent.upper())
    if bare:
        pass                      # no disc: the mark is the whole left zone
    elif lay.logo_disc_invert:
        # Dark disc, thin white keyline, white letters.
        c.rounded_rect((dcx - d / 2.0, dcy - d / 2.0, dcx + d / 2.0, dcy + d / 2.0),
                       d / 2.0, fill=pal.chip_fill,
                       outline=pal.chip_border, width=d * lay.logo_disc_border)
    else:
        c.rounded_rect((dcx - d / 2.0, dcy - d / 2.0, dcx + d / 2.0, dcy + d / 2.0),
                       d / 2.0, fill=pal.chip_border)
    drawn = False
    if lay.logo_disc_mode == "crest":
        # A hand-picked mark on disk wins; ESPN's secondary is the fallback.
        tune = lay.crest_tune.get(g.opponent.upper(), {})
        crest = assets.crest_image(g.opponent, lay.crest_dir)
        if crest is None and g.crest:
            crest = assets.remote_image(g.crest)
        if crest is not None and bare:
            # Deliberately oversized: the mark runs past the chip's edges and is
            # cut by them, so it reads as a crop of the logo rather than a logo
            # placed inside a box. Clipped to the chip's inner edge so it never
            # spills onto the wallpaper.
            ss = c.ss
            tmp = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
            if lay.logo_bare_ring > 0:
                rd = h * lay.logo_bare_ring
                rw = max(1, int(round(rd * lay.logo_bare_ring_w * ss)))
                ImageDraw.Draw(tmp).ellipse(
                    [(dcx - rd / 2.0) * ss, (dcy - rd / 2.0) * ss,
                     (dcx + rd / 2.0) * ss, (dcy + rd / 2.0) * ss],
                    outline=pal.chip_border, width=rw)
                size = rd * lay.logo_bare_in_ring
            else:
                # Every mark is drawn to the same width, so a wide logo and a
                # round one occupy the same span and their edges line up. Height
                # follows from the mark's own proportions, capped so a tall one
                # is not cut off.
                room = w * tune.get("mark_zone", tune.get("zone", lay.logo_bare_zone))
                if split:
                    # Measure against the middle, not the crest's usual zone,
                    # so a scale of 1.0 fills the gap between the type exactly
                    # and nothing is sliced down the side.
                    if lay.split_crest_centre == "type":
                        t_l, t_r = _type_span(lay, split_m, w)
                        gap_w = t_r - t_l
                    else:
                        sl_, sr_ = _split_sides(lay)
                        gap_w = w * (1.0 - sl_ - sr_)
                    # Never wider than the window it is shown through: the
                    # buffer narrows that window, and a mark sized to the raw
                    # gap was simply cropped harder as the buffer grew rather
                    # than scaling with it.
                    room = min(gap_w - 2.0 * h * lay.split_crest_margin,
                               gap_w - 2.0 * w * lay.split_crest_buffer)
                by_w = room * crest.height / crest.width
                if crest_only:
                    size = by_w * lay.live_crest_grow
                elif split and lay.split_crest_contain:
                    # Held inside the gap on both axes. by_w is the height the
                    # mark would take if it filled the gap's width, so a tall
                    # mark needs the chip's own height as the other limit.
                    room_h = h * (1.0 - 2.0 * lay.split_crest_margin)
                    size = min(by_w, room_h) * lay.split_crest_grow
                elif split:
                    size = by_w * lay.split_crest_grow * tune.get("sz", 1.0)
                elif lay.logo_bare_flush:
                    # Exactly the zone's width, whatever that costs in height,
                    # times whatever this mark was tuned to. No cap: a cap
                    # leaves a mark short of the zone line.
                    size = by_w * tune.get("grow", lay.logo_bare_grow)
                else:
                    size = min(by_w, h * tune.get("bleed", lay.logo_bare_size))
                # "zoom" pushes a mark past its zone so the zone's own crop
                # takes the sides. A short, wide mark reads small at the width
                # everyone shares; zooming it fills the chip's height instead,
                # and the crop keeps its rendered width identical to the rest.
                if not lay.logo_bare_flush:
                    size *= tune.get("zoom", 1.0)
            k = (size / crest.height if lay.logo_bare_fill_height and not lay.logo_bare_ring
                 else size / max(crest.width, crest.height))
            cw_, ch_ = max(1, int(crest.width * k * ss)), max(1, int(crest.height * k * ss))
            m = crest.resize((cw_, ch_), Image.LANCZOS)
            if lay.logo_bare_flush and tune.get("grow", lay.logo_bare_grow) > 1.0:
                # Pin the right edge to the zone line and let the growth spill
                # left, where the chip's own edge takes it. Nothing is ever
                # cut off the right, and every mark ends at the same x.
                mx = (x0 + w * zone_f) * ss - cw_ + h * tune.get("dx", 0.0) * ss
            if split:
                # Centre on the gap between the type, not on the chip: the two
                # zones are different widths, so the chip's middle sits right
                # of the gap's middle and the mark would clip the time.
                if lay.split_crest_centre == "type":
                    t_l, t_r = _type_span(lay, split_m, w)
                    mid = x0 + (t_l + t_r) / 2.0
                elif lay.split_solo:
                    # Centred in the space left over once the day and date
                    # have theirs, so the mark sits right and the text gets
                    # room, instead of both fighting over the middle.
                    mid = x0 + w * lay.split_left + w * (
                        1.0 - lay.split_left - lay.split_solo_right) / 2.0
                elif lay.split_crest_centre == "chip":
                    mid = x0 + w / 2.0
                else:
                    mid = x0 + w * lay.split_left + w * (
                        1.0 - lay.split_left - lay.split_right) / 2.0
                mx = (mid + h * tune.get("sx", 0.0)) * ss - cw_ / 2.0
            elif centre_crest:
                mx = (x0 + w / 2.0) * ss - cw_ / 2.0
            elif lay.logo_bare_flush:
                # Smaller than the zone: nothing to crop, so centre it in the
                # zone rather than leaving it hard against one side.
                mx = ((x0 + w * zone_f / 2.0 + h * tune.get("dx", 0.0)) * ss
                      - cw_ / 2.0)
            else:
                mx = (dcx + h * (lean + tune.get("dx", 0.0))) * ss - cw_ / 2.0
            # The per-team dy was measured against the old layout, where the
            # mark bled past the chip and the nudge decided which part of it
            # showed. Contained in the gap there is nothing to crop, and the
            # nudge only pushes the mark off centre and back into the chip's
            # edge.
            my_off = 0.0 if (split and lay.split_crest_contain) \
                else h * tune.get("dy", 0.0)
            if split:
                # The legacy dx/dy/optical were measured for the contained
                # layout; here the mark is cropped by the window instead, so
                # it carries its own nudge and zoom.
                my_off = h * tune.get("sy", 0.0)
            opt = tune.get("optical")
            if split and opt:
                ox, oy = _ink_centroid(crest, g.opponent.upper())
                mx -= ox * cw_
                if opt != "x":
                    my_off -= oy * ch_ / float(ss)
            tmp.alpha_composite(
                m, (int(round(mx)),
                    int(round((dcy + my_off) * ss - ch_ / 2.0))))
            crest_at = ((mx + cw_ / 2.0) / float(ss), dcy + my_off)
            mask = Image.new("L", c.layer.size, 0)
            # Held off the chip's own keyline, so the mark never runs into the
            # white border it is cut by.
            inset = bw * 0.5 + (h * lay.split_crest_pad if split else 0.0)
            md = ImageDraw.Draw(mask)
            md.rounded_rectangle(
                [(x0 + inset) * ss, (y0 + inset) * ss, (x1 - inset) * ss, (y1 - inset) * ss],
                radius=int(round(max(0.0, rad - inset) * ss)), fill=255)
            if lay.logo_bare_fill_height and not lay.logo_bare_ring:
                # Crop the width to the crest's own zone, the way the chip's
                # top and bottom crop its height. A crest that has the chip to
                # itself keeps the full width instead.
                if split:
                    # Fence it into the middle, so the day, date and time
                    # either side are never run over. Cutting with two plain
                    # rectangles leaves the mark with square sides; a rounded
                    # window gives it ends that answer the chip's own.
                    buf = w * lay.split_crest_buffer
                    if lay.split_crest_centre == "type":
                        t_l, t_r = _type_span(lay, split_m, w)
                        lf = (x0 + t_l + buf) * ss
                        rt = (x0 + t_r - buf) * ss
                    else:
                        sl_, sr_ = _split_sides(lay)
                        lf = (x0 + w * sl_ + buf) * ss
                        rt = (x1 - w * sr_ - buf) * ss
                    if lay.split_crest_arc > 0:
                        # Each side is a single arc running the chip's whole
                        # height, so the mark is held between two brackets
                        # rather than inside a rounded box.
                        import math as _m
                        top, bot = (y0 + inset) * ss, (y1 - inset) * ss
                        mcy = (top + bot) / 2.0
                        half = (bot - top) / 2.0
                        rr = max(half, h * lay.split_crest_arc * ss)
                        pts_l, pts_r = [], []
                        for n in range(41):
                            yy = top + (bot - top) * n / 40.0
                            dx = rr - _m.sqrt(max(0.0, rr * rr
                                                  - (yy - mcy) ** 2))
                            pts_l.append((lf + dx, yy))
                            pts_r.append((rt - dx, yy))
                        win = Image.new("L", c.layer.size, 0)
                        ImageDraw.Draw(win).polygon(
                            pts_l + list(reversed(pts_r)), fill=255)
                        mask = ImageChops.multiply(mask, win)
                        md = ImageDraw.Draw(mask)
                    elif lay.split_crest_round > 0:
                        win = Image.new("L", c.layer.size, 0)
                        ImageDraw.Draw(win).rounded_rectangle(
                            [lf, (y0 + inset) * ss, rt, (y1 - inset) * ss],
                            radius=int(round(h * lay.split_crest_round * ss)),
                            fill=255)
                        mask = ImageChops.multiply(mask, win)
                        md = ImageDraw.Draw(mask)
                    else:
                        md.rectangle([0, 0, lf, c.layer.size[1]], fill=0)
                        md.rectangle([rt, 0, c.layer.size[0],
                                      c.layer.size[1]], fill=0)
                elif crest_only:
                    pass
                elif swap:
                    md.rectangle([0, 0, (x1 - w * zone_f) * ss, c.layer.size[1]], fill=0)
                else:
                    md.rectangle([(x0 + w * tune.get("mark_zone", zone_f)) * ss, 0,
                                  c.layer.size[0], c.layer.size[1]], fill=0)
            tmp.putalpha(ImageChops.multiply(tmp.getchannel("A"), mask))
            recolour = None
            if invert:
                recolour = pal.chip_fill
            elif ts == "crest":
                recolour = pal.gold
            elif (ts in ACCENT_STYLES and lay.today_accent_crest == "ink"
                  and txt_col != pal.text):
                # Opt-in only. Left alone, the mark is the same artwork here
                # as on every other chip, which is the point of it.
                recolour = txt_col
            elif ts == "invert":
                # The mark is white; on a gold chip it would disappear, so it
                # takes the chip's own ink colour instead.
                recolour = pal.badge_text
            if recolour is not None:
                solid = Image.new("RGBA", tmp.size, tuple(recolour[:3]) + (255,))
                solid.putalpha(tmp.getchannel("A"))
                tmp = solid
            elif style == "dimlogo":
                a = tmp.getchannel("A").point(
                    lambda v: int(v * (1.0 - lay.played_dim)))
                tmp.putalpha(a)
            c.layer.alpha_composite(tmp)
            drawn = True
        elif crest is not None and as_disc:
            # Size by how far the ink reaches, so the mark's own rim lands on the
            # disc's rim however wide or tall its bounding box happens to be.
            k = (d / 2.0) * as_disc / assets.ink_radius(crest)
            c.paste_centered(crest,
                             (dcx + d * tune.get("dx", 0.0), dcy + d * tune.get("dy", 0.0)),
                             crest.width * k)
            drawn = True
        elif crest is not None:
            # Fit inside the keyline by whichever dimension binds.
            inner_d = d if bare else d - 2.0 * (
                d * lay.logo_disc_border if lay.logo_disc_invert else 0.0)
            room = inner_d * (1.0 if bare else tune.get("fit", lay.logo_crest_fit))
            k = min(room / crest.width, room / crest.height)
            c.paste_centered(crest,
                             (dcx + d * tune.get("dx", 0.0), dcy + d * tune.get("dy", 0.0)),
                             crest.width * k)
            drawn = True

    if not drawn:
        csz = h * lay.logo_code
        cfont = assets.font_file(lay.logo_code_font, int(round(csz * c.ss))) or c.font(csz)
        inner_d = d - 2.0 * (d * lay.logo_disc_border if lay.logo_disc_invert else 0.0)
        while c.text_width(g.opponent, cfont, 0) > inner_d * lay.logo_code_fit and csz > 4:
            csz *= 0.94
            cfont = assets.font_file(lay.logo_code_font,
                                     int(round(csz * c.ss))) or c.font(csz)
        c.text((dcx, dcy), g.opponent, cfont,
               pal.text if lay.logo_disc_invert else pal.badge_text, anchor="mc")

    def _crest_mark():
        """A W or L on the crest, for a game already played."""
        st = lay.played_crest_mark
        if st == "none" or g.won is None:
            return
        if lay.played_crest_mark_anchor != "chip" and crest_at is None:
            return
        def _rim_col():
            r = lay.played_crest_mark_rim_ink
            if r == "flip":
                return pal.purple if g.won else pal.gold
            if r == "result":
                return pal.gold if g.won else pal.purple
            if r == "black":
                return (0, 0, 0, 255)
            return pal.chip_border

        # The chip's own middle, not the artwork's: anchored to the crest
        # the plate inherited every team's sx/sy, so Detroit's came out 26px
        # low and Phoenix's 11px left of where every other one sat.
        cx_, cy_ = ((x0 + w / 2.0, y0 + h / 2.0)
                    if lay.played_crest_mark_anchor == "chip" else crest_at)
        cx_ += h * lay.played_crest_mark_dx
        cy_ += h * lay.played_crest_mark_dy
        col = pal.gold if g.won else pal.purple
        letter = "W" if g.won else "L"
        badge_col = {"white": pal.chip_border,
                     "black": (0, 0, 0, 220)}.get(
                         lay.played_crest_mark_badge, col)
        if lay.played_crest_mark_ink == "flip":
            # The other Lakers colour, so the letter is never white on gold.
            ink_col = pal.purple if g.won else pal.gold
            if lay.played_crest_mark_badge in ("white", "black"):
                ink_col = col
        elif lay.played_crest_mark_ink == "result":
            ink_col = col
        elif lay.played_crest_mark_ink == "black":
            ink_col = (0, 0, 0, 255)
        else:
            ink_col = pal.text
        d = h * lay.played_crest_mark_size
        box = (cx_ - d / 2.0, cy_ - d / 2.0, cx_ + d / 2.0, cy_ + d / 2.0)
        # A square badge keeps the chip's own corner language; a circle
        # answers the crests, which are mostly round.
        rr = d / 2.0 if lay.played_crest_mark_shape == "circle" else d * 0.240
        lsz = d * lay.played_crest_mark_letter

        if st == "knockout":
            # The letter is cut OUT of the badge, so the crest shows through
            # it. A filled letter on a filled badge says the same thing twice.
            ss2 = c.ss
            lay_ = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay_)
            ld.rounded_rectangle(
                [box[0] * ss2, box[1] * ss2, box[2] * ss2, box[3] * ss2],
                radius=int(round(rr * ss2)), fill=badge_col)
            cut = Image.new("L", c.layer.size, 255)
            assets.draw_tracked(ImageDraw.Draw(cut),
                                (cx_ * ss2, cy_ * ss2), letter,
                                c.font(lsz), 0, tracking_px=0.0, anchor="mc")
            lay_.putalpha(ImageChops.multiply(lay_.getchannel("A"), cut))
            c.layer.alpha_composite(lay_)
            return

        if lay.played_crest_mark_gap > 0 and st in ("fill", "disc", "dot"):
            # A black ring just outside the badge, the same idea as the
            # buffer that holds the crest off the type: it stops a badge
            # from fusing with whatever part of the mark it lands on.
            gp = d * lay.played_crest_mark_gap
            c.rounded_rect((box[0] - gp, box[1] - gp, box[2] + gp,
                            box[3] + gp), rr + gp, fill=(0, 0, 0, 255))
        if lay.played_crest_mark_opacity < 1.0:
            badge_col = badge_col[:3] + (
                int(round(255 * lay.played_crest_mark_opacity)),)
        if st == "plate":
            # The old three-letter plate, carrying one letter: a black body
            # with a white keyline outside it, rounded like the chip itself.
            pw2 = h * lay.played_crest_mark_plate_w
            ph2 = h * lay.played_crest_mark_plate_h
            pbox = (cx_ - pw2 / 2.0, cy_ - ph2 / 2.0,
                    cx_ + pw2 / 2.0, cy_ + ph2 / 2.0)
            prr = ph2 * lay.crest_label_radius
            flip = pal.purple if g.won else pal.gold
            pick = {"result": col, "flip": flip, "white": pal.chip_border,
                    "black": (0, 0, 0, 255)}
            body = pick.get(lay.played_crest_mark_plate_body,
                            pal.chip_fill[:3] + (255,))
            ring = lay.played_crest_mark_plate_ring
            gw2 = (ph2 * lay.crest_label_ring
                   * lay.played_crest_mark_plate_ring_w) if ring != "none" \
                else 0.0
            if gw2 > 0:
                c.rounded_rect((pbox[0] - gw2, pbox[1] - gw2,
                                pbox[2] + gw2, pbox[3] + gw2),
                               prr + gw2, fill=pick.get(ring, pal.chip_border))
            c.rounded_rect(pbox, prr, fill=body)
            c.text((cx_, cy_), letter,
                   c.font(ph2 * lay.played_crest_mark_letter), ink_col,
                   anchor="mc")
            return
        ink, sw = ink_col, 0.0
        if st == "dot":
            # No letter at all: the colour alone says win or loss.
            c.rounded_rect(box, rr, fill=badge_col)
            if lay.played_crest_mark_rim > 0:
                c.rounded_rect(box, rr, fill=None, outline=_rim_col(),
                               width=d * lay.played_crest_mark_rim)
            return
        if st == "ghost":
            # No badge at all: the letter itself, large and held back, so the
            # mark still reads through it.
            a = int(round(255 * lay.played_crest_mark_alpha))
            c.text((cx_, cy_), letter, c.font(d), col[:3] + (a,),
                   anchor="mc")
            return
        if st == "disc":
            c.rounded_rect(box, rr, fill=pal.chip_border)
        elif st == "fill":
            if lay.played_crest_mark_rim > 0:
                c.rounded_rect(box, rr, fill=_rim_col())
                r2 = d * lay.played_crest_mark_rim
                box = (box[0] + r2, box[1] + r2, box[2] - r2, box[3] - r2)
                rr = max(0.0, rr - r2)
            c.rounded_rect(box, rr, fill=badge_col)
        elif st == "shade":
            c.rounded_rect(box, rr, fill=(0, 0, 0, 220))
            ink = pal.text
        elif st == "ring":
            c.rounded_rect(box, rr, fill=None, outline=col,
                           width=d * 0.090)
        if st == "bare":
            # Nothing behind it, so it needs its own separation from the
            # artwork it is sitting on.
            sw = lsz * lay.played_crest_mark_stroke
        c.text((cx_, cy_), letter, c.font(lsz), ink,
               anchor="mc", stroke_width=sw, stroke_fill=(0, 0, 0, 255))

    def _veil():
        """Fade the finished chip back, so the games still to come read first."""
        ss = c.ss
        v = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(v).rounded_rectangle(
            [x0 * ss, y0 * ss, x1 * ss, y1 * ss], radius=int(round(rad * ss)),
            fill=(0, 0, 0, int(round(255 * lay.played_dim))))
        c.layer.alpha_composite(v)

    # Laid down before the text it should not touch, or after it when the whole
    # chip is meant to recede together.
    dimming = played and lay.played_style in ("dim", "both")
    if dimming and not lay.played_dim_text:
        _veil()

    if style == "bar":
        ss = c.ss
        bar = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
        bd = ImageDraw.Draw(bar)
        bh = h * lay.played_bar
        bd.rounded_rectangle([x0 * ss, y0 * ss, x1 * ss, y1 * ss],
                             radius=int(round(rad * ss)), fill=won_col)
        bd.rectangle([0, 0, bar.size[0], (y1 - bh) * ss], fill=(0, 0, 0, 0))
        c.layer.alpha_composite(bar)

    # Date over time, both the same size, centred as a block.
    tsz = h * (lay.logo_bare_type if bare else lay.logo_type) * scale
    font = c.font(tsz)
    top_txt = _fmt_date_style(g, cfg.date_format)
    if ts == "today":
        # The word carries the day, so the digits are not needed. It is set to
        # the same width as every other date line, so the grid stays flush.
        top_txt = "TODAY"
    result_mark = result_score = None
    live_col = None
    if g.completed and g.won is not None:
        result_mark = "W" if g.won else "L"
        result_score = g.score_line
        bot_txt = "%s %s" % (result_mark, result_score)
    elif g.state == "in":
        # What a game in progress says. "live" is the word; "score" shows the
        # running score the way a final does; "time" leaves the tip-off time
        # up, so a game underway looks like any other fixture.
        tip = (g.start_local.strftime("%-I%p") if lay.time_compact
               and g.start_local.minute == 0
               else g.start_local.strftime("%-I:%M%p")).upper()
        # Only things that stay true for the whole game. The running score is
        # deliberately not offered: the board re-renders a few times a day and
        # the phone collects it less often still, so a score would sit frozen
        # on the chip long after it stopped being right - including after the
        # final. A word, or the tip-off time, is never wrong.
        mode = lay.live_style
        WORDS = {"live": "LIVE", "now": "NOW", "inplay": "IN PLAY",
                 "playing": "PLAYING", "onnow": "ON NOW", "live_gold": "LIVE"}
        if mode == "time":
            bot_txt = tip
        elif mode == "time_dot":
            result_mark = "\u2022"
            result_score = tip
            bot_txt = "%s %s" % (result_mark, result_score)
        elif mode == "dot":
            bot_txt = "\u2022"
        elif mode == "live_dot":
            result_mark = "\u2022"
            result_score = "LIVE"
            bot_txt = "%s %s" % (result_mark, result_score)
        else:
            bot_txt = WORDS.get(mode, "LIVE")
        if mode == "live_gold":
            live_col = pal.gold
    else:
        bot_txt = (g.start_local.strftime("%-I%p") if lay.time_compact
                   and g.start_local.minute == 0
                   else g.start_local.strftime("%-I:%M%p")).upper()

    # October's dates run longer than the reference's; shrink rather than let
    # them crowd the disc.
    if bare:
        # Centre the block in whatever the crest leaves, rather than at a fixed
        # fraction of the chip: off-centre, one side runs out first and caps the
        # type well before the other side is full.
        if swap:
            lo = x0 + w * lay.logo_bare_gap_r
            hi = x1 - w * zone_f - w * lay.logo_bare_gap_l
        else:
            lo = (x0 + w * zone_f if lay.logo_bare_fill_height
                  and not lay.logo_bare_ring else dcx + d / 2.0) + w * lay.logo_bare_gap_l
            hi = x1 - w * lay.logo_bare_gap_r
        tcx, room = (lo + hi) / 2.0, hi - lo
    else:
        tcx = x0 + w * lay.logo_text_cx
        room = 2.0 * min(tcx - (dcx + d / 2.0 + w * lay.logo_text_gap),
                         (x1 - w * lay.logo_text_gap) - tcx)
    # No per-chip shrink: the scale above was solved across the whole month.

    # Both lines are set to the same width: the narrower one is tracked out to
    # meet the wider, so the block reads as a justified pair rather than two
    # centred lines of whatever length the date happened to be.
    # A badge sets the letter in a disc, so the letter itself runs smaller and
    # the disc's diameter — not the glyph — is what the line reserves for it.
    badge, mfont, slot, msz = ("none", None, 0.0, 0.0)
    if result_mark:
        badge, mfont, slot, msz = _mark_slot(c, cfg, tsz, result_mark)
    badge_d = slot if badge != "none" else 0.0
    mark_gap = tsz * lay.logo_mark_gap

    w_top = c.text_width(top_txt, font, 0)
    if result_mark:
        w_bot = slot + mark_gap + c.text_width(result_score, font, 0)
    else:
        w_bot = c.text_width(bot_txt, font, 0)
    target = max(w_top, w_bot, line_target)

    # Closing the gap by letter spacing alone pulls a short line apart - a time
    # set against a wide date ends up as "7 : 0 0 P M". So the narrower line is
    # set larger first, up to a limit, and only the remainder becomes tracking.
    def _fit(text, natural):
        """Return (font, tracking) that set `text` to `target`."""
        if natural <= 0 or target <= natural:
            return font, 0.0
        grow = min(target / natural, lay.logo_line_grow_max)
        f = c.font(tsz * grow) if grow > 1.0 else font
        wide = c.text_width(text, f, 0)
        n = len(text) - 1
        return f, ((target - wide) / n if n > 0 else 0.0)

    f_top, tr_top = _fit(top_txt, w_top)
    if not (crest_only or split):
        c.text((tcx, y0 + h * lay.logo_line1), top_txt, f_top, txt_col,
               tracking=tr_top, anchor="mc")

    yb = y0 + h * lay.logo_line2
    if crest_only or split:
        pass
    elif result_mark:
        # The slack goes into the score's letters and into the gap before it,
        # so the W/L keeps its shape and the pair still starts and ends flush.
        sw = c.text_width(result_score, font, 0)
        # The slack is shared by the score's own letter gaps and the gap after
        # the W, so it divides by one more than the letter gaps. Dividing by the
        # letter gaps alone made this line overshoot every other one.
        # The slack opens the gap after the W rather than spacing the digits:
        # a tracked-out score reads as a different size from the date above it.
        # Only a score with a two-digit opponent total falls short, by one
        # character's width. logo_mark_fill says where that goes: "gap" opens
        # the space after the W, "track" spreads it through the digits, "none"
        # leaves the line short.
        slack = max(0.0, target - w_bot)
        n = len(result_score) - 1
        if lay.logo_mark_fill == "track" and n > 0:
            tr, gap = slack / n, mark_gap
        elif lay.logo_mark_fill == "gap":
            tr, gap = 0.0, mark_gap + slack
        else:
            tr, gap = 0.0, mark_gap
        start = tcx - (slot + gap + sw + tr * n) / 2.0
        if badge == "none":
            c.text((start + slot, yb), result_mark, mfont,
                   ink_col if style == "mark" else txt_col, anchor="rc")
        else:
            # Letter in a disc. On white the result's colour carries it; on a
            # filled disc the letter is knocked out — black out of gold, white
            # out of purple, whichever stays legible against that fill.
            bcx = start + badge_d / 2.0
            disc = pal.chip_border if badge == "white" else won_col
            ring = badge_d * lay.played_badge_ring
            if ring > 0 and badge != "white":
                # White first, colour inside it: an outline stroke would be
                # drawn inward from the bounds anyway, and this keeps the rim
                # a clean circle at any weight.
                c.rounded_rect((bcx - badge_d / 2.0, yb - badge_d / 2.0,
                                bcx + badge_d / 2.0, yb + badge_d / 2.0),
                               badge_d / 2.0, fill=pal.chip_border)
            cd = badge_d - 2.0 * ring if badge != "white" else badge_d
            c.rounded_rect((bcx - cd / 2.0, yb - cd / 2.0,
                            bcx + cd / 2.0, yb + cd / 2.0),
                           cd / 2.0, fill=disc)
            if badge != "dot":
                # On white the letter takes the official colour, which reads
                # better there than the lifted purple meant for the chip's
                # black. On a filled disc it is always white, so a win and a
                # loss differ only by the colour of the disc itself.
                letter = won_col if badge == "white" else pal.text
                # A keyline on the letter, so white still separates from gold.
                stroke = msz * lay.played_badge_stroke if badge == "fill" else 0.0
                c.text((bcx, yb), result_mark, mfont, letter, anchor="mc",
                       stroke_width=stroke, stroke_fill=pal.badge_text)
        c.text((start + slot + gap, yb), result_score, font, txt_col,
               tracking=tr, anchor="lc")
    else:
        f_bot, tr_bot = _fit(bot_txt, w_bot)
        c.text((tcx, yb), bot_txt, f_bot,
               live_col or (pal.gold if ts == "goldtime" else txt_col),
               tracking=tr_bot, anchor="mc")

    if split:
        cy = (y0 + y1) / 2.0
        TOK = _split_tokens(g, lay)
        (llo, lhi), (rlo, rhi) = _split_zones(lay, w)

        def _block(mode, key, cx, room, base_size, rule_col=None):
            """Draw a stacked block, centred on cx, fitted to room.

            Both sides of the chip come through here, so they share their type
            size, their line gap and the way the two lines are set to one
            width. Matching them by eye would drift the moment either side's
            content changed. The sizes come from the month-wide solve when
            there is one, so the same slot is the same size on every chip.
            """
            lines = [(i, t) for i, t in _split_lines(mode, TOK) if t]
            if not lines:
                return
            rule = "~" in mode.split("|")
            m = (split_m or {}).get(key)
            if (lay.split_mirror_width and key == "Rp"
                    and lay.split_score_even
                    and (split_m or {}).get("L", {}).get("square") == "chip"):
                # One size for both halves of a scoreline. Solved off a
                # three-digit reference so a score reads the same height on
                # every chip, and a two-digit one is simply narrower.
                ml = split_m["L"]
                b0 = ml["base"]
                inner = room * (1.0 - 2.0 * lay.split_pad)
                want = min(ml["tar"] * lay.split_mirror_gain, inner)
                sz = b0
                for _ in range(6):
                    w0 = c.ink_width(lay.split_score_ref, c.font(sz), 0)
                    if w0 <= 0:
                        break
                    sz = min(max(sz * (want / w0), b0 * 0.2),
                             b0 * lay.split_square_cap)
                szs = {i: sz for i, _ in lines}
                tar = 0.0
            elif (lay.split_mirror_width and key != "L"
                    and (split_m or {}).get("L", {}).get("square") == "chip"):
                # Each line solved to the left block's width, so both lines
                # and the rule under them come out the same.
                ml = split_m["L"]
                b0 = ml["base"]
                inner = room * (1.0 - 2.0 * lay.split_pad)
                want = min(ml["tar"] * lay.split_mirror_gain, inner)
                szs = {}
                for i, t in lines:
                    sz = b0
                    for _ in range(6):
                        w0 = c.ink_width(t, c.font(sz), 0)
                        if w0 <= 0:
                            break
                        sz = min(max(sz * (want / w0), b0 * 0.2),
                                 b0 * lay.split_square_cap)
                    szs[i] = sz
                tar = 0.0
            elif (lay.split_mirror_sizes and key != "L"
                    and (split_m or {}).get("L", {}).get("square") == "chip"):
                # Sized off the left block, line for line, so both sides carry
                # the same two sizes on any given chip.
                ml = split_m["L"]
                b0 = ml["base"]
                inner = room * (1.0 - 2.0 * lay.split_pad)
                szs = {}
                for n, (i, t) in enumerate(lines):
                    sz = b0
                    for _ in range(6):
                        w0 = c.ink_width(ml.get("ref", ["FRI", "27"])[
                            min(n, 1)], c.font(sz), 0)
                        if w0 <= 0:
                            break
                        sz = min(max(sz * (ml["tar"] / w0), b0 * 0.2),
                                 b0 * lay.split_square_cap)
                    while sz > 4 and c.ink_width(t, c.font(sz), 0) > inner:
                        sz *= 0.97
                    szs[i] = sz
                tar = 0.0
            elif m and m.get("square") == "track" and lay.split_track_max > 0:
                # Letterspacing first, up to the cap, then sizing for whatever
                # it cannot cover. Tracking alone would have to put 9.6px
                # between FRI's letters; sizing alone changes its height and
                # drops it off the level of the line beside it.
                tar = m["tar"]
                szs = {}
                for i, t in lines:
                    sz = m["sz"][i]
                    w0 = c.ink_width(t, c.font(sz), 0)
                    n = len(t) - 1
                    if w0 <= 0:
                        szs[i] = sz
                        continue
                    if w0 > tar or n <= 0:
                        sz *= tar / w0
                    else:
                        cap = lay.split_track_max * sz
                        if (tar - w0) / n > cap:
                            sz *= (tar - cap * n) / w0
                    szs[i] = sz
            elif m and m.get("square") == "chip":
                # Each line sized so its ink is the shared width, so none of
                # them has to letterspace to get there. Solved rather than
                # scaled in one step, because ink does not grow exactly with
                # the font's integer size.
                b0 = m["base"]
                even = m.get("sz") or []
                k = max(0.0, min(1.0, lay.split_even))
                inner = room * (1.0 - 2.0 * lay.split_pad)
                day_sz = (h * lay.split_day_size
                          if (lay.split_day_size > 0 and key == "L") else 0.0)
                szs = {}
                for i, t in lines:
                    if day_sz > 0 and i == 0:
                        # The day is given its size outright, so MON and FRI
                        # carry the same letters and differ only in width.
                        sz = day_sz
                        while sz > 4 and c.ink_width(t, c.font(sz), 0) > inner:
                            sz *= 0.97
                        szs[i] = sz
                        continue
                    sz = b0
                    for _ in range(6):
                        w0 = c.ink_width(t, c.font(sz), 0)
                        if w0 <= 0:
                            break
                        nxt = sz * (m["tar"] / w0)
                        sz = min(max(nxt, b0 * 0.2), b0 * lay.split_square_cap)
                    if k > 0 and i < len(even) and even[i] > 0:
                        # One size per slot sits level down the column; one
                        # width sits level across the chip. Blended in log
                        # space so the middle is a true middle rather than
                        # the larger size dominating.
                        sz = (sz ** (1.0 - k)) * (even[i] ** k)
                        while sz > 4 and c.ink_width(t, c.font(sz), 0) > inner:
                            sz *= 0.97
                    szs[i] = sz
                tar = m["tar"] if (k <= 0 and day_sz <= 0) else 0.0
            elif m:
                szs = {i: m["sz"][i] for i, _ in lines if i < len(m["sz"])}
                tar = m["tar"]
            else:
                # Standalone: solve off this chip alone.
                sz = base_size
                f = c.font(sz)
                inner = room * (1.0 - 2.0 * lay.split_pad)
                while max(c.text_width(t, f, 0) for _, t in lines) > inner \
                        and sz > 4:
                    sz *= 0.96
                    f = c.font(sz)
                nat = [c.text_width(t, f, 0) for _, t in lines]
                tar = max(nat) if (lay.split_date_match
                                   and len(lines) > 1) else 0.0
                szs = {}
                for (i, _), n0 in zip(lines, nat):
                    grow = (min(tar / n0, lay.split_date_grow)
                            if n0 > 0 and tar > n0 else 1.0)
                    szs[i] = sz * grow
            gap = h * lay.split_date_gap
            slot_tok = [p.strip() for p in mode.split("|") if p != "~"]
            # Fonts and tracking first: where the lines sit depends on where
            # their marks fall, which is not known until they are set.
            set_up = []
            for i, t in lines:
                ff = c.font(szs.get(i, base_size))
                wide = c.text_width(t, ff, 0)
                n = len(t) - 1
                if n > 0 and tar > 0 and (m or {}).get("square") in (
                        "chip", "track"):
                    tr2 = (tar - c.ink_width(t, ff, 0)) / n
                else:
                    tr2 = (tar - wide) / n if (tar > wide and n > 0) else 0.0
                ink = txt_col
                if (lay.split_wl_ink and i < len(slot_tok)
                        and slot_tok[i] == "WL" and g.won is not None):
                    ink = pal.gold if g.won else pal.loss_ink
                # The rule is cut to this, so it has to be the painted
                # width: drawn to the advance it ran up to 7px past the
                # letters it sits under.
                set_up.append((i, t, ff, tr2, ink,
                               c.ink_vspan(t, ff), c.ink_width(t, ff, tr2)))
            rh = h * lay.split_rule_h
            ry = cy + h * lay.split_rule_dy
            boxed = (m or {}).get("square") == "scale"
            if boxed and len(lines) > 1:
                # Every line is the same box, so the two sit the same distance
                # off the rule and the block is symmetric about it.
                clr = h * lay.split_rule_clear
                half = m["block_h"] / 2.0
                ys = [ry - rh / 2.0 - clr - half,
                      ry + rh / 2.0 + clr + half]
            elif len(lines) == 1:
                ys = [cy]
            elif rule_col is not None and lay.split_rule_pos == "between":
                # Each line is placed off the rule by the same clearance, so
                # the four gaps -- above and below both rules -- all match.
                clr = h * lay.split_rule_clear
                ys = [ry - rh / 2.0 - clr - set_up[0][5][1],
                      ry + rh / 2.0 + clr - set_up[1][5][0]]
            else:
                ys = [cy - gap / 2.0, cy + gap / 2.0]
            if (lay.split_block_centre and len(set_up) > 1
                    and rule_col is not None
                    and lay.split_rule_pos == "between"):
                # The block's own marks, centred on the chip. Hung off the
                # rule alone, a block whose lower line is twice the height of
                # its upper one sits visibly low.
                top = ys[0] + set_up[0][5][0]
                bot = ys[1] + set_up[1][5][1]
                shift = (cy - (top + bot) / 2.0) * lay.split_block_centre
                # The rule travels with the lines, so the block keeps its own
                # spacing and simply sits where its marks balance.
                ys = [y + shift for y in ys]
                ry += shift
            drawn = []
            for (i, t, ff, tr2, ink, vs, wd), yy in zip(set_up, ys):
                drawn.append(wd if not boxed else (m or {})["block_w"])
                if boxed:
                    c.text_boxed((cx, yy), t, ff, ink,
                                 m["block_w"], m["block_h"])
                    continue
                dx = w * lay.split_num_dx if (key == "L" and i == 1) else 0.0
                dx -= c.ink_offset(t, ff, tr2)
                c.text((cx + dx, yy), t, ff, ink, tracking=tr2, anchor="mc")
            if rule and len(lines) > 1:
                c.rect((cx - max(drawn) / 2.0, cy - h * 0.012,
                        cx + max(drawn) / 2.0, cy + h * 0.012), txt_col)
            if rule_col is not None and drawn:
                # Measured off the type that was just set, so the rule is the
                # width of the text rather than a fraction of the zone.
                bw2 = (max(drawn) if lay.split_mirror_sizes
                       else ((m or {}).get("block_w") or max(drawn)))
                rw = (bw2 if lay.split_rule_fit else room) * lay.split_rule_w
                if not (lay.split_rule_pos == "between" and len(lines) > 1):
                    ry = ys[-1] + h * lay.split_rule_gap
                # Snapped to whole pixels, and its corners too. A 47.5px rule
                # lands half-lit on its boundary pixel, so the same rule
                # rasterised bright white and dim purple measured 49px and
                # 47px. Whole pixels give every rule identical edges.
                rh2 = max(1.0, float(round(rh)))
                solo_txt = None
                if lay.split_solo and key == "L":
                    # The rule grows into a pill and carries the time, so
                    # the chip says everything the right block used to.
                    rh2 = max(1.0, float(round(h * lay.split_solo_pill_h)))
                    tok = _split_tokens(g, lay)
                    solo_txt = tok.get("SCORE") or tok.get("HOUR") or ""
                    # The pill keeps the width the plain rule had -- the
                    # time is fitted to it rather than the other way
                    # round, which is what made the bar overshoot the
                    # text it sits under.
                    room_t = max(1.0, rw - rh2 * lay.split_solo_pad * 2.0)
                    tsz = rh2 * lay.split_solo_type
                    solo_f = c.font(tsz)
                    while (c.text_width(solo_txt, solo_f, 0) > room_t
                           and tsz > 4):
                        tsz *= 0.97
                        solo_f = c.font(tsz)
                rw = max(1.0, float(round(rw)))
                rx0 = float(round(cx - rw / 2.0))
                ry0 = float(round(ry - rh2 / 2.0))
                c.rounded_rect((rx0, ry0, rx0 + rw, ry0 + rh2),
                               rh2 / 2.0, fill=rule_col)
                if solo_txt:
                    c.text((cx - c.ink_offset(solo_txt, solo_f, 0),
                            ry0 + rh2 / 2.0), solo_txt, solo_f, pal.text,
                           anchor="mc",
                           stroke_width=rh2 * lay.split_solo_stroke,
                           stroke_fill=pal.chip_fill[:3] + (255,)
                           if lay.split_solo_stroke else None)

        bsz = h * lay.split_date_size * scale
        played = bool(result_mark) and g.completed and g.won is not None
        left_rule = txt_col if lay.split_rule_left else None
        if lay.split_solo:
            left_rule = pal.gold if g.is_home else pal.purple
        _block(lay.split_left_mode, "L", x0 + (llo + lhi) / 2.0, lhi - llo,
               bsz, left_rule)
        rmode = lay.split_right_played if played else lay.split_right_mode
        rcol = accent
        if ts in ACCENT_STYLES:
            # The chip is already the home or away colour, so a rule in that
            # same colour disappears into it. White reads against both.
            rcol = pal.text
        if played and lay.split_rule_result:
            rcol = pal.gold if g.won else pal.loss_ink
        if not lay.split_solo:
            _block(rmode, "Rp" if played else "R", x0 + (rlo + rhi) / 2.0,
                   rhi - rlo, bsz, rcol if lay.split_rule else None)

    if lay.crest_label and bare and drawn and (
            lay.split_label or not (split and lay.split_rule)):
        # Centred on the chip, not on the artwork: vertically on the chip's
        # own middle, horizontally on the space left of the schedule text.
        # Placing it on the crest put it somewhere different on every mark,
        # because each one is cropped differently by the chip and the zone.
        ly = (y0 + y1) / 2.0 + h * lay.crest_label_dy
        if split:
            lx = x0 + w * lay.split_left + w * (
                1.0 - lay.split_left - lay.split_right) / 2.0
        elif crest_only:
            lx = x0 + w / 2.0
        else:
            lx = (x0 + (tcx - target / 2.0)) / 2.0
        lx += h * lay.crest_label_dx
        # Today can be marked here instead of on the chip's body: the plate is
        # the one small shape on the chip that is already an object in its own
        # right, so colouring it reads as a state rather than a redesign.
        # On the plate's black, official purple runs about 1.9:1; the lifted
        # one the bare W/L uses is what stays legible at arm's length.
        accent_ink = pal.gold if g.is_home else pal.loss_ink

        pw, ph = h * lay.crest_label_w, h * lay.crest_label_h
        if ps == "grow":
            pw *= lay.today_plate_grow
            ph *= lay.today_plate_grow
        rr = ph * lay.crest_label_radius
        box = (lx - pw / 2.0, ly - ph / 2.0, lx + pw / 2.0, ly + ph / 2.0)
        if lay.crest_label_ring > 0:
            gw = ph * lay.crest_label_ring
            if ps == "halo":
                # A band of colour outside the white keyline, so the plate
                # keeps its own edge and the colour reads as added to it.
                hw = gw * lay.today_plate_halo
                c.rounded_rect((box[0] - gw - hw, box[1] - gw - hw,
                                box[2] + gw + hw, box[3] + gw + hw),
                               rr + gw + hw, fill=accent)
            rw_mult, ring_col = 1.0, pal.chip_border
            if lay.crest_label_accent:
                rw_mult, ring_col = lay.crest_label_accent_w, accent
                if played:
                    rw_mult = lay.crest_label_accent_played
            if ps in ("thickring", "whitepill"):
                rw_mult, ring_col = lay.today_plate_thick, accent
            elif ps in ("ring", "both"):
                ring_col = accent
            elif ps == "goldring":
                ring_col = pal.gold
            rw = gw * rw_mult
            c.rounded_rect((box[0] - rw, box[1] - rw, box[2] + rw, box[3] + rw),
                           rr + rw, fill=ring_col)
        plate_col, plate_tinted = pal.chip_fill, False
        if lay.crest_label_invert:
            # White pill, board-wide. The code flips to black with it, below.
            plate_col, plate_tinted = pal.chip_border, True
        if ps in ("plate", "both", "grow"):
            plate_col, plate_tinted = accent, True
        elif ps == "goldplate":
            plate_col, plate_tinted = pal.gold, True
        elif ps == "whitepill":
            plate_col, plate_tinted = pal.chip_border, True
        elif ps == "white":
            plate_col, plate_tinted = pal.chip_border, True
        c.rounded_rect(box, rr, fill=plate_col)
        lsz = h * lay.crest_label_size
        code = lay.crest_label_code.get(g.opponent.upper(), g.opponent.upper())
        tr = lsz * lay.crest_label_track
        lf = c.font(lsz)
        # The plate stays the one size on every chip, so a longer code sets
        # itself smaller rather than widening its own plate or running out
        # of it. Every code is three letters.
        room = pw - 2.0 * (ph * 0.22)
        while c.text_width(code, lf, tr) > room and lsz > 4:
            lsz *= 0.95
            tr = lsz * lay.crest_label_track
            lf = c.font(lsz)
        # Centre on the ink, not the advance width, which carries each glyph's
        # side bearing and leaves the letters sitting left inside the plate.
        adv = [assets.char_advance(lf, ch) / c.ss for ch in code]
        xs, run = [], 0.0
        for a in adv:
            xs.append(run); run += a + tr
        ink_mid = (xs[0] + lf.getbbox(code[0])[0] / c.ss
                   + xs[-1] + lf.getbbox(code[-1])[2] / c.ss) / 2.0
        if ps == "letters":
            code_col = accent_ink
        elif ps == "white":
            # The code itself carries home/away on a white plate. Purple holds
            # there; gold against white is close to invisible, which is the
            # trade this option is for showing.
            code_col = accent
        elif plate_tinted:
            code_col = _ink_on(plate_col, pal)
        else:
            code_col = pal.text
        c.text((lx - ink_mid, ly), code, lf, code_col, tracking=tr, anchor="lc")

    if ts == "rule":
        # A short gold rule under the pair of lines, set to a share of the
        # width they were justified to so it reads as part of that block.
        rw = target * lay.today_rule_w
        rh = h * lay.today_rule_h
        ry = y0 + h * lay.today_rule_y
        c.rounded_rect((tcx - rw / 2.0, ry - rh / 2.0, tcx + rw / 2.0, ry + rh / 2.0),
                       rh / 2.0, fill=pal.gold)

    if played and not lay.played_crest_mark_over_dim:
        _crest_mark()
    if dimming and lay.played_dim_text:
        _veil()
    if played and lay.played_crest_mark_over_dim:
        _crest_mark()
        if lay.played_keyline_bright and lay.played_hairline > 0:
            # Put the outer line back over the veil, so a played chip carries
            # the same border as one still to come and only its contents
            # step back.
            c.rounded_rect((x0, y0, x1, y1), rad, fill=None,
                           outline=pal.chip_border,
                           width=h * lay.played_hairline)
    if late_corner:
        _corner()

    if fade_other:
        # "focus": the other games still to come step back, so today is the
        # one chip at full strength.
        ss = c.ss
        v = Image.new("RGBA", c.layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(v).rounded_rectangle(
            [x0 * ss, y0 * ss, x1 * ss, y1 * ss], radius=int(round(rad * ss)),
            fill=(0, 0, 0, int(round(255 * lay.today_dim))))
        c.layer.alpha_composite(v)


def _draw_chip(c: _Canvas, box, g: Game, cfg: Config, scale: float = 1.0,
               tag_w: float = 0.0, line_target: float = 0.0,
               tag_h: float = 0.0, tag_letter: float = 0.0) -> None:
    lay, pal = cfg.layout, cfg.palette
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    radius = h * lay.corner_radius_ratio
    border = h * lay.border_ratio

    if lay.border_ratio > 0:
        dx, dy = h * lay.stack_dx, h * lay.stack_dy
        c.rounded_rect((x0 + dx, y0 + dy, x1 + dx, y1 + dy), radius,
                       fill=pal.chip_fill, outline=pal.chip_shadow, width=border)
        c.rounded_rect((x0, y0, x1, y1), radius,
                       fill=pal.chip_fill, outline=pal.chip_border, width=border)
    else:
        c.rounded_rect((x0, y0, x1, y1), radius, fill=pal.chip_fill)

    lz0, lz1, rz0, rz1 = _zones(cfg, w, tag_w)
    lcx, rcx = x0 + (lz0 + lz1) / 2.0, x0 + (rz0 + rz1) / 2.0
    lw, rw = lz1 - lz0, rz1 - rz0
    ya, yb = y0 + h * lay.line1_y, y0 + h * lay.line2_y

    tl, bl, tr, br = _chip_lines(c, g, cfg, w, h, scale)

    # Centre on the drawn ink, not on the nominal line positions. The two lines
    # have different cap heights, so symmetric line centres leave the block
    # sitting slightly high.
    _ha, _hb = _ink_height(c, tl), _ink_height(c, bl)
    _mid = ((ya - _ha / 2.0) + (yb + _hb / 2.0)) / 2.0
    _shift = (y0 + h / 2.0) - _mid
    ya += _shift
    yb += _shift
    _tag_x1 = None
    if cfg.marker == "tag":
        # Sit the tag in the middle of whatever is left between the end of the
        # text and the chip's right edge, rather than pinned to that edge.
        _lt = max(line_target) if isinstance(line_target, tuple) else (line_target or 0.0)
        _text_end = x0 + lz0 + _lt
        _inner_right = x1 - w * lay.tag_right_pad    # the chip's inner border edge
        _tw = tag_w if tag_w > 0 else h * lay.tag_circle
        _tag_x1 = (_text_end + _inner_right) / 2.0 + _tw / 2.0

    if cfg.marker == "tag":
        accent = pal.gold if g.is_home else pal.purple
        contrast = pal.purple if g.is_home else pal.gold
        th = tag_h or h * lay.tag_h
        lsz = tag_letter or th * lay.tag_letter
        font = c.font(lsz)
        tr_px = lsz * lay.tag_tracking
        tw = tag_w if tag_w > 0 else c.text_width(g.opponent, font, tr_px) + th * lay.tag_pad * 2
        tx1 = _tag_x1
        tcy = (y0 + y1) / 2.0
        tcx = tx1 - tw / 2.0

        if lay.tag_shape == "circle":
            # Three concentric discs. A single white keyline vanishes against
            # the gold, so each face carries a ring of the other team colour
            # first, with the white ring outside it.
            face = tw / (1.0 + 2.0 * (lay.tag_ring_contrast + lay.tag_ring_white))
            rings = ((tw, pal.chip_border),
                     (tw - 2.0 * face * lay.tag_ring_white, contrast),
                     (face, accent))
            for d, colour in rings:
                c.rounded_rect((tcx - d / 2.0, tcy - d / 2.0, tcx + d / 2.0, tcy + d / 2.0),
                               d / 2.0, fill=colour)
        else:
            c.rounded_rect((tx1 - tw, tcy - th / 2.0, tx1, tcy + th / 2.0),
                           th * lay.tag_radius,
                           fill=accent if lay.tag_fill_accent else pal.badge_fill)

        c.text((tcx, tcy), g.opponent, font,
               pal.text if lay.tag_fill_accent else pal.badge_text,
               tracking=tr_px, anchor="mc",
               stroke_width=th * lay.tag_letter * lay.tag_text_stroke,
               stroke_fill=pal.badge_text)

    if cfg.marker == "pill":
        pw = w * lay.pill_w
        ph = h * lay.pill_h
        px0 = x1 - w * lay.pad_x_ratio - pw
        py0 = y0 + (h - ph) / 2.0
        c.rounded_rect((px0, py0, px0 + pw, py0 + ph), pw / 2.0,
                       fill=pal.gold if g.is_home else pal.purple)
        letters = list(g.opponent)
        lsz = pw * lay.pill_letter
        lead = lsz * lay.pill_leading
        font = c.font(lsz)
        mode = lay.pill_text_mode
        if mode == "auto":
            # Gold is light enough to take dark letters; the purple is not.
            fill = pal.badge_text if g.is_home else pal.text
        else:
            fill = pal.badge_text if mode == "dark" else pal.text
        top = py0 + ph / 2.0 - lead * (len(letters) - 1) / 2.0
        for i, ch in enumerate(letters):
            c.text((px0 + pw / 2.0, top + i * lead), ch, font, fill, anchor="mc")

    if cfg.marker == "stripe":
        sw = w * lay.stripe_w
        inset = h * lay.border_ratio * 1.5
        c.rounded_rect((x0 + inset * 1.6, y0 + inset * 2.2,
                        x0 + inset * 1.6 + sw, y1 - inset * 2.2),
                       sw / 2.0, fill=pal.gold if g.is_home else pal.purple)

    if lay.justify_lines:
        # Both lines start at the chip's left padding and are set to their own
        # shared natural width - the wider of the two. Stretching them to the
        # full zone instead meant the shorter line more than doubled, so most
        # of its width was empty letter-gaps.
        t_top, t_bot = line_target if isinstance(line_target, tuple) else (line_target, line_target)
        t_top = t_top or min(_runs_width(tl), lw)
        t_bot = t_bot or min(_runs_width(bl), lw)
        _draw_runs(c, x0 + lz0, ya, _justify(c, list(tl), t_top), align="left")
        _draw_runs(c, x0 + lz0, yb, _justify(c, list(bl), t_bot), align="left")
    else:
        # Both lines start at the same x and keep their natural spacing.
        # Stretching them to a common width made a short line like "2:00 PM"
        # crawl with letter-spacing, and stretched by a different amount
        # depending on whether the game had been played.
        _draw_runs(c, x0 + lz0, ya, list(tl), align="left")
        _draw_runs(c, x0 + lz0, yb, list(bl), align="left")

    if tr is None:
        _draw_runs(c, rcx, (ya + yb) / 2.0, list(br))
    elif lay.justify_lines:
        target = min(max(_runs_width(tr), _runs_width(br)), rw)
        _draw_runs(c, rcx, ya, _justify(c, list(tr), target))
        _draw_runs(c, rcx, yb, _justify(c, list(br), target))
    else:
        _draw_runs(c, rcx, ya, list(tr))
        _draw_runs(c, rcx, yb, list(br))


def _draw_footer(c: _Canvas, size, month_key: str, record: Tuple[int, int],
                 cfg: Config, wordmark: Optional[Image.Image]) -> None:
    lay, pal = cfg.layout, cfg.palette
    W, H = size
    cx = W / 2.0

    if cfg.show_month:
        c.text((cx, H * lay.month_y), calendar.month_name[int(month_key[5:])].upper(),
               c.font(H * lay.month_size), pal.text,
               tracking=H * lay.month_size * lay.month_tracking, anchor="mc")

    if wordmark is not None:
        c.paste_centered(wordmark, (cx, H * lay.wordmark_y), W * lay.wordmark_width)

    c.text((cx, H * lay.record_y), "%d-%d" % record,
           c.font(H * lay.record_size, lay.record_weight), pal.text,
           tracking=H * lay.record_size * lay.record_tracking, anchor="mc")


def _rolling_window(games, cfg: Config):
    """The last few results, then the games still to come.

    A calendar month empties out as it is played off -- by the end of one
    the board is a page of old scores with a game or two left on it. A
    window that moves with the season keeps the same shape all year, and
    runs into the next month rather than waiting for it.

    Short at either end, it borrows from the other: early in a season there
    are not three results yet, and at the end there are not eleven games
    left, so the count stays put and only the split moves. It never reaches
    into the next season to do it -- a run of results from this one is the
    board you want in April, not a fixture in October.
    """
    done, todo = [], []
    for g in sorted(games, key=lambda x: x.start_utc):
        (done if (g.completed and g.won is not None) else todo).append(g)
    total = max(1, cfg.window_played + cfg.window_upcoming)
    n_done = min(len(done), cfg.window_played)
    n_todo = min(len(todo), total - n_done)
    if n_done + n_todo < total and cfg.window_played > 0:
        # The season is running out, so show more results rather than a
        # shorter board. Asking for no results at all means exactly that,
        # though: that board just gets shorter.
        n_done = min(len(done), total - n_todo)
    return done[len(done) - n_done:] + todo[:n_todo]


def _resolve_month(cfg: Config) -> str:
    if cfg.month:
        return cfg.month
    tz = ZoneInfo(cfg.timezone) if ZoneInfo else timezone.utc
    return datetime.now(tz).strftime("%Y-%m")


def _wordmark(cfg: Config, season: int) -> Optional[Image.Image]:
    """White 'LOS ANGELES LAKERS' lettering, ball removed."""
    if cfg.wordmark_path:
        return assets.local_image(cfg.wordmark_path)
    urls = logo_urls(cfg.team, season)
    for rel, keyed in (("primary_logo_on_white_color", True),
                       ("primary_logo_on_black_color", True),
                       ("primary_logo_white", False)):
        url = urls.get(rel)
        if not url:
            continue
        img = (assets.extract_wordmark(url, cfg.team_color)
               if keyed else assets.remote_image(url))
        if img is not None:
            return img
    return None


def build(cfg: Config, ttl: Optional[int] = None
          ) -> Tuple[Image.Image, str, List[Game], Tuple[int, int]]:
    """Render the wallpaper. Returns (image, month_key, games shown, record)."""
    W, H = cfg.dimensions
    lay = cfg.layout
    if cfg.font_path:
        assets.set_font(cfg.font_path)
    want = _resolve_month(cfg)

    anchor = datetime(int(want[:4]), int(want[5:]), 1, tzinfo=timezone.utc)
    season = season_for(anchor)
    kwargs = {} if ttl is None else {"ttl": ttl}
    games = load_games(team=cfg.team, seasons=[season], tzname=cfg.timezone, **kwargs)
    if not games:  # e.g. next season not published yet
        games = load_games(team=cfg.team, seasons=[season - 1, season + 1],
                           tzname=cfg.timezone, **kwargs)

    month_key = want
    rolling = cfg.window == "rolling" and not cfg.month
    if rolling:
        # A pinned month keeps the calendar behaviour, since pinning is how
        # you ask to look at one particular month.
        shown = _rolling_window(games, cfg)
        if shown:
            month_key = shown[0].month_key
    else:
        shown = games_in_month(games, month_key)
        if not shown:  # offseason: roll forward to the next month with basketball
            fallback = next_month_with_games(games, want)
            if fallback:
                month_key, shown = fallback, games_in_month(games, fallback)
        elif cfg.roll_when_done and not cfg.month and all(g.completed for g in shown):
            # Every game this month has been played, so the board is a page of
            # results with nothing left to look forward to. Move on to the next
            # month that has basketball in it. A pinned month is left alone,
            # since pinning is how you ask to look at a month already over.
            fallback = next_month_with_games(games, month_key)
            if fallback:
                month_key, shown = fallback, games_in_month(games, fallback)

    single = 0 < len(shown) <= cfg.single_column_max
    if cfg.pad_odd_months and not rolling and not single and len(shown) % 2 == 1:
        # Fill the odd slot with the next game on the calendar rather than
        # repeating one. If the season ends here there is nothing to borrow,
        # so the grid stays odd instead of showing a game twice.
        later = [x for x in games if x.start_utc > shown[-1].start_utc]
        if later:
            shown = shown + [later[0]]

    shown_season = shown[0].season if shown else season
    record = season_record(games, shown_season, cfg.record_includes_postseason)

    # Which calendar day is "today" in the wallpaper's own timezone. A pinned
    # month is still checked against the real date, so pinning a past month
    # highlights nothing rather than highlighting the wrong chip.
    tz = ZoneInfo(cfg.timezone) if ZoneInfo else timezone.utc
    today = datetime.now(tz).date()

    base = background.load_background((W, H), cfg.background, align=cfg.background_align)
    base = background.apply_scrim(base, cfg.scrim, lay.grid_top, lay.record_y)
    c = _Canvas((W, H))

    if shown:
        cols = 1 if single else 2
        rows = int(math.ceil(len(shown) / float(cols)))
        band_top, band_bottom = H * lay.grid_top, H * lay.grid_bottom
        band = band_bottom - band_top
        pitch = min(band / rows, H * lay.max_pitch)   # never stretch light months
        chip_h = min(pitch * lay.chip_height_ratio, H * lay.chip_max_height)
        start_y = band_top + (band - pitch * rows) / 2.0

        if cols == 1:
            col_w = W * lay.single_col_width
            col_x = ((W - col_w) / 2.0,)
        else:
            # Fill the width the margins allow, but never past the card's own
            # proportions: a chip stretched wider than logo_aspect stops looking
            # like the reference. Whatever is left over is split evenly, so the
            # pair stays centred however the two limits land.
            avail = W * (1 - 2 * lay.side_margin - lay.column_gutter) / 2.0
            col_w = min(avail, chip_h * lay.chip_aspect_max) if cfg.chip_style == "logo" else avail
            gutter = W * lay.column_gutter
            left = (W - (2 * col_w + gutter)) / 2.0
            col_x = (left, left + col_w + gutter)

        tag_w, tag_h_px, tag_letter_px = _tag_metrics(c, cfg, chip_h, shown)
        scale = (_logo_type_scale(c, cfg, col_w, chip_h, shown)
                 if cfg.chip_style == "logo"
                 else _type_scale(c, cfg, col_w, chip_h, shown, tag_w))
        logo_target = (_logo_line_target(c, cfg, chip_h, shown, scale)
                       if cfg.chip_style == "logo" else 0.0)
        split_m = (_split_metrics(c, cfg, col_w, chip_h, shown, scale)
                   if cfg.chip_style == "logo" else None)
        line_target = _line_target(c, cfg, col_w, chip_h, shown, scale, tag_w, games)
        for i, g in enumerate(shown):
            col, row = divmod(i, rows)            # column-major: the whole left
                                                  # column, then the whole right
            x0 = col_x[col]
            y0 = start_y + row * pitch + (pitch - chip_h) / 2.0
            if cfg.chip_style == "logo":
                _draw_chip_logo(c, (x0, y0, x0 + col_w, y0 + chip_h), g, cfg, scale,
                                logo_target, g.start_local.date() == today,
                                split_m)
            else:
                _draw_chip(c, (x0, y0, x0 + col_w, y0 + chip_h), g, cfg, scale,
                           tag_w, line_target, tag_h_px, tag_letter_px)

    _draw_footer(c, (W, H), month_key, record, cfg, _wordmark(cfg, shown_season))
    return c.flatten_onto(base), month_key, shown, record
