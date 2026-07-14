"""CLI: render a static PNG preview for each event, alongside the .qgs projects.

Reads the per-event layers written by scripts 01-03 and writes one
``glof_XXX.png`` per event into ``results/previews/`` for quick flip-through review.
"""

import argparse
import sys
from pathlib import Path

from glofs_exposure.config import get_path
from glofs_exposure.preview import render_event_preview


def _event_sort_key(p: Path):
    return (0, int(p.name)) if p.name.isdigit() else (1, p.name)


def main():
    parser = argparse.ArgumentParser(description="Render per-event PNG previews")
    parser.add_argument(
        "--events-dir", type=Path, default=get_path("events_dir"),
        help=f"Per-event layer root (default: {get_path('events_dir')})",
    )
    parser.add_argument(
        "--out-dir", type=Path, default=get_path("results_dir") / "previews",
        help=f"Preview output folder (default: {get_path('results_dir') / 'previews'})",
    )
    parser.add_argument(
        "--events", type=int, nargs="+",
        help="Only render these event ids (default: all found)",
    )
    parser.add_argument("--dpi", type=int, default=110, help="Output resolution (default: 110)")
    parser.add_argument(
        "--no-basemap", action="store_true", help="Skip the OpenTopoMap basemap (offline)",
    )
    parser.add_argument(
        "--cache-dir", type=Path, default=get_path("data_dir") / "tile_cache",
        help="On-disk XYZ tile cache (default: data/tile_cache)",
    )
    args = parser.parse_args()

    if not args.events_dir.exists():
        sys.exit(f"Events dir not found: {args.events_dir} (run scripts 01-03 first)")

    event_dirs = sorted(
        (d for d in args.events_dir.iterdir() if d.is_dir()), key=_event_sort_key
    )
    if args.events:
        wanted = {str(e) for e in args.events}
        event_dirs = [d for d in event_dirs if d.name in wanted]

    ok = 0
    for event_dir in event_dirs:
        try:
            event_id = int(event_dir.name)
        except ValueError:
            continue
        out_path = args.out_dir / f"glof_{event_id:03d}.png"
        print(f"  event {event_id:>3} -> {out_path.name} ... ", end="", flush=True)
        try:
            done = render_event_preview(
                event_dir, out_path, dpi=args.dpi,
                basemap=not args.no_basemap, cache_dir=args.cache_dir,
            )
            print("ok" if done else "skipped")
            ok += int(done)
        except Exception as exc:  # noqa: BLE001 — one bad event shouldn't stop the batch
            print(f"FAILED ({exc})")

    print(f"\nRendered {ok}/{len(event_dirs)} previews -> {args.out_dir}")


if __name__ == "__main__":
    main()
