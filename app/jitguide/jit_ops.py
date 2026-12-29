"""JIT execution logic using correct pymobiledevice3 async APIs.

Implements the debug attach flow per REAL_API_NOTES:
- QStartNoAckMode -> payload OK (not just ACK), then skip ACK
- vAttach;<pidhex> -> stop reply T/S + two hex digits (any valid T/S accepted)
- qProcessInfo -> parse strict 'pid:' hex field and verify
- D -> OK confirm detach
- On ANY failure after attach, finally sends D to unblock the process
- Single total deadline, not per-step timeouts
- hardware_verified is ALWAYS false
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional

from jitguide.errors import ErrorCode
from jitguide.rsp import (
    encode_packet, decode_packet, is_ack, is_error,
    parse_stop_reply, parse_process_info_pid, RspStreamReader,
)


@dataclass
class JitResult:
    debug_authorized: bool = False
    hardware_verified: bool = False  # ALWAYS false per design
    user_confirmed: bool = False     # set separately if user confirms in-app
    pid: int = 0
    bundle_id: str = ""
    error_code: str = ""
    message: str = ""

    def to_dict(self) -> dict:
        return {
            "debug_authorized": self.debug_authorized,
            "hardware_verified": self.hardware_verified,
            "user_confirmed": self.user_confirmed,
            "pid": self.pid,
            "bundle_id": self.bundle_id,
            "error_code": self.error_code,
            "message": self.message,
        }


async def _safe_detach(conn) -> None:
    try:
        async with asyncio.timeout(.5):
            await conn.sendall(encode_packet(b"D"))
            await RspStreamReader(conn,timeout=.4).read_packet()
    except Exception:
        pass

async def execute_jit_attach(service_connection,pid:int,bundle_id:str,timeout:float=15.0)->JitResult:
    result=JitResult(bundle_id=bundle_id,pid=pid)
    attach_sent=False
    try:
        if not isinstance(pid,int) or pid<=0:raise ValueError('invalid target PID')
        async with asyncio.timeout(timeout):
            reader=RspStreamReader(service_connection,timeout=timeout)
            async def exchange(payload):
                await service_connection.sendall(encode_packet(payload))
                reply,error=await reader.read_packet()
                if error:raise ValueError(error)
                return reply
            if await exchange(b'QStartNoAckMode')!=b'OK':raise ValueError('NoAck negotiation was not accepted')
            await service_connection.sendall(b'+')
            attach_sent=True
            reply=await exchange(f'vAttach;{pid:x}'.encode())
            _,error=parse_stop_reply(encode_packet(reply))
            if error:raise ValueError(error)
            reply=await exchange(b'qProcessInfo')
            actual,error=parse_process_info_pid(encode_packet(reply))
            if error or actual!=pid:raise ValueError(error or 'PID mismatch')
            if await exchange(b'D')!=b'OK':raise ValueError('detach was not confirmed')
            result.debug_authorized=True
            result.message='调试授权完成，请在目标 App 确认 JIT；尚未进行机器端运行验证。'
    except asyncio.TimeoutError:
        result.error_code=ErrorCode.JIT_TIMEOUT;result.message='授权超时，请保持设备解锁后重试。'
    except Exception as error:
        result.error_code=ErrorCode.JIT_PROTOCOL_FAILED;result.message=f'授权未完成：{error}'
    finally:
        if attach_sent and not result.debug_authorized:await _safe_detach(service_connection)
    return result
