"""Async protocol client tests using a local fake HAL server."""

import asyncio
import unittest

from halca1006.hal import HALProtocol


class HALProtocolAsyncTests(unittest.IsolatedAsyncioTestCase):
    """Exercise the stream client against a local test server."""

    async def asyncSetUp(self):
        self.commands = []
        self.drop_power_response = False
        self.hold_power_response = False
        self.use_alternate_responses = False
        self.apply_power_command = True
        self.zone_state = {
            "power": "0",
            "source": "01",
            "volume": "08",
            "mute": "0",
        }
        self.power_command_received = asyncio.Event()
        self.release_power_response = asyncio.Event()

        async def handle_client(reader, writer):
            try:
                while command := await reader.readuntil(b"\r"):
                    self.commands.append(command)
                    if command == b"VE\r":
                        writer.write(b"AM6 VERSION 1.0\n\r")
                    elif command.startswith(b"PW "):
                        self.power_command_received.set()
                        if self.hold_power_response:
                            await self.release_power_response.wait()
                        if self.drop_power_response:
                            writer.close()
                            await writer.wait_closed()
                            return
                        requested = command.split()[2].decode()
                        if self.apply_power_command:
                            self.zone_state["power"] = requested
                        writer.write(
                            b"\n\r\n\rAM6-06>"
                            if self.use_alternate_responses
                            else b"PWR STATE SEND-PLEASE WAIT\n\r"
                            b"POWER STATE SEND COMPLETE"
                        )
                    elif command.startswith(b"VA "):
                        self.zone_state["volume"] = command.split()[2].decode()
                        writer.write(
                            b"\n\r\n\rAM6-06>SE 03 1 01 16 0\n\r"
                            if self.use_alternate_responses
                            else b"VOLUME SEND - PLEASE WAIT\n\r"
                            b"VOLUME SEND COMPLETE"
                        )
                    elif command.startswith(b"SS "):
                        self.zone_state["source"] = command.split()[2].decode()
                        writer.write(
                            b"\n\r\n\rAM6-06>SE 03 1 01 16 0\n\r"
                            if self.use_alternate_responses
                            else b"SOURCE SEND - PLEASE WAIT\n\r"
                            b"SOURCE SEND COMPLETE"
                        )
                    elif command.startswith(b"MU "):
                        self.zone_state["mute"] = command.split()[2].decode()
                        writer.write(
                            b"MUTE SENDING - PLEASE WAIT\n\r\n\r\n\r"
                            b"AM6-06>SE 03 1 01 13 1\n\r"
                            if self.use_alternate_responses
                            else b"MUTE SENDING - PLEASE WAIT\n\r"
                            b"MUTE SEND COMPLETE"
                        )
                    elif command.startswith(b"SR "):
                        state = self.zone_state
                        writer.write(
                            b"Status Source Volume Video Mute  !!!!!RA Status!!!!!   \n\r"
                            + (
                                f"{int(state['power']):02d} "
                                f"{int(state['source']):02d} "
                                f"{int(state['volume']):02d} 00 "
                                f"{int(state['mute']):02d}"
                            ).encode()
                        )
                    await writer.drain()
            except (asyncio.IncompleteReadError, ConnectionError):
                pass
            finally:
                if not writer.is_closing():
                    writer.close()
                    await writer.wait_closed()

        self.server = await asyncio.start_server(handle_client, "127.0.0.1", 0)
        port = self.server.sockets[0].getsockname()[1]
        self.hal = HALProtocol("127.0.0.1", port, keepalive=0)
        self.hal._select_interval = 0.02  # pylint: disable=protected-access

    async def asyncTearDown(self):
        """Close the client and fake server after each test."""
        self.release_power_response.set()
        await self.hal.disconnect()
        self.server.close()
        await self.server.wait_closed()

    async def test_connect_and_commands_are_async_and_serialized(self):
        """Connect and serialize concurrent commands over one stream."""
        self.assertTrue(await self.hal.connect())
        self.assertEqual(self.hal.get_version(), "1.0")

        results = await asyncio.gather(
            self.hal.set_power("1", "1"),
            self.hal.set_volume("2", "50"),
            self.hal.set_source("3", "2"),
            self.hal.set_mute("4", "1"),
        )

        self.assertEqual(results, [True, True, True, True])
        self.assertEqual(
            self.commands,
            [
                b"E0\r",
                b"VE\r",
                b"PW 1 1\r",
                b"VA 2 16\r",
                b"SS 3 02\r",
                b"MU 4 1\r",
            ],
        )
        self.assertEqual(self.hal.get_power("1"), "1")
        self.assertEqual(self.hal.get_volume("2"), "50")
        self.assertEqual(self.hal.get_source("3"), "02")
        self.assertEqual(self.hal.get_mute("4"), "1")

    async def test_async_context_manager_closes_connection(self):
        """The async context manager owns the connection lifetime."""
        async with self.hal as client:
            self.assertIs(client, self.hal)
            self.assertTrue(client.is_connected())

        self.assertFalse(self.hal.is_connected())

    async def test_alternate_command_responses_require_matching_zone_state(self):
        """Accept unfamiliar replies only when a status query confirms the change."""
        self.assertTrue(await self.hal.connect())
        self.use_alternate_responses = True

        results = await asyncio.gather(
            self.hal.set_power("1", "1"),
            self.hal.set_source("1", "3"),
            self.hal.set_volume("1", "50"),
            self.hal.set_mute("1", "1"),
        )

        self.assertEqual(results, [True, True, True, True])
        self.assertEqual(self.hal.get_power("1"), "01")
        self.assertEqual(self.hal.get_source("1"), "03")
        self.assertEqual(self.hal._volume[1], "16")  # pylint: disable=protected-access
        self.assertEqual(self.hal.get_mute("1"), "01")
        self.assertEqual(
            self.commands.count(b"SR 1\r"),
            4,
        )

    async def test_prompt_without_requested_state_is_not_success(self):
        """A prompt with no corresponding state change remains a failed command."""
        self.assertTrue(await self.hal.connect())
        self.use_alternate_responses = True
        self.apply_power_command = False

        self.assertFalse(await self.hal.set_power("1", "1"))
        self.assertEqual(self.hal.get_power("1"), "00")
        self.assertIn(b"SR 1\r", self.commands)

    async def test_connection_errors_are_raised_and_connection_is_cleared(self):
        """Propagate peer disconnects and clear the client connection state."""
        self.assertTrue(await self.hal.connect())
        self.drop_power_response = True

        with self.assertRaises(ConnectionError):
            await self.hal.set_power("1", "1")

        self.assertFalse(self.hal.is_connected())

    async def test_cancellation_closes_connection_to_avoid_stale_responses(self):
        """Cancel an in-flight command without leaving the stream reusable."""
        self.assertTrue(await self.hal.connect())
        self.hold_power_response = True
        command = asyncio.create_task(self.hal.set_power("1", "1"))
        await asyncio.wait_for(self.power_command_received.wait(), timeout=1)

        command.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await command

        self.assertFalse(self.hal.is_connected())


if __name__ == "__main__":
    unittest.main()
