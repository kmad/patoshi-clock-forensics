"""Make a standalone vector comparison from the raw double-helix cells."""

from pathlib import Path
from html import escape
from helix_audit import datasets, audit

HERE = Path(__file__).resolve().parent
INK = "#142d33"
TEAL = "#006d63"
RED = "#af3b1f"
MID = "#486166"


def draw():
    _, _, labels, _, stamp, e, _, _ = datasets()
    report, _ = audit()
    bounds = report["slope_bounds"]
    q = [i for i in labels if 1300 <= i <= 2126]
    main = [i for i in q if 1400 <= i <= 1915]
    assert len(main) == 458 and len(q) == 709
    v = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 980" width="1120" height="980" role="img" aria-labelledby="title desc">',
        '<title id="title">Bitcoin’s double helix, measured two ways</title>',
        '<desc id="desc">The same 709 labelled dots show a flatter slope per block, but closely matching slopes per hour. Both tracks in the middle ascend at about 22 ExtraNonce steps per hour.</desc>',
    ]

    def rect(x, y, w, h, c):
        v.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{c}"/>')

    def text(
        x, y, s, sz=17, c=INK, anchor="start", weight=400, font="Helvetica, Arial, sans-serif"
    ):
        v.append(
            f'<text x="{x:.1f}" y="{y}" text-anchor="{anchor}" font-family="{font}" font-size="{sz}" fill="{c}" font-weight="{weight}">{escape(str(s))}</text>'
        )

    def line(x, y, z, r, c, width=1):
        v.append(
            f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{z:.2f}" y2="{r:.2f}" stroke="{c}" stroke-width="{width}"/>'
        )

    rect(0, 0, 1120, 980, "#fcfbf6")
    text(
        50,
        44,
        "BITCOIN   /   JANUARY 2009   /   MINING HISTORY",
        15,
        RED,
        weight=650,
        font="Menlo, monospace",
    )
    text(
        50,
        103,
        "Bitcoin’s double helix, measured two ways",
        46,
        INK,
        weight=500,
        font="Georgia, serif",
    )
    text(
        50,
        142,
        "Each dot is a labelled block. The shaded interval contains two rising counter tracks.",
        21,
        MID,
    )
    for mode, top in enumerate([235, 607]):
        title = "A    /    Chain growth" if not mode else "B    /    Elapsed header time"
        label = "counter steps per block" if not mode else "counter steps per hour"
        values = [bounds["before"], bounds, bounds["after"]]
        key = "per_hour" if mode else "per_height"
        middle = values[1][key]
        row = [f"{values[0][key]:.2f}", f"{middle[0]:.2f}–{middle[1]:.2f}", f"{values[2][key]:.2f}"]
        text(50, top - 40, title, 22, INK, weight=650)
        text(
            1064,
            top - 40,
            f"{row[0]}   /   {row[1]}   /   {row[2]}     {label}",
            19,
            MID,
            anchor="end",
        )
        left = 118
        right = 1064
        bottom = top + 233
        position = lambda i: (stamp[i] - stamp[1300]) / 3600 if mode else i - 1300
        x = lambda v: left + (right - left) * v / position(2126)
        y = lambda v: bottom - (bottom - top) * v / 1500
        xmin, xmax = x(position(1400)), x(position(1915))
        rect(xmin, top, xmax - xmin, bottom - top, "#fae9df")
        for k in [0, 300, 600, 900, 1200, 1500]:
            line(left, y(k), right, y(k), "#cad7d1" if k else "#95a9a5")
            text(left - 12, y(k) + 6, f"{k:,}", 16, MID, "end")
        for i in q:
            c = RED if 1400 <= i <= 1915 else TEAL
            v.append(
                f'<circle cx="{x(position(i)):.2f}" cy="{y(e[i]):.2f}" r="2.15" fill="{c}" opacity=".78"/>'
            )
        ticks = [0, 24, 48, 72, 96, 120, 144] if mode else list(range(1300, 2101, 100))
        for value in ticks:
            tx = x(value if mode else value - 1300)
            text(tx, bottom + 24, f"{value:,}", 16, MID, "middle")
        text(
            590,
            bottom + 55,
            "Hours since block 1,300" if mode else "Block height",
            17,
            MID,
            "middle",
            600,
        )
        text(50, top - 10, "ExtraNonce", 14, MID, "start", 600)
    line(50, 922, 1070, 922, "#b6c9c3")
    text(
        50,
        953,
        "Source   /   Bitcoin headers and coinbases, heights 1,300–2,126. Labels from J. Lopp. Bounds assume two rising tracks.",
        15,
        MID,
    )
    v.append("</svg>")
    folder = HERE / "figures"
    folder.mkdir(exist_ok=True)
    (folder / "double-helix.svg").write_text("\n".join(v) + "\n")


if __name__ == "__main__":
    draw()
