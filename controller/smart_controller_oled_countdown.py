import traci
import shutil
import os
import csv
import serial
import time
import math

# ============================================================
# SETTINGS
# ============================================================

TLS_ID = "J1"

MIN_GREEN = 15
MAX_GREEN = 60

DECISION_INTERVAL = 5

QUEUE_WEIGHT = 2
WAIT_WEIGHT = 0.15

SWITCH_THRESHOLD = 1.20

YELLOW_TIME = 3
ALL_RED_TIME = 1

EMERGENCY_CLEAR_DISTANCE = 20


# ============================================================
# ESP32 + OLED SERIAL DISPLAY
# ============================================================

ESP32_PORT = "COM10"
ESP32_BAUD = 115200
# Arduino firmware must parse newline-terminated messages like GREEN,15

esp32 = None
last_esp32_message = None
phase_start_time = 0


def connect_esp32():
    global esp32

    try:
        esp32 = serial.Serial(ESP32_PORT, ESP32_BAUD, timeout=1)
        # Opening a serial connection may reset the ESP32.
        time.sleep(2)
        print(f"ESP32 connected on {ESP32_PORT}")
    except Exception as exc:
        esp32 = None
        print(f"WARNING: ESP32 not connected: {exc}")


def send_signal(signal, remaining=0):
    """Send `STATE,seconds` to the ESP32; the Arduino sketch parses this format."""
    global last_esp32_message

    signal = str(signal).strip().upper()
    if signal not in {"RED", "YELLOW", "GREEN", "OFF"}:
        return

    seconds = max(0, int(math.ceil(float(remaining))))
    message = f"{signal},{seconds}"

    # Avoid duplicate writes, but only mark a message as sent after a successful write.
    if message == last_esp32_message:
        return
    if esp32 is None or not esp32.is_open:
        return

    try:
        esp32.write((message + "\n").encode("utf-8"))
        esp32.flush()
        last_esp32_message = message
        print(f"OLED/LED <- {message}")
    except Exception as exc:
        print(f"WARNING: Could not send data to ESP32: {exc}")


def set_signal_phase(phase):
    """Set the SUMO phase and update the one-head physical signal display.

    Physical 3-LED mapping used for this prototype:
      SUMO phase 0 (NS green) -> GREEN LED
      SUMO phase 1 (NS yellow) -> YELLOW LED
      SUMO phase 2 (EW green) -> RED LED
      SUMO phase 3 (EW yellow) -> YELLOW LED
    """
    global phase_start_time, green_start_time

    traci.trafficlight.setPhase(TLS_ID, phase)
    phase_start_time = traci.simulation.getTime()

    if phase == 0:
        green_start_time = phase_start_time
        send_signal("GREEN", current_green_time)
    elif phase == 1 or phase == 3:
        send_signal("YELLOW", YELLOW_TIME)
    elif phase == 2:
        green_start_time = phase_start_time
        send_signal("RED", current_green_time)


def update_oled_countdown(current_time):
    """Mirror the current SUMO phase and its remaining time on the OLED."""
    phase = traci.trafficlight.getPhase(TLS_ID)

    if phase == 0:
        remaining = math.ceil(
            current_green_time - (current_time - green_start_time)
        )
        send_signal("GREEN", max(0, remaining))

    elif phase == 1:
        remaining = math.ceil(
            YELLOW_TIME - (current_time - phase_start_time)
        )
        send_signal("YELLOW", max(0, remaining))

    elif phase == 2:
        remaining = math.ceil(
            current_green_time - (current_time - green_start_time)
        )
        send_signal("RED", max(0, remaining))

    elif phase == 3:
        remaining = math.ceil(
            YELLOW_TIME - (current_time - phase_start_time)
        )
        send_signal("YELLOW", max(0, remaining))


def run_yellow_transition(yellow_phase):
    """Run a SUMO yellow phase and send a 3, 2, 1, 0 countdown to OLED."""
    set_signal_phase(yellow_phase)

    for _ in range(YELLOW_TIME):
        traci.simulationStep()
        now = traci.simulation.getTime()
        remaining = math.ceil(
            YELLOW_TIME - (now - phase_start_time)
        )
        send_signal("YELLOW", max(0, remaining))


