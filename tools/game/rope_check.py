#!/usr/bin/env python3
"""Check the rope's runtime law against a probe log from the 1.2 player.

PigProbe logs the rope state each fixed step (`ROPE r<i> n= total= stretch= cut= pos=`)
and every plain `Rigidbody.AddForce` in `Rope::FixedUpdate` (`SEGFORCE site= seg= fv=`
with the call-site ordinal), plus the endpoint pull through the shared `FORCE` hook.
This tool asserts:

  1. total length = the sum of the logged segment distances;
  2. stretch = clamp(0.4 * ResponseCurve((total/(1.18 * 0.5 * n) - 1) / 0.4), 0, 0.4),
     where ResponseCurve(t) = (sigmoid(8(t - 0.5)) - 0.01798) / 0.9641, and `total` is the
     previous step's length (FixedUpdate runs before the step integrates);
  3. the link forces: |F| = 70 * over (over = pow(d - 0.5, 0.75) below 1, squared above,
     clamped to 2) when d > 0.5, or 50 * (d - 0.4) when d < 0.4, along the link's unit
     vector, with the paired segment taking the opposite vector;
  4. the endpoint pull: only above 1.18 * 0.5 * n, |F| = clamp(750 * stretch, 0, 300)
     along the first link's unit vector, using stretch * 0.7 when it fell this step.

Rows where the link distance sits on the 0.5 kink are counted but not compared: the
pow(d - 0.5, 0.75) slope is infinite there, so a 1e-6 change in a logged position
moves the force by percent-level.

Run:
  python tools/game/rope_check.py probe/game12/pigprobe.log
  python tools/game/rope_check.py --selftest
"""

import argparse
import math
import re
import sys
from pathlib import Path

REP_TOL = 1e-3
REP_ABS = 2e-3
KINK = 5e-3


def unit(vector):
    size = math.sqrt(sum(value * value for value in vector))
    return [value / size for value in vector] if size else None


def distance(left, right):
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right)))


def response(t):
    sigmoid = 1.0 / (1.0 + math.exp(-8.0 * (t - 0.5)))
    return (sigmoid - 0.01798) / 0.9641


def stretch_of(total, count):
    nominal = 0.5 * count
    raw = total / (1.18 * nominal) - 1.0
    return min(0.4, max(0.0, 0.4 * response(raw / 0.4)))


def drag_force(velocities, index):
    """Per-segment drag: -0.02 * |v - 0.4 v_prev - 0.4 v_next|^2 * v_hat."""
    own = velocities[index]
    previous = velocities[index - 1] if index > 0 else own
    following = velocities[index + 1] if index < len(velocities) - 1 else own
    weight = [own[i] - 0.4 * previous[i] - 0.4 * following[i] for i in range(3)]
    size = math.sqrt(sum(value * value for value in weight))
    heading = unit(own)
    if heading is None:
        return [0.0, 0.0, 0.0]
    return [-0.02 * size * size * value for value in heading]


def drag_coefficient(velocities):
    """rb.drag = 0.5 + 6 / (1 + 4 * max(|v_end|)^2)."""
    num = max(math.sqrt(sum(v * v for v in velocities[0])),
              math.sqrt(sum(v * v for v in velocities[-1])))
    return 0.5 + 6.0 / (1.0 + 4.0 * num * num)


def cut_limit(index, count):
    """PullEndpoints cuts mid links above 1.25 and end links above 1.75."""
    return 1.25 if 1 < index < count - 2 else 1.75


def link_force(a, b):
    """Return (force on a, force on b) for one link, or None inside the dead band."""
    vector = [b[i] - a[i] for i in range(3)]
    length = math.sqrt(sum(value * value for value in vector))
    if length <= 0.0:
        return None
    if length > 0.5:
        over = length - 0.5
        over = over ** 0.75 if over < 1.0 else over ** 2
        magnitude = 70.0 * min(2.0, over)
    elif length < 0.4:
        magnitude = 50.0 * (length - 0.4)
    else:
        return None
    heading = [value / length for value in vector]
    first = [magnitude * value for value in heading]
    return first, [-value for value in first]


