"""Fly a short hover through a day of weather: needs an envgen environment (mrrsim env use NAME).

Takes off to 15 m, then changes the world every few seconds: evening light, rain, fog at dawn, autumn, snow.
In the simulator's own world, which has no live conditions, it says so and only hovers.
"""
import os
import sys
import time

from dronekit import VehicleMode, connect
from mrrsim_world import World, WorldError

TARGET_ALT_M = 15
HOLD_S = 8
STAGES = [
    ("a clear summer noon", dict(time=12, day=172, cloud=0.1, fog=0, rain=0, snow=0, snowfall=0, wind=2)),
    ("evening light under broken cloud", dict(time=19, cloud=0.6)),
    ("heavy rain from the west", dict(time=15, cloud=1, rain=0.9, wind=10, winddir=270)),
    ("fog at dawn", dict(time=6.5, cloud=0.4, rain=0, fog=0.7, wind=1)),
    ("an autumn afternoon", dict(time=15, day=295, cloud=0.3, fog=0)),
    ("snow falling in January", dict(time=13, day=20, cloud=0.9, snow=0.6, snowfall=0.7, wind=4)),
    ("back to a clear summer noon", dict(time=12, day=172, cloud=0.1, snow=0, snowfall=0, wind=2)),
]


def wait_for(predicate, what, timeout_s, poll_s=1.0):
    deadline = time.monotonic() + timeout_s
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError(f"timed out waiting for {what}")
        time.sleep(poll_s)


def main() -> int:
    world = World() if World.available() else None
    if world is None:
        print("this world has no live conditions; hovering without changing anything", flush=True)
    vehicle = connect(os.environ.get("SIM_CONNECT", "tcp:127.0.0.1:5762"), wait_ready=True, timeout=180,
                      heartbeat_timeout=180)
    try:
        wait_for(lambda: vehicle.is_armable, "vehicle to become armable", 120)
        vehicle.mode = VehicleMode("GUIDED")
        wait_for(lambda: vehicle.mode.name == "GUIDED", "GUIDED mode", 15)
        vehicle.armed = True
        wait_for(lambda: vehicle.armed, "arming", 30)
        print(f"taking off to {TARGET_ALT_M} m", flush=True)
        vehicle.simple_takeoff(TARGET_ALT_M)
        wait_for(lambda: vehicle.location.global_relative_frame.alt >= TARGET_ALT_M * 0.95, "target altitude", 90)
        for name, conditions in STAGES:
            if world is not None:
                try:
                    world.set(**conditions)
                    print(name, flush=True)
                except WorldError as exc:
                    print(f"could not set {name}: {exc}", flush=True)
            time.sleep(HOLD_S)
            if world is not None:
                try:  # a picture of each, beside the environment: .../Saved/Screenshots/EnvGen/tour-N.png
                    world.picture(f"tour-{STAGES.index((name, conditions)) + 1}")
                except WorldError:
                    pass
        print("landing", flush=True)
        vehicle.mode = VehicleMode("LAND")
        wait_for(lambda: not vehicle.armed, "disarm after landing", 120)
        print("landed and disarmed", flush=True)
        return 0
    except KeyboardInterrupt:
        print("interrupted; switching to LAND", flush=True)
        return 130
    finally:
        if vehicle.armed:
            vehicle.mode = VehicleMode("LAND")
            try:
                wait_for(lambda: not vehicle.armed, "disarm", 60)
            except (TimeoutError, KeyboardInterrupt):
                pass
        vehicle.close()


if __name__ == "__main__":
    sys.exit(main())
