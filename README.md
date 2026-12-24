# MRRSimulator

```text
Windows (native)                          WSL2 distro, rootless podman, --network host
  mrrsim launcher  ──── starts ───▶ Unreal (Simulation-Win64-Shipping.exe)
        │                                      ▲ UDP 9002/9003 + 10i
        └── wsl.exe -d mrr --exec podman ──▶ mrrsim-scene     loads the scene, stays connected
                                             mrrsim-sitl-0..N arducopter, one per vehicle
                                             mrrsim-script    Python 3.12 + DroneKit -> tcp:127.0.0.1:5762+10i
```

Windows and WSL share `127.0.0.1` through `.wslconfig`'s `networkingMode=mirrored` option

## Layout

| Folder | Contents |
|---|---|
| [launcher/](launcher) | launcher UI and runtime |
| [containers/](containers) | `sitl/` (pinned ArduPilot Copter ref) and `script/` (Python 3.12 + DroneKit, pymavlink from MRR package index) |
| [config/](config) | launcher settings |
| [scripts/](scripts) | script examples |
| [sim_config/](sim_config) | Project AirSim scene + robot `.jsonc` |
| `Windows/` | the packaged Unreal build |
| `mrrsim.cmd` | runs the launcher straight from this folder |

## First run

0. WSL 2 must already be set up (Windows 11 22H2 or newer, WSL 2.0 or newer, virtualization on).
   The installer (`MRRSimulationLauncher.iss`) only checks this and stops with instructions if it is not;
   it never enables WSL itself.
1. `.\mrrsim.cmd doctor` to see what is missing.
2. Copy the scene and robot `.jsonc` files into [sim_config/](sim_config) and set `[scene] scene`
   in [config/mrrsim.toml](config/mrrsim.toml). See [sim_config/README.md](sim_config/README.md).
3. `.\mrrsim.cmd images build all` (downloads base images and clones ArduPilot and Project AirSim).
4. `.\mrrsim.cmd up` runs `scripts/takeoff_land.py`. Use `up --dry-run` first to read the commands.

## Flying somewhere else: environments

The simulator ships with one world. An **environment** is another one: a folder with its own packaged Unreal build
and a `flight.json` saying what to start, where on Earth it is, and where a vehicle can stand.
[envgen](https://github.com/PetalNet/envgen) makes them: it rebuilds a real place from public data (terrain,
buildings, trees, roads) with weather, seasons and time of day that change while you fly, and
`envgen flight NAME` packages it with Project AirSim for this launcher.

```bat
mrrsim.cmd env                          rem what there is; * marks the one runs use
mrrsim.cmd env add D:\maps\meadow       rem an environment kept somewhere else
mrrsim.cmd env use meadow               rem every run from now on flies there
mrrsim.cmd images build script --env meadow   rem once per environment build (see below)
mrrsim.cmd up                           rem the same scripts, the same vehicle, another place
mrrsim.cmd run mission.py --env default rem one run back in the simulator's own world
```

What a run takes from the environment, and what still wins over it:

| From the environment | Overridden by |
|---|---|
| the Unreal build to start (instead of `[unreal] exe`) | `--env default` |
| the home point, for the scene and for ArduPilot | `--home` |
| where vehicle 0 stands (open, level ground near the middle) | `--position`, `--vehicle-pose` |

Vehicles, sensors, designs, cameras and scripts are unchanged: an environment only swaps the world.

Good to know:

- **Where they are looked for:** `%LOCALAPPDATA%\MRRSimulator\environments` (or `MRRSIM_ENVIRONMENTS`), plus every
  folder given to `env add`. Nothing is downloaded, and none is bundled with the installer.
  A folder that keeps its package in a `flight` sub-folder counts too, so an envgen library can be the
  environments folder as it is: `set MRRSIM_ENVIRONMENTS=D:\envgen\library`.
- **Engine version:** envgen environments are built on Unreal 5.8 with the Project AirSim commit named in their
  `flight.json`; the simulator's own world stays on its Unreal 5.2 build. The Python client must match the build
  it talks to, so an environment gets its own script image, tagged with that commit.
  `mrrsim images build script --env NAME` builds it once; the stock images stay as they are, and `mrrsim doctor`
  reports the image as missing until then.
