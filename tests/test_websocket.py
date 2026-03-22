"""Tests for WebSocket frame parsing and encoding."""

import pytest
from zephyr.websocket.frame import WebSocketFrame, Opcode
from zephyr.websocket.handler import WebSocketConnection


class TestWebSocketFrame:
    def test_encode_text_frame(self) -> None:
        payload = b"Hello"
        raw = WebSocketFrame.encode(Opcode.TEXT, payload)
        # First byte: FIN=1, opcode=1 (text) -> 0x81
        assert raw[0] == 0x81
        # Second byte: mask=0, length=5
        assert raw[1] == 5
        assert raw[2:] == payload

    def test_encode_medium_frame(self) -> None:
        payload = b"x" * 200
        raw = WebSocketFrame.encode(Opcode.BINARY, payload)
        assert raw[0] == 0x82  # FIN + BINARY
        assert raw[1] == 126  # Extended length marker
        # Next 2 bytes: length = 200
        import struct
        length = struct.unpack("!H", raw[2:4])[0]
        assert length == 200
        assert raw[4:] == payload

    def test_encode_large_frame(self) -> None:
        payload = b"x" * 70000
        raw = WebSocketFrame.encode(Opcode.BINARY, payload)
        assert raw[1] == 127  # 64-bit length marker

    def test_decode_unmasked_frame(self) -> None:
        # Manually build an unmasked text frame: "Hi"
        raw = bytes([0x81, 0x02]) + b"Hi"
        frame, consumed = WebSocketFrame.decode(raw)
        assert frame is not None
        assert frame.fin is True
        assert frame.opcode == Opcode.TEXT
        assert frame.payload == b"Hi"
        assert consumed == 4

    def test_decode_masked_frame(self) -> None:
        # Build a masked text frame: "Hi" with mask key [0x01, 0x02, 0x03, 0x04]
        mask = bytes([0x01, 0x02, 0x03, 0x04])
        payload = b"Hi"
        masked_payload = bytes([payload[i] ^ mask[i % 4] for i in range(len(payload))])
        raw = bytes([0x81, 0x80 | len(payload)]) + mask + masked_payload

        frame, consumed = WebSocketFrame.decode(raw)
        assert frame is not None
        assert frame.payload == b"Hi"

    def test_decode_incomplete(self) -> None:
        raw = bytes([0x81])  # Only first byte
        frame, consumed = WebSocketFrame.decode(raw)
        assert frame is None
        assert consumed == 0

    def test_decode_close_frame(self) -> None:
        raw = bytes([0x88, 0x00])  # Close frame, no payload
        frame, consumed = WebSocketFrame.decode(raw)
        assert frame is not None
        assert frame.opcode == Opcode.CLOSE

    def test_decode_ping_frame(self) -> None:
        raw = bytes([0x89, 0x04]) + b"ping"
        frame, consumed = WebSocketFrame.decode(raw)
        assert frame is not None
        assert frame.opcode == Opcode.PING
        assert frame.payload == b"ping"

    def test_roundtrip(self) -> None:
        payload = b"Hello, WebSocket!"
        encoded = WebSocketFrame.encode(Opcode.TEXT, payload)
        decoded, _ = WebSocketFrame.decode(encoded)
        assert decoded is not None
        assert decoded.payload == payload
        assert decoded.opcode == Opcode.TEXT
        assert decoded.fin is True


class TestWebSocketAcceptKey:
    def test_known_accept_key(self) -> None:
        key = "dGhlIHNhbXBsZSBub25jZQ=="
        accept = WebSocketConnection.compute_accept_key(key)
        # Verify it produces a deterministic base64-encoded SHA1
        assert accept == "EOl1lxETZp78qsec2AoPDb9P7JE="

    def test_accept_key_deterministic(self) -> None:
        key = "x3JJHMbDL1EzLkh9GBhXDw=="
        a1 = WebSocketConnection.compute_accept_key(key)
        a2 = WebSocketConnection.compute_accept_key(key)
        assert a1 == a2
        assert len(a1) > 0
