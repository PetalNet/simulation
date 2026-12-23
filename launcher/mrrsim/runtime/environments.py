"""Environments: Unreal worlds the simulator can fly in besides the one it ships with.

An environment is a folder holding a `flight.json` and the packaged Unreal build it names. envgen
(github.com/PetalNet/envgen) writes such folders: a real place rebuilt from public data, with live weather,
seasons and time of day, and the Project AirSim plugin compiled in.

    <environments>/<name>/
        flight.json          what to start, where on Earth it is, where a vehicle can stand
        Windows/...          the packaged build

Nothing here is downloaded and no environment is bundled: a folder is found because it is in the environments
folder, or because `mrrsim env add FOLDER` pointed at it. Folders hold real coordinates, so they stay out of
this repository.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from ..core import paths

FLIGHT_FILE = "flight.json"
FLIGHT_VERSION = 1
DEFAULT = "default"  # the name of the simulator's own world


class EnvironmentError_(ValueError):
    """An environment cannot be used; the message says which and why."""


@dataclass(frozen=True)
class Environment:
    name: str
    folder: Path
    exe: Path
    title: str = ""
    args: tuple[str, ...] = ()
    # the scene's home point: latitude and longitude in degrees, altitude in meters
    home: tuple[float, float, float] | None = None
    # where vehicle 0 stands, meters north, east and down from the home point (the simulator's NED frame)
    spawn: tuple[float, float, float] | None = None
    engine: str = ""
    # the Project AirSim commit the build was compiled from; the script image must hold the same client
    projectairsim_ref: str = ""
    # the UDP port on this machine where the world takes live conditions (weather, season, time of day); 0: none
    conditions_port: int = 0
    problems: tuple[str, ...] = field(default=(), compare=False)


def folder() -> Path:
    """Where environments live: MRRSIM_ENVIRONMENTS, else <data folder>/environments."""
    override = os.environ.get("MRRSIM_ENVIRONMENTS")
    return Path(override) if override else paths.data_dir() / "environments"


def _state() -> Path:
    return paths.data_dir() / "environment.json"


def _read_state() -> dict:
    try:
        state = json.loads(_state().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def _write_state(state: dict) -> None:
    _state().parent.mkdir(parents=True, exist_ok=True)
    _state().write_text(json.dumps(state, indent=2), encoding="utf-8")


def _numbers(value: object, keys: tuple[str, ...]) -> tuple[float, ...] | None:
    if not isinstance(value, dict):
        return None
    try:
        return tuple(float(value[key]) for key in keys)
    except (KeyError, TypeError, ValueError):
        return None


def _locate(path: Path) -> Path | None:
    """The environment folder at `path`: the folder itself, or its `flight` sub-folder (an envgen library entry
    keeps its flight package there, beside the map it was made from)."""
    for root in (path, path / "flight"):
        if (root / FLIGHT_FILE).is_file():
            return root
    return None


def _name(root: Path) -> str:
    """An environment's name: the one its file gives, else its folder's (its parent's for a `flight` sub-folder)."""
    try:
        name = json.loads((root / FLIGHT_FILE).read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError):
        name = None
    if isinstance(name, str) and name.strip() and not set(name) & set('\\/:*?"<>| '):
        return name.strip()
    return root.parent.name if root.name == "flight" else root.name


def _port(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and 1024 <= value <= 65535 else 0


def set_conditions(port: int, words: str, host: str = "127.0.0.1", timeout: float = 2.0) -> str:
    """Send conditions ("rain=0.8 time=7") to a running world. Returns its answer: "ok", or what it did not
    understand. Raises EnvironmentError_ when nothing answers (no run in progress, or another world)."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
        link.settimeout(timeout)
        try:
            link.sendto(words.encode("utf-8"), (host, port))
            return link.recv(1024).decode("utf-8", "replace")
        except OSError as exc:
            raise EnvironmentError_(f"the world did not answer on {host}:{port} ({exc}); is a run in progress?") from None


def read(root: Path) -> Environment:
    """The environment in `root`. Raises EnvironmentError_ when the folder is not one or its file cannot be read;
    what is wrong but readable (a missing build, no home point) is listed in `problems`."""
    path = root / FLIGHT_FILE
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise EnvironmentError_(f"{root} is not an environment: it has no {FLIGHT_FILE}") from None
    except ValueError as exc:
        raise EnvironmentError_(f"{path} is not valid JSON: {exc}") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("exe"), str):
        raise EnvironmentError_(f"{path} does not name the program to start (\"exe\")")
    problems = []
    if doc.get("flight_version") != FLIGHT_VERSION:
        problems.append(f"written as version {doc.get('flight_version')!r}; this launcher reads version {FLIGHT_VERSION}")
    exe = (root / doc["exe"]).resolve()
    if not exe.is_relative_to(root.resolve()):
        raise EnvironmentError_(f"{path} names a program outside its own folder")
    if not exe.is_file():
        problems.append(f"the build is missing: {exe}")
    home = _numbers(doc.get("home"), ("latitude", "longitude", "altitude"))
    if home is None or not (-90 <= home[0] <= 90 and -180 <= home[1] <= 180):
        problems.append("no usable home point; ArduPilot and the scene keep the configured one")
        home = None
    args = doc.get("args") or []
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise EnvironmentError_(f"{path}: \"args\" must be a list of strings")
    return Environment(
        name=_name(root), folder=root, exe=exe, title=str(doc.get("title") or ""), args=tuple(args), home=home,
        spawn=_numbers(doc.get("spawn"), ("north_m", "east_m", "down_m")), engine=str(doc.get("engine") or ""),
        projectairsim_ref=str(doc.get("projectairsim_ref") or ""), conditions_port=_port(doc.get("conditions_port")),
        problems=tuple(problems),
    )


def _roots() -> dict[str, Path]:
    """Every folder that may be an environment, by name: the environments folder's sub-folders, then the added
    ones (an added folder wins a name clash, since someone chose it on purpose)."""
    roots = {}
    base = folder()
    if base.is_dir():
        for child in sorted(base.iterdir()):
            root = _locate(child)
            if root:
                roots[_name(root)] = root
    for text in _read_state().get("added", []):
        root = _locate(Path(text))
        if root:
            roots[_name(root)] = root
    roots.pop(DEFAULT, None)
    return roots


def available() -> list[Environment]:
    found = []
    for root in _roots().values():
        try:
            found.append(read(root))
        except EnvironmentError_ as exc:
            found.append(Environment(_name(root), root, root / "missing", problems=(str(exc),)))
    return found


def get(name: str) -> Environment:
    roots = _roots()
    if name not in roots:
        known = ", ".join(sorted(roots)) or "none found"
        raise EnvironmentError_(
            f"no environment named {name!r} (have: {known}). Put its folder in {folder()} or run "
            "`mrrsim env add FOLDER`"
        )
    return read(roots[name])


def add(path: Path) -> Environment:
    """Remember an environment that lives somewhere else (a library on another drive)."""
    root = _locate(path.resolve())
    if root is None:
        raise EnvironmentError_(f"{path} is not an environment: it has no {FLIGHT_FILE} (nor a flight folder with one)")
    environment = read(root)
    if environment.name == DEFAULT:
        raise EnvironmentError_(f"a folder named {DEFAULT!r} would hide the simulator's own world; rename it")
    state = _read_state()
    added = [text for text in state.get("added", []) if (_locate(Path(text)) or Path(text)) != environment.folder]
    state["added"] = [*added, str(environment.folder)]
    _write_state(state)
    return environment


def selected() -> str:
    """The environment runs use when none is named: DEFAULT, or one chosen with `mrrsim env use`. A choice whose
    folder has gone falls back to DEFAULT, said once by the caller."""
    return str(_read_state().get("selected") or DEFAULT)


def select(name: str) -> None:
    if name != DEFAULT:
        get(name)
    state = _read_state()
    state["selected"] = name
    _write_state(state)
