"""Deterministic SVG refraction diagram using Snell's law (air/water)."""
from __future__ import annotations

import math


def geometry(spec: dict) -> dict:
    direction = spec.get("direction", "air_to_water")
    if direction not in ("air_to_water", "water_to_air"):
        raise ValueError("Unsupported refraction direction")
    angle = float(spec.get("angle", 40))
    if not math.isfinite(angle) or not 5 <= angle <= 45:
        raise ValueError("Incidence angle must be between 5 and 45 degrees")
    n1, n2 = (1.0, 4 / 3) if direction == "air_to_water" else (4 / 3, 1.0)
    refracted = math.degrees(math.asin(n1 / n2 * math.sin(math.radians(angle))))
    return {"direction": direction, "incident_angle": angle, "refracted_angle": refracted,
            "n1": n1, "n2": n2}


def render(spec: dict) -> str:
    g = geometry(spec)
    into_water = g["direction"] == "air_to_water"
    i, r = map(math.radians, (g["incident_angle"], g["refracted_angle"]))
    origin = (320, 200)
    start = (320 - 155 * math.sin(i), 200 + (-1 if into_water else 1) * 155 * math.cos(i))
    end = (320 + 155 * math.sin(r), 200 + (1 if into_water else -1) * 155 * math.cos(r))

    def ray(a, b, color, label):
        mid = (a[0] + 0.65 * (b[0] - a[0]), a[1] + 0.65 * (b[1] - a[1]))
        return (f'<g aria-label="{label}" stroke="{color}" stroke-width="3" fill="none">'
                f'<path d="M {a[0]:.2f} {a[1]:.2f} L {mid[0]:.2f} {mid[1]:.2f}" marker-end="url(#ray-head)"/>'
                f'<path d="M {mid[0]:.2f} {mid[1]:.2f} L {b[0]:.2f} {b[1]:.2f}"/></g>')

    def arc(angle, upper, side):
        # Arc starts at the vertical normal and ends at the corresponding ray.
        radius = 54
        ysign = -1 if upper else 1
        ax, ay = 320, 200 + ysign * radius
        bx = 320 + side * radius * math.sin(angle)
        by = 200 + ysign * radius * math.cos(angle)
        sweep = 1 if side * ysign < 0 else 0
        return f'<path d="M {ax} {ay} A {radius} {radius} 0 0 {sweep} {bx:.2f} {by:.2f}" fill="none" stroke="#475569"/>'

    title = "空气斜射入水" if into_water else "水斜射入空气"
    iy, ry = (115, 285) if into_water else (285, 115)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" role="img" aria-label="{title}的折射光路">
<title>{title}：入射角 {g['incident_angle']:.1f}°，折射角 {g['refracted_angle']:.1f}°</title>
<defs><marker id="ray-head" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3L0 6Z" fill="context-stroke"/></marker></defs>
<rect width="640" height="200" fill="#f8fafc"/><rect y="200" width="640" height="200" fill="#dbeafe"/>
<path d="M30 200H610" stroke="#64748b" stroke-width="2" aria-label="水面界面"/>
<path d="M320 35V365" stroke="#64748b" stroke-width="2" stroke-dasharray="7 6" aria-label="法线"/>
{ray(start, origin, '#dc2626', '入射光线')}{ray(origin, end, '#2563eb', '折射光线')}
{arc(i, into_water, -1)}{arc(r, not into_water, 1)}
<g font-family="sans-serif" font-size="18" fill="#0f172a">
<text x="40" y="48">空气</text><text x="40" y="360">水</text><text x="333" y="32">法线（虚线）</text>
<text x="118" y="{iy}">入射光线</text><text x="435" y="{ry}">折射光线</text>
<text x="220" y="{160 if into_water else 245}">i={g['incident_angle']:.1f}°</text>
<text x="355" y="{245 if into_water else 160}">r={g['refracted_angle']:.1f}°</text>
<text x="520" y="190">水面</text></g></svg>'''
