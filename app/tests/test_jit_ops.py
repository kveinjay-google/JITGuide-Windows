"""Tests for JIT execution logic with streaming transport."""
import asyncio
import pytest
from jitguide.rsp import encode_packet
from jitguide.jit_ops import execute_jit_attach, JitResult


class FakeTransport:
    """Simulates a ServiceConnection that sends fragmented RSP responses."""
    def __init__(self, pid_hex='2a', bad_checksum=False, wrong_pid=False):
        self.buffer = b''
        self.sent = []
        self.pid_hex = pid_hex
        self.bad_checksum = bad_checksum
        self.wrong_pid = wrong_pid

    async def sendall(self, data):
        self.sent.append(data)
        if data == b'+':
            return
        # Parse payload from packet
        payload = data[1:data.index(b'#')]
        if payload == b'QStartNoAckMode':
            reply = b'+' + encode_packet(b'OK')
        elif payload.startswith(b'vAttach;'):
            reply = encode_packet(b'T05thread:1;')
        elif payload == b'qProcessInfo':
            actual_pid = '2b' if self.wrong_pid else self.pid_hex
            reply = encode_packet(f'pid:{actual_pid};name:test;'.encode())
        elif payload == b'D':
            reply = encode_packet(b'OK')
        else:
            reply = encode_packet(b'E01')

        if self.bad_checksum and payload.startswith(b'vAttach;'):
            # Corrupt the checksum
            reply = reply[:-2] + b'00'

        self.buffer += reply

    async def recvall(self, n):
        if len(self.buffer) < n:
            raise EOFError('not enough data')
        d, self.buffer = self.buffer[:n], self.buffer[n:]
        return d

    async def recv_any(self, n=4096):
        if not self.buffer:
            raise EOFError('closed')
        n = min(n, 3, len(self.buffer))
        d, self.buffer = self.buffer[:n], self.buffer[n:]
        return d

    async def close(self):
        pass


class TestJitAttachSuccess:
    def test_streaming_success(self):
        t = FakeTransport(pid_hex='2a')
        r = asyncio.run(execute_jit_attach(t, 42, 'com.test.app', timeout=1.0))
        assert r.debug_authorized is True
        assert r.hardware_verified is False
        assert r.pid == 42
        assert r.message != ""

    def test_hex_pid_uppercase(self):
        t = FakeTransport(pid_hex='FF')
        r = asyncio.run(execute_jit_attach(t, 255, 'com.test.app', timeout=1.0))
        assert r.debug_authorized is True

    def test_detach_sent_on_success(self):
        t = FakeTransport()
        asyncio.run(execute_jit_attach(t, 42, 'com.test.app', timeout=1.0))
        # D packet should be in sent
        assert any(x.startswith(b'$D#') for x in t.sent)


class TestJitAttachFailure:
    def test_bad_checksum_not_authorized(self):
        t = FakeTransport(bad_checksum=True)
        r = asyncio.run(execute_jit_attach(t, 42, 'com.test.app', timeout=1.0))
        assert r.debug_authorized is False

    def test_wrong_pid_not_authorized(self):
        t = FakeTransport(wrong_pid=True)
        r = asyncio.run(execute_jit_attach(t, 42, 'com.test.app', timeout=1.0))
        assert r.debug_authorized is False

    def test_wrong_pid_sends_detach(self):
        """After attach succeeds but PID mismatches, D must be sent to unblock."""
        t = FakeTransport(wrong_pid=True)
        r = asyncio.run(execute_jit_attach(t, 42, 'com.test.app', timeout=1.0))
        assert r.debug_authorized is False
        assert any(x.startswith(b'$D#') for x in t.sent), \
            "Must send D to unblock process on failure after attach"

    def test_error_response_not_authorized(self):
        """Error packets must never result in debug_authorized."""
        class ErrorTransport(FakeTransport):
            async def sendall(self, data):
                self.sent.append(data)
                if data == b'+':
                    return
                payload = data[1:data.index(b'#')]
                if payload == b'QStartNoAckMode':
                    self.buffer += encode_packet(b'E01')
                else:
                    self.buffer += encode_packet(b'E01')

        t = ErrorTransport()
        r = asyncio.run(execute_jit_attach(t, 42, 'com.test.app', timeout=1.0))
        assert r.debug_authorized is False

    def test_timeout_not_authorized(self):
        """Timeout must not produce debug_authorized."""
        class SlowTransport(FakeTransport):
            async def recv_any(self, n=4096):
                await asyncio.sleep(10)  # Simulate hang
                return b''

        t = SlowTransport()
        r = asyncio.run(execute_jit_attach(t, 42, 'com.test.app', timeout=0.2))
        assert r.debug_authorized is False
