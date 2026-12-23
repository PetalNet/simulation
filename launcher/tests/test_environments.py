"""Environments: finding them, choosing one, and what a run takes from it."""

import argparse
import json
from pathlib import Path

import pytest

from mrrsim import cli
from mrrsim.core import config, paths
from mrrsim.runtime import environments
from mrrsim.scene import poseargs


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("MRRSIM_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("MRRSIM_ENVIRONMENTS", raising=False)
    return tmp_path


def make(root: Path, folder_name: str = "meadow", **changes) -> Path:
    folder = root / folder_name
    (folder / "Windows").mkdir(parents=True)
    (folder / "Windows" / "Game.exe").write_bytes(b"")
    doc = {
        "flight_version": 1, "title": "A meadow", "exe": "Windows/Game.exe", "args": ["/Game/Maps/Site?game=X"],
        "home": {"latitude": 38.5, "longitude": -90.25, "altitude": 140.0},
        "spawn": {"north_m": 12.0, "east_m": -3.0, "down_m": -2.0},
        "engine": "5.8", "projectairsim_ref": "0123456789abcdef0123", "conditions_port": 9100,
    }
    doc.update(changes)
    (folder / "flight.json").write_text(json.dumps(doc), encoding="utf-8")
    return folder


def fresh() -> config.Config:
    return config.load(paths.repo_root() / "config" / "mrrsim.toml")


def run_args(**given) -> argparse.Namespace:
    return argparse.Namespace(**{"env": None, "home": None, "scene": None, **given})


def test_only_the_simulators_own_world_without_any_environment(home):
    assert environments.available() == []
    assert environments.selected() == environments.DEFAULT


def test_an_environment_in_the_folder_is_found_and_read(home):
    make(home / "data" / "environments")
    (env,) = environments.available()
    assert (env.name, env.title, env.problems) == ("meadow", "A meadow", ())
    assert env.exe.name == "Game.exe" and env.home == (38.5, -90.25, 140.0) and env.spawn == (12.0, -3.0, -2.0)


def test_an_added_folder_elsewhere_is_found_and_can_be_chosen(home):
    environments.add(make(home / "library"))
    environments.select("meadow")
    assert environments.selected() == "meadow"
    assert environments.get("meadow").folder == (home / "library" / "meadow").resolve()


def test_choosing_an_unknown_environment_is_refused(home):
    with pytest.raises(environments.EnvironmentError_, match="no environment named 'nowhere'"):
        environments.select("nowhere")


def test_a_program_outside_the_environments_folder_is_refused(home):
    make(home / "library", exe="../../elsewhere.exe")
    with pytest.raises(environments.EnvironmentError_, match="outside its own folder"):
        environments.read(home / "library" / "meadow")


def test_a_missing_build_is_a_problem_not_a_crash(home):
    folder = make(home / "data" / "environments")
    (folder / "Windows" / "Game.exe").unlink()
    (env,) = environments.available()
    assert "the build is missing" in env.problems[0]
    with pytest.raises(config.ConfigError, match="the build is missing"):
        cli._apply_environment(fresh(), run_args(env="meadow"), None)


def test_a_run_takes_the_program_home_spawn_and_image_from_the_environment(home, capsys):
    make(home / "data" / "environments")
    cfg, args = fresh(), run_args(env="meadow")
    pose = cli._apply_environment(cfg, args, None)
    assert cfg.unreal.exe.name == "Game.exe"
    assert cfg.unreal.launch_args[0] == "/Game/Maps/Site?game=X"  # the map comes before every switch
    assert args.home == "38.50000000,-90.25000000,140.00000000,0"
    assert pose.position == (12.0, -3.0, -2.0)
    assert cfg.scene.image.endswith(":airsim-0123456789ab")
    assert cfg.scene.world_port == 9100
    assert "mrrsim images build script --env meadow" in capsys.readouterr().out


def test_home_and_position_given_for_the_run_win_over_the_environment(home):
    make(home / "data" / "environments")
    args = run_args(env="meadow", home="1,2")
    given = poseargs.Pose(position=(5.0, 5.0, -1.0))
    assert cli._apply_environment(fresh(), args, given) is given
    assert args.home == "1,2"


def test_the_chosen_environment_is_used_and_default_turns_it_off(home):
    make(home / "data" / "environments")
    environments.select("meadow")
    cfg = fresh()
    cli._apply_environment(cfg, run_args(), None)
    assert cfg.unreal.exe.name == "Game.exe"
    cfg = fresh()
    before = cfg.unreal.exe
    cli._apply_environment(cfg, run_args(env=environments.DEFAULT), None)
    assert cfg.unreal.exe == before


def test_a_chosen_environment_that_has_gone_falls_back_with_a_note(home, capsys):
    folder = make(home / "data" / "environments")
    environments.select("meadow")
    (folder / "flight.json").unlink()
    cfg = fresh()
    before = cfg.unreal.exe
    cli._apply_environment(cfg, run_args(), None)
    assert cfg.unreal.exe == before and "not usable" in capsys.readouterr().out


def test_a_library_entry_with_its_package_in_a_flight_folder_is_found_under_the_entrys_name(home):
    entry = home / "data" / "environments" / "hillside"
    make(entry, "flight")
    (env,) = environments.available()
    assert env.name == "hillside" and env.folder == entry / "flight"
    assert environments.add(entry).name == "hillside"


def test_the_name_in_the_file_wins_over_the_folders(home):
    make(home / "data" / "environments", "some-folder", name="riverbank")
    assert [env.name for env in environments.available()] == ["riverbank"]
    assert environments.get("riverbank").exe.name == "Game.exe"


def test_conditions_are_sent_to_the_world_and_its_answer_comes_back(home):
    import socket
    import threading

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as world:
        world.bind(("127.0.0.1", 0))
        heard = []

        def answer():
            words, sender = world.recvfrom(1024)
            heard.append(words.decode())
            world.sendto(b"ok", sender)

        thread = threading.Thread(target=answer)
        thread.start()
        assert environments.set_conditions(world.getsockname()[1], "rain=0.8 time=7") == "ok"
        thread.join()
    assert heard == ["rain=0.8 time=7"]


def test_a_world_that_is_not_running_says_so(home):
    with pytest.raises(environments.EnvironmentError_, match="did not answer"):
        environments.set_conditions(9, "rain=1", timeout=0.2)


def test_a_port_that_is_not_a_plain_port_number_means_no_live_conditions(home):
    make(home / "data" / "environments", conditions_port="9100")
    assert environments.available()[0].conditions_port == 0
