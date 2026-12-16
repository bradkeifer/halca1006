# pylint: disable=too-many-lines

"""This module provides support for the HAL CA1006 prtocol"""

# Copyright (c) 2020 Brad Keifer
#
# This file is part of the HAL CA1006 package.
#
# The HAL CA1006 package is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# The HAL CA1006 package  is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# For a copy of the GNU General Public License, see <https://www.gnu.org/licenses/>.
#
#
# Contributors:
#    Brad Keifer - initial release
#

# Protocol details:
# E0: TURN ECHO OFF
# E1: TURN ECHO ON
# HE: HELP
# ? : HELP
# ID: INTERCOM DISABLE
# IE: INTERCOM ENABLE
# IM: XMIT IR MACRO  :- IM <MACRO>
# IR: XMIT IR        :- IR <SRC> <KEY>
# MU: SET NODE MUTE  :- MU <ADDR> <MUTE>
# NO: GET NODE STATUS:- NO <ADDR>
# PM: SET NODE PARTY MODE :- PM <PARTY ZONE> <STATE> <SOURCE> <VOLUME> <MUTE>
# PW: SET NODE POWER :- PW <ADDR> <STATE>
# SA: SET NODE SOURCE REL:-  SA <ADDR> <SRC>
# SC: SCAN 485 NODES
# SE: SET NODE STATUS:- SE <ADDR> <STATE> <SRC> <VOL> <MUTE>
# SS: SET NODE SOURCE:- SS <ADDR> <SRC>
# SR: RETURNS RA STATUS  :- SR <ADDR>
# SL: SET SLAVE STATUS:- SL <STATE>
# ST: AM6 STATUS
# TO: SYSTEM PWR SAVE
# VA: NODE VOL ABS   :- VA <ADDR> <VOL>
# VE: VERSION
# VR: NODE VOL REL   :- VR <ADDR> <INC/DEC>
# VX: RETURNS RA FIRMWARE VERSION  :- VX <ADDR>
# ZI: Transmit IR Code of the Nodes' selected source :- ZI <ADDR> <KEY>


import argparse
import asyncio
import logging
import socket
import sys
import time


# HAL CA1006 Protocol Commands
ECHO_OFF = b"E0"
ECHO_ON = b"E1"
HELP = b"HE"
INTERCOM_DISABLE = b"ID"
INTERCOM_ENABLE = b"IE"
SET_NODE_MUTE = b"MU "  # <ADDR> <MUTE>
GET_NODE_STATUS = b"NO "  # <ADDR>
SET_NODE_PARTY_MODE = b"PM "  # <PARTY ZONE> <STATE> <SOURCE> <VOLUME> <MUTE>
SET_NODE_POWER = b"PW "  # <ADDR> <STATE>
SET_NODE_SOURCE_REL = b"SA "  # <ADDR> <SRC>
SCAN_485_NODES = b"SC"
SET_NODE_STATUS = b"SE "  # <ADDR> <STATE> <SRC> <VOL> <MUTE>
SET_NODE_SOURCE = b"SS "  # <ADDR> <SRC>
GET_RA_STATUS = b"SR "  # <ADDR>
SET_SLAVE_STATUS = b"SL "  # <STATE>
GET_AM6_STATUS = b"ST"
SET_SYSTEM_PWR_SAVE = b"TO"
SET_NODE_VOL_ABS = b"VA "  # <ADDR> <VOL>
GET_VERSION = b"VE"
SET_NODE_VOL_REL = b"VR "  # <ADDR> <INC/DEC>
GET_RA_VERSION = b"VX "  # <ADDR>

HAL_MSG = {
    ECHO_OFF: "ECHO OFF",
    ECHO_ON: "ECHO ON",
    HELP: "HELP",
    INTERCOM_DISABLE: "INTERCOM DISABLE",
    INTERCOM_ENABLE: "INTERCOM ENABLE",
    SET_NODE_MUTE: "SET NODE MUTE",
    GET_NODE_STATUS: "GET NODE STATUS",
    SET_NODE_PARTY_MODE: "SET PARTY MODE",
    SET_NODE_POWER: "SET NODE POWER",
    SET_NODE_SOURCE_REL: "SET NODE SOURCE REL",
    SCAN_485_NODES: "SCAN 485 NODES",
    SET_NODE_STATUS: "SET NODE STATUS",
    SET_NODE_SOURCE: "SET NODE SOURCE",
    GET_RA_STATUS: "GET RA STATUS",
    SET_SLAVE_STATUS: "SET SLAVE STATUS",
    GET_AM6_STATUS: "GET AM6 STATUS",
    SET_SYSTEM_PWR_SAVE: "SET SYSTEM POWER SAVE",
    SET_NODE_VOL_ABS: "SET NODE VOL ABS",
    GET_VERSION: "GET VERSION",
    SET_NODE_VOL_REL: "SET NODE VOL REL",
    GET_RA_VERSION: "GET RA FIRMWARE VERSION",
}