connect_esp32()

# ============================================================
# START SUMO
# ============================================================

sumo = shutil.which("sumo-gui")

if sumo is None:
    print("ERROR: SUMO was not found in PATH.")
    exit()

sumo_config = os.path.abspath("../simulation/simulation.sumocfg")

traci.start([
    sumo,
    "-c", sumo_config
])

print()
print("================================================")
print(" SMART TRAFFIC CONTROL - VERSION 4")
print(" Adaptive Traffic + Emergency Priority")
print("================================================")
print("Connected to SUMO")
print()

# ============================================================
# CSV
# ============================================================

os.makedirs("../results", exist_ok=True)

csv_file = open(
    "../results/smart_controller_v4.csv",
    "w",
    newline=""
)

csv_writer = csv.writer(csv_file)

csv_writer.writerow([
    "Time",
    "North",
    "South",
    "East",
    "West",
    "NS_Queue",
    "EW_Queue",
    "NS_Wait",
    "EW_Wait",
    "NS_Score",
    "EW_Score",
    "Direction",
    "Emergency"
])

# ============================================================
# TRAFFIC INFORMATION
# ============================================================

def get_traffic():

    north = 0
    south = 0
    east = 0
    west = 0

    ns_wait = 0
    ew_wait = 0

    ns_queue = 0
    ew_queue = 0

    vehicles = traci.vehicle.getIDList()

    for vehicle_id in vehicles:

        road = traci.vehicle.getRoadID(vehicle_id)

        speed = traci.vehicle.getSpeed(vehicle_id)

        waiting = traci.vehicle.getWaitingTime(vehicle_id)

        if road == "N_J1":

            north += 1
            ns_wait += waiting

            if speed < 0.5:
                ns_queue += 1

        elif road == "S_J1":

            south += 1
            ns_wait += waiting

            if speed < 0.5:
                ns_queue += 1

        elif road == "E_J1":

            east += 1
            ew_wait += waiting

            if speed < 0.5:
                ew_queue += 1

        elif road == "W_J1":

            west += 1
            ew_wait += waiting

            if speed < 0.5:
                ew_queue += 1

    return (
        north,
        south,
        east,
        west,
        ns_wait,
        ew_wait,
        ns_queue,
        ew_queue
    )

# ============================================================
# TRAFFIC SCORE
# ============================================================

def calculate_score(vehicles, queue, waiting):

    return (
        vehicles
        + QUEUE_WEIGHT * queue
        + WAIT_WEIGHT * waiting
    )

# ============================================================
# ADAPTIVE GREEN TIME
# ============================================================

def calculate_green_time(score):

    green = MIN_GREEN + int(score * 1.5)

    return max(
        MIN_GREEN,
        min(MAX_GREEN, green)
    )

# ============================================================
# EMERGENCY VEHICLE DETECTION
# ============================================================

def find_emergency_vehicle():

    emergency_vehicles = []

    for vehicle_id in traci.vehicle.getIDList():

        vehicle_type = traci.vehicle.getTypeID(vehicle_id)

        if vehicle_type == "emergency":

            road = traci.vehicle.getRoadID(vehicle_id)

            if road in ["N_J1", "S_J1", "E_J1", "W_J1"]:

                emergency_vehicles.append(
                    (vehicle_id, road)
                )

    return emergency_vehicles

# ============================================================
# DETERMINE EMERGENCY DIRECTION
# ============================================================

def get_emergency_direction(road):

    if road == "N_J1":
        return "NS"

    elif road == "S_J1":
        return "NS"

    elif road == "E_J1":
        return "EW"

    elif road == "W_J1":
        return "EW"

    return None

# ============================================================
# CHECK WHETHER EMERGENCY VEHICLE CLEARED
# ============================================================

