import asyncio
import sys
from pathlib import Path
from unittest.mock import AsyncMock,patch
import pytest
from jitguide.jitserver_engine import resolve_script,request
from jitguide.compat import resolve_compat,CompatMethod

def test_modern_ios_uses_desktop_engine():
    assert resolve_compat('27.3').method==CompatMethod.JITSERVER
    assert resolve_compat('27.3').needs_developer_mode

@pytest.mark.parametrize('name,script',[('UTM','legacy'),('DolphiniOS','legacy'),('Manic EMU','universal'),('Henge','universal'),('My Ordinary App',None)])
def test_script_matching_does_not_assume_every_app_supports_jit(name,script):
    assert resolve_script('example.app',name)==script

def test_missing_engine_never_reports_success():
    with patch('jitguide.jitserver_engine.ENGINE') as engine:
        engine.is_file.return_value=False
        with pytest.raises(RuntimeError,match='缺少'):asyncio.run(request('version'))


def test_large_app_inventory_crosses_default_stream_limit(tmp_path):
    # A local stub exercises real pipe framing and shutdown without any device.
    spawn = asyncio.create_subprocess_exec
    script = """
import json, sys
assert json.loads(sys.stdin.readline())['action'] == 'apps'
apps = [{'display_name': 'x' * 90, 'bundle_id': str(i)} for i in range(800)]
print(json.dumps({'ok': True, 'data': {'apps': apps}}))
"""

    async def launch(executable, **kwargs):
        return await spawn(executable, "-c", script, **kwargs)

    with patch("jitguide.jitserver_engine.ROOT", tmp_path), \
            patch("jitguide.jitserver_engine.ENGINE", Path(sys.executable)), \
            patch("asyncio.create_subprocess_exec", launch):
        result = asyncio.run(request("apps", "demo-device"))
    assert len(result["apps"]) == 800
    assert result["apps"][-1]["bundle_id"] == "799"

def test_new_worker_routes_to_actual_jitserver_core():
    from jitguide.worker import execute_jit,mount_developer_image,list_apps
    info=AsyncMock(return_value={'ios_version':'27.3'})
    native=AsyncMock(return_value={'engine':'JITserver'})
    async def run():
        with patch('jitguide.worker.get_device_info',info),patch('jitguide.jitserver_engine.request',native):
            await mount_developer_image('device');await list_apps('device');await execute_jit('device','example.app','legacy')
        assert native.await_args_list[0].args==('prepare','device')
        assert native.await_args_list[1].args==('apps','device')
        assert native.await_args_list[2].kwargs=={'bundle_id':'example.app','script':'legacy'}
    asyncio.run(run())