HAL_SUCCESS_MSG = {
    ECHO_OFF: "ECHO OFF",
    ECHO_ON: "ECHO ON",
    HELP: "HELP",
    # Unfortunately, there is disparity in the Intercom Enable/Disable replies depending
    # upon the firmware version. The only common reply is an 'I' in the replies.
    # INTERCOM_DISABLE: b"EXITED INTERCOM MODE",
    # INTERCOM_ENABLE: b"INTERCOM EXECUTING\n\rINTERCOM EXECUTED",
    INTERCOM_DISABLE: b"I",
    INTERCOM_ENABLE: b"I",
    SET_NODE_MUTE: b"MUTE SENDING - PLEASE WAIT\n\rMUTE SEND COMPLETE",
    GET_NODE_STATUS: b"SCAN COMPLETE",
    SET_NODE_PARTY_MODE: "SET PARTY MODE",
    SET_NODE_POWER: b"PWR STATE SEND-PLEASE WAIT\n\rPOWER STATE SEND COMPLETE",
    SET_NODE_SOURCE_REL: "SET NODE SOURCE REL",
    SCAN_485_NODES: "SCAN 485 NODES",
    SET_NODE_STATUS: b"SE ",
    SET_NODE_SOURCE: b"SOURCE SEND - PLEASE WAIT\n\rSOURCE SEND COMPLETE",
    GET_RA_STATUS: b"Status Source Volume Video Mute  !!!!!RA Status!!!!!   \n\r",
    SET_SLAVE_STATUS: "SET SLAVE STATUS",
    GET_AM6_STATUS: "GET AM6 STATUS",
    SET_SYSTEM_PWR_SAVE: b"SYSTEM POWERSAVE EXECUTING\n\rSYSTEM POWERSAVE EXECUTED",
    SET_NODE_VOL_ABS: b"VOLUME SEND - PLEASE WAIT\n\rVOLUME SEND COMPLETE",
    GET_VERSION: b"AM6 VERSION ",
    SET_NODE_VOL_REL: "SET NODE VOL REL",
    GET_RA_VERSION: "GET RA FIRMWARE VERSION",
}

# Constants/defaults for this package
HAL_ERR_NO_CONN = 1
HAL_MSG_INTERVAL = 0.1  # Seconds to wait between commands to the HAL
HAL_SELECT_INTERVAL = 1  # Max Seconds to wait for response to command
HAL_SELECT_MIN_INTERVAL = 0.3  # Min seconds that _select_interval can be set to
HAL_MAX_VOL = 32
HAL_EOL = b"\r"
HAL_ZONES = 6
HAL_SOURCES = 8
HAL_NODES = 64
HAL_UNKNOWN = "UNKNOWN"
PING_PERIOD = 60  # Seconds between pings of the HAL

# Log levels
HAL_LOG_INFO = "info"
HAL_LOG_WARNING = "warning"
HAL_LOG_ERROR = "error"
HAL_LOG_DEBUG = "debug"
HAL_LOG_CRITICAL = "critical"
LOGGING_LEVEL = {
    HAL_LOG_DEBUG: logging.DEBUG,
    HAL_LOG_INFO: logging.INFO,
    HAL_LOG_WARNING: logging.WARNING,
    HAL_LOG_ERROR: logging.ERROR,
    HAL_LOG_CRITICAL: logging.CRITICAL,
}


