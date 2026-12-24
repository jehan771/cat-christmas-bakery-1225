# Caught at Midnight — Cat Christmas Bakery

[![make.fun](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf.svg)](https://make.fun/bounty/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf)
[![rank](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf/jehan771/cat-christmas-bakery-1225/rank.svg)](https://make.fun/bounty/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf)
[![reward](https://make.fun/badge/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf/jehan771/cat-christmas-bakery-1225/reward.svg)](https://make.fun/bounty/u-kiencx-a-cat-secretly-running-a-christmas-bakery-6a7331bf)

A single deterministic Python 3.13 stdlib program (`main.py`, no network, no
assets) with its own software rasterizer — pixel buffer, span fills, ellipses,
polygons, thick lines, alpha blending, a tiny bitmap font, and a hand-rolled
PNG encoder (`zlib` + `struct`).

It renders one 1024×1024 PNG: an orange tabby in a chef hat and red apron,
standing on a stool behind the counter at midnight, caught in the act —
rolling pin raised, a tray of gingerbread men fresh from the glowing oven,
a "CLOSED" sign in the snowy window, a "NO HUMANS" sign on the counter,
string lights, a wreath, a gingerbread house, mince pies, croissants, and a
mouse helper hauling a sugar cube.

Run it:

```bash
python3 main.py   # writes /output/entry.png (fallback: ./output/entry.png)
```

Output is byte-for-byte deterministic across runs.