- **Keep them out of this repository:** an environment holds real coordinates and tens of gigabytes of content.
- **Graphics card:** these worlds use Nanite and Lumen and need a DirectX 12 card; 8 GB of video memory is a
  sensible minimum.

Checked in an envgen map on one computer (Unreal 5.8, RTX 3080): one and two ArduPilot quadrotors take off, hover and land
(`takeoff_land.py`, `takeoff_land_all.py`); further vehicles stand 5 m apart from the environment's start spot. Not yet
checked there: camera and sensor streams, and frame rate with them on.

### Weather, seasons and time of day, while flying

An envgen environment changes its conditions live. From a script:

```python
from mrrsim_world import World

world = World()                       # World.available() is False in the simulator's own world
world.set(time=18.5, cloud=0.7)       # early evening under broken cloud
world.set(rain=0.8, wind=9, winddir=270)
world.set(day=20, snow=0.6, snowfall=0.5)
```

From a terminal, during a run: `mrrsim.cmd weather rain=0.8 time=7`.
[scripts/weather_tour.py](scripts/weather_tour.py) hovers through a day of weather.

| Word | Meaning |
|---|---|
| `time` | solar time in hours, 0 to 24 |
| `day` | day of the year, 1 to 365: trees leaf out, turn and go bare, and grass browns, with the date |
| `cloud`, `fog` | 0 to 1 |
| `rain` | 0 to 1: falling rain, wet surfaces, puddles |
| `snow`, `snowfall` | snow lying, and snow in the air, 0 to 1 |
| `wind`, `winddir` | metres per second, and degrees from north it blows from |

