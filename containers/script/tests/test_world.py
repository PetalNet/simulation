"""mrrsim_world: what a script sends to change the world, and what it is told when it cannot."""
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mrrsim_world  # noqa: E402


class WorldTest(unittest.TestCase):
    def serve(self, reply: bytes):
        world = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        world.bind(("127.0.0.1", 0))
        self.addCleanup(world.close)
        heard = []

        def answer():
            words, sender = world.recvfrom(1024)
            heard.append(words.decode())
            world.sendto(reply, sender)

        thread = threading.Thread(target=answer, daemon=True)
        thread.start()
        return world.getsockname()[1], heard, thread

    def test_conditions_go_out_as_words_and_ok_is_silent(self):
        port, heard, thread = self.serve(b"ok")
        mrrsim_world.World(port, "127.0.0.1").set(rain=0.8, time=7)
        thread.join(2)
        self.assertEqual(heard, ["rain=0.8 time=7"])

    def test_the_port_comes_from_the_launcher(self):
        port, heard, thread = self.serve(b"ok")
        with mock.patch.dict("os.environ", {"SIM_WORLD_PORT": str(port), "PROJECTAIRSIM_HOST": "127.0.0.1"}):
            self.assertTrue(mrrsim_world.World.available())
            mrrsim_world.World().set(fog=1)
        thread.join(2)
        self.assertEqual(heard, ["fog=1"])

    def test_a_world_without_live_conditions_says_how_to_get_one(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertFalse(mrrsim_world.World.available())
            with self.assertRaisesRegex(mrrsim_world.WorldError, "envgen environment"):
                mrrsim_world.World()

    def test_an_unknown_name_is_refused_before_anything_is_sent(self):
        with self.assertRaisesRegex(mrrsim_world.WorldError, "unknown condition.*hail"):
            mrrsim_world.World(9, "127.0.0.1").set(hail=1)

    def test_what_the_world_did_not_understand_is_an_error(self):
        port, _, _ = self.serve(b"unknown: rain")
        with self.assertRaisesRegex(mrrsim_world.WorldError, "unknown: rain"):
            mrrsim_world.World(port, "127.0.0.1").set(rain=2)

    def test_a_picture_is_asked_for_by_name_and_odd_names_are_refused(self):
        port, heard, thread = self.serve(b"ok")
        mrrsim_world.World(port, "127.0.0.1").picture("first-snow_2")
        thread.join(2)
        self.assertEqual(heard, ["shot=first-snow_2"])
        with self.assertRaisesRegex(mrrsim_world.WorldError, "letters, digits"):
            mrrsim_world.World(port, "127.0.0.1").picture("../elsewhere")

    def test_a_simulator_that_does_not_answer_is_an_error(self):
        with self.assertRaisesRegex(mrrsim_world.WorldError, "did not answer"):
            mrrsim_world.World(9, "127.0.0.1", timeout=0.2).set(rain=1)


if __name__ == "__main__":
    unittest.main()
