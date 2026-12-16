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
                        writer.write(
                            b"PWR STATE SEND-PLEASE WAIT\n\r"
                            b"POWER STATE SEND COMPLETE"
                        )
                    elif command.startswith(b"VA "):
                        writer.write(
                            b"VOLUME SEND - PLEASE WAIT\n\r"
                            b"VOLUME SEND COMPLETE"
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
        )

        self.assertEqual(results, [True, True])
        self.assertEqual(
            self.commands,
            [b"E0\r", b"VE\r", b"PW 1 1\r", b"VA 2 16\r"],
        )
        self.assertEqual(self.hal.get_power("1"), "1")
        self.assertEqual(self.hal.get_volume("2"), "50")

    async def test_async_context_manager_closes_connection(self):
        """The async context manager owns the connection lifetime."""
        async with self.hal as client:
            self.assertIs(client, self.hal)
            self.assertTrue(client.is_connected())

        self.assertFalse(self.hal.is_connected())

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
