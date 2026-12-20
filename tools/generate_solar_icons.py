import json, math, re, sys, urllib.request

ICONS = [
    ("ICON_PLAY", "play-linear"),
    ("ICON_CODE", "code-linear"),
    ("ICON_TERMINAL", "programming-linear"),
    ("ICON_SETTINGS", "settings-linear"),
    ("ICON_DELETE", "trash-bin-minimalistic-linear"),
    ("ICON_CLIPBOARD", "clipboard-linear"),
    ("ICON_COPY", "copy-linear"),
    ("ICON_PLUS", "add-linear"),
    ("ICON_STOP", "stop-linear"),
    ("ICON_CLOSE", "close-linear"),
    ("ICON_SEARCH", "magnifier-linear"),
    ("ICON_REFRESH", "refresh-linear"),
    ("ICON_FOLDER", "folder-linear"),
    ("ICON_SAVE", "diskette-linear"),
    ("ICON_PLUG", "plug-circle-linear"),
    ("ICON_GLOBE", "globe-linear"),
    ("ICON_TREE", "tree-linear"),
    ("ICON_PULSE", "pulse-linear"),
    ("ICON_MINIMIZE", "minimize-linear"),
    ("ICON_CURSOR", "cursor-linear"),
    ("ICON_MOVE", "move-linear"),
    ("ICON_ROTATE", "rotate-clockwise-linear"),
    ("ICON_SCALE", "scale-linear"),
]

NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def tokenize(d):
    tokens = []
    i = 0
    n = len(d)
    while i < n:
        c = d[i]
        if c in " \t\r\n,":
            i += 1
        elif c.isalpha():
            tokens.append(c)
            i += 1
        else:
            m = NUM_RE.match(d, i)
            if not m:
                raise ValueError(f"bad path char {c!r} at {i}")
            tokens.append(float(m.group()))
            i = m.end()
    return tokens


def arc_to_center(x1, y1, rx, ry, phi_deg, fa, fs, x2, y2):
    if rx == 0 or ry == 0:
        return None
    phi = math.radians(phi_deg % 360.0)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cp * dx + sp * dy
    y1p = -sp * dx + cp * dy
    rx, ry = abs(rx), abs(ry)
    lam = x1p * x1p / (rx * rx) + y1p * y1p / (ry * ry)
    if lam > 1.0:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(0.0, num / den)) if den != 0 else 0.0
    if fa == fs:
        coef = -coef
    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2.0
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2.0
    def ang(ux, uy, vx, vy):
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        a = math.acos(max(-1.0, min(1.0, dot / mag))) if mag else 0.0
        if ux * vy - uy * vx < 0:
            a = -a
        return a
    th1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dth = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not fs and dth > 0:
        dth -= 2 * math.pi
    elif fs and dth < 0:
        dth += 2 * math.pi
    return cx, cy, rx, ry, phi, th1, dth


