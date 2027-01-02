"""Device presets, palette, and the layout/theme knobs for the wallpaper."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

# Native portrait pixel dimensions. Render at native res so iOS never rescales.
DEVICES: Dict[str, Tuple[int, int]] = {
    # iPhone 17 family reuses the 16 Pro panel sizes. If a screenshot from your
    # phone reports different dimensions, trust the screenshot and pass
    # --size WxH (or correct the entry here).
    "iphone-17-pro-max": (1320, 2868),
    "iphone-17-pro": (1206, 2622),
    "iphone-17": (1206, 2622),
    "iphone-16-pro-max": (1320, 2868),
    "iphone-16-pro": (1206, 2622),
    "iphone-16-plus": (1290, 2796),
    "iphone-16": (1179, 2556),
    "iphone-15-pro-max": (1290, 2796),
    "iphone-15-pro": (1179, 2556),
    "iphone-15": (1179, 2556),
    "iphone-14-pro-max": (1290, 2796),
    "iphone-14-pro": (1179, 2556),
    "iphone-14-plus": (1284, 2778),
    "iphone-14": (1170, 2532),
    "iphone-13": (1170, 2532),
    "iphone-13-mini": (1080, 2340),
    "iphone-se": (750, 1334),
}

DEFAULT_DEVICE = "iphone-17-pro"

RGBA = Tuple[int, int, int, int]


@dataclass
class Palette:
    gold: RGBA = (253, 185, 39, 255)          # #FDB927, official Lakers gold
    purple: RGBA = (85, 37, 131, 255)         # #552583, official Lakers purple
    loss_ink: RGBA = (155, 107, 232, 255)     # #9B6BE8, the bare L when
                                              # played_badge is "none".
                                              # Official purple on the chip's
                                              # black runs about 1.9:1 against
                                              # the gold W's 11:1; lifted it
                                              # reads at arm's length and still
                                              # scans as purple. Unused once
                                              # the letter sits in a disc.
    chip_fill: RGBA = (8, 8, 10, 236)
    chip_border: RGBA = (255, 255, 255, 255)
    chip_shadow: RGBA = (255, 255, 255, 150)  # the offset "sticker stack" edge
    text: RGBA = (255, 255, 255, 255)
    text_dim: RGBA = (176, 176, 182, 255)
    badge_fill: RGBA = (255, 255, 255, 255)     # W/L badge: white square...
    badge_text: RGBA = (0, 0, 0, 255)           # ...with a black letter
    live: RGBA = (255, 72, 72, 255)


@dataclass
class Layout:
    """All values are fractions of image width (x) or height (y).

    Derived from the reference mockup so the design scales to any iPhone.
    """
    # Vertical band the two-column grid may occupy (below clock, above footer).
    # Every value below was measured off the reference lock screen at 1206x2622.
    grid_top: float = 0.2825
    grid_bottom: float = 0.8675
    # Horizontal geometry.
    side_margin: float = 0.0450         # fraction of width; two-column mode only
    column_gutter: float = 0.0300       # fraction of width
    # Chip proportions.
    max_pitch: float = 0.1050           # row-to-row spacing cap, of image height
    single_col_width: float = 0.4975    # chip width in single-column mode, of image width
    chip_height_ratio: float = 0.8950    # of the per-row pitch
    chip_max_height: float = 0.0864     # of image height, caps chips in light months
    corner_radius_ratio: float = 0.3200   # of chip height
    border_ratio: float = 0.0300         # of chip height
    stack_dx: float = -0.025            # sticker-stack offset, of chip height
    stack_dy: float = 0.069
    # Chip interior. Contents sit in two zones, each centred on itself.
    pad_x_ratio: float = 0.1000          # of chip width
    split: float = 0.6400
    split_compact: float = 0.7300       # split when the marker needs less room
    stripe_w: float = 0.075             # home/away edge stripe, of chip width
    # "pill" marker: a gold/purple capsule on the right holding the team code
    # stacked vertically, freeing the rest of the chip for date and time.
    pill_w: float = 0.125               # of chip width
    pill_h: float = 0.860               # of chip height
    pill_gap: float = 0.060             # space between text block and pill, of chip width
    pill_letter: float = 0.760          # letter size, of pill width
    pill_leading: float = 0.860         # line spacing, of letter size
    pill_text_mode: str = "auto"        # auto | dark | light; auto = dark on gold,
                                        # white on purple, for best contrast either way
    pill_text_boost: float = 1.45       # date/time enlargement in pill mode
    # "tag" marker: team code in a rounded rectangle built to the same corner
    # proportions as the W/L badge, so the two read as one shape language.
    tag_h: float = 0.3200                # tag height, of chip height
    tag_pad: float = 0.1600              # horizontal padding inside, of tag height
    tag_letter: float = 0.5500           # letter size, of tag height
    tag_tracking: float = 0.060
    tag_radius: float = 0.500          # tag corner radius, of tag height
    tag_shape: str = "circle"          # circle | pill
    tag_circle: float = 0.4500          # circle diameter, of chip height
    tag_fit: float = 0.7200             # share of the diameter the code may span
    tag_gap: float = 0.0500             # space between text block and tag, of chip width
    tag_right_pad: float = 0.0250       # tag inset from the chip's right edge
    justify_lines: bool = True         # stretch lines to a shared width
    justify_per_role: bool = False      # dates match dates, line twos match
                                        # line twos, rather than each other
    ref_line: str = "WED, 11/28"        # width every line is set to; the
                                        # longest real date, so every month matches
    tag_outline: float = 0.000          # superseded by the two rings below
    tag_ring_contrast: float = 0.0000     # inner ring, in the opposite team colour
    tag_ring_white: float = 0.0750        # outer ring, white; of the accent diameter          # white keyline around the tag, of tag height
    tag_text_stroke: float = 0.032      # black keyline on the letters, of letter size
    tag_fill_accent: bool = True        # gold/purple tag + white letters,
                                        # else white tag + dark letters                # boundary between date zone and team zone
    zone_gap: float = 0.0550             # dead space at the boundary, of chip width
    line1_y: float = 0.355              # vertical centres of the two text lines
    line2_y: float = 0.645
    date_size: float = 0.3350           # font sizes, of chip height
    time_size: float = 0.2900
    vs_size: float = 0.2650
    team_size: float = 0.2900
    dot_w: float = 0.085                # home/away swatch, of chip height
    dot_h: float = 0.058
    dot_gap: float = 0.170              # space between vs/at and the swatch
    date_tracking: float = 0.0000
    date_gap: float = 0.4000           # space between weekday and date, of font size        # letter-spacing, as a fraction of font size
    vs_tracking: float = 0.250
    team_tracking: float = 0.2600
    badge_size: float = 0.1350           # W/L badge square, of chip height
    badge_radius: float = 0.500         # corner radius, of badge size
    badge_font: float = 0.620           # letter size inside the badge, of badge size
    result_gap: float = 0.2600            # space between the W/L badge and the score
    chip_vpad: float = 0.0850            # inner top/bottom margin, of chip height
    line_min_gap: float = 0.0700         # minimum ink gap between the two lines
    # "logo" chip style. Every value measured off the supplied reference card
    # (410x155 px), expressed against chip height unless noted.
    logo_aspect: float = 2.650          # chip width / height
    chip_aspect_max: float = 3.050      # how long a two-column chip may run
                                        # before it stops widening
    logo_border: float = 0.065          # white stroke
    logo_radius: float = 0.440          # corner radius
    logo_stack: bool = False             # draw the offset stroke behind
    logo_offset: float = 0.084          # offset stroke, same on both axes
    logo_disc_mode: str = "crest"       # crest | code
    logo_crest_fit: float = 0.780       # crest size inside the disc
    crest_dir: str = "assets/crests"    # hand-picked per-team marks, white on transparent
    # Per-team overrides for the crest in the disc. "fit" replaces logo_crest_fit;
    # "dx"/"dy" nudge the mark, as a share of the disc diameter.
    # Every mark picked team by team: how far past the zone it is
    # scaled, and any nudge. The right edge stays pinned to the zone
    # line either way, so none is ever cut off on that side.
    # Per-team adjustment inside the split chip's window. "sx"/"sy" nudge the
    # mark across and down as fractions of the chip's height; "sz" zooms it.
    # The older grow/dx/dy/optical keys belong to the contained layout and are
    # ignored here.
    crest_tune: Dict[str, Dict[str, float]] = field(default_factory=lambda: {
        "BOS": {"sz": 0.850},
        "WAS": {"sz": 0.850, "sy": 0.050},
        "MIL": {"sy": -0.050},
        "CHA": {"sx": -0.060},
        "CHI": {"sy": -0.060},
        "CLE": {"sy": 0.060},
        "DAL": {"sz": 0.850},
        "DET": {"sz": 0.900, "sy": 0.150, "sx": -0.100},
        "HOU": {"sz": 0.950, "sy": 0.430},
        "IND": {"sz": 0.780, "sy": 0.115},
        "MIA": {"sy": 0.060},
        "OKC": {"sz": 1.200},
        "ORL": {"sx": -0.060, "sy": -0.050},
        "PHI": {"sz": 0.850, "sy": -0.050},
        "PHO": {"sx": -0.060, "sy": 0.050},
        "TOR": {"sy": 0.010},
    })
    # Overrides layered on crest_tune when the crest is contained rather than
    # cropped by the chip. The base table's "sy" nudges were hand-set for the
    # bleeding layout, where a mark overflowed the chip and had to be pulled
    # back into frame; once the mark is fitted whole those same nudges are what
    # push it off-centre, so the contained board zeroes them. Sizes here were
    # picked by eye against the contained layout. Keeping this separate is what
    # lets the full 14-game board keep the numbers it was tuned with.
    # Two small marks at the far left and right of the board, there only
    # to widen what iOS sees as the content. The Lock Screen scales the
    # wallpaper until its content fills roughly 75% of the screen and
    # never scales below 1.0, so a narrow board gets inflated and its
    # bottom runs off the screen. Widening the wordmark to 0.780 fixed
    # that and was confirmed on the phone at zoom 0.999, which is what
    # established the rule -- these marks aim to do the same job without
    # an oversized wordmark. Whether a faint mark counts is the open
    # question: iOS may measure the pixels or it may look for a salient
    # subject, and only the phone can answer that.
    span_mark: bool = False
    span_mark_width: float = 0.780     # outer edge to outer edge, of image width
    span_mark_size: float = 0.0120     # each mark's side, of image width
    span_mark_alpha: int = 40          # 0-255 white; 255 is plainly visible
    span_mark_height: float = 0.0       # each mark's height, of image width;
                                        # 0 keeps it square. A tall thin tick
                                        # can be drawn at full brightness, so
                                        # it registers whatever iOS measures,
                                        # while taking up little room.

    crest_tune_contain: Dict[str, Dict[str, float]] = field(
        default_factory=lambda: {
            # The base table's "sy" and "sx" nudges were hand-set for the
            # bleeding layout, where a mark overflowed the chip and had to be
            # pulled back into frame. Once the mark is fitted whole, those same
            # nudges are what push it off-centre -- the four teams carrying an
            # "sx" measured 16 to 39px left of the chip centre while every
            # other mark sat dead on it. CHA is zeroed here. DET is halved to
            # -0.050, landing midway between its old -39px and centre, which
            # is where it was judged to look right -- the horse's head leans
            # left, so the mark's ink centre and its optical centre are not
            # the same point. ORL and PHO keep their nudge: both were
            # reviewed and approved as they are, so their 16px offset is a
            # choice, not an oversight.
            "CHI": {"sy": 0.0},
            "CLE": {"sy": 0.0, "sz": 0.900},
            "DET": {"sy": 0.0, "sx": -0.050},
            "HOU": {"sy": 0.0, "sz": 1.000},
            "IND": {"sy": 0.0, "sz": 0.860},
            "MIA": {"sy": 0.0},
            "MIL": {"sy": 0.0},
            "PHO": {"sy": 0.0},
            "WAS": {"sy": 0.0},
            "CHA": {"sx": 0.0, "sz": 0.900},
            "ORL": {"sz": 0.850},
            "BOS": {"sz": 0.920},
            "DEN": {"sz": 0.850},
            "SAC": {"sz": 0.850},
            "UTA": {"sz": 0.850},
            "OKC": {"sz": 1.000},
        })

    # Marks that are already a ring. The chip's own keyline is still drawn, and
    # sits over the mark's thinner ring, so every chip's border matches while the
    # mark stays whole. Sized by radius, not by bounding box: the value is how
    # much of the radius the furthest ink reaches.
    crest_as_disc: Dict[str, float] = field(default_factory=lambda: {})
    logo_code_fit: float = 0.620        # share of the disc's inner width the code may span
    logo_disc_invert: bool = True       # dark disc, white keyline, white code
    logo_disc_border: float = 0.045     # that keyline, of disc diameter
    # "bare" crest: no disc at all. The circle costs roughly a third of the
    # chip's width in padding alone, so dropping it and shortening the date
    # lets the mark itself grow by about 1.8x.
    logo_bare: bool = True
    logo_bare_size: float = 1.250       # crest's long side, of chip height;
                                        # over 1.0 it runs past the chip edges
    logo_bare_cx: float = 0.185         # unused when bare: the mark centres on
                                        # its zone, shifted by logo_bare_dx
    logo_bare_dx: float = -0.060        # every mark sits this far left of its
                                        # zone's centre, of chip height
    # A finished game mirrors the chip - crest on the right, result on the
    # left - so played and upcoming are told apart at a glance.
    logo_swap_played: bool = False
    # How a finished game is set apart: "none", "dim" (the whole chip
    # recedes), "quiet" (keyline drops to grey), "both", "mark" (quiet, and
    # the W/L takes the result's colour), "dimlogo", "bar", "invert" or
    # "ghost".
    played_style: str = "both"
    # What a game in progress shows on its second line: "live", "now",
    # "inplay", "time" (leave the tip-off time up) or "time_dot" (that
    # time with a dot before it). The running score is not an option on
    # purpose - see the note in render.py.
    live_style: str = "live"
    # A chip split three ways: the day and date stacked at the left, the
    # crest large through the middle, the time or result at the right.
    chip_split: bool = True 
    # How the left block is composed. Each is a list of lines; "~" marks a
    # rule drawn between them. Tokens: DAY (FRI), DATE (11/27), MON (NOV),
    # NUM (27), MONDAY (NOV 27), DOTTED (11.27), D1 (F).
    split_left_mode: str = "DAY|NUM" 
    # The right block is built the same way, from the same machinery, so the
    # two sides match in size and shape by construction. Tokens: TIME
    # (7:00PM), HOUR (7:00), MERID (PM), WL (W), SCORE (124-118), US, THEM.
    split_right_mode: str = "OPP|HOUR" 
    split_right_played: str = "US|THEM" 
    split_left_align: str = "centre"   # centre | left
    split_line_ratio: float = 1.000    # second line, relative to the first
    split_day_gold: bool = False       # the day in the home or away colour
    split_date_match: bool = True      # set the day and the date to one
                                       # width; off, each sits at its own
    split_date_grow: float = 2.400     # how far the shorter date line may be
                                       # set larger to meet the longer one
                                       # before the rest becomes letter space
    split_rule: bool = True # a colour rule under the time instead
                                       # of the three-letter plate
    split_rule_w: float = 1.000 # its length: of the text it sits
                                       # under when split_rule_fit, else of
                                       # the zone
    split_rule_fit: bool = True # rule exactly as wide as the text
    split_rule_left: bool = True # a matching white rule on the left
    split_wl_ink: bool = False # set the W or L itself in gold or
                                       # purple rather than white
    split_rule_result: bool = False # on played chips colour it by the
                                       # result rather than home/away
    split_rule_h: float = 0.080 # its thickness, of chip height
    split_rule_gap: float = 0.150      # below the text, of chip height
    split_rule_pos: str = "between" # or "between" the two lines
    split_rule_clear: float = 0.045 # the gap between a line's marks and
                                       # the rule, of chip height. The same
                                       # on both sides of both rules: the
                                       # lines are placed off the rule, so
                                       # a big date and a small day clear
                                       # it by the same amount.
    split_rule_dy: float = 0.000 # nudge the rule off the middle, of
                                       # chip height. The lower line is the
                                       # larger one, so a rule on the exact
                                       # middle sits nearer to it.
    split_inset: float = 0.065 # blocks held in from the chip edge
    split_ref_left: str = "FRI|27"     # the pair the left sizes are solved
                                       # from, so every chip matches it.
                                       # Empty solves from the month, which
                                       # sizes the date off the widest day
                                       # (MON is 67% wider than FRI).
    split_ref_right: str = ""          # same for the right block
    # Rather than solve the right block on its own, take its sizes from the
    # pair the left block solved: "big" is the left's larger line (the
    # date), "small" its smaller (the day). So the time can be the big line
    # with PM small, mirroring the day over the date.
    # Which line of each block is the large one, for "block" squaring.
    split_size_left: str = "small|big"
    split_size_right: str = "big|small"
    split_size_played_sq: str = "big|big"
    # Squaring. Every line is set to one width, so both blocks and both
    # rules are the same width. "month" holds one size per slot for the
    # whole month and tracks the narrow ones out (FRI letterspaces to meet
    # MON); "chip" sizes each line to the width instead, so nothing
    # letterspaces but the day changes size from chip to chip. The two
    # cannot both hold: MON is 67% wider than FRI at one size.
    # "block": each block is set to one width, its large line filling that
    # width and its small line centred under it — so both blocks and both
    # rules match without letterspacing anything.
    # "box": every block is set to the width of the reference pair, so the
    # FRI 27 block is the box each of them fills.
    # "rows": one size per row, shared by both blocks -- the top line of the
    # left block is set at the same size as the top line of the right, so
    # they sit on exactly the same level on every chip. Widths then follow
    # the content, since MON has more letters than 02.
    # "mirror": the right block takes the left block's sizes for that chip,
    # line for line, instead of being sized to a shared width. Each line is
    # then shrunk only if it will not fit its own zone, and each rule is cut
    # to the text above it rather than to a common width.
    split_mirror_sizes: bool = True 
    # Match the left block's WIDTH rather than its sizes: each right line is
    # sized so its marks span the same width the left block does, the way
    # the left already sizes its own two lines to one width. The rule then
    # matches both lines instead of only the wider one.
    split_mirror_width: bool = True
    # How much wider than the left block the right one may run. Equal
    # width is not equal size: "6:30" has twice the characters of "27",
    # so at one width it comes out half the height. A gain above 1 buys
    # the right block back some of that height, out of the crest gap.
    split_mirror_gain: float = 1.3125
    # A scoreline is the one place matching WIDTH goes wrong: 97 and 109 have
    # different digit counts, so holding both to one width set 97 at 52px
    # tall against 109's 32px on the same chip. Both halves take one size
    # instead, solved off this reference, and their widths differ.
    split_score_even: bool = True
    split_score_ref: str = "100"
    # How far to trade equal width for equal letter size. At 0 every line is
    # set so its marks span one width, which is why FRI comes out at 48px and
    # MON at 29px: MON's letters are two thirds wider at any one size, so it
    # has to shrink that far to reach the same width. At 1 every line in a
    # slot carries the same size and the widths differ instead. Both cannot
    # hold at once for strings of different letters.
    split_even: float = 0.000
    # One outright size for the day line, as a fraction of chip height,
    # instead of a size solved from its width. 0 leaves it to split_even.
    # Every day name then carries the same letter height and keeps its
    # own width, which is what a wide MON needs to stop shrinking.
    split_day_size: float = 0.000
    split_square: str = "box"    # "rows"|"box"|"block"|"month"|"chip"|"off"
    # Each block is nudged so its marks centre on the chip rather than
    # hanging off the rule: with a big date under a small day, equal
    # clearances leave the left block sitting low. The nudge is clamped so
    # clearances between the lines and the rule are untouched.
    split_block_centre: float = 1.000
    split_track_max: float = 0.000  # how much letterspacing may be used to
                                    # make up a line's width, per gap, as a
                                    # fraction of its size. Whatever the
                                    # tracking cannot cover is made up by
                                    # sizing, so a larger cap holds the
                                    # levels and a smaller one holds the
                                    # letterforms.
    split_rows_track: bool = False  # in "rows", letterspace every line out
                                    # to the rule's width. Keeps the levels
                                    # and the letterforms; FRI reads F R I.
    split_day_free: bool = False       # the day keeps one size instead of
                                       # being set to the box width
    split_time_big: bool = False       # right block sized by role (7:00
                                       # large over a small PM) rather than
                                       # by width
    split_roles: bool = False          # every block takes the reference
                                       # pair's two sizes outright
    split_num_dx: float = 0.000 # the date nudged right, of chip w
    split_box_scale: float = 1.480 # widen the box past what the base
                                       # type size gives, up to the zone
    split_box_fit: str = "chip" # how a line reaches the box width:
                                       # "scale" sets every line at one
                                       # size and fits it to the box, so
                                       # all of them share a height and a
                                       # width; others keep the type's own
                                       # proportions and so cannot.
    split_box_h: float = 0.185         # the box height, of chip height
                                       # "chip" sizes it to the width,
                                       # "month" holds one size and
                                       # letterspaces the narrow ones out
    split_square_w: float = 1.000      # the shared width, of what fits
    split_square_scope: str = "both"   # one width for both blocks, or "side"
    split_pad_num: bool = True # 02 rather than 2, so dates square
    split_square_cap: float = 3.000    # most a slot may grow to reach width
    split_size_played: str = "small|small"
    split_left: float = 0.235 # left zone, of chip width
    split_right: float = 0.235 # mirrors split_left, so the two
                                       # zones and their margins match and
                                       # the crest lands on the chip's centre
    split_date_size: float = 0.215     # the stacked day and date, of chip height
    split_date_gap: float = 0.255      # between those two lines, of chip height
    split_time_size: float = 0.215     # the time or result, of chip height
    # The mark is held inside the gap on both axes, with the same margin
    # of chip left around every one -- sized on width alone, a tall mark
    # runs past the chip's top and bottom and is cut by them.
    split_crest_contain: bool = False
    # The right zone can be widened on its own when its block needs more
    # room than the left's. Its own inset then keeps the text the same
    # distance from the chip's edge, and the crest can stay centred on the
    # chip rather than on a gap that is no longer central.
    split_inset_right: float = 0.0576    # -1 follows split_inset
    split_crest_centre: str = "chip"    # "gap" | "chip" | "type"
    split_crest_pad: float = 0.055     # black held between the mark and the
                                       # chip's white keyline, of chip height
    split_crest_buffer: float = 0.030  # space held between the text and the
                                       # window the mark is cut to, of chip
                                       # width
    # Bow the window's sides into a pair of parentheses instead of rounding
    # its corners. The value is the arc's radius as a multiple of the chip's
    # height: 0.5 is a semicircle, larger is a gentler curve, 0 is off.
    split_crest_arc: float = 0.620
    split_crest_round: float = 0.000   # round the ends of the window the
                                       # mark is cut to, as a fraction of
                                       # the chip's height. 0 leaves the
                                       # square cut; 0.5 makes it a pill.
    split_crest_margin: float = 0.130  # black kept around it, of chip height
    split_crest_grow: float = 1.000 # crest scale through the middle
    split_pad: float = 0.045           # breathing room at each end, of width
    live_crest_grow: float = 1.300      # how big the crest goes when it is
                                        # the only thing on the chip
    live_cursive_font: str = "assets/fonts/AlexBrush.ttf"
    live_cursive_word: str = "Live"
    live_cursive_size: float = 1.050    # of chip height
    live_cursive_alpha: float = 0.28    # how far back it sits
    played_dim: float = 0.700           # how far a dimmed chip fades, 0-1
    played_dim_text: bool = True       # the date and score fade with the rest;
                                       # off, only the chip and crest recede
    played_bar: float = 0.085         # colour bar along a played chip's foot
    played_keyline: float = 0.00       # keyline level for a played chip, 0-1
    # A played chip's own keyline is left dark; this line stands in for it.
    # At 0.009 it read 2px against an upcoming chip's 11px, and because it
    # sat on the outer edge rather than where that band's inner edge falls,
    # it left 14px of black between itself and the crest where the chip
    # beside it had 4. Matched to logo_border, both come out the same, and
    # the veil then fades it with the rest of the chip.
    played_hairline: float = 0.065     # white line standing in for the
                                       # keyline, of chip height
    played_hairline_inset: bool = True  # sit it where the full keyline's
                                        # inner edge is, not on the outer
                                        # edge (no-op once the two match)
    played_keyline_bright: bool = False  # redraw it after the chip has
                                         # faded, so it stays full white
    played_accent: bool = True         # keep the home/away cling after the game
    # The W/L sits in a small disc rather than loose on the chip's black.
    # "none" leaves the W/L bare, "white" is a white disc with the result's
    # colour as the letter, "fill" is a gold/purple disc with a white letter,
    # and "dot" drops the letter entirely: the colour alone says win or loss.
    played_badge: str = "none"
    played_badge_size: float = 0.50    # the dot's whole footprint, rim and
                                       # all, of the date's type size
    played_badge_ring: float = 0.00    # white rim, of that footprint. It eats
                                       # inward, so the colour comes out at
                                       # size * (1 - 2 * ring)
    played_badge_letter: float = 0.58  # letter inside it, of the DISC's size,
                                       # so the rim holds as the disc resizes
    played_badge_stroke: float = 0.06  # black keyline on a white letter over a
                                       # filled disc, of the letter's size; it
                                       # is what separates white from gold
    # A W or L on the crest itself for a played game, so the result reads
    # without parsing two numbers. "none" leaves it off; "bare" is the letter
    # alone, "disc" a white circle with the result's colour as the letter,
    # "fill" a gold or purple circle with a white letter, "shade" a black
    # circle so the mark behind still shows through, "ring" an outline.
    # What the mark is centred on. "crest" follows the artwork, which means
    # it follows each team's sx/sy nudge -- Detroit's plate came out 26px
    # low and Phoenix's 8px left. "chip" puts every one in the same place.
    played_crest_mark_anchor: str = "chip"   # "chip" | "crest"
    played_crest_mark: str = "plate"
    played_crest_mark_size: float = 0.420    # the circle, of chip height
    played_crest_mark_letter: float = 0.660  # letter, of the circle
    played_crest_mark_stroke: float = 0.070  # black keyline on a bare letter
    played_crest_mark_over_dim: bool = False  # lay it after the veil, so the
                                              # result keeps full strength
    played_crest_mark_shape: str = "circle"  # "circle" | "square"
    played_crest_mark_rim: float = 0.000     # white rim, of the badge
    played_crest_mark_dx: float = 0.000      # nudge off the crest's centre,
    played_crest_mark_dy: float = 0.000      # of chip height
    played_crest_mark_alpha: float = 1.000   # for "ghost", how solid it is
    # The badge's body and its letter. loss_ink is a lightened purple meant
    # for a bare L on black; on a filled badge it reads washed out, so
    # "result" uses the official purple. "flip" puts the Lakers' other
    # colour in the letter -- purple on gold, gold on purple -- which is a
    # far stronger pairing than white on gold.
    played_crest_mark_badge: str = "result"  # "result" | "white" | "black"
    played_crest_mark_ink: str = "white"      # "flip" | "white" | "black"
                                             #  | "result"
    played_crest_mark_rim_ink: str = "white"  # the rim's own colour
    played_crest_mark_gap: float = 0.000     # black ring held outside the
                                             # badge, of badge size, so it
                                             # separates from busy artwork
    played_crest_mark_opacity: float = 1.000  # badge body, so the mark can
                                              # still read through it
    # "plate" rebuilds the old three-letter plate -- black body, white
    # keyline outside it, rounded like the chip -- with a single white
    # letter in it. Its height and radius follow crest_label_*; only the
    # width is its own, since one letter needs far less than three.
    played_crest_mark_plate_w: float = 0.380  # plate width, of chip height
    played_crest_mark_plate_h: float = 0.280  # plate height, of chip height
    # The plate's three colours, each on its own. "result" is gold for a win
    # and purple for a loss; "flip" is the other one of that pair, which is
    # what keeps a letter off white-on-gold.
    played_crest_mark_plate_body: str = "black"  # "black"|"result"|"white"
    played_crest_mark_plate_ring: str = "white"  # "white"|"result"|"flip"
                                                 #  |"black"|"none"
    played_crest_mark_plate_ring_w: float = 1.000  # of crest_label_ring
    played_accent_over_dim: bool = False  # True lays that cling after the veil,
                                       # so the one spot of colour keeps its
                                       # strength while the chip recedes; off,
                                       # it fades with everything else
    played_accent_hairline: bool = True  # a played chip's cling matches its hairline
                                       # of chip height, so the shape still reads
                                       # separates it from the background
    # A thin ring around the mark, so a shape like the Jazz note reads as
    # round the way the Warriors and Blazers marks already do. 0 turns it
    # off. The stroke is 2.66% of the ring's diameter, measured off the
    # Warriors' own ring so it matches a mark that came with one.
    # Sizing the mark by its long side leaves a wide logo sitting small with
    # air around it while a tall one overflows and gets cut. Driving off the
    # height instead makes every mark overflow, and a fixed zone crops the
    # width, so all 29 are cut the same way.
    logo_bare_fill_height: bool = True
    logo_bare_zone: float = 0.400       # the crest's share of chip width
    # Every mark drawn exactly the zone's width and centred in it: flush at
    # the zone line on the right, running out to the chip's edge on the left,
    # so all 29 occupy the identical patch of chip and none is cut off on the
    # right. Overrides bleed, zoom and the left lean, which are what used to
    # leave some marks short of the zone and all of them sitting left of it.
    logo_bare_flush: bool = True
    logo_bare_grow: float = 1.000       # with flush on, scale every mark
                                        # past the zone by this much. The
                                        # right edge stays pinned to the
                                        # zone line, so the growth is cut
                                        # off the left and the top only.

    # A small plate over the middle of the crest carrying the team's code, so
    # a mark you do not recognise still tells you who it is.
    crest_label: bool = True
    split_label: bool = False# show the three-letter plate in the
                                       # split layout too, where the rule
                                       # would otherwise stand in for it
    crest_label_w: float = 0.560        # plate width, of chip height
    crest_label_h: float = 0.230        # plate height, of chip height
    crest_label_radius: float = 0.440    # corner radius, of plate height
    crest_label_size: float = 0.160     # letter size, of chip height
    crest_label_track: float = 0.030    # letter spacing, of letter size
    crest_label_ring: float = 0.075     # white keyline on the plate, of its height
    crest_label_dx: float = 0.000       # nudge the plate off that centre
    # What the plate says, where the feed's own code is not what you want.
    # Keyed by the schedule abbreviation, so the crest and the fixture keep
    # looking themselves up by that and only the lettering changes.
    crest_label_code: Dict[str, str] = field(default_factory=lambda: {
        "PHO": "PHX",                   # and Phoenix PHX
    })
    crest_label_dy: float = 0.000
    logo_bare_ring: float = 0.000       # ring diameter, of chip height
    logo_bare_ring_w: float = 0.0266    # stroke, of ring diameter
    logo_bare_in_ring: float = 0.860    # crest size inside the ring
    logo_bare_text_cx: float = 0.655    # unused when bare: the block centres
                                        # itself in the space the crest leaves
    logo_bare_type: float = 0.300       # date and time when bare, of chip height
    # Clearance either side of the text when bare. Asymmetric on purpose:
    # the left side only has to clear a graphic, the right is the chip's
    # own edge and the colour cling, so it wants more air.
    logo_bare_gap_l: float = 0.045      # of chip width
    logo_bare_gap_r: float = 0.075
    logo_line_grow_max: float = 1.000   # how much larger the shorter of the
                                        # two lines may be set to reach the
                                        # other's width before tracking takes over
    time_compact: bool = False          # 4PM rather than 4:00PM on the hour
    # How the chip for a game happening TODAY is set apart from the rest.
    # "none" treats it like any other. The rest are the candidates:
    #   keyline  - the chip's white border is drawn in gold
    #   halo     - a gold stroke offset behind the chip, sticker-stack style
    #   glow     - a soft gold bloom radiating out from the chip
    #   today    - the date line reads TODAY instead of MON, 11/9
    #   goldtime - the tip-off time is set in gold
    #   fill     - the chip's black body becomes Lakers purple
    #   crest    - the opponent's mark is rendered in gold
    #   rule     - a short gold rule under the date and time
    #   invert   - gold chip, black type
    #   focus    - today keeps full strength; every other upcoming chip is
    #              veiled back a little
    #   accent      - the chip is filled with its own home/away colour and the
    #                 corner cling comes off, the fill having taken its job
    #   accentdeep  - the same, mixed back toward black so the colour sits
    #                 down into the board rather than glowing off it
    #   accentblock - the same, and the white border goes too: one solid
    #                 shape of colour
    #   accenttint  - the chip keeps its black, with the colour laid over it
    #                 at part strength
    #   accentgrad  - the fill deepens toward the bottom-right, so the colour
    #                 still reads as coming from where the cling was
    today_style: str = "none"      
    # Whose contrast the type and the crest follow on an accent-filled chip.
    # "auto" flips them to black on a light body (gold) and leaves them white
    # on a dark one (purple). "white" keeps them white on both, so today's
    # chip is the same object in either colour and only the colour moves.
    today_accent_ink: str = "white"
    # The crest on an accent-filled chip. "original" leaves the team's own
    # mark exactly as it is drawn on every other chip; "ink" flips it with
    # the type, which keeps it visible on a light body at the cost of the
    # mark no longer matching itself elsewhere on the board.
    today_accent_crest: str = "original"
    # Today marked on the code plate alone - the small ringed pill over the
    # crest - leaving the chip's own black alone. Independent of today_style.
    #   plate      - the plate fills with the home/away colour
    #   ring       - its white keyline takes that colour instead
    #   both       - keyline and plate together
    #   letters    - plate stays black, the code itself takes the colour
    #   halo       - a second ring of colour outside the white one
    #   thickring  - the keyline in colour, at double weight
    #   goldplate  - the plate is gold whatever the fixture
    #   goldring   - the keyline is gold whatever the fixture
    #   grow       - coloured plate, set larger
    #   white      - white plate, the code in colour
    #   whitepill  - white plate, black code, thick keyline in colour
    # Home/away carried by the code plate's keyline on EVERY chip, with the
    # corner cling dropped board-wide - the same idea as today_plate
    # "thickring", applied as the general rule rather than as today's mark.
    # With this on, today needs its own marker again; today_plate still
    # applies over the top.
    crest_label_accent: bool = False
    # White pill with black letters, board-wide. Pairs with crest_label_accent
    # so the coloured keyline is what separates it from the white crest it
    # sits on.
    crest_label_invert: bool = False
    crest_label_accent_w: float = 2.10     # that keyline's weight multiple
    # The same keyline on a finished game. The veil already takes its colour
    # down; thinning it as well lets a played chip step further back without
    # losing the fixture. 1.00 is the weight the plain white keyline uses.
    crest_label_accent_played: float = 0.70
    today_plate: str = "none"
    # With the plate marking today in the home/away colour, the corner cling
    # is the same fact twice. False pulls it from today's chip only; every
    # other chip keeps its own.
    today_plate_cling: bool = False
    today_plate_grow: float = 1.22     # "grow": plate size against its normal
    today_plate_thick: float = 2.10    # "thickring": keyline weight multiple
    today_plate_halo: float = 1.15     # "halo": the outer ring, of the white
    # Mixes a LIGHT accent back toward black when the ink is white. 1.0, the
    # setting here, leaves the official colour exactly as it is, so the fill
    # matches the cling value for value - which is the point - at the cost of
    # white-on-gold measuring about 1.7:1. Lower it if the home chip ever
    # needs to be readable rather than matched: 0.58 gives 4.8:1.
    today_accent_light_mix: float = 1.0
    today_accent_mix: float = 0.62     # "accentdeep": how far toward black
    today_accent_tint: float = 0.46    # "accenttint": the colour's strength
                                       # over the chip's own black
    today_accent_grad: float = 0.38    # "accentgrad": the colour's strength
                                       # at the far (top-left) corner
    today_halo: float = 0.085          # halo offset/stroke, of chip height
    today_glow: float = 0.230          # bloom radius, of chip height
    today_glow_alpha: float = 0.70     # bloom strength, 0-1
    today_fill: RGBA = (46, 20, 72, 236)   # the "fill" body colour
    today_rule_y: float = 0.885        # rule centre, of chip height
    today_rule_h: float = 0.040        # rule thickness, of chip height
    today_rule_w: float = 0.620        # rule width, of the text block's width
    today_dim: float = 0.300           # how far "focus" veils the other
                                       # upcoming chips, 0-1
    logo_disc: float = 0.619            # white disc diameter
    logo_disc_cx: float = 0.191         # disc centre, of chip width
    logo_text_cx: float = 0.622         # text block centre, of chip width
    logo_line1: float = 0.387           # line centres
    logo_line2: float = 0.680
    logo_type: float = 0.274            # date and time, both the same size
    logo_text_gap: float = 0.055        # clearance either side of the text
    logo_cling_rise: float = 0.120      # how far up the right side the run goes
    logo_corner_w: float = 0.142        # arc thickness, when corner mode is used
    logo_cap_depth: float = 0.420       # end-cap depth, of arc thickness
    logo_cap_radius: float = 0.170      # end-cap corner radius
    logo_accent: str = "none"             # ring | gap | corner | none
    logo_ring_w: float = 0.075          # colour ring around the disc
    logo_code: float = 0.330            # team code inside the disc
    logo_mark_circle: bool = False       # W/L sits in a small white disc
    logo_mark_dia: float = 0.980        # that disc's diameter, of the score size
    logo_mark_fit: float = 0.560        # share of the disc the letter may span
    logo_mark_size: float = 0.680       # W/L size, of the score's size
    logo_mark_gap: float = 0.360        # space after the W/L, of the score's size
    logo_mark_fill: str = "track"        # how a short score reaches the
                                        # month's width: gap | track | none
    logo_mark_font: str = "assets/sans/Khula-ExtraBold.ttf"
    logo_code_font: str = "assets/sans/Khula.ttf"
    min_shrink: float = 0.62            # floor for auto-shrinking an overlong line
    # Footer.
    grid_bottom_pad: float = 0.0
    wordmark_y: float = 0.9094          # level with the flashlight/camera buttons
    wordmark_width: float = 0.235       # of image width
    record_y: float = 0.9363
    month_y: float = 0.8330
    month_size: float = 0.0215          # of image height
    record_size: float = 0.0165
    month_tracking: float = 0.300
    record_tracking: float = 0.140
    record_weight: str = "light"        # the face the record is set in


@dataclass
class Config:
    device: str = DEFAULT_DEVICE
    size: Optional[Tuple[int, int]] = None
    timezone: str = "America/Los_Angeles"
    chip_style: str = "logo"
    date_format: str = "full"           # full "FRI, 10/23" | nocomma "FRI 10/23"
                                        # | dayonly "FRI, 23" | nameless "10/23"
    font_path: Optional[str] = "assets/sans/Khula.ttf"   # all chip text
    marker: str = "tag"                  # vs | tint | dot | stripe | pill | tag
    team: str = "lal"
    team_color: str = "552583"       # hex used to key the wordmark out of the logo
    wordmark_path: Optional[str] = None  # override with your own PNG
    background: Optional[str] = None
    background_align: str = "center"   # top | center | bottom crop for tall screens
    show_scores: bool = True
    record_includes_postseason: bool = False
    # What the board shows. "month" is a calendar month. "rolling" is a
    # window that moves with the season: the last few results, then the
    # games still to come, running past the end of the month and into the
    # next one rather than emptying out as a month is played off.
    window: str = "rolling"             # "month" | "rolling"
    window_played: int = 3              # results kept behind today
    window_upcoming: int = 11           # games ahead of it
    pad_odd_months: bool = True         # repeat the last game so rows stay paired
    single_column_max: int = 8          # <= this many games render in one centred column
    scrim: float = 0.15                 # darkening behind the grid, 0..1
    month: Optional[str] = None         # "YYYY-MM" override; default = today
    roll_when_done: bool = True         # once every game in the month has been
                                        # played, show the next month instead
    show_month: bool = False            # print the month name above the wordmark
    palette: Palette = field(default_factory=Palette)
    layout: Layout = field(default_factory=Layout)

    @property
    def dimensions(self) -> Tuple[int, int]:
        if self.size:
            return self.size
        if self.device not in DEVICES:
            raise SystemExit(
                "Unknown device %r. Choose one of: %s"
                % (self.device, ", ".join(sorted(DEVICES)))
            )
        return DEVICES[self.device]