class HALProtocol:  # pylint: disable=too-many-instance-attributes, too-many-public-methods
    """HAL CA1006 protocol class

    This is the main class for communication with a HAL CA1006
    multi-zone amplifier.

    General usage flow:

    * Use await connect() to connect to a HAL CA1006 unit
    * Use enable_logger() to enable logging
    * Use disable_logger() to disable logging
    * ADD STUFF IN HERE
    * Use await disconnect() to disconnect from the HAL CA1006 unit
    """

    def __init__(self, host, port, name="", keepalive=PING_PERIOD):
        """Initialise HAL CA1006 class"""

        self._host = host
        self._port = int(port)
        self._name = name
        self._keepalive = keepalive
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._logger = None
        self._last_tx_t = time.monotonic()
        self._power = {}
        self._source = {}
        self._volume = {}
        self._mute = {}
        self._node_status = {}
        self._lock = asyncio.Lock()
        self._connect_lock = asyncio.Lock()
        self._select_interval = HAL_SELECT_INTERVAL
        self._version = HAL_UNKNOWN
        self._intercom_enabled = False
        for i in range(1, HAL_ZONES + 1):
            self._power[i] = HAL_UNKNOWN
            self._source[i] = HAL_UNKNOWN
            self._volume[i] = HAL_UNKNOWN
            self._mute[i] = HAL_UNKNOWN
        for i in range(HAL_NODES):
            self._node_status[i] = HAL_UNKNOWN

    async def __aenter__(self):
        if not await self.connect():
            raise ConnectionError(
                f"Unable to connect to HAL CA1006 at {self._host}:{self._port}"
            )
        return self

    async def __aexit__(self, _exc_type, _exc_value, _traceback):
        del _exc_type, _exc_value, _traceback
        await self.disconnect()

    async def _txrx(self, send_msg):
        self._easy_log(HAL_LOG_DEBUG, f"_txrx: Obtaining lock for {self._lock}")
        async with self._lock:
            self._easy_log(HAL_LOG_DEBUG, f"_txrx: Lock obtained for {self._lock}")
            try:
                await self._sock_send(send_msg)
                rcv_msg = await self._read_input_buffer()
            except asyncio.CancelledError:
                await self._close_connection()
                raise
            except (ConnectionError, OSError):
                await self._close_connection()
                raise

        self._easy_log(HAL_LOG_DEBUG, f"_txrx: Lock released for {self._lock}")
        return rcv_msg

    async def _sock_send(self, buf):
        writer = self._writer
        if writer is None or writer.is_closing():
            raise ConnectionError("Not connected to the HAL CA1006 amplifier")
        if not buf.endswith(HAL_EOL):
            self._easy_log(
                HAL_LOG_WARNING,
                f"_sock_send():{self._name}: buffer ({buf}) does not "
                f"end with EOL byte ({HAL_EOL!r}). "
                f"It will be added.",
            )
            buf += HAL_EOL
        now = time.monotonic()
        inter_tx_time = now - self._last_tx_t
        self._easy_log(
            HAL_LOG_DEBUG,
            f"_sock_send():{self._name}: inter_tx_time = {inter_tx_time}.",
        )
        if inter_tx_time < HAL_MSG_INTERVAL:
            await asyncio.sleep(HAL_MSG_INTERVAL - inter_tx_time)

        self._easy_log(HAL_LOG_DEBUG, f"_sock_send():{self._name}: Sending {buf}")
        writer.write(buf)
        await writer.drain()
        self._last_tx_t = time.monotonic()

    async def _set_echo(self, echo):
        """Set echo property of HAL device
        :param echo: 0 = off, 1 = on
        """

        self._easy_log(
            HAL_LOG_DEBUG, f"set_echo():{self._name}: change echo to {echo}."
        )
        if echo == "0":
            send_msg = ECHO_OFF
        else:
            send_msg = ECHO_ON
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(HAL_LOG_DEBUG, f"set_echo():{self._name}: Bytes read: {rcv_msg}")
        return True

    async def _get_all_info(self):
        """Obtain all info about HAL CA1006 system"""
        if not self.is_connected() and not await self.connect():
            raise ConnectionError(
                f"Unable to connect to HAL CA1006 at {self._host}:{self._port}"
            )
        await self._get_version()
        for i in range(1, HAL_ZONES + 1):
            await self.get_zone_info(str(i))
        for i in range(HAL_NODES):
            await self._get_node_status(str(i))

    async def _flush_input_buffer(self):
        """Flush any and all data in the input buffer"""
        await self._read_input_buffer()

    async def _read_input_buffer(self):
        """Read and return the input buffer"""
        reader = self._reader
        if reader is None:
            raise ConnectionError("Not connected to the HAL CA1006 amplifier")
        reply_msg = b""
        while True:
            try:
                data = await asyncio.wait_for(
                    reader.read(1024), timeout=self._select_interval
                )
            except TimeoutError:
                break
            if not data:
                raise ConnectionError("HAL CA1006 closed the connection")
            reply_msg += data
            self._easy_log(HAL_LOG_DEBUG, f"Read data:{self._name}: {reply_msg}")
            self._easy_log(HAL_LOG_DEBUG, "Data length = %d bytes ", len(reply_msg))

        return reply_msg

    def _easy_log(self, level, fmt, *args):
        if self._logger is not None:
            level_std = LOGGING_LEVEL[level]
            self._logger.log(level_std, fmt, *args)

    def _find_signature(self, data_stream, msg_signature):
        """Takes the stream of bytes received and looks for a
        message that matches the signature of the expected response"""

        index = data_stream.find(msg_signature)
        if index == -1:
            self._easy_log(
                HAL_LOG_DEBUG,
                f"find_signature():{self._name}: {msg_signature} "
                f"not found in {data_stream}.",
            )
        else:
            self._easy_log(
                HAL_LOG_DEBUG,
                f"find_signature():{self._name}: {msg_signature} "
                f" found in {data_stream} at index {index}.",
            )
        return index

    def enable_logger(self, logger=None):
        """Enables a logger to send log messages to"""
        if logger is None:
            if self._logger is not None:
                # Do not replace existing logger
                return
            logger = logging.getLogger(__name__)
        self._logger = logger

    def disable_logger(self):
        """Disables the logger"""
        self._logger = None

    async def connect(self):
        """Connect to a HAL CA1006 multi-zone amplifier"""

        async with self._connect_lock:
            if self.is_connected():
                return True
            self._easy_log(
                HAL_LOG_DEBUG,
                f"connect():{self._name}:Attempting connection to host {self._host}, "
                f"port {self._port} with keepalive {self._keepalive}s.",
            )
            try:
                self._reader, self._writer = await asyncio.open_connection(
                    self._host, self._port
                )
            except OSError as err:
                self._easy_log(
                    HAL_LOG_ERROR,
                    f"connect():{self._name}: Error connecting to "
                    f"{self._host}:{self._port}: {err}",
                )
                return False

            try:
                writer = self._writer
                if writer is None:
                    raise ConnectionError("Connection was not established")
                sock = writer.get_extra_info("socket")
                if sock is not None:
                    sock.setsockopt(
                        socket.SOL_SOCKET,
                        socket.SO_KEEPALIVE,
                        int(bool(self._keepalive)),
                    )
                async with self._lock:
                    await self._flush_input_buffer()
                    await self._sock_send(ECHO_OFF + HAL_EOL)
                    await self._read_input_buffer()
                    await self._sock_send(GET_VERSION + HAL_EOL)
                    self._update_version(await self._read_input_buffer())
            except BaseException:
                await self._close_connection()
                raise
            return True

    async def _close_connection(self):
        writer = self._writer
        self._reader = None
        self._writer = None
        if writer is not None:
            writer.close()
            await writer.wait_closed()

    async def disconnect(self):
        """Disconnect from a HAL CA1006 multi-zone amplifier"""
        async with self._connect_lock:
            async with self._lock:
                if self._writer is None:
                    return HAL_ERR_NO_CONN

                self._easy_log(HAL_LOG_DEBUG, "disconnect(): Disconnecting.")
                await self._close_connection()
                return None

    def is_connected(self):
        """Check whether the async stream is connected."""
        return self._writer is not None and not self._writer.is_closing()

    async def ping(self):
        """Ping the amp.

        Does nothing. Not yet implemented
        """

    async def loop_misc(self):
        """Run periodic connection housekeeping."""
        if time.monotonic() - self._last_tx_t > PING_PERIOD:
            self._easy_log(
                HAL_LOG_DEBUG, f"loop_misc():{self._name}: Time for a ping!"
            )
            await self.ping()

    def get_select_interval(self):
        """Return the quiet interval used to delimit HAL responses."""
        return self._select_interval

    def set_select_interval(self, interval):
        """Set the quiet interval used to delimit HAL responses."""
        self._easy_log(
            HAL_LOG_DEBUG,
            f"set_select_interval():Changing _select_interval from "
            f"{self._select_interval} to {interval}.",
        )
        new_interval = float(interval)
        if new_interval <= HAL_SELECT_MIN_INTERVAL:
            self._easy_log(
                HAL_LOG_WARNING,
                f"set_select_interval():New interval {interval} is invalid. "
                f"Must be greater than {HAL_SELECT_MIN_INTERVAL}.",
            )
        else:
            self._select_interval = new_interval

    async def turn_off(self):
        """Turn off all zones."""
        self._easy_log(HAL_LOG_DEBUG, "turn_off() called.")
        send_msg = SET_SYSTEM_PWR_SAVE
        send_msg += HAL_EOL
        rcv_msg = await self._txrx(send_msg)
        i = self._find_signature(rcv_msg, HAL_SUCCESS_MSG[SET_SYSTEM_PWR_SAVE])
        if i != -1:
            self._easy_log(HAL_LOG_DEBUG, "turn_off() Success.")
            return True
        self._easy_log(HAL_LOG_ERROR, "turn_off() Failure.")
        return False

    async def intercom_enable(self):
        """Enable Intercom Interrupt.

        Prepares the HAL to play an intercom message. If a source is currently active, 
        it is deactivated whilst in intercom interrupt mode. The only command which
        will be recognised whilst in intercom interrupt mode is intercom_disable().
        """
        self._easy_log(HAL_LOG_DEBUG, "intercom_enable() called.")
        send_msg = INTERCOM_ENABLE
        send_msg += HAL_EOL
        rcv_msg = await self._txrx(send_msg)
        i = self._find_signature(rcv_msg, HAL_SUCCESS_MSG[INTERCOM_ENABLE])
        if i != -1:
            self._intercom_enabled = True
            self._easy_log(HAL_LOG_DEBUG, "intercom_enable() Success.")
            return True
        self._easy_log(HAL_LOG_ERROR, "intercom_enable() Failure for %s.", self._name)
        return False

    async def intercom_disable(self):
        """Disable Intercom Interrupt.

        Returns all outputs HAL to state they were in before the intercom
        interrupt was enabled.
        """
        self._easy_log(HAL_LOG_DEBUG, "intercom_disable() called.")
        send_msg = INTERCOM_DISABLE
        send_msg += HAL_EOL
        rcv_msg = await self._txrx(send_msg)
        i = self._find_signature(rcv_msg, HAL_SUCCESS_MSG[INTERCOM_DISABLE])
        if i != -1:
            self._intercom_enabled = False
            self._easy_log(HAL_LOG_DEBUG, "intercom_disable() Success.")
            return True
        self._easy_log(HAL_LOG_ERROR, "intercom_disable() Failure.")
        return False

    async def set_node_status(self, zone, power, source, volume, mute):  # pylint: disable=too-many-arguments, too-many-positional-arguments
        """Generic node status change"""

        if self._intercom_enabled is True:
            self._easy_log(HAL_LOG_WARNING,
                           "set_node_status:Unable to set node status due "
                           "to intercom enabled state for %s.",
                           self._name
                           )
            return False
        z = int(zone)
        vol = str(int(volume) * HAL_MAX_VOL // 100)
        self._easy_log(
            HAL_LOG_DEBUG,
            f"set_node_status():{self._name}: zone {zone}, "
            f"change power from {self._power[z]} to {power}, "
            f"change source from {self._source[z]} to {source}, "
            f"change volume from {self._volume[z]} to {vol}, "
            f"change mute from {self._mute[z]} to {mute}",
        )
        send_msg = SET_NODE_STATUS
        send_msg += zone.encode()
        send_msg += b" "
        send_msg += power.encode()
        send_msg += b" "
        send_msg += source.encode()
        send_msg += b" "
        send_msg += vol.encode()
        send_msg += b" "
        send_msg += mute.encode()
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"set_node_status():{self._name}: Bytes read: {rcv_msg}"
        )
        i = self._find_signature(rcv_msg, HAL_SUCCESS_MSG[SET_NODE_STATUS])
        if i != -1:
            j = i + 15  # self._find_signature(rcv_msg[i:], b'\n')
            attrs = rcv_msg[i:j].decode().split()
            self._easy_log(
                HAL_LOG_DEBUG,
                f"set_node_status():{self._name}: i {i}, j {j}, attrs {attrs}.",
            )
            if z != int(attrs[1]):
                self._easy_log(
                    HAL_LOG_ERROR,
                    f"set_node_status():Error: Expected zone {zone}, "
                    f"but read zone {attrs[1]} in the response from HAL",
                )
                return False
            self._power[z] = attrs[2]
            self._source[z] = attrs[3]
            self._volume[z] = attrs[4]
            self._mute[z] = attrs[5]
            self._easy_log(HAL_LOG_DEBUG, f"set_node_status():{self._name}: Success!.")
            return True
        self._easy_log(
            HAL_LOG_ERROR, f"set_node_status():{self._name}: Failure :-(."
        )
        return False

    async def _verify_zone_state(self, zone, state, expected):
        """Verify a command using the zone's reported state."""
        if await self.get_zone_info(zone):
            reported = state[int(zone)].strip()
            matches = reported == expected
            if reported.isdigit() and expected.isdigit():
                matches = int(reported) == int(expected)
            if matches:
                self._easy_log(
                    HAL_LOG_DEBUG,
                    f"Command state verified for zone {zone}: {expected}.",
                )
                return True
        self._easy_log(
            HAL_LOG_ERROR,
            f"Unable to verify zone {zone} state; expected {expected}, "
            f"reported {state[int(zone)]}.",
        )
        return False

    async def set_power(self, zone, power):
        """Switch power on/off to a zone
        :param zone: The zone to be controlled [1-6]
        :param power: 0 = off, 1 = on
        """

        self._easy_log(
            HAL_LOG_DEBUG,
            f"set_power():{self._name}: zone {zone}, change power to {power}.",
        )
        send_msg = SET_NODE_POWER
        send_msg += zone.encode()
        send_msg += b" "
        send_msg += power.encode()
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"set_power():{self._name}: Bytes read: {rcv_msg}"
        )
        if self._find_signature(rcv_msg, HAL_SUCCESS_MSG[SET_NODE_POWER]) != -1:
            self._power[int(zone)] = power
            self._easy_log(HAL_LOG_DEBUG, f"set_power():{self._name}: Success!.")
            return True
        if await self._verify_zone_state(zone, self._power, power):
            return True
        self._easy_log(HAL_LOG_ERROR, f"set_power():{self._name}: Failure :-(.")
        return False

    async def set_volume(self, zone, volume):
        """Set volume for zone to specific value.
        Scale the volume to translate to a range (0..HAL_MAX_VOL) as expected by HAL
        (Even though the keypads show 0..100).
        """

        volume = str((int(volume) * HAL_MAX_VOL) // 100)
        self._easy_log(
            HAL_LOG_DEBUG,
            f"set_volume():{self._name}: zone {zone}, change volume to {volume}.",
        )
        send_msg = SET_NODE_VOL_ABS
        send_msg += zone.encode()
        send_msg += b" "
        send_msg += volume.encode()
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"set_volume():{self._name}: Bytes read: {rcv_msg}"
        )
        if self._find_signature(rcv_msg, HAL_SUCCESS_MSG[SET_NODE_VOL_ABS]) != -1:
            self._volume[int(zone)] = volume
            self._easy_log(HAL_LOG_DEBUG, f"set_volume():{self._name}: Success!.")
            return True
        if await self._verify_zone_state(zone, self._volume, volume):
            return True
        self._easy_log(HAL_LOG_ERROR, f"set_volume():{self._name}: Failure :-(.")
        return False

    async def set_source(self, zone, source):
        """Set source for a zone"""

        # Source must be a two char field
        source = f"{int(source):02d}"
        self._easy_log(
            HAL_LOG_DEBUG,
            f"set_source():{self._name}: zone {zone}, change source to {source}.",
        )
        send_msg = SET_NODE_SOURCE
        send_msg += zone.encode()
        send_msg += b" "
        send_msg += source.encode()
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"set_source():{self._name}: Bytes read: {rcv_msg}"
        )
        if self._find_signature(rcv_msg, HAL_SUCCESS_MSG[SET_NODE_SOURCE]) != -1:
            self._source[int(zone)] = source
            self._easy_log(HAL_LOG_DEBUG, f"set_source():{self._name}: Success!.")
            return True
        if await self._verify_zone_state(zone, self._source, source):
            return True
        self._easy_log(HAL_LOG_ERROR, f"set_source():{self._name}: Failure :-(.")
        return False

    async def all_on_off(self, power):
        """Turn all zones on or off

        Note that the all on function is not supported by the HAL CA1006, 
        although it does support the all off.
        """

        self._easy_log(HAL_LOG_DEBUG, f"all_on_off():{self._name}: Power {power}.")

        if power != "0":
            self._easy_log(
                HAL_LOG_WARNING, f"all_on_off():{self._name}: Only supports all off."
            )
            return False

        send_msg = SET_SYSTEM_PWR_SAVE
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"all_on_off():{self._name}: Bytes read: {rcv_msg}"
        )
        if self._find_signature(rcv_msg, HAL_SUCCESS_MSG[SET_SYSTEM_PWR_SAVE]) != -1:
            for i in range(1, HAL_ZONES + 1):
                self._power[i] = power
            self._easy_log(HAL_LOG_DEBUG, f"all_on_off():{self._name}: Success!.")
            return True
        self._easy_log(HAL_LOG_ERROR, f"all_on_off():{self._name}: Failure :-(.")
        return False

    async def set_mute(self, zone, mute):
        """Switch mute on/off to a zone
        :param zone: The zone to be controlled [1-6]
        :param mute: 0 = off, 1 = on
        """
        mute_str = str(mute)
        self._easy_log(
            HAL_LOG_DEBUG,
            f"set_mute():{self._name}: Setting zone {zone} mute to {mute_str}",
        )

        send_msg = SET_NODE_MUTE
        send_msg += zone.encode()
        send_msg += b" "
        send_msg += mute_str.encode()
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(HAL_LOG_DEBUG, f"set_mute():{self._name}: Bytes read: {rcv_msg}")
        if self._find_signature(rcv_msg, HAL_SUCCESS_MSG[SET_NODE_MUTE]) != -1:
            self._mute[int(zone)] = mute_str
            self._easy_log(HAL_LOG_DEBUG, f"set_mute():{self._name}: Success!.")
            return True
        if await self._verify_zone_state(zone, self._mute, mute_str):
            return True
        self._easy_log(HAL_LOG_ERROR, f"set_mute():{self._name}: Failure :-(.")
        return False

    async def _get_version(self):
        """Get HAL CA1006 firmware version"""

        self._easy_log(HAL_LOG_DEBUG, f"_get_version():{self._name}.")
        send_msg = GET_VERSION
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"_get_version():{self._name}: Bytes read: {rcv_msg}"
        )
        self._update_version(rcv_msg)

    def _update_version(self, rcv_msg):
        index = self._find_signature(rcv_msg, HAL_SUCCESS_MSG[GET_VERSION])
        if index != -1:
            self._easy_log(
                HAL_LOG_DEBUG, f"_get_version():{self._name}: Success! Index {index}."
            )
            index += len(HAL_SUCCESS_MSG[GET_VERSION])
            data = rcv_msg[index:].split(b"\n\r")
            ver_dt = data[0].split()
            self._version = ver_dt[0].decode() if ver_dt else HAL_UNKNOWN
        else:
            self._version = HAL_UNKNOWN

    def get_version(self):
        """Get HAL CA1006 firmware version"""

        return self._version

    async def _get_am6_status(self):
        """Get status for entire device

        Useful for resetting a blocked zone.
        Response signature is not checked
        """
        self._easy_log(HAL_LOG_DEBUG, "_get_am6_status()")
        send_msg = GET_AM6_STATUS
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"_get_node_status():{self._name}: Bytes read: {rcv_msg}"
        )

    async def _get_node_status(self, zone):
        """Get node status for the zone"""

        if self._intercom_enabled is True:
            self._easy_log(HAL_LOG_DEBUG,
                           "%s is in INTERCOM ENABLE mode. Assuming no change of status.",
                           self._name)
            return self._node_status[int(zone)]

        self._easy_log(HAL_LOG_DEBUG, f"_get_node_status():{self._name}: zone {zone}.")
        send_msg = GET_NODE_STATUS
        send_msg += zone.encode()
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"_get_node_status():{self._name}: Bytes read: {rcv_msg}"
        )
        index = self._find_signature(rcv_msg, HAL_SUCCESS_MSG[GET_NODE_STATUS])
        if index != -1:
            self._easy_log(
                HAL_LOG_DEBUG,
                f"_get_node_status():{self._name}: Success! Index {index}.",
            )
            status_msg = rcv_msg[index + len(HAL_SUCCESS_MSG[GET_NODE_STATUS]) :]
            i = self._find_signature(status_msg, b"- ")
            j = self._find_signature(status_msg[i:], b"\n")
            status = status_msg[i + 2 : i + j].decode()
            self._easy_log(
                HAL_LOG_DEBUG, f"_get_node_status():{self._name}: Status is {status}."
            )
        else:
            self._easy_log(
                HAL_LOG_ERROR,
                f"_get_node_status():{self._name}: Failure :-(. Will attempt recovery.",
            )
            status = HAL_UNKNOWN
            await self._get_am6_status()  # This can sometimes reset a blocked zone

        self._node_status[int(zone)] = status
        return status

    def get_node_status(self, zone):
        """Get node status for the zone"""

        self._easy_log(HAL_LOG_DEBUG, f"get_node_status():{self._name}: zone {zone}.")
        return self._node_status[int(zone)]

    async def get_zone_info(self, zone):
        """Get all relevant info for the zone"""

        self._easy_log(HAL_LOG_DEBUG, f"get_zone_info():{self._name}: zone {zone}.")
        send_msg = GET_RA_STATUS
        send_msg += zone.encode()
        send_msg += HAL_EOL

        rcv_msg = await self._txrx(send_msg)

        self._easy_log(
            HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Bytes read: {rcv_msg}"
        )
        index = self._find_signature(rcv_msg, HAL_SUCCESS_MSG[GET_RA_STATUS])
        if index != -1:
            self._easy_log(
                HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Success! Index {index}."
            )
            index += len(HAL_SUCCESS_MSG[GET_RA_STATUS])
            data = rcv_msg[index : index + 14]
            split_data = data.split(b" ")
            self._easy_log(
                HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Data ({data})."
            )
            self._easy_log(
                HAL_LOG_DEBUG,
                f"get_zone_info():{self._name}: Split data ({split_data}).",
            )
            status = data[0:2]
            self._power[int(zone)] = status.decode()
            self._easy_log(
                HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Status ({status})."
            )
            source = data[3:5]
            self._source[int(zone)] = source.decode()
            self._easy_log(
                HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Source ({source})."
            )
            volume = data[6:8]
            self._volume[int(zone)] = volume.decode()
            self._easy_log(
                HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Volume ({volume})."
            )
            video = data[9:11]
            self._easy_log(
                HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Video ({video})."
            )
            mute = data[12:14]
            self._mute[int(zone)] = mute.decode()
            self._easy_log(
                HAL_LOG_DEBUG, f"get_zone_info():{self._name}: Mute ({mute})."
            )
            return True
        self._easy_log(HAL_LOG_ERROR, f"get_zone_info():{self._name}: Failure :-(.")
        return False

    def get_power(self, zone):
        """Get power info for the zone"""

        self._easy_log(
            HAL_LOG_DEBUG,
            f"get_power():{self._name}: Power for zone {zone} "
            f"is {self._power[int(zone)]}.",
        )

        return self._power[int(zone)]

    def get_source(self, zone):
        """Get source info for the zone"""

        self._easy_log(
            HAL_LOG_DEBUG,
            f"get_source():{self._name}: Source for zone {zone} "
            f"is {self._source[int(zone)]}.",
        )

        return self._source[int(zone)]

    def get_volume(self, zone):
        """Get volume info [0..100] for the zone"""

        self._easy_log(
            HAL_LOG_DEBUG,
            f"get_volume():{self._name}: Volume for zone {zone} "
            f"is {self._volume[int(zone)]}.",
        )

        vol_pc = (int(self._volume[int(zone)]) * 100) // HAL_MAX_VOL
        return f"{vol_pc}"

    def get_mute(self, zone):
        """Get mute info for the zone"""

        self._easy_log(
            HAL_LOG_DEBUG,
            f"get_mute():{self._name}: Mute for zone {zone} "
            f"is {self._mute[int(zone)]}.",
        )

        return self._mute[int(zone)]


