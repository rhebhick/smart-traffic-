import traci
import shutil
import os
import csv
import json
import urllib.request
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
# SEND TRAFFIC STATE TO WEBSITE
# ============================================================

WEBSITE_URL = "http://127.0.0.1:5000/update"


def send_to_website(direction, state, remaining, emergency=False):

    data = {
        "direction": direction,
        "state": state,
        "remaining": max(0, round(remaining, 1)),
        "emergency": emergency
    }

    try:

        json_data = json.dumps(data).encode("utf-8")

        request = urllib.request.Request(
            WEBSITE_URL,
            data=json_data,
            headers={
                "Content-Type": "application/json"
            },
            method="POST"
        )

        urllib.request.urlopen(
            request,
            timeout=0.5
        ).close()

    except Exception:
        # Website may not be running.
        # Do not stop the SUMO controller.
        pass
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

# ============================================================
# MAIN LOOP
# ============================================================

while traci.simulation.getMinExpectedNumber() > 0:

    traci.simulationStep()

    current_time = traci.simulation.getTime()
    # Send current signal state to website
    green_elapsed = current_time - green_start_time

    remaining = current_green_time - green_elapsed

    send_to_website(
        current_direction,
        "GREEN",
        remaining,
        emergency_active
    )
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

            traci.trafficlight.setPhase(
                TLS_ID,
                1
            )

            # Wait for yellow
            for _ in range(YELLOW_TIME):

                traci.simulationStep()

            # EW GREEN
            print(
                "  >>> EAST/WEST GREEN"
            )

            traci.trafficlight.setPhase(
                TLS_ID,
                2
            )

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

            traci.trafficlight.setPhase(
                TLS_ID,
                3
            )

            # Wait for yellow
            for _ in range(YELLOW_TIME):

                traci.simulationStep()

            # NS GREEN
            print(
                "  >>> NORTH/SOUTH GREEN"
            )

            traci.trafficlight.setPhase(
                TLS_ID,
                0
            )

            current_direction = "NS"

            green_start_time = (
                traci.simulation.getTime()
            )

        continue

    # ========================================================
    # EMERGENCY MODE
    # ========================================================

    if emergency_active:

        # Keep emergency direction green
        if emergency_direction == "NS":

            traci.trafficlight.setPhase(
                TLS_ID,
                0
            )

        elif emergency_direction == "EW":

            traci.trafficlight.setPhase(
                TLS_ID,
                2
            )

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

            traci.trafficlight.setPhase(
                TLS_ID,
                1
            )

            for _ in range(YELLOW_TIME):

                traci.simulationStep()

            traci.trafficlight.setPhase(
                TLS_ID,
                2
            )

            current_direction = "EW"

            green_start_time = (
                traci.simulation.getTime()
            )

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

            traci.trafficlight.setPhase(
                TLS_ID,
                3
            )

            for _ in range(YELLOW_TIME):

                traci.simulationStep()

            traci.trafficlight.setPhase(
                TLS_ID,
                0
            )

            current_direction = "NS"

            green_start_time = (
                traci.simulation.getTime()
            )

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