def parse(text):
    ropes = {}
    segforces = []
    pulls = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("ROPE "):
            fields = line.split()
            entry = {"id": fields[1]}
            for field in fields[2:]:
                key, _, value = field.partition("=")
                if key in ("pos", "vel"):
                    entry[key] = [[float(item) for item in group.split(",")] for group in value.split("|")]
                elif key == "drag":
                    entry[key] = [float(item) for item in value.split("|")]
                else:
                    entry[key] = float(value)
            ropes[(entry["id"], round(entry["t"], 3))] = entry
        elif line.startswith("SEGFORCE "):
            fields = line.split()
            entry = {"id": fields[1]}
            for field in fields[2:]:
                key, _, value = field.partition("=")
                if key == "fv":
                    entry[key] = [float(item) for item in value.split(",")]
                else:
                    entry[key] = float(value)
            segforces.append(entry)
        elif line.startswith("FORCE ") and " Rope " in line:
            fields = line.split()
            entry = {"part": fields[1]}
            for field in fields[3:]:
                key, _, value = field.partition("=")
                if key == "fv":
                    entry[key] = [float(item) for item in value.split(",")]
                elif key == "t":
                    entry[key] = float(value)
            if "t" in entry and "fv" in entry:
                pulls.append(entry)
    return ropes, segforces, pulls


def close(expected, actual):
    return all(math.isclose(a, b, rel_tol=REP_TOL, abs_tol=REP_ABS) for a, b in zip(expected, actual))


def check(ropes, segforces, pulls):
    problems = []
    stats = {"steps": 0, "stretch": 0, "links": 0, "kinks": 0, "pulls": 0, "cuts": 0, "cut_steps": 0, "drag": 0, "drag_coef": 0}
    for entry in ropes.values():
        points = entry.get("pos") or []
        if len(points) != int(entry["n"]):
            problems.append(f"{entry['id']} t={entry['t']}: {len(points)} positions for n={entry['n']:.0f}")
            continue
        total = 0.0
        for i in range(1, len(points)):
            total += distance(points[i - 1], points[i])
        if abs(total - entry["total"]) > max(1e-3, 1e-6 * abs(entry["total"])):
            problems.append(f"{entry['id']} t={entry['t']}: total {entry['total']:.6g} != sum {total:.6g}")
        stats["steps"] += 1
        if entry.get("cut"):
            stats["cut_steps"] += 1
    for entry in ropes.values():
        previous = ropes.get((entry["id"], round(entry["t"] - 0.02, 3)))
        if previous is None:
            continue
        if entry.get("cut") and not previous.get("cut"):
            index = int(entry.get("cut_at", -1))
            points = previous.get("pos") or []
            count = int(entry["n"])
            stats["cuts"] += 1
            if not 1 <= index < len(points):
                problems.append(f"{entry['id']} t={entry['t']}: cut index {index} out of range")
            else:
                length = distance(points[index - 1], points[index])
                limit = cut_limit(index, count)
                if length <= limit:
                    problems.append(
                        f"{entry['id']} t={entry['t']}: cut at link {index} with length {length:.5g} <= {limit}"
                    )
                first = None
                for k in range(1, len(points)):
                    if distance(points[k - 1], points[k]) > cut_limit(k, count):
                        first = k
                        break
                if first is not None and first != index:
                    problems.append(f"{entry['id']} t={entry['t']}: cut at {index} but first violation is {first}")
        if entry.get("cut") or previous.get("cut"):
            continue  # PullEndpoints stops after a cut; the factor freezes
        expected = stretch_of(previous["total"], entry["n"])
        stats["stretch"] += 1
        if abs(expected - entry["stretch"]) > 1e-6:
            problems.append(
                f"{entry['id']} t={entry['t']}: stretch {entry['stretch']:.8g} != {expected:.8g}"
            )
    for entry in ropes.values():
        before = ropes.get((entry["id"], round(entry["t"] - 0.02, 3)))
        if before is None or not before.get("vel"):
            continue
        expected = drag_coefficient(before["vel"])
        for value in entry.get("drag") or []:
            stats.setdefault("drag_coef", 0)
            stats["drag_coef"] += 1
            if abs(value - expected) > 1e-5 * max(1.0, expected):
                problems.append(f"{entry['id']} t={entry['t']}: drag {value:.8g} != {expected:.8g}")
    for row in segforces:
        site = int(row["site"])
        if site == 0:
            segment = int(row["seg"])
            previous = ropes.get((row["id"], round(row["t"] - 0.02, 3)))
            if previous is None or not previous.get("vel"):
                continue
            if segment < 0 or segment >= len(previous["vel"]):
                continue
            expected = drag_force(previous["vel"], segment)
            stats.setdefault("drag", 0)
            stats["drag"] += 1
            if not close(expected, row["fv"]):
                problems.append(
                    f"{row['id']} t={row['t']} drag seg={segment}: "
                    f"({row['fv'][0]:.5g},{row['fv'][1]:.5g}) != ({expected[0]:.5g},{expected[1]:.5g})"
                )
            continue
        segment = int(row["seg"])
        previous = ropes.get((row["id"], round(row["t"] - 0.02, 3)))
        if previous is None:
            continue
        first = site in (1, 3)
        a, b = (segment, segment + 1) if first else (segment - 1, segment)
        points = previous.get("pos") or []
        if a < 0 or b >= len(points):
            continue
        link = link_force(points[a], points[b])
        if link is None:
            continue
        length = distance(points[a], points[b])
        if abs(length - 0.5) < KINK:
            stats["kinks"] += 1
            continue
        expected = link[0] if first else link[1]
        stats["links"] += 1
        if not close(expected, row["fv"]):
            problems.append(
                f"{row['id']} t={row['t']} site={site} seg={segment}: force "
                f"({row['fv'][0]:.5g},{row['fv'][1]:.5g}) != ({expected[0]:.5g},{expected[1]:.5g})"
            )
    for row in pulls:
        candidates = [entry for entry in ropes.values() if abs(entry["t"] - row["t"]) < 1e-6]
        previous = [entry for entry in ropes.values() if abs(entry["t"] - (row["t"] - 0.02)) < 1e-6]
        if len(candidates) != 1 or len(previous) != 1:
            continue  # the FORCE line does not name the rope, so only a single-rope run is checked
        entry = candidates[0]
        before = previous[0]
        if entry.get("cut") or before.get("cut"):
            continue  # no pull after the rope is cut
        nominal = 0.5 * entry["n"]
        if before["total"] <= 1.18 * nominal:
            problems.append(f"t={row['t']}: pull applied below the stretch threshold ({before['total']:.6g})")
            continue
        fell = entry["stretch"] < before["stretch"]
        stretch = entry["stretch"] * 0.7 if fell else entry["stretch"]
        magnitude = min(300.0, max(0.0, 750.0 * stretch))
        heading = unit([before["pos"][1][i] - before["pos"][0][i] for i in range(3)])
        if heading is None:
            continue
        expected = [magnitude * value for value in heading]
        stats["pulls"] += 1
        if not close(expected, row["fv"]):
            problems.append(
                f"t={row['t']}: pull ({row['fv'][0]:.5g},{row['fv'][1]:.5g}) "
                f"!= {magnitude:.5g} * first link"
            )
    return problems, stats