def emergency_still_present():

    for vehicle_id in traci.vehicle.getIDList():

        if traci.vehicle.getTypeID(vehicle_id) == "emergency":

            road = traci.vehicle.getRoadID(vehicle_id)

            if road in [
                "N_J1",
                "S_J1",
                "E_J1",
                "W_J1"
            ]:
                return True

    return False

# ============================================================
# STATE
# ============================================================

current_direction = "NS"

green_start_time = 0

current_green_time = MIN_GREEN

last_check = -1

emergency_active = False

emergency_direction = None

emergency_vehicle_id = None

phase_start_time = 0

# Initial state: SUMO starts with NS GREEN.
send_signal("GREEN", MIN_GREEN)

# ============================================================
# MAIN LOOP
# ============================================================

while traci.simulation.getMinExpectedNumber() > 0:

    traci.simulationStep()

    current_time = traci.simulation.getTime()

    # Keep OLED state/countdown synchronized with the active SUMO phase.
    update_oled_countdown(current_time)

    # ========================================================
    # EMERGENCY DETECTION
    # ========================================================

    emergency_vehicles = find_emergency_vehicle()

    if emergency_vehicles and not emergency_active:

        emergency_vehicle_id, emergency_road = (
            emergency_vehicles[0]
        )

        emergency_direction = (
            get_emergency_direction(emergency_road)
        )

        emergency_active = True

        print()
        print("================================================")
        print(" 🚑 EMERGENCY VEHICLE DETECTED")
        print("================================================")
        print(
            f"Vehicle : {emergency_vehicle_id}"
        )
        print(
            f"Approach: {emergency_road}"
        )
        print(
            f"Priority: {emergency_direction}"
        )
        print("================================================")

        # ====================================================
        # EMERGENCY IS ALREADY ON GREEN
        # ====================================================

        if emergency_direction == current_direction:

            print(
                "  >>> Emergency direction already GREEN"
            )

        # ====================================================
        # CHANGE NS → EW
        # ====================================================

        elif (
            current_direction == "NS"
            and emergency_direction == "EW"
        ):

            print(
                "  >>> NS GREEN -> YELLOW"
            )

            set_signal_phase(1)

            # Wait for yellow
            for _ in range(YELLOW_TIME):

                traci.simulationStep()
                now = traci.simulation.getTime()
                remaining = math.ceil(
                    YELLOW_TIME - (now - phase_start_time)
                )
                send_signal("YELLOW", max(0, remaining))

            # EW GREEN
            print(
                "  >>> EAST/WEST GREEN"
            )

            set_signal_phase(2)

            current_direction = "EW"

            green_start_time = (
                traci.simulation.getTime()
            )

        # ====================================================
        # CHANGE EW → NS
        # ====================================================

        elif (
            current_direction == "EW"
            and emergency_direction == "NS"
        ):

            print(
                "  >>> EW GREEN -> YELLOW"
            )

            set_signal_phase(3)

            # Wait for yellow
            for _ in range(YELLOW_TIME):

                traci.simulationStep()
                now = traci.simulation.getTime()
                remaining = math.ceil(
                    YELLOW_TIME - (now - phase_start_time)
                )
                send_signal("YELLOW", max(0, remaining))

            # NS GREEN
            print(
                "  >>> NORTH/SOUTH GREEN"
            )

            set_signal_phase(0)

            current_direction = "NS"

            green_start_time = (
                traci.simulation.getTime()
            )

        continue

    # ========================================================
    # EMERGENCY MODE
    # ========================================================

    if emergency_active:

        # Keep emergency direction green without restarting the phase every step.
        desired_phase = 0 if emergency_direction == "NS" else 2
        if traci.trafficlight.getPhase(TLS_ID) != desired_phase:
            set_signal_phase(desired_phase)

        # Check whether emergency vehicle cleared
        if not emergency_still_present():

            print()
            print("================================================")
            print(" 🚑 EMERGENCY VEHICLE CLEARED")
            print("================================================")
            print("  >>> Returning to adaptive traffic control")
            print("================================================")
            print()

            emergency_active = False
            emergency_direction = None
            emergency_vehicle_id = None

            current_direction = (
                "NS"
                if traci.trafficlight.getPhase(TLS_ID) == 0
                else "EW"
            )

            green_start_time = current_time

        continue

    # ========================================================
    # NORMAL ADAPTIVE CONTROL
    # ========================================================

    if current_time - last_check < DECISION_INTERVAL:
        continue

    last_check = current_time

    (
        north,
        south,
        east,
        west,
        ns_wait,
        ew_wait,
        ns_queue,
        ew_queue
    ) = get_traffic()

    ns_vehicles = north + south

    ew_vehicles = east + west

    ns_score = calculate_score(
        ns_vehicles,
        ns_queue,
        ns_wait
    )

    ew_score = calculate_score(
        ew_vehicles,
        ew_queue,
        ew_wait
    )

    green_elapsed = (
        current_time - green_start_time
    )

    # Calculate adaptive green duration
    if current_direction == "NS":

        current_green_time = calculate_green_time(
            ns_score
        )

    else:

        current_green_time = calculate_green_time(
            ew_score
        )

    print(
        f"Time {current_time:5.0f}s | "
        f"N:{north:2d} "
        f"S:{south:2d} "
        f"E:{east:2d} "
        f"W:{west:2d} | "
        f"Queue NS:{ns_queue:2d} "
        f"EW:{ew_queue:2d} | "
        f"Score NS:{ns_score:5.1f} "
        f"EW:{ew_score:5.1f} | "
        f"Green:{current_green_time:2d}s"
    )

    # ========================================================
    # NS GREEN
    # ========================================================

    if current_direction == "NS":

        if green_elapsed < MIN_GREEN:
            continue

        if (
            green_elapsed >= current_green_time
            and ew_score > ns_score * SWITCH_THRESHOLD
        ):

            print()
            print(
                "  >>> SWITCH: "
                "NORTH/SOUTH -> EAST/WEST"
            )

            print(
                "  >>> NS GREEN -> YELLOW"
            )

            set_signal_phase(1)

            for _ in range(YELLOW_TIME):

                traci.simulationStep()
                now = traci.simulation.getTime()
                remaining = math.ceil(
                    YELLOW_TIME - (now - phase_start_time)
                )
                send_signal("YELLOW", max(0, remaining))

            set_signal_phase(2)

            current_direction = "EW"

            green_start_time = (
                traci.simulation.getTime()
            )
            current_green_time = calculate_green_time(ew_score)

    # ========================================================
    # EW GREEN
    # ========================================================

    else:

        if green_elapsed < MIN_GREEN:
            continue

        if (
            green_elapsed >= current_green_time
            and ns_score > ew_score * SWITCH_THRESHOLD
        ):

            print()
            print(
                "  >>> SWITCH: "
                "EAST/WEST -> NORTH/SOUTH"
            )

            print(
                "  >>> EW GREEN -> YELLOW"
            )

            set_signal_phase(3)

            for _ in range(YELLOW_TIME):

                traci.simulationStep()
                now = traci.simulation.getTime()
                remaining = math.ceil(
                    YELLOW_TIME - (now - phase_start_time)
                )
                send_signal("YELLOW", max(0, remaining))

            set_signal_phase(0)

            current_direction = "NS"

            green_start_time = (
                traci.simulation.getTime()
            )
            current_green_time = calculate_green_time(ns_score)

    # ========================================================
    # SAVE DATA
    # ========================================================

    csv_writer.writerow([
        current_time,
        north,
        south,
        east,
        west,
        ns_queue,
        ew_queue,
        round(ns_wait, 2),
        round(ew_wait, 2),
        round(ns_score, 2),
        round(ew_score, 2),
        current_direction,
        "YES" if emergency_active else "NO"
    ])

# ============================================================
# FINISH
# ============================================================

csv_file.close()

if esp32 is not None and esp32.is_open:
    try:
        send_signal("OFF", 0)
        time.sleep(0.05)
        esp32.close()
    except Exception:
        pass

traci.close()

print()
print("================================================")
print(" Simulation finished")
print("================================================")
print()
print(
    "Results saved to:"
)
print(
    "../results/smart_controller_v4.csv"
)