"""Change the weather, the season and the time of day of the world you are flying in, while you fly.

    from mrrsim_world import World

    world = World()
    world.set(time=18.5, cloud=0.7)        # early evening under broken cloud
    world.set(rain=0.8, wind=9, winddir=270)
    world.set(day=20, snow=0.6, snowfall=0.5)
    world.picture("first-snow")            # saves the simulator's view as first-snow.png (see picture())

Only a world that takes live conditions has this: an envgen environment (see "Flying somewhere else" in the README).
`World.available()` says whether this run has one; in the simulator's own world `World()` raises WorldError, so a
script that should fly anywhere checks first.

What can be set (anything left out keeps its value):

    time       solar time in hours, 0 to 24 (12 is the sun's highest point)
    day        day of the year, 1 to 365: trees leaf out, turn and go bare, and grass browns, with the date
    cloud      cloud cover, 0 clear to 1 overcast
    fog        0 none to 1 thick
    rain       0 none to 1 heavy: falling rain, wet surfaces, puddles
    snow       snow lying on the ground, 0 none to 1 deep
    snowfall   snow in the air, 0 none to 1 heavy
    wind       wind speed in metres per second (how the trees and grass move; it does not push the vehicle)
    winddir    where the wind comes from, in degrees from north

The change shows within a quarter of a second. Run `python -m mrrsim_world rain=0.8 time=7` to set them by hand.
"""
from __future__ import annotations

import os
import socket
import sys

KEYS = ("time", "day", "cloud", "fog", "rain", "snow", "snowfall", "wind", "winddir")


class WorldError(RuntimeError):
    """The world cannot be changed: this run has no live conditions, or the simulator did not answer."""


class World:
    def __init__(self, port: int | None = None, host: str | None = None, timeout: float = 2.0) -> None:
        """`port` and `host` default to what the launcher gives the script (SIM_WORLD_PORT, PROJECTAIRSIM_HOST)."""
        port = port if port is not None else int(os.environ.get("SIM_WORLD_PORT") or 0)
        if not port:
            raise WorldError(
                "this world has no live conditions: fly in an envgen environment (mrrsim env) to change the weather")
        self.address = (host or os.environ.get("PROJECTAIRSIM_HOST") or "127.0.0.1", port)
        self.timeout = timeout

    @staticmethod
    def available() -> bool:
        """Does this run's world take live conditions?"""
        return bool(int(os.environ.get("SIM_WORLD_PORT") or 0))

    def set(self, **values: float) -> None:
        """Set some conditions, for example set(rain=0.8, time=7). Raises WorldError for a name the world does not
        know, a value that is not a number, or a simulator that does not answer."""
        unknown = sorted(set(values) - set(KEYS))
        if unknown:
            raise WorldError(f"unknown condition(s): {', '.join(unknown)}; there are {', '.join(KEYS)}")
        try:
            words = " ".join(f"{key}={float(value):g}" for key, value in values.items())
        except (TypeError, ValueError):
            raise WorldError("every condition is a number, for example rain=0.8") from None
        if not words:
            return
        self._send(words)

    def picture(self, name: str) -> None:
        """Save what the simulator's window shows as NAME.png, in the environment's own folder on the computer
        that runs it (Windows/<project>/Saved/Screenshots/EnvGen). Letters, digits, - and _ only."""
        if not name or not all(letter.isalnum() or letter in "-_" for letter in name):
            raise WorldError("a picture's name is letters, digits, - and _")
        self._send(f"shot={name}")

    def _send(self, words: str) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
            link.settimeout(self.timeout)
            try:
                link.sendto(words.encode("ascii"), self.address)
                reply = link.recv(1024).decode("utf-8", "replace")
            except OSError as exc:  # a timeout, or nothing listening
                raise WorldError(f"the simulator did not answer on {self.address[0]}:{self.address[1]} ({exc})") from None
        if reply != "ok":
            raise WorldError(f"the world answered: {reply}")


def main(argv: list[str] | None = None) -> int:
    words = sys.argv[1:] if argv is None else argv
    try:
        values = {key: float(value) for key, value in (word.split("=", 1) for word in words)}
        World().set(**values)
    except ValueError:
        print("usage: python -m mrrsim_world rain=0.8 time=7 ...  (" + ", ".join(KEYS) + ")", file=sys.stderr)
        return 2
    except WorldError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
