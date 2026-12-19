"""Concept model for the 3D preview: camera unit in front of any phone stand.

Run from the project folder:  python cad/concept_unit.py . cad/preview/model.json
"""
import sys, json, math
import numpy as np
sys.path.insert(0, sys.argv[1] + "/cad")
import stand as s  # only the shape helpers (box, prism, cyl_z, union, hull_yz)
from manifold3d import Manifold

box, prism, cyl_z, union = s.box, s.prism, s.cyl_z, s.union
LEAN = math.radians(25)
S = np.array([0, -math.sin(LEAN), math.cos(LEAN)])   # up the stand's face (x, y, z)
N = np.array([0, math.cos(LEAN), math.sin(LEAN)])    # out of the face, toward the camera
P0 = np.array([0, 0, 18.0])                          # where the phone's bottom edge rests
PLATE = 5.0
def at(sv, nv):  # point on the stand's face, as (y, z)
    p = P0 + sv * S + nv * N
    return (float(p[1]), float(p[2]))
def quad(s0, s1, n0, n1):
    return [at(s0, n0), at(s1, n0), at(s1, n1), at(s0, n1)]
def rbox(x0, x1, y0, y1, z0, z1, r):  # box with rounded vertical edges
    cs = [cyl_z(x, y, z0, z1, 2 * r, 32) for x in (x0 + r, x1 - r) for y in (y0 + r, y1 - r)]
    return Manifold.batch_hull(cs)
def basis(origin, r, f, u):  # local (x=r, y=f, z=u) -> world
    return [[r[0], f[0], u[0], origin[0]], [r[1], f[1], u[1], origin[1]], [r[2], f[2], u[2], origin[2]]]

parts = {}
# --- foot plate: stand zone (grip pad + stop bar) and a rail for the camera unit.
# The plate itself is built further down, once the housing position is known.
parts["foot_plate"] = None
parts["grip_pad"] = box(-80, 80, -110, 26, PLATE, PLATE + 1.2)

# --- an example phone stand (yours will differ) and the phone
Z0 = PLATE + 1.2
stand = union([
    box(-70, 70, -100, 26, Z0, Z0 + 6),                                       # its base
    prism(quad(-6, 140, -6, 0), -60, 60),                                     # back plate
    prism(quad(-8, 0, -6, 13), -60, 60), prism(quad(0, 6, 10, 13), -60, 60),  # ledge + lip
    prism(s.hull_yz([at(95, -6), at(103, -6), (-96.0, Z0 + 6), (-88.0, Z0 + 6)]), -40, 40),  # leg
])
parts["stand"] = stand
parts["phone"] = prism(quad(0, 71.6, 0, 7.8), -73.8, 73.8)

# --- camera: Raspberry Pi Camera Module 3 (standard): 66 x 41 deg, autofocus
CAM_HFOV = 66.0
VIEW_W = 175.0  # width to see on the screen: a Pro Max screen (~155 mm) plus margin
# Aim: from slightly below the screen's centre line, looking up at it (as in the sketch).
AIM = np.array([0, 0.936, 0.353])  # unit vector from screen centre out to the camera

screen_c = P0 + 36 * S + 7.8 * N
lens_dist = (VIEW_W / 2) / math.tan(math.radians(CAM_HFOV / 2))
lens = screen_c + lens_dist * AIM / np.linalg.norm(AIM)
f = screen_c - lens; f /= np.linalg.norm(f)
r = np.cross(f, [0, 0, 1]); r /= np.linalg.norm(r)
u = np.cross(r, f)
head_c = lens - 16 * f
ball = head_c - 22 * f - 10 * u

# --- camera unit: housing on a sled, tilt hinge, arm, ball joint, camera head + hood
# The housing is placed so its hinge sits under the ball joint.
HX, HZ1 = 68, Z0 + 44
pivot = np.array([0, ball[1] + 6, HZ1 + 12])
HY0 = float(pivot[1]) - 51
HY1 = HY0 + 80
dy = HY0 - 140  # shift for the boards and vents (laid out for HY0 = 140)
housing = rbox(-HX, HX, HY0, HY1, PLATE, HZ1, 9)
housing = housing - rbox(-HX + 2.4, HX - 2.4, HY0 + 2.4, HY1 - 2.4, PLATE + 2.4, HZ1 - 2.4, 7)
housing = housing - union([box(x, x + 3, 175 + dy, 210 + dy, HZ1 - 3, HZ1 + 1) for x in range(-55, 0, 7)])  # vents
housing = housing - box(-52, -40, HY1 - 3, HY1 + 1, PLATE + 8, PLATE + 16)   # power in (back)
housing = housing + box(-14, 14, HY1 - 2, HY1 + 22, PLATE, PLATE + 6)        # rear tab for the lock knob
parts["housing"] = housing
parts["knob"] = union([cyl_z(0, HY1 + 12, PLATE + 6, PLATE + 16, 22, 12), cyl_z(0, HY1 + 12, PLATE + 16, PLATE + 19, 16, 24)])

# Foot plate rail reaches just past the lock knob.
PLATE_END = HY1 + 26
parts["foot_plate"] = (union([box(-85, 85, -115, 35, 0, PLATE), box(-45, 45, 35, PLATE_END, 0, PLATE)])
                       + box(-85, 85, 28, 35, PLATE, PLATE + 7)
                       - box(-2.75, 2.75, HY0 + 10, HY1 + 18, -1, PLATE + 1))