async def _async_input(prompt):
    return await asyncio.to_thread(input, prompt)


async def main():  # pylint: disable=too-many-branches, too-many-statements
    """Run the interactive command-line test client."""
    # Parse arguments
    parser = argparse.ArgumentParser(
        description="Expose HAL CA1006 multi-zone amplifier"
    )
    parser.add_argument(
        "--log_level",
        help="Set logging level. Defaults to error.",
        choices=[
            HAL_LOG_DEBUG,
            HAL_LOG_INFO,
            HAL_LOG_WARNING,
            HAL_LOG_ERROR,
            HAL_LOG_CRITICAL,
        ],
        default=HAL_LOG_DEBUG,
    )
    parser.add_argument(
        "--hal_host",
        help="The hostname or IP address of the HAL CA1006. " "Defaults to localhost.",
        default="localhost",
    )
    parser.add_argument(
        "--hal_port",
        help="The HAL CA1006 IP port. Defaults to 7000.",
        type=int,
        default=7000,
    )
    main_args = parser.parse_args()

    # Establish logging
    main_logger = logging.getLogger(sys.argv[0])
    main_logger.setLevel(LOGGING_LEVEL[main_args.log_level])

    # create handler and set level
    ch = logging.StreamHandler()
    ch.setLevel(LOGGING_LEVEL[main_args.log_level])

    # create formatter
    formatter = logging.Formatter("%(levelname)s: %(message)s")

    # add formatter to handler
    ch.setFormatter(formatter)

    # add handler to logger
    main_logger.addHandler(ch)

    main_logger.info("Obtaining HAL client")
    hal = HALProtocol(main_args.hal_host, main_args.hal_port)
    main_logger.info("Enabling logger")
    hal.enable_logger(main_logger)
    try:
        while True:
            print(
                "Test commands:\n"
                "0: Exit\t"
                "1: Connect\t"
                "2: Is connected?\n"
                "3: Set Power\t"
                "4: Set Volume\t"
                "5: Set Source\t"
                "6: All on/off\n"
                "7: Toggle Mute\t"
                "8: Get Zone Info\t"
                "9: Get Power\n"
                "10: Get Source\t"
                "11: Get Volume\t"
                "12: Get Mute\n"
                "13: Set Echo\t"
                "14: Get Version\t"
                "15: Set Node Status\n"
                "16: Get Node Status\t"
                "17: Set Select Interval\t"
                "18: Get Select Interval\n"
                "20: Show all\t"
                "21: Get all\n"
            )
            cmd = await _async_input("Enter command you would like to test: ")
            if cmd == "1":
                main_logger.info("OK. Connecting..")
                await hal.connect()
            elif cmd == "2":
                main_logger.info("OK. Checking if connected")
                if hal.is_connected():
                    print("Yes, we are connected.\n")
                else:
                    print("No, we are not connected.\n")
            elif cmd == "3":
                main_zone = await _async_input("Enter zone [1-6]: ")
                main_power = await _async_input("Enter Power mode 0=Off, 1=On: ")
                await hal.set_power(main_zone, main_power)
            elif cmd == "4":
                main_zone = await _async_input("Enter zone [1-6]: ")
                main_volume = await _async_input("Enter Volume [0-100]: ")
                await hal.set_volume(main_zone, main_volume)
            elif cmd == "5":
                main_zone = await _async_input("Enter zone [1-6]: ")
                main_source = await _async_input("Enter Source [1-8]: ")
                await hal.set_source(main_zone, main_source)
            elif cmd == "6":
                main_power = await _async_input("Enter Power mode 0=Off, 1=On: ")
                await hal.all_on_off(main_power)
            elif cmd == "7":
                main_zone = await _async_input("Enter zone [1-6]: ")
                main_mute = await _async_input("Enter Mute 0=Off, 1=On: ")
                await hal.set_mute(main_zone, main_mute)
            elif cmd == "8":
                main_zone = await _async_input("Enter zone [1-6]: ")
                await hal.get_zone_info(main_zone)
            elif cmd == "9":
                main_zone = await _async_input("Enter zone [1-6]: ")
                print(f"Zone {main_zone} power is {hal.get_power(main_zone)}.")
            elif cmd == "10":
                main_zone = await _async_input("Enter zone [1-6]: ")
                print(f"Zone {main_zone} source is {hal.get_source(main_zone)}.")
            elif cmd == "11":
                main_zone = await _async_input("Enter zone [1-6]: ")
                print(f"Zone {main_zone} volume is {hal.get_volume(main_zone)}.")
            elif cmd == "12":
                main_zone = await _async_input("Enter zone [1-6]: ")
                print(f"Zone {main_zone} mute is {hal.get_mute(main_zone)}.")
            elif cmd == "13":
                await hal._set_echo(await _async_input("Enter echo [0,1]: "))  # pylint: disable=protected-access
            elif cmd == "14":
                print(hal.get_version())
            elif cmd == "15":
                main_zone = await _async_input("Enter zone [1-6]: ")
                main_power = await _async_input("Enter Power mode 0=Off, 1=On: ")
                main_source = await _async_input("Enter Source [1-8]: ")
                main_volume = await _async_input("Enter Volume [0-100]: ")
                main_mute = await _async_input("Enter Mute 0=Off, 1=On: ")
                await hal.set_node_status(
                    main_zone, main_power, main_source, main_volume, main_mute
                )
            elif cmd == "16":
                main_zone = await _async_input("Enter zone [1-6]: ")
                print(f"Zone {main_zone} status is {hal.get_node_status(main_zone)}")
            elif cmd == "17":
                main_interval = await _async_input(
                    f"Enter new interval > {HAL_SELECT_MIN_INTERVAL}:"
                )
                hal.set_select_interval(main_interval)
            elif cmd == "18":
                print(f"Select interval is {hal.get_select_interval()}s.")
            elif cmd == "20":
                for izone in range(1, HAL_ZONES + 1):
                    print(
                        f"Zone {izone} power is {hal._power[izone]}, "  # pylint: disable=protected-access
                        f"source is {hal._source[izone]}, "
                        f"volume is {hal._volume[izone]}, "  # pylint: disable=protected-access
                        f"mute is {hal._mute[izone]}."  # pylint: disable=protected-access
                    )
            elif cmd == "21":
                await hal._get_all_info()  # pylint: disable=protected-access
            else:
                break
    finally:
        await hal.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
