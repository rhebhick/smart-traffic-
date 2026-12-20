import traci
import shutil
import os

# ============================================================
# SETTINGS
# ============================================================

TLS_ID = "J1"

MIN_GREEN = 15
MAX_GREEN = 60

DECISION_INTERVAL = 5

# How much waiting time influences the decision
WAIT_WEIGHT = 0.15

# Prevent unnecessary switching
SWITCH_THRESHOLD = 1.20


# ============================================================
# START SUMO
# ============================================================

sumo = shutil.which("sumo")

if sumo is None:
    print("ERROR: SUMO was not found in PATH.")
    exit()

sumo_config = os.path.abspath(
    "../simulation/simulation.sumocfg"
)

traci.start([
    sumo,
    "-c", sumo_config
])

print()
print("==========================================")
print(" SMART TRAFFIC CONTROL - VERSION 2")
print(" Queue + Waiting Time Controller")
print("==========================================")
print("Connected to SUMO")
print()


# ============================================================
# GET TRAFFIC INFORMATION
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

        waiting = traci.vehicle.getAccumulatedWaitingTime(
            vehicle_id
        )

        # -----------------------------
        # NORTH
        # -----------------------------

        if road == "N_J1":

            north += 1
            ns_wait += waiting

            if speed < 0.5:
                ns_queue += 1

        # -----------------------------
        # SOUTH
        # -----------------------------

        elif road == "S_J1":

            south += 1
            ns_wait += waiting

            if speed < 0.5:
                ns_queue += 1

        # -----------------------------
        # EAST
        # -----------------------------

        elif road == "E_J1":

            east += 1
            ew_wait += waiting

            if speed < 0.5:
                ew_queue += 1

        # -----------------------------
        # WEST
        # -----------------------------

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
# CALCULATE SMART SCORE
# ============================================================

def calculate_score(vehicles, queue, waiting):

    score = (
        vehicles
        + (queue * 2)
        + (waiting * WAIT_WEIGHT)
    )

    return score


# ============================================================
# CALCULATE GREEN TIME
# ============================================================

def calculate_green_time(score):

    green = MIN_GREEN + int(score * 1.5)

    green = max(
        MIN_GREEN,
        min(MAX_GREEN, green)
    )

    return green


# ============================================================
# MAIN CONTROLLER
# ============================================================

current_direction = "NS"

green_start_time = 0

last_check = -1


while traci.simulation.getMinExpectedNumber() > 0:

    traci.simulationStep()

    current_time = traci.simulation.getTime()

    # --------------------------------------------------------
    # Check every 5 seconds
    # --------------------------------------------------------

    if current_time - last_check < DECISION_INTERVAL:
        continue

    last_check = current_time

    # ========================================================
    # GET DATA
    # ========================================================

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

    # ========================================================
    # SMART SCORES
    # ========================================================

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

    green_elapsed = current_time - green_start_time

    # ========================================================
    # DISPLAY
    # ========================================================

    print(
        f"Time {current_time:5.0f}s | "
        f"N:{north:2d} "
        f"S:{south:2d} "
        f"E:{east:2d} "
        f"W:{west:2d} | "
        f"Queue NS:{ns_queue:2d} "
        f"EW:{ew_queue:2d} | "
        f"Score NS:{ns_score:5.1f} "
        f"EW:{ew_score:5.1f}"
    )

    # ========================================================
    # DECISION
    # ========================================================

    if current_direction == "NS":

        # Minimum green time
        if green_elapsed < MIN_GREEN:
            continue

        # EW has significantly higher score
        if ew_score > ns_score * SWITCH_THRESHOLD:

            print(
                "  >>> SWITCH: "
                "NORTH/SOUTH -> EAST/WEST"
            )

            print(
                "  >>> NS GREEN -> YELLOW"
            )

            # Phase 1 = NS yellow
            traci.trafficlight.setPhase(
                TLS_ID,
                1
            )

            current_direction = "EW"

            green_start_time = current_time + 3

    else:

        # Minimum green time
        if green_elapsed < MIN_GREEN:
            continue

        # NS has significantly higher score
        if ns_score > ew_score * SWITCH_THRESHOLD:

            print(
                "  >>> SWITCH: "
                "EAST/WEST -> NORTH/SOUTH"
            )

            print(
                "  >>> EW GREEN -> YELLOW"
            )

            # Phase 3 = EW yellow
            traci.trafficlight.setPhase(
                TLS_ID,
                3
            )

            current_direction = "NS"

            green_start_time = current_time + 3


# ============================================================
# FINISH
# ============================================================

traci.close()

print()
print("==========================================")
print(" Simulation finished")
print("==========================================")