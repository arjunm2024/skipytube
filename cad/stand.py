"""SkipyTube stand: a slanted landscape phone stand that holds the Pi 3 B+,
the ESP32 and the camera.

    python cad/stand.py            # writes cad/stl/*.stl and cad/preview.png

Parts (all print without supports on a 220 mm bed):
  body.stl        hollow slanted stand: phone ledge, rest pads, vents
  base_plate.stl  bottom plate: Pi 3 B+ standoffs, ESP32 holder; screws to body
  camera_arm.stl  bolts on top of the body, holds the camera square to the screen

Coordinates (assembled): x = left/right, y = toward you, z = up.
The phone leans back against the body's front face. Along that face:
  s = distance up the slope from the ledge, n = distance out from the face.
All sizes in mm. Change the parameters below and re-run.
"""
import math
import struct
from pathlib import Path

from manifold3d import CrossSection, Manifold

# --- parameters ----------------------------------------------------------
LEAN = 25.0  # face leans back this many degrees from vertical
WIDTH = 180.0  # body width (x). Phones may overhang the sides
FACE_LEN = 100.0  # face length up the slope (phones up to ~85 mm tall incl. case)
LEDGE_Z = 14.0  # height of the phone's resting edge above the base plate
LEDGE_DEPTH = 22.0  # ledge depth out from the face (pads take 5: max phone+case ≈ 17)
LIP_H = 6.0  # lip that stops the phone sliding forward (covers only the bezel)
LIP_T = 4.0
PAD_H = 5.0  # rest pads: clear iPhone camera bumps (~4 mm on Pro models)
PAD_X = (6.0, 26.0)  # pads span |x| in this range, inside where camera bumps sit
DEPTH = 73.0  # body depth behind the ledge point (back wall at y = -DEPTH)
WALL = 2.4
PLATE_T = 3.0

# Camera: OV5647 (Camera Module v1 size, 25 x 24 mm, holes 21 x 12.5 mm)
CAM_S = 39.0  # camera height up the slope: middle of an iPhone 14-16 screen
CAM_N = 195.0  # arm reach out from the face; lens ends up ~160 mm from the screen
ARM_X = (-8.0, 6.0)  # arm sits here across x (14 mm thick)
ARM_T = 10.0  # arm beam depth
BRACKET_X = (-14.0, -8.0)  # camera bracket bolts to the arm's left side
CAM_ADJUST = 8.0  # bracket slots let the camera slide this much up/down the slope
CAM_PLATE = (28.0, 32.0, 3.0)  # camera plate width (x), height (s), thickness (n)
FOOT_HOLES_Y = (-68.0, -58.0)  # M3 bolts holding the arm's foot to the body top

# Raspberry Pi 3 B+ (85 x 56 mm, M2.5 holes 58 x 49 mm)
PI_X0, PI_Y0 = -76.0, -68.0  # board corner at the SD-card end, power-connector edge
PI_STANDOFF = 5.0
ESP_HOLDER = (44.0, -66.0, 29.5, 57.0)  # x, y, inner width, inner length (ESP32 DevKit)
BOSSES = [(-83.0, -66.0), (83.0, -66.0), (-83.0, -4.0), (83.0, -4.0)]  # body <-> plate screws

# --- geometry helpers ----------------------------------------------------
A = math.radians(LEAN)
S = (-math.sin(A), math.cos(A))  # unit vector up the face (y, z)
N = (math.cos(A), math.sin(A))  # unit vector out of the face
P0 = (0.0, LEDGE_Z)  # where the phone's bottom edge rests


def at(s, n):
    """Point on the face plane, s up the slope and n out from it, as (y, z)."""
    return (P0[0] + s * S[0] + n * N[0], P0[1] + s * S[1] + n * N[1])


def face_y(z, n=0.0):
    """y of the plane parallel to the face at offset n, at height z."""
    # n = (y - P0y) * N[0] + (z - P0z) * N[1]
    return (n - (z - P0[1]) * N[1]) / N[0] + P0[0]


def prism(poly_yz, x0, x1):
    """Extrude a polygon drawn in the (y, z) side view across x0..x1."""
    if _area(poly_yz) < 0:
        poly_yz = poly_yz[::-1]
    solid = CrossSection([poly_yz]).extrude(x1 - x0)
    # extrude makes (u, v, w) = (y, z, x); reorder axes to (x, y, z)
    return solid.transform([[0, 0, 1, x0], [1, 0, 0, 0], [0, 1, 0, 0]])


