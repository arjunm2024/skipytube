// SkipyTube Bluetooth mouse (ESP32).
//
// Pairs with the iPhone as a Bluetooth mouse (AssistiveTouch must be on) and
// takes simple commands from the Raspberry Pi over USB serial, 115200 baud:
//
//   P            -> "ok connected" | "ok disconnected"   (is the phone paired?)
//   S step ms    -> set move speed: `step` counts every `ms` milliseconds
//   H sx sy      -> push the pointer hard into a corner (sx, sy = -1 or 1)
//   G dx dy      -> move by dx then dy counts, at a steady speed
//   C            -> left click (= tap)
//
// Every command answers one line starting with "ok" or "err".
//
// Needs: board package "esp32" by Espressif, version 2.0.x (2.0.17 tested target),
// and the ESP32-BLE-Mouse library: https://github.com/T-vK/ESP32-BLE-Mouse
// (Sketch > Include Library > Add .ZIP Library).

#include <BleMouse.h>

BleMouse mouse("SkipyTube Mouse", "SkipyTube", 100);

int stepSize = 12;     // counts per report
int stepDelayMs = 15;  // ms between reports
String line;

// Moves along one axis at a constant speed, so iOS pointer acceleration is
// the same every time and the Pi's calibration stays valid.
void moveAxis(long d, bool xAxis) {
  while (d != 0) {
    long s = d > stepSize ? stepSize : (d < -stepSize ? -stepSize : d);
    if (xAxis) {
      mouse.move((signed char)s, 0);
    } else {
      mouse.move(0, (signed char)s);
    }
    d -= s;
    delay(stepDelayMs);
  }
}

// Far more movement than the screen size: the pointer stops at the edges,
// so it always ends up exactly in the corner.
void home(int sx, int sy) {
  for (int i = 0; i < 80; i++) {
    mouse.move((signed char)(sx * 127), (signed char)(sy * 127));
    delay(6);
  }
  delay(150);
}

void handle(const String &cmd) {
  char op = cmd.length() ? cmd[0] : '?';
  const char *args = cmd.c_str() + 1;
  long a = 0, b = 0;

  if (op == 'P') {
    Serial.println(mouse.isConnected() ? "ok connected" : "ok disconnected");
    return;
  }
  if (op == 'S') {
    if (sscanf(args, "%ld %ld", &a, &b) == 2 && a >= 1 && a <= 127 && b >= 1 && b <= 200) {
      stepSize = a;
      stepDelayMs = b;
      Serial.println("ok");
    } else {
      Serial.println("err bad S command");
    }
    return;
  }
  if (op != 'H' && op != 'G' && op != 'C') {
    Serial.println("err unknown command");
    return;
  }
  if (!mouse.isConnected()) {
    Serial.println("err phone not connected");
    return;
  }
  if (op == 'H') {
    if (sscanf(args, "%ld %ld", &a, &b) != 2) {
      Serial.println("err bad H command");
      return;
    }
    home(a < 0 ? -1 : 1, b < 0 ? -1 : 1);
  } else if (op == 'G') {
    if (sscanf(args, "%ld %ld", &a, &b) != 2) {
      Serial.println("err bad G command");
      return;
    }
    moveAxis(a, true);  // X first, then Y: never diagonal, so the speed matches calibration
    moveAxis(b, false);
  } else {  // 'C'
    mouse.press(MOUSE_LEFT);
    delay(60);
    mouse.release(MOUSE_LEFT);
  }
  Serial.println("ok");
}

void setup() {
  Serial.begin(115200);
  mouse.begin();
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      line.trim();
      if (line.length()) handle(line);
      line = "";
    } else if (line.length() < 64) {
      line += c;
    }
  }
}
