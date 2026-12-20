# Santa's Reindeer Caught Napping on the Job

A wordless 1024x1024 Christmas Eve cartoon, drawn entirely by code.

On the busiest night of the year, one of Santa's reindeer has curled up
in the snow and fallen fast asleep: Santa hat slipped down over his
forehead, snore bubbles and Z's drifting up, snow settling on his back.
His harness is half undone — one strap dangles unbuckled in the snow,
one hoof is still caught in its loop — while the sleigh waits behind
him, loaded with gifts, lantern lit, going nowhere.

## How it works

`main.py` uses only the Python standard library. It implements a small
raster canvas (ellipses, polygons, thick strokes, arcs, beziers,
alpha blending) at 2x supersampling for anti-aliasing, downsamples to
1024x1024, and encodes the PNG directly with `zlib`/`struct`.
No image assets, no third-party packages, no network.

## Run

```sh
python3 main.py            # writes /output/entry.png
ENTRY_OUTPUT=entry.png python3 main.py   # local test
```

Output: PNG, 1024x1024, well under 1 MiB. Renders in a few seconds.