def build_selftest(cut_gap=2.0):
    """Five steps of an 8-segment rope: slack, taut, a cut, with velocities logged."""
    count = 8

    def points(link):
        out = [[0.0, 0.0, 0.0]]
        for _ in range(count - 1):
            out.append([out[-1][0] + link, 0.0, 0.0])
        return out

    def total_of(pts):
        return sum(distance(pts[i - 1], pts[i]) for i in range(1, count))

    def velocities():
        return [[1.0, 0.0, 0.0]] + [[0.0, 0.0, 0.0] for _ in range(count - 1)]

    def vel_field(vel):
        return "|".join(",".join(f"{value:.6f}" for value in item) for item in vel)

    def rope_line(t, link, stretch, vel, cut=0, cut_at=0):
        pts = points(link)
        body = "|".join(",".join(f"{value:.6f}" for value in point) for point in pts)
        drag = "|".join(f"{drag_coefficient(vel):.8f}" for _ in range(count))
        return (
            f"ROPE r0 t={t:.2f} n={count:.0f} total={total_of(pts):.8f} stretch={stretch:.8f} cut={cut} "
            f"dmin={link:.6f} dmax={link:.6f} pos={body} vel={vel_field(vel)} drag={drag} "
            f"left=0 right=1 cut_at={cut_at}"
        )

    def force_lines(t, previous_points):
        lines = []
        for j in range(1, count):
            link = link_force(previous_points[j - 1], previous_points[j])
            if link is None:
                continue
            for site, segment, vector in ((1, j - 1, link[0]), (2, j, link[1])):
                lines.append(
                    f"SEGFORCE r0 t={t:.2f} site={site} seg={segment} "
                    f"fv={vector[0]:.8f},{vector[1]:.8f},{vector[2]:.8f}"
                )
        return lines

    slack = points(0.6)
    taut = points(0.7)
    stretch_slack = stretch_of(total_of(slack), count)
    stretch_taut = stretch_of(total_of(taut), count)
    vel = velocities()
    drag = drag_force(vel, 0)
    lines = [
        rope_line(1.00, 0.6, stretch_slack, vel),
        rope_line(1.02, 0.7, stretch_slack, vel),
        rope_line(1.04, cut_gap, stretch_taut, vel),
    ]
    lines += force_lines(1.02, slack)
    lines += force_lines(1.04, taut)
    lines.append(f"SEGFORCE r0 t=1.02 site=0 seg=0 fv={drag[0]:.8f},{drag[1]:.8f},{drag[2]:.8f}")
    magnitude = min(300.0, max(0.0, 750.0 * stretch_taut))
    heading = unit([taut[1][i] - taut[0][i] for i in range(3)])
    vector = [magnitude * value for value in heading]
    lines.append(
        f"FORCE p5 Rope t=1.04 fv={vector[0]:.8f},{vector[1]:.8f},{vector[2]:.8f} v=0,0,0 right=0,1,0 fdir=0,0,0"
    )
    # a cut step: the previous line's link 1 is 2.0, above the end-link limit
    lines.append(rope_line(1.06, 2.0, stretch_taut, vel, cut=1, cut_at=1))
    return "\n".join(lines)


