# SkipyTube

A small stand that watches your iPhone while YouTube plays. When the **Skip** button
appears on an ad, it clicks it for you **wherever YouTube puts it**.

**Watch it work:** [demo video on YouTube](https://www.youtube.com/watch?v=cRKFMMb182I)

[![SkipyTube demo video](https://img.youtube.com/vi/cRKFMMb182I/hqdefault.jpg)](https://www.youtube.com/watch?v=cRKFMMb182I)

```
   Pi camera ──► Raspberry Pi ──USB──► ESP32 ))) Bluetooth ))) iPhone
   watches the   finds "Skip",         acts as a              AssistiveTouch
   phone screen  works out where       Bluetooth mouse        pointer clicks Skip
```

How it works:

1. The Pi compares each camera frame against pictures of the Skip button that **you
   teach it once** (template matching). It searches the whole screen, so it doesn't
   matter where YouTube moves the button.
2. When it sees the button in 2 frames in a row, it tells the ESP32 where to click.
3. The ESP32 is paired with the iPhone as a Bluetooth mouse. iOS mice only move
   *relative* to where the pointer is, so for every click the ESP32 pushes the pointer
   into a corner of the screen (a known starting point). Then it moves a calibrated
   distance to the button and clicks.

Nothing is installed on the phone and it doesn't use your YouTube account. You turn on
AssistiveTouch, so a small pointer dot appears while it moves and hides again afterwards.

---

## 1. Parts

| Part | Notes | ≈ Price |
|---|---|---|
| Raspberry Pi 3 B+ (or newer) with 2.5 A supply | Use **Raspberry Pi OS Lite (64-bit)** | have it |
| **Raspberry Pi Camera Module 3** (standard, not Wide or NoIR) | Autofocus, and a 66° view that covers the screen from about 13.5 cm. An OV5647 also works, but focus its lens by hand | $25 |
| **ESP32 dev board** (classic ESP32, e.g. “ESP32-WROOM-32 DevKit”) | Must have Bluetooth LE, so not an Arduino Uno/Nano or STM32. Get one with a USB port. | $6–10 |
| USB cable for the ESP32: **USB-A to micro-USB** (or USB-C, to match the board) | 15–30 cm, must carry data, not just charge. The Pi's own micro-USB port is power-in only | $5–8 |
| microSD card (16 GB+) | | $8 |
| Any phone stand, plus the 3D-printed camera unit | See [3D design](#3d-design) for the parts and screws | $10–20 |

No wiring: the ESP32 plugs into one of the Pi's USB-A ports, which also powers it. The whole
system runs from **one wall plug**, the Pi's 5 V 2.5 A supply. For cordless use, a USB power bank
(2.4 A or more) works instead. A 9 V battery won't: the Pi needs a steady 5 V.

Any 5 V supply rated 2 A or more is fine (5 V 3 A included: the Pi only draws what it needs).
A laptop's USB port is OK for setup only: USB-C usually works, USB-A 2.0 (0.5 A) doesn't. Check with
`vcgencmd get_throttled` on the Pi: `throttled=0x0` means the power is good.

## 2. Program the ESP32 (on your Mac or PC, once)

1. Install **Arduino IDE 2**.
2. *Settings › Additional boards manager URLs:*
   `https://espressif.github.io/arduino-esp32/package_esp32_index.json`
3. *Boards Manager:* install **esp32 by Espressif Systems**, version **2.0.17**. The
   mouse library doesn't build with 3.x yet.
4. Download the mouse library as a ZIP from <https://github.com/T-vK/ESP32-BLE-Mouse>
   (*Code › Download ZIP*), then *Sketch › Include Library › Add .ZIP Library*.
5. Open `firmware/skipytube_mouse/skipytube_mouse.ino`, choose board **ESP32 Dev Module**
   and your USB port, then **Upload**. If uploading stalls at “Connecting…”, hold the
   board's **BOOT** button until it starts.
   - **Windows, no port listed (or “could not open COMx”):** the board's USB chip needs a driver.
     Look at the chip next to the USB socket: **CP2102** → install Silicon Labs' *CP210x Windows
     Drivers*; **CH340** → install WCH's *CH341SER*. Replug the board and pick the new COM port.
     (In Device Manager, an undriven board shows as “CP2102 USB to UART Bridge Controller” with a warning.)
6. Check it: open the Serial Monitor (115200 baud, “Newline”), type `P` and press Enter.
   It should answer `ok disconnected`.

## 3. Pair it with the iPhone

1. *Settings › Accessibility › Touch › **AssistiveTouch**:* turn it **on**.
   - Turn off **Always Show Menu**, so the floating button doesn't cover the video.
   - Leave **Dwell** and **Hot Corners** off. The pointer visits a corner before every click,
     and a hot corner would trigger an action.
   - Leave **Tracking Speed** alone after calibrating. Changing it means calibrating again.
2. *Settings › Bluetooth:* with the ESP32 powered, tap **SkipyTube Mouse** to pair.
   A round grey pointer appears when it moves.
3. *Settings › Accessibility › Pointer Control:* turn **Automatically Hide Pointer** on,
   with a few seconds' delay.

## 4. Pi setup

1. Flash **Raspberry Pi OS Lite (64-bit)** with Raspberry Pi Imager (device *Raspberry Pi 3*, OS
   under *Raspberry Pi OS (other)*). In its OS customisation settings, set the hostname `skipytube`,
   the username **`pi`** (the service file expects it), your Wi-Fi **and Wi-Fi country**, and
   enable SSH with password authentication. On Windows, click **Cancel** on any “format this disk” prompt.
2. Put the card in the Pi (slot on the underside), power it, and wait 3–5 minutes for the first boot
   (it restarts once). Then copy the project from your Mac:
   ```bash
   rsync -av --exclude .venv --exclude skipper/config.json --exclude 'skipper/templates' \
     ./ pi@skipytube.local:~/skipytube/
   ```
   or from Windows PowerShell, in the project folder:
   ```powershell
   ssh pi@skipytube.local "mkdir -p ~/skipytube"
   scp -r skipper skipytube.service pi@skipytube.local:~/skipytube/
   ```
3. On the Pi (`ssh pi@skipytube.local`):
   ```bash
   sudo apt update
   sudo apt install -y python3-opencv python3-picamera2 python3-serial
   sudo usermod -aG dialout $USER   # lets you use the ESP32's USB port; log out and back in
   rpicam-hello --list-cameras      # should list your camera (imx708 = Camera Module 3)
   cd ~/skipytube && python3 -m skipper.main
   ```
   If no camera is listed, check the ribbon cable (contacts facing the HDMI port) and run
   `sudo apt full-upgrade`. For an OV5647 that still isn't found, edit `/boot/firmware/config.txt`:
   change `camera_auto_detect=1` to `camera_auto_detect=0`, add the line `dtoverlay=ov5647`, then reboot.
4. Plug the ESP32 into the Pi. Open **http://skipytube.local:8080** on your Mac.
   *Mouse* should say **connected**.

## 5. Set up the stand

- Put the phone in **landscape** and always play videos **fullscreen**.
- Point the camera at the screen from about 13–15 cm away (Camera Module 3), slightly angled so lamps don't
  reflect off the glass. The whole screen should be in view.
- **Focus:** the Camera Module 3 focuses itself once at startup. If the live view looks blurry,
  press **Refocus camera** on the setup page with a video playing.
- Once calibrated, **don't move the phone or the camera.** If you do, calibrate again (2 minutes).

## 6. Calibrate the pointer (once)

On the setup page, under **Calibrate the pointer**, with a video playing fullscreen:

1. Press **Move** on step 1. The pointer jumps into the top-left corner and the view freezes.
   Click the **centre of the grey pointer dot** in the view.
2. Do the same for steps 2, 3 and 4. The pointer moves sideways, up/down, then diagonally
   from the corner. Four points let it correct for the camera viewing the screen at an angle.
   If the pointer hits the edge of the screen in any step, lower *Calibration move
   distance* and start again from step 1.
3. Turn on **Test mode** and click a few places in the view. The pointer should land
   where you clicked. Tick *also tap* to try a real tap.

**Tip:** if YouTube's Skip button is usually near another corner, set *Home corner* to that
corner and calibrate again. Shorter moves are more accurate.

## 7. Teach it the Skip button

1. Optional, but makes it faster: drag a box around the phone screen in the view and press
   **Set selection as search area**.
2. Play videos until an ad shows **Skip**. Press **Freeze view**, drag a tight box around
   the button, press **Save selection as Skip button**, then **Unfreeze**.
3. On the next ad, the box turns **green** and the score goes above 0.70. The pointer appears,
   clicks Skip, and the ad ends.
4. If YouTube redesigns the button, save the new look too. It keeps every version, and
   position never matters.

## 8. Start automatically at boot

```bash
sudo cp ~/skipytube/skipytube.service /etc/systemd/system/
sudo systemctl enable --now skipytube
journalctl -u skipytube -f      # watch the logs
```
The service file assumes the user `pi` and the folder `~/skipytube`. Edit it if yours differ.

## Troubleshooting

| Problem | Fix |
|---|---|
| *Mouse:* “ESP32 not found on USB” | Use a data USB cable. Check that `ls /dev/ttyUSB* /dev/ttyACM*` lists it |
| *Mouse:* “permission denied” | Run `sudo usermod -aG dialout $USER` and log in again |
| `sudo is disabled on this machine` | That's Windows talking: the command ran on your PC. Run `ssh pi@skipytube.local` first and wait for the `pi@skipytube:~ $` prompt |
| `apt install` stopped and SSH said `connection reset` | Usually power (the Pi restarted) or Wi-Fi. Log back in, check `uptime` and `vcgencmd get_throttled`, then run `sudo dpkg --configure -a` and the install again |
| *Mouse:* “phone not paired” | Re-pair *SkipyTube Mouse* in iPhone Bluetooth settings. Check AssistiveTouch is on |
| Clicks land a bit off | Lower *Pointer step* (slower moves are more consistent), then calibrate again. Use a home corner closer to where Skip usually is |
| Clicks land in a totally different place | Did the phone or camera move? Calibrate again |
| Clicks when there's no Skip | Raise the threshold to 0.75–0.8, save a tighter template, check `skipper/captures/` (the last 20 frames that triggered a click) |
| Doesn't click when Skip shows | The score is just under the threshold: lower it to 0.6–0.65, or save another template under the current lighting |
| Camera image upside-down | Set `"rotate": 180` under `camera` in `skipper/config.json`. Calibration doesn't care, but redo it after changing |

## Try it on a Mac first

```bash
python3 -m venv .venv && .venv/bin/pip install opencv-python-headless numpy pyserial pytest
.venv/bin/python -m pytest tests            # tests, with a simulated ESP32 + iPhone pointer
.venv/bin/python -m skipper.main --dry-run  # uses the Mac webcam; mouse commands are only logged
```
Without `--dry-run`, it also works on a Mac with the ESP32 plugged into the Mac's USB.

## 3D design

A **camera unit that sits in front of any phone stand**, with both on one foot plate.

![The assembled unit](cad/preview/assembly.png)
`python cad/unit.py` writes the printable parts to `cad/stl/` and the 3D preview model.
It has been printed and assembled once, and works as designed. To view the 3D preview, run:

```bash
cd cad/preview && python3 -m http.server 8000   # then open http://localhost:8000
```
(Opening `index.html` directly from disk won't load the model, so serve the folder as above.)

Every part fits a 180 x 180 mm bed and prints in the orientation the STL is saved in,
without supports. PLA or PETG, 0.2 mm layers, 3 walls, 20 % infill.

| STL | Print | What it is |
|---|---|---|
| `base_front.stl` | 1 | Plate under your phone stand, with the stop bar and a dovetail tongue |
| `base_rail.stl` | 1 | Rail the housing slides on. Drops onto the dovetail |
| `housing_tray.stl` | 1 | Holds the Pi 3 B+ (standoffs) and the ESP32 (stands on edge, foam-taped to the front wall) |
| `housing_lid.stl` | 1 | Vents, camera-cable slot, tilt-hinge ears |
| `arm.stl` | 1 | Link between the tilt hinge and the camera hinge |
| `camera_head.stl` | 1 | Camera Module 3 pocket, hinge ears underneath |
| `camera_cover.stl` | 1 | Pushes onto the back of the head; the camera cable comes out of its slot |
| `camera_hood.stl` | 1 | Slides over the front of the head to keep glare off the lens |
| `knob.stl` | **3** | Slide lock, tilt hinge, camera hinge |

Hardware: 2 x M4 x 35 bolts (hinges), 1 x M4 x 20 **hex-head** bolt (slide lock: its head
slides in the channel under the rail), 3 x M4 nuts (pressed into the knobs), 4 x M4 washers,
4 x M3 x 10 screws (lid), 4 x M2.5 x 5 screws (Pi: the holes are 4 mm deep, so x 6 bottoms out), 4 x M2 x 6 screws (camera), double-sided
foam tape (ESP32), and a non-slip pad or shelf liner under your stand (about 160 x 135 mm).
The camera cable runs about 12 cm, so the one that comes with the Camera Module 3 works.

**Without the foot plate:** print `housing_tray_freestanding.stl` instead of `housing_tray.stl`,
skip `base_front` and `base_rail`, and print 2 knobs (no slide lock or M4 x 20 bolt). Stick rubber
feet under the housing and your stand so neither slides. Put the housing's front edge about 116 mm
in front of where the phone's bottom edge rests, aim the camera with the two hinges, then calibrate.
Skip is found wherever the camera is, but clicks rely on calibration, so recalibrate if either moves.

- `cad/unit.py`: the design. It also checks that no parts overlap and nothing blocks the camera's view
- `cad/concept_unit.py`: the earlier look-only concept of the same unit
- `cad/stand.py`: an earlier all-in-one stand design. `unit.py` reuses its shape helpers.
  Running it adds that design's 4 STLs to `cad/stl/` as well, so don't print those by mistake

## Files

- `skipper/main.py`: detect → click loop and the setup web server
- `skipper/detector.py`: finds the Skip button (OpenCV template matching)
- `skipper/clicker.py`: talks to the ESP32, plus the camera → pointer calibration
- `skipper/camera.py`: Pi camera, with a webcam fallback
- `skipper/web.html`: the setup page
- `firmware/skipytube_mouse/`: ESP32 Bluetooth-mouse firmware
- `skipper/config.json`, `skipper/templates/`: created when you set it up
