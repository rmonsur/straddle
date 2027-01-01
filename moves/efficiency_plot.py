"""python3 moves/efficiency_plot.py > docs/img/source-release.svg"""
from html import escape

import efficiency


def chart(pairs):
    """Six paired timelines on one elapsed-time scale, with observed end events."""
    teal, amber, ink, dim = "#54e6c4", "#ffb86b", "#eef6fa", "#afc4d5"
    grid = "#334858"
    plot = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 810" role="img" aria-labelledby="title desc">',
            '<title id="title">Source memory release and aborted moves in six matched comparisons</title>',
            '<desc id="desc">Each row compares two runs of the same Virtax fork. The lower bar ends when the '
            'source can release memory. The upper bar ends when migration aborts and the VM remains on the source.</desc>',
            '<rect width="1200" height="810" rx="16" fill="#0c1c29"/>',
            '<g font-family="Helvetica,Arial,sans-serif" style="font-variant-numeric:tabular-nums">']

    def label(x, y, s, size=18, color=ink, weight=400, anchor="start"):
        plot.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                    f'font-weight="{weight}" text-anchor="{anchor}">{escape(s)}</text>')

    def line(x1, y1, x2, y2, color=grid, width=1):
        plot.append(f'<path d="M{x1:.1f} {y1} L{x2:.1f} {y2}" stroke="{color}" stroke-width="{width}"/>')

    def x(t):
        return 203 + 3.75 * t

    off, on = (efficiency.total(pairs, arm, "sent") / efficiency.GIB for arm in ("off", "on"))
    label(42, 49, "STRADDLE    /    VIRTAX 0.1.23    /    1 Gbit/s    /    1 JAN 2027", 17, teal, 600)
    label(42, 102, "When could the old host let go of the guest?", 41, ink, 700)
    for start, color, caption in [(44, amber, "Off    ·    Migration aborted"), (375, teal, "On    ·    Source memory released")]:
        line(start, 147, start+31, 147, color, 12)
        label(start+45, 153, caption, 19)
    label(1157, 153, "Seconds from request", 18, dim, anchor="end")
    for tick in (0, 30, 60, 90, 120, 150, 180, 210, 240):
        line(x(tick), 205, x(tick), 643)
        label(x(tick), 194, str(tick), 17, dim, anchor="middle")
    for i, ((work, block), pair) in enumerate(pairs.items()):
        y = 231 + 72*i
        label(42, y+16, f"{'Writers' if work == 'writers' else 'stress-ng'}  ·  {block}", 19)
        for arm, color, dy in (("off", amber, 0), ("on", teal, 22)):
            end = pair[arm].end_s
            line(x(0), y+dy, x(end), y+dy, color, 12)
            label(round(x(end))+10, y+dy+6, f"{end:.1f} s", 17, color, 600)
    line(42, 664, 1158, 664)
    label(42, 710, f"{off:.2f} GiB across six aborts", 28, amber, 700)
    label(572, 710, f"{on:.2f} GiB across six completions", 28, teal, 700)
    label(42, 753, f"{1-on/off:.1%} less peer traffic with late pages, including transfers after guest resumption.", 21)
    label(42, 783, "Post-hoc analysis of the same fork in separate trials. Traffic covers both directions over each full observation.", 17, dim)
    return "\n".join(plot + ["</g>", "</svg>"]) + "\n"


if __name__ == "__main__":
    print(chart(efficiency.pairs()), end="")