def _area(poly):
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl_z(x, y, z0, z1, d, seg=32):
    return Manifold.cylinder(z1 - z0, d / 2, quality=seg).translate([x, y, z0])


def union(parts):
    return Manifold.batch_boolean(parts, _OP_ADD)


def hull_yz(points):
    """Convex hull of (y, z) points, as a polygon."""
    pts = sorted(set(points))
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


from manifold3d import OpType  # noqa: E402

_OP_ADD = OpType.Add

# --- derived sizes -------------------------------------------------------
Y_BACK = -DEPTH
TOP = at(FACE_LEN, 0)  # front edge of the flat top
Z_TOP = TOP[1]
FOOT = face_y(0.0)  # where the face meets the base plate
LEDGE_FRONT = at(0, LEDGE_DEPTH + LIP_T)[0]


def body():
    outer = [(Y_BACK, 0), (Y_BACK, Z_TOP), TOP, (FOOT, 0)]
    zi = Z_TOP - WALL
    cavity = [
        (Y_BACK + WALL, -1),
        (Y_BACK + WALL, zi),
        (face_y(zi, -WALL), zi),
        (face_y(-1, -WALL), -1),
    ]
    shell = prism(outer, -WIDTH / 2, WIDTH / 2) - prism(cavity, -WIDTH / 2 + WALL, WIDTH / 2 - WALL)

    # Ledge + lip, solid down to the base plate.
    b, c = at(0, LEDGE_DEPTH), at(LIP_H, LEDGE_DEPTH)
    d, e = at(LIP_H, LEDGE_DEPTH + LIP_T), at(0, LEDGE_DEPTH + LIP_T)
    ledge = prism([P0, b, c, d, e, (e[0], 0), (FOOT, 0)], -WIDTH / 2, WIDTH / 2)

    # Rest pads the phone leans on (camera bumps sit beside them).
    pad = [at(0, 0), at(FACE_LEN - 5, 0), at(FACE_LEN - 5, PAD_H), at(0, PAD_H)]
    pads = [prism(pad, PAD_X[0], PAD_X[1]), prism(pad, -PAD_X[1], -PAD_X[0])]

    bosses = [cyl_z(x, y, 0, 10, 8) for x, y in BOSSES]
    solid = union([shell, ledge, *pads, *bosses])

    cuts = [cyl_z(x, y, -1, 9, 2.6) for x, y in BOSSES]  # M3 self-tapping
    # Arm foot bolts (M3 + nuts from inside), camera ribbon slot.
    cuts += [cyl_z(sum(ARM_X) / 2, y, Z_TOP - 5, Z_TOP + 1, 3.4) for y in FOOT_HOLES_Y]
    cuts.append(box(-50, -28, -64, -60, Z_TOP - 5, Z_TOP + 1))
    # Pi micro-USB power, through the back wall.
    usb_x = PI_X0 + 10.6
    cuts.append(box(usb_x - 6.5, usb_x + 6.5, Y_BACK - 1, Y_BACK + WALL + 1, 3.5, 12.5))
    # Vents: back wall and top.
    cuts += [box(x, x + 3, Y_BACK - 1, Y_BACK + WALL + 1, 28, 58) for x in range(-62, 66, 8)]
    cuts += [box(x, x + 3, -68, -48, Z_TOP - 5, Z_TOP + 1) for x in range(10, 80, 7)]
    return solid - union(cuts)


