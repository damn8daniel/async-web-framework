"""
WebSocket connection handler.

Manages the full lifecycle of a WebSocket connection: upgrade handshake,
frame reading/writing, ping/pong, and clean shutdown.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
from typing import AsyncIterator

from .frame import Opcode, WebSocketFrame

# Magic GUID from RFC 6455 Section 4.2.2
_WS_MAGIC = b"258EAFA5-E914-47DA-95CA-5AB9DC85B117"


class WebSocketDisconnect(Exception):
    """Raised when the WebSocket peer disconnects."""

    def __init__(self, code: int = 1000, reason: str = "") -> None:
        self.code = code
        self.reason = reason
        super().__init__(f"WebSocket closed: {code} {reason}")


class WebSocketConnection:
    """
    Manages a single WebSocket connection over asyncio streams.

    Usage in a route handler:
        async def ws_handler(ws: WebSocketConnection):
            await ws.accept()
            async for message in ws:
                await ws.send_text(f"Echo: {message}")
    """

    __slots__ = (
        "_reader", "_writer", "_accepted", "_closed", "_buffer",
    )

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        self._reader = reader
        self._writer = writer
        self._accepted = False
        self._closed = False
        self._buffer = bytearray()

    @staticmethod
    def compute_accept_key(ws_key: str) -> str:
        """Compute the Sec-WebSocket-Accept value for the handshake."""
        combined = ws_key.strip().encode("utf-8") + _WS_MAGIC
        sha1 = hashlib.sha1(combined).digest()
        return base64.b64encode(sha1).decode("utf-8")

    async def accept(
        self,
        ws_key: str,
        subprotocol: str | None = None,
    ) -> None:
        """Send the HTTP 101 upgrade response to complete the handshake."""
        accept_key = self.compute_accept_key(ws_key)
        lines = [
            "HTTP/1.1 101 Switching Protocols",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Accept: {accept_key}",
        ]
        if subprotocol:
            lines.append(f"Sec-WebSocket-Protocol: {subprotocol}")

        response = "\r\n".join(lines) + "\r\n\r\n"
        self._writer.write(response.encode("latin-1"))
        await self._writer.drain()
        self._accepted = True

    async def receive(self) -> WebSocketFrame:
        """
        Read and return the next complete data frame.

        Automatically handles PING with PONG, and raises
        WebSocketDisconnect on CLOSE frames.
        """
        while True:
            frame, consumed = WebSocketFrame.decode(bytes(self._buffer))
            if frame is not None:
                self._buffer = self._buffer[consumed:]

                if frame.opcode == Opcode.PING:
                    await self._send_frame(Opcode.PONG, frame.payload)
                    continue
                elif frame.opcode == Opcode.PONG:
                    continue
                elif frame.opcode == Opcode.CLOSE:
                    code = 1000
                    reason = ""
                    if len(frame.payload) >= 2:
                        import struct
                        code = struct.unpack("!H", frame.payload[:2])[0]
                        reason = frame.payload[2:].decode("utf-8", "replace")
                    await self.close(code)
                    raise WebSocketDisconnect(code, reason)

                return frame

            chunk = await self._reader.read(4096)
            if not chunk:
                raise WebSocketDisconnect(1006, "Connection lost")
            self._buffer.extend(chunk)

    async def receive_text(self) -> str:
        """Receive a text message."""
        frame = await self.receive()
        return frame.payload.decode("utf-8")

    async def receive_bytes(self) -> bytes:
        """Receive a binary message."""
        frame = await self.receive()
        return frame.payload

    async def send_text(self, data: str) -> None:
        """Send a text message."""
        await self._send_frame(Opcode.TEXT, data.encode("utf-8"))

    async def send_bytes(self, data: bytes) -> None:
        """Send a binary message."""
        await self._send_frame(Opcode.BINARY, data)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        """Send a close frame and shut down the writer."""
        if self._closed:
            return
        self._closed = True
        import struct
        payload = struct.pack("!H", code) + reason.encode("utf-8")
        try:
            await self._send_frame(Opcode.CLOSE, payload)
            self._writer.close()
            await self._writer.wait_closed()
        except Exception:
            pass

    async def ping(self, data: bytes = b"") -> None:
        """Send a ping frame."""
        await self._send_frame(Opcode.PING, data)

    async def _send_frame(self, opcode: Opcode, payload: bytes) -> None:
        """Encode and write a frame."""
        raw = WebSocketFrame.encode(opcode, payload)
        self._writer.write(raw)
        await self._writer.drain()

    def __aiter__(self) -> AsyncIterator[str]:
        return self

    async def __anext__(self) -> str:
        try:
            return await self.receive_text()
        except WebSocketDisconnect:
            raise StopAsyncIteration
