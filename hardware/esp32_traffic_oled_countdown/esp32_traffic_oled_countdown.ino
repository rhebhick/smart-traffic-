#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1

// LEDs: keep the same GPIO pins as the working setup
#define RED_LED 25
#define YELLOW_LED 26
#define GREEN_LED 27

Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
bool oledReady = false;
String signalState = "WAIT";
int secondsRemaining = 0;
unsigned long lastDrawMs = 0;

void applySignal() {
  // Turn all LEDs off first, then turn on exactly one matching LED.
  digitalWrite(RED_LED, LOW);
  digitalWrite(YELLOW_LED, LOW);
  digitalWrite(GREEN_LED, LOW);

  if (signalState == "RED") {
    digitalWrite(RED_LED, HIGH);
  } else if (signalState == "YELLOW") {
    digitalWrite(YELLOW_LED, HIGH);
  } else if (signalState == "GREEN") {
    digitalWrite(GREEN_LED, HIGH);
  }
}

void drawScreen() {
  if (!oledReady) return;

  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(1);
  display.setCursor(0, 0);
  display.println("SMART TRAFFIC");
  display.drawLine(0, 12, 127, 12, SSD1306_WHITE);

  display.setCursor(0, 18);
  display.println("Signal state:");
  display.setTextSize(2);
  display.setCursor(0, 29);
  display.println(signalState);

  display.setTextSize(1);
  display.setCursor(0, 54);
  display.print("Time remaining: ");
  display.print(secondsRemaining);
  display.print(" s");
  display.display();
}

void setup() {
  // Configure LEDs BEFORE OLED initialization, so they remain usable
  // even if the OLED is disconnected or its controller/address differs.
  pinMode(RED_LED, OUTPUT);
  pinMode(YELLOW_LED, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);
  applySignal();

  Serial.begin(115200);
  Serial.setTimeout(50);
  Wire.begin(21, 22);  // SDA = GPIO21, SCL = GPIO22

  oledReady = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (!oledReady) {
    oledReady = display.begin(SSD1306_SWITCHCAPVCC, 0x3D);
  }

  if (oledReady) {
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(1);
    display.setCursor(0, 0);
    display.println("SMART TRAFFIC");
    display.println("Waiting for SUMO...");
    display.display();
    Serial.println("OLED_READY");
  } else {
    // Do NOT halt here. Serial commands and LEDs must still work.
    Serial.println("OLED_INIT_FAILED; LEDs and serial will still work");
  }
}

void loop() {
  if (Serial.available() > 0) {
    String message = Serial.readStringUntil('\n');
    message.trim();
    if (message.length() == 0) return;

    int comma = message.indexOf(',');
    if (comma >= 0) {
      signalState = message.substring(0, comma);
      signalState.trim();
      secondsRemaining = message.substring(comma + 1).toInt();
    } else {
      signalState = message;
      secondsRemaining = 0;
    }

    signalState.toUpperCase();
    secondsRemaining = max(0, secondsRemaining);

    if (signalState != "RED" && signalState != "YELLOW" && signalState != "GREEN" && signalState != "OFF") {
      Serial.print("UNKNOWN_STATE:");
      Serial.println(signalState);
      return;
    }

    applySignal();
    drawScreen();

    Serial.print("OK,");
    Serial.print(signalState);
    Serial.print(',');
    Serial.println(secondsRemaining);
  }
}