def base_plate():
    plate = box(-WIDTH / 2, WIDTH / 2, Y_BACK, LEDGE_FRONT, -PLATE_T, 0)
    pi_holes = [(PI_X0 + dx, PI_Y0 + dy) for dx in (3.5, 61.5) for dy in (3.5, 52.5)]
    standoffs = [cyl_z(x, y, 0, PI_STANDOFF, 6) for x, y in pi_holes]
    ex, ey, ew, el = ESP_HOLDER
    holder = box(ex, ex + ew + 3.2, ey, ey + el + 3.2, 0, 5) - box(ex + 1.6, ex + 1.6 + ew, ey + 1.6, ey + 1.6 + el, -1, 6)
    solid = union([plate, *standoffs, holder])

    cuts = [cyl_z(x, y, -1, PI_STANDOFF + 1, 2.2) for x, y in pi_holes]  # M2.5 self-tapping
    for x, y in BOSSES:  # countersunk M3
        cuts.append(cyl_z(x, y, -PLATE_T - 1, 1, 3.4))
        cuts.append(Manifold.cylinder(1.8, 3.3, 1.7, quality=32).translate([x, y, -PLATE_T]))
    cuts += [box(x, x + 3, -60, -22, -PLATE_T - 1, 1) for x in range(-66, -14, 8)]  # vents under Pi
    cuts += [box(x, x + 3, -60, -14, -PLATE_T - 1, 1) for x in range(50, 72, 7)]  # under ESP32
    return solid - union(cuts)


def quad(s0, s1, n0, n1):
    """Rectangle in face coordinates (s0..s1 up the slope, n0..n1 out), as a (y, z) polygon."""
    return [at(s0, n0), at(s1, n0), at(s1, n1), at(s0, n1)]


def cyl_x(y, z, x0, x1, d, seg=24):
    return Manifold.cylinder(x1 - x0, d / 2, quality=seg).rotate([0, 90, 0]).translate([x0, y, z])


# The arm reaches out along n at the top of the face; the bracket hangs down from its end.
BEAM_S = (FACE_LEN, FACE_LEN + ARM_T)
JOINT_S = sum(BEAM_S) / 2
JOINT_N = (CAM_N - 18.0, CAM_N - 6.0)  # where the bracket bolts to the arm


def camera_arm():
    foot = [(Y_BACK + 1, Z_TOP), (TOP[0], Z_TOP), (TOP[0], Z_TOP + 5), (Y_BACK + 1, Z_TOP + 5)]
    beam = quad(*BEAM_S, 0, CAM_N)
    # Brace between foot and beam; stops short of the foot bolts.
    gusset = hull_yz([(TOP[0] - 10, Z_TOP), (TOP[0] - 10, Z_TOP + 5), TOP,
                      at(BEAM_S[0], 30), at(BEAM_S[1], 30), at(BEAM_S[1], 0)])
    arm = union([prism(p, *ARM_X) for p in (foot, beam, gusset)])

    cuts = [cyl_z(sum(ARM_X) / 2, y, Z_TOP - 1, Z_TOP + 6, 3.4) for y in FOOT_HOLES_Y]
    cuts += [cyl_x(*at(JOINT_S, n), ARM_X[0] - 1, ARM_X[1] + 1, 3.4) for n in JOINT_N]
    return arm - union(cuts)


def camera_bracket():
    pw, ph, pt = CAM_PLATE
    tab = quad(BEAM_S[0] - CAM_ADJUST, BEAM_S[1] + CAM_ADJUST, CAM_N - 24, CAM_N)
    drop = quad(CAM_S - ph / 2 - 2, BEAM_S[1] + CAM_ADJUST, CAM_N - ARM_T, CAM_N)
    n0 = CAM_N - ARM_T  # camera plate sits on the screen side of the drop, centred on x = 0
    plate = quad(CAM_S - ph / 2, CAM_S + ph / 2, n0 - pt, n0)
    bracket = union([prism(tab, *BRACKET_X), prism(drop, *BRACKET_X), prism(plate, -pw / 2, pw / 2)])

    cuts = []
    for n in JOINT_N:  # slots: slide the camera up/down to suit the phone, then tighten
        ends = [at(JOINT_S - CAM_ADJUST, n), at(JOINT_S + CAM_ADJUST, n)]
        pts = [(y + 1.7 * math.cos(t), z + 1.7 * math.sin(t)) for y, z in ends
               for t in (k * math.pi / 12 for k in range(24))]
        cuts.append(prism(hull_yz(pts), BRACKET_X[0] - 1, BRACKET_X[1] + 1))
    # M2 camera screw holes, along n through the plate (and the drop where it is behind).
    for hx in (-10.5, 10.5):
        for hs in (-6.25, 6.25):
            y, z = at(CAM_S + hs, n0 - pt - 1)
            hole = Manifold.cylinder(ARM_T + pt + 2, 0.9, quality=16)
            hole = hole.rotate([-(90 - LEAN), 0, 0]).translate([hx, y, z])  # z axis -> N
            cuts.append(hole)
    return bracket - union(cuts)


