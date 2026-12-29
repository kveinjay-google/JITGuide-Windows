"""Tests for compatibility matrix and version routing."""
import pytest
from jitguide.compat import (
    parse_ios_version, resolve_compat, CompatMethod,
    IOS_14_TO_16, IOS_17_0_TO_17_3, IOS_17_4_TO_18,
    IOS_19_TO_25, IOS_26_TO_27, IOS_UNKNOWN,
)


class TestParseIosVersion:
    def test_simple_version(self):
        assert parse_ios_version("17.2.1") == (17, 2, 1)

    def test_two_part_version(self):
        assert parse_ios_version("18.0") == (18, 0)

    def test_single_part(self):
        assert parse_ios_version("17") == (17,)

    def test_invalid_version(self):
        assert parse_ios_version("abc") == (0,)

    def test_empty_version(self):
        assert parse_ios_version("") == (0,)

    def test_whitespace_stripped(self):
        assert parse_ios_version("  17.2  ") == (17, 2)


class TestResolveCompat:
    def test_ios_14_traditional(self):
        entry = resolve_compat("14.0")
        assert entry.method == CompatMethod.TRADITIONAL_LOCKDOWN
        assert entry.needs_developer_mode is False

    def test_ios_16_developer_mode_needed(self):
        entry = resolve_compat("16.5")
        assert entry.method == CompatMethod.TRADITIONAL_LOCKDOWN
        assert entry.needs_developer_mode is True

    def test_ios_17_0_legacy_admin(self):
        entry = resolve_compat("17.0")
        assert entry.method == CompatMethod.LEGACY_DEBUG
        assert entry.needs_admin is True
        assert entry.version_range == IOS_17_0_TO_17_3

    def test_ios_17_3_legacy_admin(self):
        entry = resolve_compat("17.3.1")
        assert entry.method == CompatMethod.LEGACY_DEBUG
        assert entry.needs_admin is True

    def test_ios_17_4_user_space(self):
        entry = resolve_compat("17.4")
        assert entry.method == CompatMethod.USER_SPACE
        assert entry.needs_admin is False

    def test_ios_18_user_space(self):
        entry = resolve_compat("18.0")
        assert entry.method == CompatMethod.USER_SPACE
        assert entry.needs_admin is False

    def test_ios_19_unsupported(self):
        entry = resolve_compat("19.0")
        assert entry.method == CompatMethod.UNSUPPORTED

    def test_ios_25_unsupported(self):
        entry = resolve_compat("25.0")
        assert entry.method == CompatMethod.UNSUPPORTED

    def test_ios_26_stikdebug(self):
        entry = resolve_compat("26.0")
        assert entry.method == CompatMethod.JITSERVER
        assert entry.needs_admin is False

    def test_ios_27_stikdebug(self):
        entry = resolve_compat("27.0")
        assert entry.method == CompatMethod.JITSERVER

    def test_ios_28_unsupported(self):
        entry = resolve_compat("28.0")
        assert entry.method == CompatMethod.UNSUPPORTED

    def test_ios_13_unsupported(self):
        entry = resolve_compat("13.0")
        assert entry.method == CompatMethod.UNSUPPORTED

    def test_unknown_version(self):
        entry = resolve_compat("abc")
        assert entry.method == CompatMethod.UNSUPPORTED
        assert entry.version_range == IOS_UNKNOWN

    def test_empty_version(self):
        entry = resolve_compat("")
        assert entry.method == CompatMethod.UNSUPPORTED