def flatten_cubic(p0, p1, p2, p3):
    approx = (math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3))
    steps = max(4, min(28, int(approx / 1.6) + 2))
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt**3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def flatten_quad(p0, p1, p2):
    approx = math.dist(p0, p1) + math.dist(p1, p2)
    steps = max(3, min(20, int(approx / 1.6) + 2))
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def parse_path(d):
    """Return list of (points, closed) subpaths in absolute coords."""
    toks = tokenize(d)
    i = 0
    n = len(toks)
    subpaths = []
    cur = []
    closed = False
    x = y = 0.0
    sx = sy = 0.0
    last_ctrl = None
    last_cmd = None
    cmd = None

    def flush():
        nonlocal cur, closed
        if len(cur) >= 2:
            subpaths.append((cur, closed))
        cur = []
        closed = False

    def read_num():
        nonlocal i
        v = toks[i]
        if isinstance(v, str):
            raise ValueError("expected number got command")
        i += 1
        return v

    while i < n:
        if isinstance(toks[i], str):
            cmd = toks[i]
            i += 1
            if cmd in "Zz":
                if cur:
                    closed = True
                    flush()
                x, y = sx, sy
                last_cmd = cmd
                last_ctrl = None
                continue
        if cmd is None:
            raise ValueError("path must start with command")
        rel = cmd.islower()
        C = cmd.upper()
        if C == "M":
            nx, ny = read_num(), read_num()
            if rel:
                nx += x
                ny += y
            flush()
            x, y = nx, ny
            sx, sy = x, y
            cur = [(x, y)]
            cmd = "l" if rel else "L"
            last_ctrl = None
        elif C == "L":
            nx, ny = read_num(), read_num()
            if rel:
                nx += x
                ny += y
            cur.append((nx, ny))
            x, y = nx, ny
            last_ctrl = None
        elif C == "H":
            nx = read_num()
            if rel:
                nx += x
            cur.append((nx, y))
            x = nx
            last_ctrl = None
        elif C == "V":
            ny = read_num()
            if rel:
                ny += y
            cur.append((x, ny))
            y = ny
            last_ctrl = None
        elif C == "C":
            x1, y1, x2, y2, nx, ny = [read_num() for _ in range(6)]
            if rel:
                x1 += x; y1 += y; x2 += x; y2 += y; nx += x; ny += y
            cur.extend(flatten_cubic((x, y), (x1, y1), (x2, y2), (nx, ny)))
            last_ctrl = (x2, y2)
            x, y = nx, ny
        elif C == "S":
            x2, y2, nx, ny = [read_num() for _ in range(4)]
            if rel:
                x2 += x; y2 += y; nx += x; ny += y
            if last_cmd and last_cmd.upper() in ("C", "S") and last_ctrl:
                x1, y1 = 2 * x - last_ctrl[0], 2 * y - last_ctrl[1]
            else:
                x1, y1 = x, y
            cur.extend(flatten_cubic((x, y), (x1, y1), (x2, y2), (nx, ny)))
            last_ctrl = (x2, y2)
            x, y = nx, ny
        elif C == "Q":
            x1, y1, nx, ny = [read_num() for _ in range(4)]
            if rel:
                x1 += x; y1 += y; nx += x; ny += y
            cur.extend(flatten_quad((x, y), (x1, y1), (nx, ny)))
            last_ctrl = (x1, y1)
            x, y = nx, ny
        elif C == "T":
            nx, ny = read_num(), read_num()
            if rel:
                nx += x; ny += y
            if last_cmd and last_cmd.upper() in ("Q", "T") and last_ctrl:
                x1, y1 = 2 * x - last_ctrl[0], 2 * y - last_ctrl[1]
            else:
                x1, y1 = x, y
            cur.extend(flatten_quad((x, y), (x1, y1), (nx, ny)))
            last_ctrl = (x1, y1)
            x, y = nx, ny
        elif C == "A":
            rx, ry, rot, fa, fs, nx, ny = [read_num() for _ in range(7)]
            if rel:
                nx += x; ny += y
            res = arc_to_center(x, y, rx, ry, rot, int(fa), int(fs), nx, ny)
            if res is None:
                cur.append((nx, ny))
            else:
                cx, cy, rrx, rry, phi, th1, dth = res
                cp, sp = math.cos(phi), math.sin(phi)
                steps = max(4, min(36, int(abs(dth) * max(rrx, rry) / 1.4) + 2))
                for k in range(1, steps + 1):
                    th = th1 + dth * k / steps
                    ex = math.cos(th) * rrx
                    ey = math.sin(th) * rry
                    px = cp * ex - sp * ey + cx
                    py = sp * ex + cp * ey + cy
                    cur.append((px, py))
            x, y = nx, ny
            last_ctrl = None
        else:
            raise ValueError(f"unsupported command {cmd}")
        last_cmd = cmd
    flush()
    return subpaths


def circle_subpath(cx, cy, r, steps=40):
    pts = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts, True


def attr(tag_text, name, default=None):
    m = re.search(r'\b' + re.escape(name) + r'="([^"]*)"', tag_text)
    return m.group(1) if m else default