def phone_dummy(length=147.6, height=71.6, thick=7.8):
    """An iPhone 14/15/16 leaning on the pads, for the preview only."""
    return prism(quad(0, height, PAD_H, PAD_H + thick), -length / 2, length / 2)


# --- output --------------------------------------------------------------
def write_stl(solid, path):
    mesh = solid.to_mesh()
    verts, tris = mesh.vert_properties[:, :3], mesh.tri_verts
    with open(path, "wb") as f:
        f.write(b"SkipyTube stand".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        for a, b, c in tris:
            p, q, r = verts[a], verts[b], verts[c]
            u, v = q - p, r - p
            nx, ny, nz = u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            f.write(struct.pack("<12fH", nx / ln, ny / ln, nz / ln, *p, *q, *r, 0))


def on_bed(solid):
    """Move a part so it sits on z = 0, centred on x/y (for the slicer)."""
    x0, y0, z0, x1, y1, z1 = solid.bounding_box()
    return solid.translate([-(x0 + x1) / 2, -(y0 + y1) / 2, -z0])


SIDEWAYS = [[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, 0]]  # x axis -> print z axis


def parts():
    """name -> (assembled solid, solid in print orientation)."""
    b, p, a, c = body(), base_plate(), camera_arm(), camera_bracket()
    # Arm and bracket print lying on their side, flat face down, no supports.
    return {
        "body": (b, b),
        "base_plate": (p, p),
        "camera_arm": (a, a.transform(SIDEWAYS)),
        "camera_bracket": (c, c.transform(SIDEWAYS)),
    }


def preview(assembled, path):
    """Render the assembled stand (with a dummy phone) from three angles."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    colors = {"body": "#d8d4cc", "base_plate": "#a9a49a", "camera_arm": "#c4302b",
              "camera_bracket": "#e0703a", "phone": "#2b2b2b"}
    views = [(18, -60, "front-left"), (12, 0, "side"), (35, 200, "back")]
    fig = plt.figure(figsize=(15, 5.5))
    light = np.array([0.4, 0.6, 0.7])
    light /= np.linalg.norm(light)
    for i, (elev, azim, title) in enumerate(views):
        ax = fig.add_subplot(1, 3, i + 1, projection="3d")
        for name, solid in assembled.items():
            mesh = solid.to_mesh()
            v, t = mesh.vert_properties[:, :3], mesh.tri_verts
            tris = v[t]
            nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
            nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
            shade = 0.35 + 0.65 * np.clip(nrm @ light, 0, 1)
            base = np.array(matplotlib.colors.to_rgb(colors[name]))
            ax.add_collection3d(Poly3DCollection(tris, facecolors=base * shade[:, None], linewidths=0))
        ax.set_xlim(-110, 110), ax.set_ylim(-80, 160), ax.set_zlim(-10, 210)
        ax.set_box_aspect((220, 240, 220))
        ax.view_init(elev, azim)
        ax.set_title(title)
        ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path, dpi=110)


def main():
    here = Path(__file__).parent
    out = here / "stl"
    out.mkdir(exist_ok=True)
    assembled = {}
    for name, (solid, printable) in parts().items():
        assert printable.status().name == "NoError", (name, printable.status())
        assembled[name] = solid
        flat = on_bed(printable)
        x0, y0, z0, x1, y1, z1 = flat.bounding_box()
        write_stl(flat, out / f"{name}.stl")
        print(f"{name:15s} {x1 - x0:6.1f} x {y1 - y0:6.1f} x {z1 - z0:6.1f} mm  "
              f"{flat.volume() / 1000:6.1f} cm³  genus {flat.genus()}")
    lens_n = CAM_N - ARM_T - CAM_PLATE[2] - 7  # ~7 mm of board, spacers and lens
    print(f"lens ≈ {lens_n - PAD_H - 8:.0f} mm from a bare iPhone's screen")
    assembled["phone"] = phone_dummy()
    try:
        preview(assembled, here / "preview.png")
        print("wrote", here / "preview.png")
    except ImportError:
        print("matplotlib not installed: skipped preview.png")


if __name__ == "__main__":
    main()