# hinge ears on the housing + side knob
ears = union([box(sx, sx + 5, pivot[1] - 8, pivot[1] + 8, HZ1 - 1, pivot[2] + 7) for sx in (-12, 7)])
hk = Manifold.cylinder(8, 8, quality=24).rotate([0, 90, 0]).translate([12, pivot[1], pivot[2]])
parts["hinge"] = ears + hk
# arm: pivot disc -> ball
d = ball - pivot; L = float(np.linalg.norm(d)); a = d / L
side = np.array([1.0, 0, 0]); w = np.cross(side, a)
arm = Manifold.cube([12, L, 9], center=True).transform(basis((pivot + ball) / 2, side, a, w))
disc = Manifold.cylinder(14, 8, quality=24, center=True).rotate([0, 90, 0]).translate(list(pivot))
parts["arm"] = union([arm, disc, Manifold.sphere(8, 32).translate(list(ball))])
# camera head: body, lens, hood, ball socket with clamp knob (built in local frame, then placed)
head = union([
    Manifold.cube([36, 24, 36], center=True).translate([0, -2, 0]),
    Manifold.cylinder(8, 6, quality=24).rotate([-90, 0, 0]).translate([0, 10, 0]),
])
hood = Manifold.cube([46, 30, 36], center=True).translate([0, 26, 0]) - Manifold.cube([42, 34, 32], center=True).translate([0, 26, 0])
sock = Manifold.cylinder(14, 11, 8, quality=24).rotate([-90, 0, 0]).translate([0, -26, -10]) + \
       Manifold.cylinder(6, 5, quality=16).rotate([0, 90, 0]).translate([10, -20, -10])
M = basis(head_c, r, f, u)
parts["camera_head"] = union([head, sock]).transform(M)
parts["hood"] = hood.transform(M)

# Pi 3 B+ and ESP32 inside the housing
pz = PLATE + 2.4 + 5
parts["pi"] = union([box(-62, 23, 152, 208, pz, pz + 1.6), box(6, 25, 154, 206, pz + 1.6, pz + 17),
                     box(-55, -4, 202, 207, pz + 1.6, pz + 10), box(-40, -26, 172, 186, pz + 1.6, pz + 7)]).translate([0, dy, 0])
parts["esp32"] = union([box(32, 60, 152, 207, pz + 6, pz + 7.6), box(37, 55, 182, 207, pz + 7.6, pz + 10.6),
                        box(33, 35.5, 154, 205, pz - 2, pz + 6), box(56.5, 59, 154, 205, pz - 2, pz + 6)]).translate([0, dy, 0])

# --- field of view on the screen plane (16:9 image)
th = math.tan(math.radians(CAM_HFOV / 2))
tv = th * 9 / 16
fov = []
for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
    ray = f + sx * th * r + sz * tv * u
    t = np.dot(screen_c - lens, N) / np.dot(ray, N)
    fov.append([round(float(c), 1) for c in lens + t * ray + 0.3 * N])
widths = [np.linalg.norm(np.array(fov[1]) - np.array(fov[0])), np.linalg.norm(np.array(fov[2]) - np.array(fov[3]))]
off_axis = math.degrees(math.acos(float(np.dot(-f, N))))

out = {}
for name, m in parts.items():
    assert m.status().name == "NoError", name
    mesh = m.to_mesh()
    out[name] = {"p": [round(float(c), 1) for c in mesh.vert_properties[:, :3].flatten()],
                 "i": [int(i) for i in mesh.tri_verts.flatten()]}
sc = screen_c + 0.25 * N
out["_meta"] = {
    "lens": [round(float(c), 1) for c in lens], "fov": fov,
    "lens_to_screen": round(float(np.linalg.norm(screen_c - lens))),
    "view_w": [round(float(w)) for w in widths], "off_axis": round(off_axis, 1),
    "screen": {"c": [float(c) for c in sc], "S": S.tolist(), "N": N.tolist(), "w": 141, "h": 65},
    "plate_len": round(PLATE_END + 115), "unit": [2 * HX, round(HY1 - HY0), round(float(head_c[2] + 20))],
    "camera": "Camera Module 3", "hfov": CAM_HFOV,
    "anchors": {
        "stand": [55, *at(120, -6)], "phone": [0, *at(62, 8)], "stop": [70, 31.5, PLATE + 7],
        "housing": [-HX + 10, HY0 + 10, HZ1], "knob": [0, HY1 + 12, PLATE + 19],
        "power": [-46, HY1, PLATE + 16], "hinge": [17, float(pivot[1]), float(pivot[2])],
        "ball": [0, float(ball[1]), float(ball[2]) + 8], "camera": [0, *[float(c) for c in (head_c + 18 * u)[1:]]],
        "pi": [-20, 180 + dy, pz + 17], "esp32": [46, 180 + dy, pz + 11], "pad": [-70, -60, Z0],
    },
}
json.dump(out, open(sys.argv[2], "w"), separators=(",", ":"))
print("tris", {k: len(v["i"]) // 3 for k, v in out.items() if k != "_meta"})
print("lens->screen", out["_meta"]["lens_to_screen"], "view widths", out["_meta"]["view_w"], "off-axis", out["_meta"]["off_axis"],
      "unit", out["_meta"]["unit"], "ball", ball.round(1), "pivot", pivot.round(1), "arm len", round(L),
      "plate", out["_meta"]["plate_len"])
