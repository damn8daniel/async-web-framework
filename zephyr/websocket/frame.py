"""
WebSocket frame parser and builder per RFC 6455.

Handles encoding/decoding of WebSocket frames including masking,
fragmentation awareness, and control frame handling.
"""

from __future__ import annotations

import struct
from enum import IntEnum


class Opcode(IntEnum):
    """WebSocket frame opcodes."""
    CONTINUATION = 0x0
    TEXT = 0x1
    BINARY = 0x2
    CLOSE = 0x8
    PING = 0x9
    PONG = 0xA


class WebSocketFrame:
    """A single WebSocket frame."""

    __slots__ = ("fin", "opcode", "payload")

    def __init__(self, fin: bool, opcode: Opcode, payload: bytes) -> None:
        self.fin = fin
        self.opcode = opcode
        self.payload = payload

    @staticmethod
    def decode(data: bytes) -> tuple[WebSocketFrame | None, int]:
        """
        Attempt to decode a frame from raw bytes.

        Returns (frame, bytes_consumed) if a complete frame is available,
        or (None, 0) if more data is needed.
        """
        if len(data) < 2:
            return None, 0

        byte0, byte1 = data[0], data[1]
        fin = bool(byte0 & 0x80)
        opcode = Opcode(byte0 & 0x0F)
        masked = bool(byte1 & 0x80)
        length = byte1 & 0x7F

        offset = 2

        if length == 126:
            if len(data) < offset + 2:
                return None, 0
            length = struct.unpack("!H", data[offset:offset + 2])[0]
            offset += 2
        elif length == 127:
            if len(data) < offset + 8:
                return None, 0
            length = struct.unpack("!Q", data[offset:offset + 8])[0]
            offset += 8

        if masked:
            if len(data) < offset + 4:
                return None, 0
            mask_key = data[offset:offset + 4]
            offset += 4
        else:
            mask_key = None

        if len(data) < offset + length:
            return None, 0

        payload = bytearray(data[offset:offset + length])

        if mask_key:
            for i in range(length):
                payload[i] ^= mask_key[i % 4]

        return WebSocketFrame(fin, opcode, bytes(payload)), offset + length

    @staticmethod
    def encode(
        opcode: Opcode,
        payload: bytes,
        fin: bool = True,
        mask: bool = False,
    ) -> bytes:
        """
        Encode a WebSocket frame to raw bytes.

        Server-to-client frames are not masked per RFC 6455.
        """
        frame = bytearray()

        byte0 = (0x80 if fin else 0x00) | (opcode & 0x0F)
        frame.append(byte0)

        length = len(payload)
        mask_bit = 0x80 if mask else 0x00

        if length < 126:
            frame.append(mask_bit | length)
        elif length < 65536:
            frame.append(mask_bit | 126)
            frame.extend(struct.pack("!H", length))
        else:
            frame.append(mask_bit | 127)
            frame.extend(struct.pack("!Q", length))

        frame.extend(payload)
        return bytes(frame)
