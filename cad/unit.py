"""SkipyTube camera unit, ready to print (the design shown in cad/preview/).

Run from the project folder:

    python cad/unit.py

Writes cad/stl/*.stl, each part laid flat for printing, and cad/preview/model.json,
the assembled unit for the 3D preview.

Parts (print each once unless noted):
  base_front     foot plate under your phone stand: grip-pad area, stop bar, dovetail tongue
  base_rail      rail the housing slides on; drops onto the dovetail; M4 bolt slot underneath
  housing_tray   Pi 3 B+ standoffs, ESP32 bay, power + SD openings, rear tab for the lock knob
  housing_lid    vents, camera-cable slot, tilt-hinge ears; 4 x M3 screws into the tray
  arm            flat link between the tilt hinge and the camera hinge
  camera_head    Camera Module 3 pocket (4 x M2 screws), hinge ears underneath
  camera_cover   push-on back cover with the cable slot
  camera_hood    slides over the front of the head, keeps glare off the lens
  knob           x3: slide lock, tilt hinge, camera hinge (each holds an M4 nut)

Without the foot plate (phone stand and camera unit just sit on the desk): print
housing_tray_freestanding instead of housing_tray, skip base_front and base_rail, and
print 2 knobs instead of 3. Put the housing's front edge about 116 mm in front of where
the phone's bottom edge rests, then fine-tune with the two hinges before calibrating.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from manifold3d import CrossSection, Manifold

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stand as s  # noqa: E402  (shape helpers and the STL writer)

box, cyl_z, cyl_x, prism, union, hull_yz = s.box, s.cyl_z, s.cyl_x, s.prism, s.union, s.hull_yz


def cyl_y(x, z, y0, y1, d, seg=24):
    return Manifold.cylinder(y1 - y0, d / 2, quality=seg).rotate([-90, 0, 0]).translate([x, y0, z])


def circle(c, r, n=48):
    return [(c[0] + r * math.cos(2 * math.pi * k / n), c[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def rbox(x0, x1, y0, y1, z0, z1, r):
    """Box with rounded vertical edges."""
    cs = [cyl_z(x, y, z0, z1, 2 * r, 32) for x in (x0 + r, x1 - r) for y in (y0 + r, y1 - r)]
    return Manifold.batch_hull(cs)


def basis(origin, r, f, u):
    """Matrix taking local (x = r, y = f, z = u) to world."""
    return [[r[0], f[0], u[0], origin[0]], [r[1], f[1], u[1], origin[1]], [r[2], f[2], u[2], origin[2]]]


# --- clearances and hardware ---------------------------------------------
GAP = 0.2        # sliding fits
M4 = 4.4         # M4 clearance hole
M4_NUT = 7.4     # across flats, with clearance
M3_PILOT, M3_HOLE = 2.5, 3.4
M25_PILOT = 2.2  # Pi screws, self-tapping into the standoffs
M2_PILOT = 1.7   # camera screws
LINK_T = 10.0    # arm thickness; the hinge ears leave LINK_T + 0.4 between them
EAR_X0, EAR_X1 = LINK_T / 2 + 0.2, LINK_T / 2 + 5.2

# --- your phone stand and the phone (reference only, not printed) --------
PLATE = 5.0
LEAN = math.radians(25)
S = np.array([0, -math.sin(LEAN), math.cos(LEAN)])  # up the stand's face
N = np.array([0, math.cos(LEAN), math.sin(LEAN)])   # out of the face, toward the camera
P0 = np.array([0, 0, 18.0])                         # where the phone's bottom edge rests
Z0 = PLATE + 1.2                                    # top of the grip pad


def at(sv, nv):
    p = P0 + sv * S + nv * N
    return (float(p[1]), float(p[2]))


def quad(s0, s1, n0, n1):
    return [at(s0, n0), at(s1, n0), at(s1, n1), at(s0, n1)]


ref = {}
ref["grip_pad"] = box(-80, 80, -110, 26, PLATE, Z0)
ref["stand"] = union([
    box(-70, 70, -100, 26, Z0, Z0 + 6),
    prism(quad(-6, 140, -6, 0), -60, 60),
    prism(quad(-8, 0, -6, 13), -60, 60), prism(quad(0, 6, 10, 13), -60, 60),
    prism(hull_yz([at(95, -6), at(103, -6), (-96.0, Z0 + 6), (-88.0, Z0 + 6)]), -40, 40),
])
ref["phone"] = prism(quad(0, 71.6, 0, 7.8), -73.8, 73.8)

# --- where the camera goes: Camera Module 3 (66 x 41 deg) ------------------
CAM_HFOV = 66.0
VIEW_W = 175.0                     # width it sees on the screen: a Pro Max plus margin
AIM = np.array([0, 0.936, 0.353])  # from the screen centre out to the camera (slightly low)
screen_c = P0 + 36 * S + 7.8 * N
lens_dist = (VIEW_W / 2) / math.tan(math.radians(CAM_HFOV / 2))
lens = screen_c + lens_dist * AIM / np.linalg.norm(AIM)
f = screen_c - lens
f /= np.linalg.norm(f)
r = np.cross(f, [0, 0, 1])
r /= np.linalg.norm(r)
u = np.cross(r, f)
CAM_M = basis(lens, r, f, u)  # camera head frame: origin at the lens, on the head's front face


def cam(p):
    return lens + p[0] * r + p[1] * f + p[2] * u


# --- camera head (local frame: X right, Y toward the screen, Z up) --------
# Camera Module 3 board is 25 x 24 mm, M2 holes 21 x 12.5 mm. The lens sits 1.2 mm below
# the middle of the hole pattern and 2.5 mm above the middle of the board; the cable
# connector is on the back, at the bottom edge.
HOLE_Z = 1.21
BOARD_Z = -2.54
HW = 16.0                       # half width
H_TOP = BOARD_Z + 12 + 3.5      # room above the board
H_BOT = -22.0                   # room below it for the cable to turn backward
H_DEPTH = 20.0
FRONT_T = 2.4
STANDOFF = 6.0                  # lens front ends up just behind the front face
CAM_HINGE = (-10.0, H_BOT - 9)  # (Y, Z) of the camera hinge, under the head


def camera_head():
    head = box(-HW, HW, -H_DEPTH, 0, H_BOT, H_TOP) - box(-HW + 2, HW - 2, -H_DEPTH - 1, -FRONT_T, H_BOT + 2, H_TOP - 2)
    head -= box(-5.5, 5.5, -FRONT_T - 1, 1, -5.5, 5.5)  # lens window (11 mm: forgiving)
    posts, holes = [], []
    for hx in (-10.5, 10.5):
        for hz in (HOLE_Z - 6.25, HOLE_Z + 6.25):
            posts.append(cyl_y(hx, hz, -FRONT_T - STANDOFF, -FRONT_T + 0.01, 4.5))
            holes.append(cyl_y(hx, hz, -FRONT_T - STANDOFF - 1, -FRONT_T - 0.8, M2_PILOT, 16))
    ear = hull_yz([(-H_DEPTH, H_BOT - 0.5), (0.0, H_BOT - 0.5), (-H_DEPTH, H_BOT + 1), (0.0, H_BOT + 1)]
                  + circle(CAM_HINGE, 10))
    ears = union([prism(ear, -EAR_X1, -EAR_X0), prism(ear, EAR_X0, EAR_X1)])
    head = union([head, *posts, ears]) - union(holes)
    return head - cyl_x(CAM_HINGE[0], CAM_HINGE[1], -HW, HW, M4)


def camera_cover():
    ix, iz0, iz1 = HW - 2, H_BOT + 2, H_TOP - 2  # head inside
    plate = box(-HW, HW, -H_DEPTH - 2, -H_DEPTH, H_BOT, H_TOP)
    c = 0.15
    lip = box(-ix + c, ix - c, -H_DEPTH - 0.01, -H_DEPTH + 3, iz0 + c, iz1 - c) - \
        box(-ix + c + 1, ix - c - 1, -H_DEPTH - 1, -H_DEPTH + 4, iz0 + c + 1, iz1 - c - 1)
    slot = box(-9.5, 9.5, -H_DEPTH - 3, -H_DEPTH + 0.5, iz0 + 1.5, iz0 + 4.5)  # cable out
    return plate + lip - slot


def camera_hood():
    c = GAP
    x_in, zt, zb = HW + c, H_TOP + c, H_BOT - c
    sleeve, flare, wall = 6.0, 18.0, 1.8
    gx, gz = flare * math.tan(math.radians(25)), flare * math.tan(math.radians(15))

    def shell(o):
        return Manifold.batch_hull([
            box(-x_in - o, x_in + o, -sleeve, 0, zb - o, zt + o),
            box(-x_in - gx - o, x_in + gx + o, flare, flare + 0.01, zb - gz - o, zt + gz + o)])
    inner = union([box(-x_in, x_in, -sleeve - 1, 0.01, zb, zt), Manifold.batch_hull([
        box(-x_in, x_in, 0, 0.01, zb, zt),
        box(-x_in - gx, x_in + gx, flare, flare + 1, zb - gz, zt + gz)])])
    hood = shell(wall) - inner
    # Open the sleeve's underside, where the hinge ears and the camera knob sit.
    return hood - box(-HW - 3, HW + 3, -sleeve - 1, 0.01, zb - wall - 1, H_BOT + 2)


# --- tilt hinge and housing position --------------------------------------
cam_hinge = cam((0, *CAM_HINGE))
HX = 68.0
FLOOR = 3.0
WALL = 2.4
LID_T = 2.4
HZ1 = PLATE + FLOOR + 34 + LID_T        # housing top (34 mm inside)
pivot = np.array([0, cam_hinge[1] + 38, HZ1 + 13])
HY0 = float(pivot[1]) - 60
HY1 = HY0 + 86
IN_X, IN_Y0, IN_Y1, IN_Z0 = HX - WALL, HY0 + WALL, HY1 - WALL, PLATE + FLOOR
TRAY_TOP = HZ1 - LID_T

# Raspberry Pi 3 B+: power edge toward the back wall, USB ports toward +x.
PI_X0 = -IN_X + 2.0          # SD-card end
PI_EDGE = IN_Y1 - 3.0        # power-connector edge
PI_Z = IN_Z0 + 5.0           # standoff height
PI_HOLES = [(PI_X0 + a, PI_EDGE - b) for a in (3.5, 61.5) for b in (3.5, 52.5)]
CSI = (PI_X0 + 45.0, PI_EDGE - 11.5)  # camera connector

BOSSES = [(sx * (IN_X - 3.5), y) for sx in (-1, 1) for y in (IN_Y0 + 3.5, IN_Y1 - 3.5)]
BOLT_Y = HY1 + 12  # slide-lock bolt


def housing_tray(freestanding=False):
    """freestanding: no foot plate. Flat bottom, no rear lock tab; stick rubber feet on."""
    tray = rbox(-HX, HX, HY0, HY1, PLATE, TRAY_TOP, 9) - rbox(-IN_X, IN_X, IN_Y0, IN_Y1, IN_Z0, HZ1, 1)
    tab = box(-14, 14, HY1 - 2, HY1 + 22, PLATE, PLATE + 6)
    posts = [cyl_z(x, y, IN_Z0 - 0.01, PI_Z, 6) for x, y in PI_HOLES]
    # Lid-screw bosses hang from the corners (sloped underneath, so no supports).
    bosses = []
    for x, y in BOSSES:
        cx, cy = math.copysign(IN_X, x), (IN_Y0 if y < (HY0 + HY1) / 2 else IN_Y1)
        bosses.append(Manifold.batch_hull([cyl_z(x, y, TRAY_TOP - 10, TRAY_TOP, 7),
                                           box(cx - 0.5, cx + 0.5, cy - 0.5, cy + 0.5, TRAY_TOP - 17, TRAY_TOP - 16)]))
    tray = union([tray, *posts, *bosses] if freestanding else [tray, tab, *posts, *bosses])
    cuts = [cyl_z(x, y, IN_Z0 + 1, PI_Z + 1, M25_PILOT, 16) for x, y in PI_HOLES]
    cuts += [cyl_z(x, y, TRAY_TOP - 11, TRAY_TOP + 1, M3_PILOT, 16) for x, y in BOSSES]
    if not freestanding:
        cuts.append(cyl_z(0, BOLT_Y, PLATE - 1, PLATE + 7, M4))
        cuts.append(box(-5.3, 5.3, HY0 - 1, HY1 + 23, PLATE - 1, PLATE + 1.8))   # key groove (rides the rib)
    cuts.append(box(PI_X0 + 3.6, PI_X0 + 17.6, IN_Y1 - 1, HY1 + 1, PI_Z - 2, PI_Z + 8))  # Pi power plug
    cuts.append(box(-HX - 1, -IN_X + 1, PI_EDGE - 36, PI_EDGE - 20, PI_Z - 4, PI_Z + 2))  # SD card
    return tray - union(cuts)


def lid_plate():
    lid = rbox(-HX, HX, HY0, HY1, TRAY_TOP, HZ1, 9)
    cuts = [cyl_z(x, y, TRAY_TOP - 1, HZ1 + 1, M3_HOLE, 16) for x, y in BOSSES]
    cuts.append(rbox(CSI[0] - 3, CSI[0] + 3, CSI[1] - 12, CSI[1] + 12, TRAY_TOP - 1, HZ1 + 1, 1.4))  # camera cable
    vents = [box(x, x + 3, PI_EDGE - 50, PI_EDGE - 6, TRAY_TOP - 1, HZ1 + 1) for x in np.arange(-56, -26, 6)]
    vents += [box(x, x + 3, IN_Y0 + 10, IN_Y1 - 10, TRAY_TOP - 1, HZ1 + 1) for x in np.arange(26, 54, 6)]
    return lid - union(cuts + vents)


def lid_ears():
    py, pz = float(pivot[1]), float(pivot[2])
    ear = hull_yz([(py - 9, HZ1 - 0.5), (py + 9, HZ1 - 0.5)] + circle((py, pz), 9))
    ears = union([prism(ear, -EAR_X1, -EAR_X0), prism(ear, EAR_X0, EAR_X1)])
    return ears - cyl_x(py, pz, -EAR_X1 - 1, EAR_X1 + 1, M4)


def arm():
    a = (float(pivot[1]), float(pivot[2]))
    b = (float(cam_hinge[1]), float(cam_hinge[2]))
    link = prism(hull_yz(circle(a, 10) + circle(b, 8)), -LINK_T / 2, LINK_T / 2)
    return link - cyl_x(*a, -LINK_T, LINK_T, M4) - cyl_x(*b, -LINK_T, LINK_T, M4)


def knob():
    k = cyl_z(0, 0, 0, 10, 20, 64)
    k -= union([cyl_z(10 * math.cos(t), 10 * math.sin(t), -1, 11, 3, 16)
                for t in np.linspace(0, 2 * math.pi, 12, endpoint=False)])
    k -= cyl_z(0, 0, -1, 11, M4, 24)
    nut = Manifold.cylinder(3.6, M4_NUT / math.sqrt(3), quality=6).translate([0, 0, 6.5])
    return k - nut


# --- foot plate: two pieces joined by a dovetail ---------------------------
SPLIT = 50.0
PLATE_END = BOLT_Y + 13
TONGUE = [(-12.0, SPLIT), (12.0, SPLIT), (17.0, SPLIT + 12), (-17.0, SPLIT + 12)]


def flat(poly_xy, z0, z1):
    """Extrude an (x, y) polygon from z0 to z1."""
    if s._area(poly_xy) < 0:
        poly_xy = poly_xy[::-1]
    return CrossSection([poly_xy]).extrude(z1 - z0).translate([0, 0, z0])


def base_front():
    plate = union([rbox(-85, 85, -115, 35, 0, PLATE, 6), box(-45, 45, 30, SPLIT, 0, PLATE),
                   box(-85, 85, 28, 35, PLATE - 0.01, PLATE + 7),  # stop bar for your stand
                   flat(TONGUE, 0, PLATE)])
    return plate


def base_rail():
    rail = rbox(-45, 45, SPLIT - 6, PLATE_END, 0, PLATE, 4) - box(-46, 46, SPLIT - 7, SPLIT, -1, PLATE + 1)
    socket = [(-12.25, SPLIT - 1), (12.25, SPLIT - 1), (17.25, SPLIT + 12.2), (-17.25, SPLIT + 12.2)]
    rail = rail - flat(socket, -1, PLATE + 1)
    rail = rail + box(-5, 5, SPLIT + 14, PLATE_END - 2, PLATE - 0.01, PLATE + 1.5)  # key rib
    rail -= box(-2.25, 2.25, BOLT_Y - 45, BOLT_Y + 6, -1, PLATE + 2)              # bolt slot
    rail -= box(-M4_NUT / 2, M4_NUT / 2, BOLT_Y - 49, BOLT_Y + 10, -1, 3.2)        # bolt head channel
    return rail


# --- Pi and ESP32 (reference only) ----------------------------------------
ref["pi"] = union([
    box(PI_X0, PI_X0 + 85, PI_EDGE - 56, PI_EDGE, PI_Z, PI_Z + 1.6),
    box(PI_X0 + 65, PI_X0 + 87, PI_EDGE - 54, PI_EDGE - 2, PI_Z + 1.6, PI_Z + 17.6),   # USB + Ethernet
    box(PI_X0 + 7, PI_X0 + 58, PI_EDGE - 55, PI_EDGE - 50, PI_Z + 1.6, PI_Z + 10),     # GPIO header
    box(PI_X0 + 7, PI_X0 + 14, PI_EDGE - 5, PI_EDGE + 1, PI_Z + 1.6, PI_Z + 4.6),      # power in
    box(CSI[0] - 1.5, CSI[0] + 1.5, CSI[1] - 11, CSI[1] + 11, PI_Z + 1.6, PI_Z + 7),   # camera connector
])
EY = IN_Y0 + 1  # ESP32 DevKit stands on edge against the front wall (foam tape)
ref["esp32"] = union([
    box(-45, 10, EY, EY + 3, IN_Z0 + 1, IN_Z0 + 29),            # module (taped to the wall)
    box(-45, 10, EY + 3, EY + 4.6, IN_Z0 + 1, IN_Z0 + 29),      # board
    box(-43, 8, EY + 4.6, EY + 12.6, IN_Z0 + 2, IN_Z0 + 4.5),   # header pins
    box(-43, 8, EY + 4.6, EY + 12.6, IN_Z0 + 25.5, IN_Z0 + 28),
    box(10, 13, EY + 3, EY + 7, IN_Z0 + 12, IN_Z0 + 18),        # USB port
])


# --- build ----------------------------------------------------------------
def build():
    knob_s = knob()
    head, cover, hood = camera_head(), camera_cover(), camera_hood()
    lid, ears = lid_plate(), lid_ears()
    py, pz = float(pivot[1]), float(pivot[2])
    printed = {  # name -> (assembled pieces, print-orientation solid, copies)
        "base_front": ([base_front()], None, 1),
        "base_rail": ([base_rail()], None, 1),
        "housing_tray": ([housing_tray()], None, 1),
        "housing_tray_freestanding": ([housing_tray(freestanding=True)], None, 0),
        "housing_lid": ([lid, ears], None, 1),
        "arm": ([arm()], s.SIDEWAYS, 1),
        "camera_head": ([head.transform(CAM_M)], head.transform([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0]]), 1),
        "camera_cover": ([cover.transform(CAM_M)], cover.transform([[-1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0]]), 1),
        "camera_hood": ([hood.transform(CAM_M)], hood.transform([[-1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0]]), 1),
        "knob": ([], knob_s, 3),
    }
    knobs = {
        "lock": knob_s.translate([0, BOLT_Y, PLATE + 6]),
        "tilt": knob_s.rotate([0, 90, 0]).translate([EAR_X1, py, pz]),
        "camera": knob_s.rotate([0, 90, 0]).translate([EAR_X1, *CAM_HINGE]).transform(CAM_M),
    }
    return printed, knobs, lid, ears


def main():
    printed, knobs, lid, ears = build()
    out = HERE / "stl"
    out.mkdir(exist_ok=True)
    print(f"{'part':14s} {'print size (mm)':>22s} {'cm3':>6s}  copies")
    for name, (pieces, orient, copies) in printed.items():
        if orient is None:
            solid = union(pieces)
        elif isinstance(orient, list):
            solid = union(pieces).transform(orient)
        else:
            solid = orient
        assert solid.status().name == "NoError", name
        solid = s.on_bed(solid)
        x0, y0, z0, x1, y1, z1 = solid.bounding_box()
        s.write_stl(solid, out / f"{name}.stl")
        warn = "  <-- over 180 mm" if max(x1 - x0, y1 - y0) > 180 else ""
        print(f"{name:14s} {x1 - x0:6.1f} x {y1 - y0:6.1f} x {z1 - z0:5.1f} {solid.volume() / 1000:6.1f}  {f"x{copies}" if copies else "alt"}{warn}")

    # Assembled model, grouped the way the preview colours it.
    asm = {
        "foot_plate": union(printed["base_front"][0] + printed["base_rail"][0]),
        "grip_pad": ref["grip_pad"], "stand": ref["stand"], "phone": ref["phone"],
        "housing": union([printed["housing_tray"][0][0], lid]),
        "knob": knobs["lock"],
        "hinge": union([ears, knobs["tilt"]]),
        "arm": printed["arm"][0][0],
        "camera_head": union([printed["camera_head"][0][0], printed["camera_cover"][0][0], knobs["camera"]]),
        "hood": printed["camera_hood"][0][0],
        "pi": ref["pi"], "esp32": ref["esp32"],
    }

    # Interference check between everything that shouldn't overlap.
    names = list(asm)
    clashes = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            v = (asm[a] ^ asm[b]).volume()
            if v > 2.0 and {a, b} not in ({"grip_pad", "stand"}, {"stand", "phone"}, {"housing", "hinge"}):  # lid + its ears: one part
                clashes.append(f"{a}/{b} {v:.0f} mm3")
    print("clashes:", ", ".join(clashes) or "none")

    # Field of view: where it lands on the screen plane, and whether anything blocks it.
    th = math.tan(math.radians(CAM_HFOV / 2))
    tv = th * 9 / 16
    fov = []
    for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        ray = f + sx * th * r + sz * tv * u
        t = np.dot(screen_c - lens, N) / np.dot(ray, N)
        fov.append([round(float(c), 1) for c in lens + t * ray + 0.3 * N])
    cone = Manifold.batch_hull([Manifold.sphere(0.2, 8).translate(list(lens + 0.6 * f))]
                               + [Manifold.sphere(0.2, 8).translate(p) for p in fov])
    blocked = [k for k in names if k not in ("phone", "stand", "grip_pad") and (cone ^ asm[k]).volume() > 0.5]
    print("view blocked by:", ", ".join(blocked) or "nothing")
    widths = [np.linalg.norm(np.array(fov[1]) - np.array(fov[0])), np.linalg.norm(np.array(fov[2]) - np.array(fov[3]))]
    off_axis = math.degrees(math.acos(float(np.dot(-f, N))))

    # Camera cable path, Pi connector -> lid slot -> along the arm -> camera.
    path = [np.array([CSI[0], CSI[1], PI_Z + 7]), np.array([CSI[0], CSI[1], HZ1]),
            np.array([-EAR_X1, pivot[1], pivot[2]]), np.array([-EAR_X1, cam_hinge[1], cam_hinge[2]]),
            cam((0, -H_DEPTH - 2, H_BOT + 5)), cam((0, -12, BOARD_Z - 12))]
    cable = sum(np.linalg.norm(b - a) for a, b in zip(path, path[1:]))
    print(f"lens to screen {np.linalg.norm(screen_c - lens):.0f} mm, sees {widths[0]:.0f}-{widths[1]:.0f} mm wide, "
          f"{off_axis:.1f} deg off-axis; camera cable path ~{cable:.0f} mm")
    print(f"no foot plate: housing front edge {HY0:.0f} mm in front of the phone's bottom edge")
    print(f"arm {np.linalg.norm(pivot - cam_hinge):.0f} mm between hinges; slide travel 45 mm forward, 6 mm back")

    model = {}
    for name, m in asm.items():
        assert m.status().name == "NoError", name
        mesh = m.to_mesh()
        model[name] = {"p": [round(float(c), 1) for c in mesh.vert_properties[:, :3].flatten()],
                       "i": [int(i) for i in mesh.tri_verts.flatten()]}
    model["_meta"] = {
        "lens": [round(float(c), 1) for c in lens], "fov": fov,
        "lens_to_screen": round(float(np.linalg.norm(screen_c - lens))),
        "view_w": [round(float(w)) for w in widths], "off_axis": round(off_axis, 1),
        "screen": {"c": [float(c) for c in screen_c + 0.25 * N], "S": S.tolist(), "N": N.tolist(), "w": 141, "h": 65},
        "plate_len": round(PLATE_END + 115), "unit": [round(2 * HX), round(HY1 - HY0), round(float(cam((0, 0, H_TOP))[2]))],
        "camera": "Camera Module 3", "hfov": CAM_HFOV,
        "anchors": {
            "stand": [55, *at(120, -6)], "phone": [0, *at(62, 8)], "stop": [70, 31.5, PLATE + 7],
            "housing": [-HX + 10, HY0 + 10, HZ1], "knob": [0, BOLT_Y, PLATE + 16],
            "power": [PI_X0 + 10.6, HY1, PI_Z + 8], "hinge": [EAR_X1 + 10, float(pivot[1]), float(pivot[2])],
            "ball": [float(c) for c in cam((-EAR_X1 - 10, *CAM_HINGE))],
            "camera": [float(c) for c in cam((0, -H_DEPTH / 2, H_TOP))],
            "pi": [PI_X0 + 40, PI_EDGE - 28, PI_Z + 10], "esp32": [-15, EY, IN_Z0 + 29], "pad": [-70, -60, Z0],
        },
    }
    (HERE / "preview" / "model.json").write_text(json.dumps(model, separators=(",", ":")))
    print("wrote", out, "and", HERE / "preview" / "model.json")


if __name__ == "__main__":
    main()
