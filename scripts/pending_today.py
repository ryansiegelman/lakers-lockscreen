"""Is there a Lakers game today that has not finished yet?

Prints "pending" when today still holds a game without a final score, and
"done" otherwise. The workflow uses it to decide whether to keep watching:
a run that lands in the evening stays alive across the game rather than
rendering once and leaving the board stale until the next cron delivery.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone

from lakerscreen.config import Config
from lakerscreen.espn import load_games, season_for


def main() -> int:
    cfg = Config()
    now = datetime.now(timezone.utc)
    try:
        games = load_games(team=cfg.team, seasons=[season_for(now)],
                           tzname=cfg.timezone, ttl=0)
    except Exception as exc:                      # a feed blip is not "done"
        print("pending")
        print("could not read the schedule: %s" % exc, file=sys.stderr)
        return 0
    today = None
    for g in games:
        if today is None:
            today = g.start_local.date().__class__  # keep the tz-aware date type
        break
    # "Today" in the board's own timezone, which is what lights a chip.
    local_now = None
    for g in games:
        local_now = now.astimezone(g.start_local.tzinfo)
        break
    if local_now is None:
        print("done")
        return 0
    todays = [g for g in games if g.start_local.date() == local_now.date()]
    if not todays:
        print("done")
        return 0
    unfinished = [g for g in todays if not (g.completed and g.won is not None)]
    print("pending" if unfinished else "done")
    for g in todays:
        print("  %s %s  %s" % (g.start_local.strftime("%H:%M"), g.opponent,
                               "final" if (g.completed and g.won is not None)
                               else "not final"), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
