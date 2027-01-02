#!/usr/bin/env python3
"""Render the Lakers lock-screen wallpaper to a PNG."""
from __future__ import annotations

import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lakerscreen import assets
from lakerscreen.config import DEVICES, Config
from lakerscreen.render import build


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-o", "--out", default="out/wallpaper.png", help="output PNG path")
    p.add_argument("-d", "--device", default="iphone-17-pro",
                   choices=sorted(DEVICES), help="iPhone model (sets pixel size)")
    p.add_argument("--size", help="explicit WxH in pixels, overrides --device")
    p.add_argument("-m", "--month", help="YYYY-MM to render (default: current month)")
    p.add_argument("--tz", default="America/Los_Angeles", help="timezone for tip-off times")
    p.add_argument("--team", default="lal", help="ESPN team slug")
    p.add_argument("--marker", default=None,
                   choices=("vs", "tint", "dot", "stripe", "pill", "tag"),
                   help="how home/away is shown (default: the value in config.py)")
    p.add_argument("--bg", help="background photo (cover-cropped); default is synthetic water")
    p.add_argument("--bg-align", default="center", choices=("top", "center", "bottom"),
                   help="which part of a landscape photo to keep when cropping to portrait")
    p.add_argument("--scrim", type=float, default=0.15,
                   help="0-1 darkening behind the grid for legibility")
    p.add_argument("--no-scores", action="store_true",
                   help="show a bare W/L instead of W plus the final score")
    p.add_argument("--wordmark", help="PNG of your own wordmark instead of the ESPN-derived one")
    p.add_argument("--logo-width", type=float, default=None,
                   help="wordmark width as a fraction of screen width (default 0.235)")
    p.add_argument("--window", choices=("rolling", "month"), default=None,
                   help="rolling window of games, or a calendar month")
    p.add_argument("--window-played", type=int, default=None,
                   help="results kept behind today in a rolling window")
    p.add_argument("--window-upcoming", type=int, default=None,
                   help="games ahead of today in a rolling window")
    p.add_argument("--fit", type=float, default=None,
                   help="shrink the whole layout toward the centre, e.g. 0.78, "
                        "to counter a phone that sets the wallpaper zoomed")
    p.add_argument("--chip-aspect", type=float, default=None,
                   help="hold chips to this width/height, e.g. the full "
                        "board's 2.7057, so both boards share one chip shape")
    p.add_argument("--keep-aspect", action="store_true",
                   help="widen or narrow chips with their height, so the "
                        "chip shape and the crest's crop never change")
    p.add_argument("--grid-top", type=float, default=None,
                   help="where the chips start, of image height")
    p.add_argument("--grid-bottom", type=float, default=None,
                   help="where the chips end, of image height")
    p.add_argument("--wordmark-width", type=float, default=None,
                   help="wordmark width, of image width")
    p.add_argument("--split-inset", type=float, default=None,
                   help="how far the left block is held in from the chip "
                        "edge, of chip width -- raise it to move the text "
                        "right")
    p.add_argument("--split-left", type=float, default=None,
                   help="the left block's zone, of chip width; it also sets "
                        "where the crest's window begins")
    p.add_argument("--solo-crest-right", type=float, default=None,
                   help="how far in from the chip's right edge the crest's "
                        "window stops -- lower it to move the crest right")
    p.add_argument("--split-solo", action="store_true",
                   help="drop the right block; colour the left rule "
                        "home/away and set the time inside it")
    p.add_argument("--solo-pill-h", type=float, default=None,
                   help="the pill's height, of chip height")
    p.add_argument("--solo-stroke", type=float, default=None,
                   help="black outline on the time, of pill height")
    p.add_argument("--solo-pad", type=float, default=None,
                   help="space each side of the time inside the pill, of "
                        "pill height -- lower it to let the time fill more")
    p.add_argument("--solo-type", type=float, default=None,
                   help="the time inside the pill, of pill height")
    p.add_argument("--crest-contain", action="store_true",
                   help="fit the crest inside the chip instead of letting "
                        "it bleed past the keyline")
    p.add_argument("--crest-grow", type=float, default=None,
                   help="crest scale through the middle of the chip")
    p.add_argument("--crest-margin", type=float, default=None,
                   help="black kept around the crest, of chip height")
    p.add_argument("--split-box-fit", choices=("chip", "box", "even", "scale"),
                   default=None,
                   help="how a line reaches the box: chip/box stretch every "
                        "line to the same width (so short strings come out "
                        "tall); even gives every line one type size")
    p.add_argument("--split-type-scale", type=float, default=None,
                   help="multiply the type size inside each chip; the chip "
                        "itself is unchanged")
    p.add_argument("--record-size", type=float, default=None,
                   help="record type size, of image height")
    p.add_argument("--wordmark-y", type=float, default=None,
                   help="wordmark centre, of image height")
    p.add_argument("--record-y", type=float, default=None,
                   help="record centre, of image height")
    p.add_argument("--max-pitch", type=float, default=None,
                   help="row-to-row spacing cap, of image height")
    p.add_argument("--chip-height-ratio", type=float, default=None,
                   help="how much of each row slot a chip fills")
    p.add_argument("--chip-max-height", type=float, default=None,
                   help="chip height cap, of image height")
    p.add_argument("--single-column-max", type=int, default=8,
                   help="months with at most this many games use one centred column")
    p.add_argument("--show-month", action="store_true", help="print the month name above the wordmark")
    p.add_argument("--playoff-record", action="store_true",
                   help="count playoff games in the record (default: regular season only)")
    p.add_argument("--font", help="path to a .ttf/.otf to use instead of the system font")
    p.add_argument("--font-index", type=int, default=0, help="face index inside a .ttc")
    p.add_argument("--font-variation", help='named instance in a variable font, e.g. "Bold"')
    p.add_argument("--font-variation-light", help='lighter instance for the score line, e.g. "Regular"')
    p.add_argument("--ttl", type=int, default=900,
                   help="seconds to reuse cached ESPN data (0 = always refetch)")
    p.add_argument("-q", "--quiet", action="store_true")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.font:
        assets.set_font(args.font, args.font_index, args.font_variation,
                        args.font_variation_light)

    size = None
    if args.size:
        try:
            w, h = args.size.lower().split("x")
            size = (int(w), int(h))
        except ValueError:
            raise SystemExit("--size must look like 1179x2556")

    cfg = Config(
        device=args.device, size=size, timezone=args.tz, team=args.team,
        background=args.bg, background_align=args.bg_align,
        show_scores=not args.no_scores, scrim=args.scrim,
        month=args.month, wordmark_path=args.wordmark, show_month=args.show_month,
        record_includes_postseason=args.playoff_record,
        single_column_max=args.single_column_max,
    )
    # Only override what was asked for, so the config's own defaults stand.
    if args.window is not None:
        cfg.window = args.window
    if args.window_played is not None:
        cfg.window_played = args.window_played
    if args.window_upcoming is not None:
        cfg.window_upcoming = args.window_upcoming
    if args.fit is not None:
        # Everything that is placed as a fraction of image height, pulled
        # toward the middle by the same factor, so the board keeps its
        # proportions and simply occupies less of the picture.
        k = args.fit
        L = cfg.layout
        for attr in ("grid_top", "grid_bottom", "wordmark_y", "record_y",
                     "month_y"):
            setattr(L, attr, 0.5 + (getattr(L, attr) - 0.5) * k)
        # Both of a chip's dimensions, so its shape is untouched and every
        # fraction measured against its height -- the crest window, the
        # buffers, the type -- comes out the same picture, smaller. Scaling
        # the height alone squashed the chip and moved the crest's crop.
        L.max_pitch *= k
        L.chip_max_height *= k
        L.single_col_width *= k
        L.side_margin = 0.5 - (0.5 - L.side_margin) * k
        L.column_gutter *= k
        # The wordmark and the record keep their own size; only where they
        # sit moves. Shrinking them too made the footer read as a different
        # board rather than the same one, smaller.
    # Hold the chip's shape whatever the band does. Narrowing the band
    # shortens a chip, and without this its width stayed put and the shape
    # -- and the crest's crop inside it -- changed with it.
    keep_aspect = args.keep_aspect or args.chip_aspect is not None
    if keep_aspect:
        L = cfg.layout
        W0, H0 = cfg.dimensions
        band0 = H0 * (L.grid_bottom - L.grid_top)
        rows0 = max(1, int(math.ceil(
            (args.window_upcoming if args.window_upcoming is not None
             else cfg.window_upcoming) / 1.0)))
        pitch0 = min(band0 / rows0, H0 * L.max_pitch)
        ch0 = min(pitch0 * L.chip_height_ratio, H0 * L.chip_max_height)
        aspect = (args.chip_aspect if args.chip_aspect is not None
                  else (W0 * L.single_col_width) / ch0)
    for flag, attr in (("grid_top", "grid_top"), ("grid_bottom", "grid_bottom"),
                       ("wordmark_y", "wordmark_y"), ("record_y", "record_y"),
                       ("wordmark_width", "wordmark_width"),
                       ("record_size", "record_size")):
        v = getattr(args, flag)
        if v is not None:
            setattr(cfg.layout, attr, v)
    if args.split_inset is not None:
        cfg.layout.split_inset = args.split_inset
    if args.split_left is not None:
        cfg.layout.split_left = args.split_left
    if args.solo_crest_right is not None:
        cfg.layout.split_solo_right = args.solo_crest_right
    if args.split_solo:
        cfg.layout.split_solo = True
    if args.solo_pill_h is not None:
        cfg.layout.split_solo_pill_h = args.solo_pill_h
    if args.solo_stroke is not None:
        cfg.layout.split_solo_stroke = args.solo_stroke
    if args.solo_pad is not None:
        cfg.layout.split_solo_pad = args.solo_pad
    if args.solo_type is not None:
        cfg.layout.split_solo_type = args.solo_type
    if args.crest_contain:
        cfg.layout.split_crest_contain = True
    if args.crest_grow is not None:
        cfg.layout.split_crest_grow = args.crest_grow
    if args.crest_margin is not None:
        cfg.layout.split_crest_margin = args.crest_margin
    if args.split_box_fit is not None:
        cfg.layout.split_box_fit = args.split_box_fit
    if args.split_type_scale is not None:
        # Shrinks the type without touching the chip. Every line is
        # solved off split_date_size, so scaling it moves the whole
        # block in step. (date_size and split_time_size are dead in
        # this layout -- changing either renders byte-identical.)
        cfg.layout.split_date_size *= args.split_type_scale
    if args.max_pitch is not None:
        cfg.layout.max_pitch = args.max_pitch
    if args.chip_height_ratio is not None:
        cfg.layout.chip_height_ratio = args.chip_height_ratio
    if args.chip_max_height is not None:
        cfg.layout.chip_max_height = args.chip_max_height
    if keep_aspect:
        L = cfg.layout
        W0, H0 = cfg.dimensions
        rows0 = max(1, (args.window_upcoming if args.window_upcoming is not None
                        else cfg.window_upcoming))
        band = H0 * (L.grid_bottom - L.grid_top)
        pitch = min(band / rows0, H0 * L.max_pitch)
        ch = min(pitch * L.chip_height_ratio, H0 * L.chip_max_height)
        L.single_col_width = (ch * aspect) / W0
    if args.marker:
        cfg.marker = args.marker
    if args.logo_width:
        cfg.layout.wordmark_width = args.logo_width

    img, month_key, shown, record = build(cfg, ttl=args.ttl)
    out = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out, "PNG", compress_level=6)

    if not args.quiet:
        done = sum(1 for g in shown if g.completed)
        print("%s  %d games (%d played)  record %d-%d  %dx%d" % (
            month_key, len(shown), done, record[0], record[1], img.width, img.height))
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
