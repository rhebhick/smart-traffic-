import traci
import shutil
import os

sumo = shutil.which("sumo")

sumo_config = os.path.abspath(
    "../simulation/simulation.sumocfg"
)

traci.start([
    sumo,
    "-c", sumo_config
])

print("\nTraffic Light IDs:")
print(traci.trafficlight.getIDList())

tls_id = "J1"

print("\nTraffic Light:", tls_id)

print("\nCurrent phase:")
print(traci.trafficlight.getPhase(tls_id))

print("\nAll signal programs:")

programs = traci.trafficlight.getAllProgramLogics(tls_id)

for program in programs:

    print("\nProgram ID:", program.programID)

    for i, phase in enumerate(program.phases):

        print(
            f"Phase {i}: "
            f"duration={phase.duration}s "
            f"state={phase.state}"
        )

traci.close()