"""Tests for RSP packet framing, checksum, streaming, and parsing."""
import pytest
from jitguide.rsp import (
    compute_checksum, encode_packet, decode_packet,
    is_ack, is_error, parse_stop_reply, parse_process_info_pid,
)


class TestComputeChecksum:
    def test_simple_payload(self):
        assert compute_checksum(b"QStartNoAckMode") == f"{sum(b'QStartNoAckMode') % 256:02x}"

    def test_empty_payload(self):
        assert compute_checksum(b"") == "00"

    def test_all_zeros(self):
        assert compute_checksum(b"\x00\x00\x00") == "00"

    def test_wrap_around(self):
        # Sum of bytes(range(256)) = 32640, 32640 % 256 = 128 = 0x80
        payload = bytes(range(256))
        assert compute_checksum(payload) == "80"


class TestEncodeDecodePacket:
    def test_roundtrip(self):
        payload = b"vAttach;1a2b"
        encoded = encode_packet(payload)
        assert encoded.startswith(b"$")
        assert b"#" in encoded
        decoded, err = decode_packet(encoded)
        assert err is None
        assert decoded == payload

    def test_encode_format(self):
        payload = b"test"
        encoded = encode_packet(payload)
        expected_checksum = compute_checksum(payload)
        assert encoded == b"$" + payload + b"#" + expected_checksum.encode()

    def test_decode_missing_start(self):
        _, err = decode_packet(b"no_dollar_sign#00")
        assert err is not None
        assert "missing start marker" in err

    def test_decode_missing_separator(self):
        _, err = decode_packet(b"$nopound")
        assert err is not None

    def test_decode_checksum_mismatch(self):
        _, err = decode_packet(b"$test#ff")
        assert err is not None
        assert "checksum mismatch" in err

    def test_decode_empty(self):
        _, err = decode_packet(b"")
        assert err is not None

    def test_decode_missing_checksum(self):
        _, err = decode_packet(b"$test#")
        assert err is not None


class TestIsAck:
    def test_plus_is_ack(self):
        assert is_ack(b"+") is True

    def test_not_ack(self):
        assert is_ack(b"$OK#00") is False
        assert is_ack(b"") is False
        assert is_ack(b"++") is False


class TestIsError:
    def test_e_prefix_is_error(self):
        assert is_error(b"E01") is True

    def test_empty_is_error(self):
        assert is_error(b"") is True

    def test_normal_not_error(self):
        assert is_error(b"$OK#00") is False
        assert is_error(b"+") is False


class TestParseStopReply:
    def test_valid_T_stop(self):
        payload = b"T05thread:1;"
        packet = encode_packet(payload)
        info, err = parse_stop_reply(packet)
        assert err is None
        assert info is not None

    def test_valid_S_stop(self):
        payload = b"S01signal:5;"
        packet = encode_packet(payload)
        info, err = parse_stop_reply(packet)
        assert err is None
        assert info is not None

    def test_error_reply(self):
        info, err = parse_stop_reply(b"E01")
        assert info is None
        assert err is not None

    def test_invalid_packet(self):
        info, err = parse_stop_reply(b"garbage")
        assert info is None
        assert err is not None

    def test_non_TS_prefix_rejected(self):
        payload = b"X05something"
        packet = encode_packet(payload)
        info, err = parse_stop_reply(packet)
        assert info is None
        assert err is not None


class TestParseProcessInfoPid:
    def test_hex_pid_with_semicolons(self):
        # Standard format: pid:2a;name:...
        payload = b"pid:2a;name:74657374;"
        packet = encode_packet(payload)
        pid, err = parse_process_info_pid(packet)
        assert err is None
        assert pid == 42  # 0x2a = 42

    def test_hex_pid_uppercase(self):
        payload = b"pid:FF;"
        packet = encode_packet(payload)
        pid, err = parse_process_info_pid(packet)
        assert err is None
        assert pid == 255

    def test_pid_at_end_without_trailing_semicolon(self):
        payload = b"name:test;pid:1a"
        packet = encode_packet(payload)
        pid, err = parse_process_info_pid(packet)
        assert err is None
        assert pid == 26

    def test_no_pid_field(self):
        payload = b"name:test;version:1.0"
        packet = encode_packet(payload)
        pid, err = parse_process_info_pid(packet)
        assert pid is None
        assert err is not None

    def test_arbitrary_number_not_matched(self):
        # Should NOT match random numbers in text
        payload = b"info:12345;data:xyz"
        packet = encode_packet(payload)
        pid, err = parse_process_info_pid(packet)
        assert pid is None
        assert err is not None

    def test_error_response(self):
        pid, err = parse_process_info_pid(b"E01")
        assert pid is None
        assert err is not None