def selftest():
    failures = 0

    def expect(label, text, want_empty):
        ropes, segforces, pulls = parse(text)
        problems, stats = check(ropes, segforces, pulls)
        ok = (not problems) == want_empty
        print(f"SELFTEST {label}: {'ok' if ok else 'MISMATCH'} ({len(problems)} problem(s), {stats})")
        return 0 if ok else 1

    text = build_selftest()
    failures += expect("good", text, True)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("ROPE") and "t=1.04" in line:
            lines[i] = re.sub(r"stretch=[-0-9.]+", "stretch=0.1", line)
            break
    failures += expect("stretch mutant", "\n".join(lines), False)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("SEGFORCE") and "site=1" in line:
            lines[i] = line.replace("fv=", "fv=1.01,", 1)
            break
    failures += expect("link mutant", "\n".join(lines), False)
    lines = text.splitlines()
    lines = [line for line in lines if not line.startswith("FORCE")] + [
        "FORCE p5 Rope t=1.02 fv=0.001,0.001,0.001 v=0,0,0 right=0,1,0 fdir=0,0,0"
    ]
    failures += expect("pull below threshold", "\n".join(lines), False)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("SEGFORCE") and "site=0" in line:
            lines[i] = line.replace("fv=", "fv=1,", 1)
            break
    failures += expect("drag mutant", "\n".join(lines), False)
    failures += expect("cut threshold mutant", build_selftest(cut_gap=1.5), False)
    print("SELFTEST OK" if not failures else "SELFTEST FAIL")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("log", nargs="?", help="pigprobe.log from a 1.2 rope run")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.log:
        parser.error("log or --selftest is required")
    text = Path(args.log).read_text(encoding="utf-8", errors="replace")
    ropes, segforces, pulls = parse(text)
    if not ropes:
        print("FAIL no ROPE lines")
        return 1
    problems, stats = check(ropes, segforces, pulls)
    if problems:
        print(f"FAIL ({len(problems)} problem(s))")
        for problem in problems[:10]:
            print(f"  {problem}")
        return 1
    print(
        f"PASS ropes={len({entry['id'] for entry in ropes.values()})} steps={stats['steps']} "
        f"stretch={stats['stretch']} links={stats['links']} kinks={stats['kinks']} "
        f"drag={stats['drag']} drag_coef={stats['drag_coef']} "
        f"pulls={stats['pulls']} cuts={stats['cuts']} cut_steps={stats['cut_steps']}"
    )
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())