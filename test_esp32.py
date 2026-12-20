print("TEST PROGRAM STARTED")

import serial

print("PySerial imported")

port = "COM10"

print("Trying to open", port)

esp32 = serial.Serial(port, 115200, timeout=1)

print("ESP32 connected successfully!")

while True:
    command = input("Enter RED, YELLOW, GREEN or OFF: ").strip().upper()

    if command in ["RED", "YELLOW", "GREEN", "OFF"]:
        esp32.write((command + "\n").encode())
        print("Sent:", command)
    else:
        print("Invalid command")