def parse_body(body):
    """Return list of (points, closed, filled)."""
    out = []
    # Walk tags, tracking group fill/stroke defaults.
    pos = 0
    group_fill = "none"
    group_stack = []
    for m in re.finditer(r"<(/?)([a-zA-Z]+)([^>]*)>", body):
        closing, tag, attrs = m.group(1), m.group(2), m.group(3)
        if tag == "g":
            if closing:
                group_fill = group_stack.pop() if group_stack else "none"
            else:
                group_stack.append(group_fill)
                f = attr(attrs, "fill")
                if f:
                    group_fill = f
            continue
        fill_attr = attr(attrs, "fill", group_fill)
        filled = fill_attr is not None and fill_attr != "none"
        if tag == "path":
            d = attr(attrs, "d", "")
            for pts, closed in parse_path(d):
                out.append((pts, closed, filled))
        elif tag == "circle":
            cx = float(attr(attrs, "cx", "0"))
            cy = float(attr(attrs, "cy", "0"))
            r = float(attr(attrs, "r", "0"))
            pts, closed = circle_subpath(cx, cy, r)
            out.append((pts, closed, filled))
        elif tag in ("line", "polyline", "polygon", "rect", "ellipse"):
            raise ValueError(f"unexpected shape {tag} in {body[:80]}")
    return out


def main():
    names = [n for _, n in ICONS]
    url = "https://api.iconify.design/solar.json?icons=" + ",".join(names)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = json.load(urllib.request.urlopen(req, timeout=40))
    icons = data["icons"]
    all_points = []
    all_subpaths = []
    ranges = []
    for enum_name, icon_name in ICONS:
        body = icons[icon_name]["body"]
        subs = parse_body(body)
        first_sub = len(all_subpaths)
        for pts, closed, filled in subs:
            # dedupe consecutive identical points
            clean = []
            for p in pts:
                if not clean or abs(p[0] - clean[-1][0]) > 1e-3 or abs(p[1] - clean[-1][1]) > 1e-3:
                    clean.append(p)
            if len(clean) < 2:
                continue
            first_pt = len(all_points)
            for p in clean:
                all_points.append(p)
            all_subpaths.append((first_pt, len(clean), closed, filled))
        ranges.append((first_sub, len(all_subpaths) - first_sub))
    print("icons", len(ICONS), "points", len(all_points), "subpaths", len(all_subpaths))

    lines = []
    lines.append("#pragma once")
    lines.append("")
    lines.append("// Solar Icons (https://solar-icons.dev), linear style: 24x24 grid, 1.5 stroke.")
    lines.append("// Path geometry generated from the Iconify \"solar\" set. Do not edit by hand.")
    lines.append("namespace module::core::graphics::ui")
    lines.append("{")
    lines.append("enum icon_id")
    lines.append("{")
    for enum_name, _ in ICONS:
        lines.append(f"    {enum_name},")
    lines.append("    ICON_COUNT")
    lines.append("};")
    lines.append("")
    lines.append("struct solar_subpath_t")
    lines.append("{")
    lines.append("    unsigned short first;")
    lines.append("    unsigned short count;")
    lines.append("    unsigned char closed;")
    lines.append("    unsigned char filled;")
    lines.append("};")
    lines.append("")
    lines.append("struct solar_icon_range_t")
    lines.append("{")
    lines.append("    unsigned short first;")
    lines.append("    unsigned short count;")
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr float solar_points[] = {")
    row = []
    for x, y in all_points:
        row.append(f"{x:.2f}f, {y:.2f}f,")
        if len(row) == 6:
            lines.append("    " + " ".join(row))
            row = []
    if row:
        lines.append("    " + " ".join(row))
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr solar_subpath_t solar_subpaths[] = {")
    for first, count, closed, filled in all_subpaths:
        lines.append(f"    {{{first}, {count}, {1 if closed else 0}, {1 if filled else 0}}},")
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr solar_icon_range_t solar_icon_ranges[ICON_COUNT] = {")
    for first, count in ranges:
        lines.append(f"    {{{first}, {count}}},")
    lines.append("};")
    lines.append("} // namespace module::core::graphics::ui")
    out = sys.argv[1]
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote", out)


if __name__ == "__main__":
    main()