The wind moves the trees and the grass; it does not push the vehicle (use Project AirSim's wind for that). The
script image must be rebuilt once to have `mrrsim_world` (`mrrsim images build script`).

`flight.json`, for anyone packaging a world by hand:

```json
{
  "flight_version": 1,
  "title": "shown in mrrsim env",
  "exe": "Windows/Project/Binaries/Win64/Project.exe",
  "args": ["/Game/Maps/Site?game=/Script/ProjectAirSim.ProjectAirSimGameMode"],
  "home": {"latitude": 0.0, "longitude": 0.0, "altitude": 0.0},
  "spawn": {"north_m": 0.0, "east_m": 0.0, "down_m": -2.0},
  "conditions_port": 8998,
  "engine": "5.8",
  "projectairsim_ref": "full commit of github.com/iamaisim/ProjectAirSim the build was compiled from"
}
```

`exe` must stay inside the folder. `args` are passed to it; one that is not a switch (a map to open) goes first.
`spawn` is in the simulator's NED frame, so a negative `down_m` is above the ground. `conditions_port` (optional)
is a UDP port on this machine where the world takes words like `rain=0.8` and answers `ok`.

## Building the installer

Run from the repository root:

```bat
tools\build_installer.cmd
```

Builds everything: the script images, the Linux payload, the launcher and the installer. Use it when anything under `containers\` changed.

```bat
tools\build_installer.cmd quick
```

Rebuilds only the launcher and the installer, and reuses the existing Linux payload.

Either way, the result is `Output\MRRSimulator-Setup-<version>.exe`.

### What a full build does

1. **`mrrsim images build script`** rebuilds the script images in your `mrr` WSL distro (cached layers keep it quick). The payload is made from these images, so this step comes first.
2. **`python tools/build_distro.py`** makes `payload/mrr-rootfs.tar.gz`. The archive is a clean Ubuntu 24.04 WSL distro with rootless podman, a `mrr` user, and the three simulator images already loaded.
   - On the first run it downloads the official Ubuntu image and checks it against a pinned checksum.
   - It copies the images out of your `mrr` with `podman save` and tests the result. It only reads your `mrr` and never changes it.
   - It writes a version stamp to `payload/distro_version.iss`. The stamp changes whenever the images or the provisioning change.
3. **`launcher\build.cmd`** builds `MRRSimulator.exe` and `MRRSimulatorGUI.exe`.
4. **Inno Setup** compiles `MRRSimulationLauncher.iss` into the setup program.

### What the installer does

- **WSL distro:** at the end of an install, setup imports the payload as the WSL distro `mrr` for the account running setup.
  - An `mrr` that setup did not create is never replaced.
  - One that setup created is replaced when its version stamp differs from the installer's. Setup asks first; a silent install replaces it without asking.
  - Your scripts and projects are not stored in the distro.

### Testing an install without touching your `mrr`

```bat
MRRSimulator-Setup-<version>.exe /DISTRO=mrr-test
```

Then set the distro to `mrr-test` in the installed `config\mrrsim.toml` too.

## Receiving a camera's pictures in your script

A camera in the simulator can send its pictures to the Python script that is running, as UDP packets to a port you
choose. Switch it on in the Vehicle window (View > Vehicle; the setting is saved with the design):

1. Select the camera, open **Stream pictures to the script (UDP)** and set **Stream the pictures** to true. Pick the
   **Port** (default 5600), how many **Pictures per second** at most, the **Picture format** (JPEG, or lossless PNG)
   and, to keep them small, **Shrink wider than** (a width in pixels). **Which capture** chooses the image type;
   that capture must have **Send images to scripts** on (the provided `DownCamera` has it on for the color image);
   the Problems list says so if it is not.
2. Use the design when running (`mrrsim run script.py --design NAME`). The launcher prints which port each camera
   sends to.
3. In the script:

   ```python
   from mrrsim_camera import CameraReceiver

   with CameraReceiver(5600) as camera:       # the port from the camera; CameraReceiver() uses the first camera's
       frame = camera.get(timeout=5)          # the newest picture you have not seen yet (None if none came)
       image = frame.image()                  # NumPy array (BGR, like OpenCV); frame.data holds the JPEG/PNG bytes
       print(frame.vehicle, frame.camera, frame.width, frame.height)
   ```

   `camera.latest()` returns the newest picture without waiting, `for frame in camera.frames(timeout=5):` loops
   over them as they come, and `python -m mrrsim_camera --port 5600` shows what a camera sends without a script.
   [scripts/camera_receiver.py](scripts/camera_receiver.py) is a complete example. Environment variables
   `SIM_CAMERA_PORT` (first camera's port) and `SIM_CAMERA_STREAMS` (all of them, as JSON) are set for the script.

Good to know:

- Several cameras and all the vehicles of a run can send to one port: each picture says which vehicle (counted from
  0, like `SIM_CONNECT_<n>`) and which camera it came from. Use different ports to give each camera its own receiver.
- Pictures are dropped rather than queued: a picture that lost a packet is discarded, and a script slower than
  the camera skips to the newest picture (`camera.dropped` counts them). Lower the rate or the size if you need
  every picture.
- The packets are small (1400 bytes) on purpose: WSL's mirrored networking silently loses larger UDP packets between
  programs on the computer. A 640x480 JPEG is about 6-40 packets; a large PNG is hundreds, so prefer JPEG.
- Only one program at a time can receive the simulator's pictures and sensor data, so the launcher's scene loader (which
  holds that connection) does the receiving and relays the pictures; a script that subscribes to the camera itself
  with the Project AirSim client would find nothing. The packet format is in `containers/script/mrrsim_camera.py` for
  receivers written in another language.
- Depth captures are sent as gray pictures (black = 0 m, white = **Depth: white at** meters or more).

## Port scheme (vehicle `i`, from 0)

| | |
|---|---|
| MAVLink SYSID | `i + 1` |
| Physics UDP | `9003 + 10i` (SITL receives sensors), `9002 + 10i` (sim receives motor output) |
| SERIAL0 | `udpclient` to `127.0.0.1:14550` for a GCS (QGC / Mission Planner), all vehicles |
| SERIAL1 | `tcp:127.0.0.1:5762 + 10i`: DroneKit and scripts |
| SERIAL2 | `tcp:127.0.0.1:5763 + 10i`: launcher health monitor |
