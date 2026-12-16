# halca1006

This module provides support for the HAL CA1006 protocol.
It is intended to provide a device driver capability to allow integration of HAL CA1006 multi-zone
amplifiers into home automation systems like Home Assistant.
It can also be run in a standalone mode in order to test connectivity and protocol support.

## Installation

Run the following to install:

```python
pip install halca1006
```

## Standalone Usage
```bash
usage: hal.py [-h] [--log_level {debug,info,warning,error,critical}]
              [--hal_host HAL_HOST] [--hal_port HAL_PORT]

Expose HAL CA1006 multi-zone amplifier

optional arguments:
  -h, --help            show this help message and exit
  --log_level {debug,info,warning,error,critical}
                        Set logging level. Defaults to error.
  --hal_host HAL_HOST   The hostname or IP address of the HAL CA1006. Defaults
                        to localhost.
  --hal_port HAL_PORT   The HAL CA1006 IP port. Defaults to 7000.
```

## Integrated Usage

```python
import asyncio

from halca1006 import HALProtocol

async def main():
    async with HALProtocol("192.0.2.10", 7000) as hal:
        await hal.set_power("1", "1")
        print(f"Zone 1 volume: {hal.get_volume('1')}%")

asyncio.run(main())
```

Connection and command methods are asynchronous and must be awaited. Cached state
getters such as `get_power()` and `get_volume()` are synchronous. Use
`async with HALProtocol(...)` to connect and disconnect automatically, or call
`await connect()` and `await disconnect()` explicitly.
`connect()` returns `False` if the TCP connection cannot be established.
Transport errors during commands are raised and are not automatically retried.
When a setter receives an unrecognized acknowledgment, it confirms the requested
value with a zone-status query; a prompt by itself is not treated as success.
