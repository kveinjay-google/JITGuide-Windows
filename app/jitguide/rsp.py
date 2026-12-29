"""RSP (Remote Service Protocol) packet framing, checksum, and streaming reader.

Packet format: '$' + payload + '#' + f'{sum(payload) % 256:02x}'
ACK: '+' (single byte, must be skipped but NEVER treated as success)
Error: 'E' prefix or empty = failure
"""
from __future__ import annotations

from typing import Optional, Tuple


def compute_checksum(payload: bytes) -> str:
    """Compute RSP checksum for a payload."""
    return f"{sum(payload) % 256:02x}"


def encode_packet(payload: bytes) -> bytes:
    """Encode a payload into an RSP packet with framing and checksum."""
    checksum = compute_checksum(payload)
    return b"$" + payload + b"#" + checksum.encode("ascii")


def decode_packet(data: bytes) -> Tuple[Optional[bytes], Optional[str]]:
    """Decode an RSP packet. Validates framing and checksum."""
    if not data:
        return None, "empty response"
    if data[0:1] != b"$":
        return None, f"missing start marker: {data[:20]!r}"
    hash_pos = data.find(b"#", 1)
    if hash_pos < 0:
        return None, "missing checksum separator"
    payload = data[1:hash_pos]
    checksum_bytes = data[hash_pos + 1:]
    if not checksum_bytes:
        return None, "missing checksum"
    expected = compute_checksum(payload)
    actual = checksum_bytes.decode("ascii", errors="replace").strip()
    if actual != expected:
        return None, f"checksum mismatch: expected={expected} actual={actual}"
    return payload, None


def is_ack(data: bytes) -> bool:
    """Check if data is an ACK ('+'). ACK alone is NOT success."""
    return data == b"+"


def is_error(data: bytes) -> bool:
    """Check if data indicates an error."""
    if not data:
        return True
    if data[0:1] == b"E":
        return True
    return False


def parse_stop_reply(data: bytes) -> Tuple[Optional[str], Optional[str]]:
    """Parse a vAttach stop reply (T/S packet with two hex status digits).

    Accepts any T or S prefix followed by thread info. Returns decoded text.
    """
    if is_error(data):
        return None, f"error in stop reply: {data!r}"
    payload, err = decode_packet(data)
    if err:
        return None, f"decode failed: {err}"
    if payload and len(payload)>=3 and payload[:1] in (b'T',b'S') and all(c in b'0123456789abcdefABCDEF' for c in payload[1:3]):
        return payload.decode("ascii", errors="replace"), None
    return None, f"unexpected stop reply: {payload!r}"


def parse_process_info_pid(data: bytes) -> Tuple[Optional[int], Optional[str]]:
    """Parse qProcessInfo response to extract PID from strict 'pid:' field.

    The PID is hexadecimal (e.g. 'pid:2a;' means 42). Only matches the
    'pid:' field at the start of a segment, not arbitrary numbers.
    """
    if is_error(data):
        return None, f"error in process info: {data!r}"
    payload, err = decode_packet(data)
    if err:
        return None, f"decode failed: {err}"
    text = payload.decode("ascii", errors="replace")
    import re
    # Strict: pid followed by colon and hex digits, terminated by ; or end
    pid_match = re.search(r'(?:^|;)pid:([0-9a-fA-F]+)(?:;|$)', text)
    if pid_match:
        try:
            return int(pid_match.group(1), 16), None
        except ValueError:
            return None, f"invalid hex PID: {pid_match.group(1)}"
    return None, f"could not find strict pid: field in: {text[:200]}"


class RspStreamReader:
    """Streaming RSP reader that handles fragmented packets from a ServiceConnection.

    Reads byte-by-byte (or small chunks) to avoid waiting for fixed-size buffers.
    Skips ACK bytes but never treats them as success. Assembles complete packets
    terminated by '#' + 2 hex checksum digits.
    """

    def __init__(self, connection, timeout: float = 15.0):
        self._conn = connection
        self._timeout = timeout
        self._buffer = bytearray()

    async def _recv_chunk(self) -> bytes:
        """Read available data without blocking for a specific size."""
        try:
            # Try recv_any first (non-blocking style), fall back to recvall(1)
            data = await self._conn.recv_any(4096)
            return data
        except Exception:
            # Fallback: read one byte at a time
            try:
                return await self._conn.recvall(1)
            except Exception:
                return b""

    async def read_packet(self) -> Tuple[Optional[bytes], Optional[str]]:
        """Read a complete RSP packet, skipping ACKs.

        Returns (payload, error_message). Error if malformed or timeout.
        """
        import asyncio
        deadline = asyncio.get_event_loop().time() + self._timeout

        while True:
            # Check for complete packet in buffer: $...#XX
            pkt = self._try_extract_packet()
            if pkt is not None:
                payload, err = pkt
                if err:
                    return None, err
                return payload, None

            # Need more data
            if asyncio.get_event_loop().time() > deadline:
                return None, "timeout waiting for RSP packet"

            chunk = await asyncio.wait_for(self._recv_chunk(), max(.001,deadline-asyncio.get_event_loop().time()))
            if not chunk:
                # Connection closed or no data
                if not self._buffer:
                    return None, "connection closed / no data"
                # Try to extract what we have
                pkt = self._try_extract_packet()
                if pkt is not None:
                    return pkt
                return None, f"incomplete packet at EOF: {bytes(self._buffer[:50])!r}"

            self._buffer.extend(chunk)
            if len(self._buffer)>65536:return None,'RSP packet exceeds size limit'

    def _try_extract_packet(self) -> Optional[Tuple[Optional[bytes], Optional[str]]]:
        """Try to extract a complete packet from buffer. Skip leading ACKs."""
        # Skip leading ACK bytes
        while self._buffer and self._buffer[0:1] == b"+":
            self._buffer = self._buffer[1:]

        if not self._buffer:
            return None

        # Must start with '$'
        if self._buffer[0:1] != b"$":
            # Could be error response like 'E01'
            if self._buffer[0:1] == b"E":
                return None, f"error response: {bytes(self._buffer[:20])!r}"
            return None, f"unexpected data: {bytes(self._buffer[:20])!r}"

        # Find '#' separator after position 0
        hash_idx = -1
        for i in range(1, len(self._buffer)):
            if self._buffer[i:i+1] == b"#":
                hash_idx = i
                break

        if hash_idx < 0:
            return None  # Incomplete, need more data

        # Need at least 2 more bytes after '#' for checksum
        if hash_idx + 3 > len(self._buffer):
            return None  # Incomplete checksum

        payload = bytes(self._buffer[1:hash_idx])
        checksum_str = bytes(self._buffer[hash_idx+1:hash_idx+3]).decode("ascii", errors="replace")
        expected = compute_checksum(payload)

        # Consume the packet from buffer
        self._buffer = self._buffer[hash_idx+3:]

        if checksum_str != expected:
            return None, f"checksum mismatch: expected={expected} actual={checksum_str}"

        return payload, None
