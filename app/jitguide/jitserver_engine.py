"""Owned headless JITserver process; JSON IPC, USB-only, no phone companion."""
import asyncio,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ENGINE=ROOT/'bin/jitguide-jitserver-engine.exe'
# A device's app inventory is returned as one JSON line, potentially >64 KiB.
MAX_ENGINE_LINE = 4 * 1024 * 1024

async def request(action,udid='',**params):
    if not ENGINE.is_file():raise RuntimeError('缺少 JITserver 核心，请修复软件安装。')
    env=os.environ.copy();env['LOCALAPPDATA']=str(ROOT/'data');env['TEMP']=env['TMP']=str(ROOT/'data/tmp')
    (ROOT/'data/tmp').mkdir(parents=True,exist_ok=True)
    process = await asyncio.create_subprocess_exec(
        str(ENGINE), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, limit=MAX_ENGINE_LINE, env=env, cwd=str(ROOT),
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
    )
    job=None
    try:
        if os.name=='nt':
            import win32job,win32api,win32con
            job=win32job.CreateJobObject(None,'')
            limits=win32job.QueryInformationJobObject(job,win32job.JobObjectExtendedLimitInformation)
            limits['BasicLimitInformation']['LimitFlags']=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            win32job.SetInformationJobObject(job,win32job.JobObjectExtendedLimitInformation,limits)
            handle=win32api.OpenProcess(win32con.PROCESS_SET_QUOTA|win32con.PROCESS_TERMINATE,False,process.pid)
            try:win32job.AssignProcessToJobObject(job,handle)
            finally:handle.Close()
        process.stdin.write((json.dumps({'action':action,'udid':udid,**params})+'\n').encode());await process.stdin.drain()
        async def drain_logs():
            while line:=await process.stderr.readline():print('[JITserver] '+line.decode('utf-8',errors='replace').strip(),file=sys.stderr,flush=True)
        logs=asyncio.create_task(drain_logs())
        try:
            raw=await asyncio.wait_for(process.stdout.readline(),600 if action=='prepare' else 150)
            await asyncio.wait_for(process.wait(),5)
            result=json.loads(raw)
            if process.returncode!=0 or result.get('ok') is not True:raise RuntimeError(result.get('error') or 'JITserver 核心异常退出')
            return result['data']
        finally:
            if process.returncode is None:
                try:
                    process.stdin.write(b'cancel\n');await process.stdin.drain();await asyncio.wait_for(process.wait(),1)
                except (OSError,asyncio.TimeoutError):process.kill();await process.wait()
            logs.cancel()
            try:await logs
            except asyncio.CancelledError:pass
    finally:
        if process.returncode is None:process.kill();await process.wait()
        if job is not None:job.Close()

def resolve_script(bundle_id,name,choice='auto'):
    """UI hint only; native core rechecks entitlement and script independently."""
    if choice!='auto':return choice
    text=(bundle_id+' '+name).lower()
    if 'geode' in text:return 'geode'
    if 'macios' in text:return 'macios'
    if any(x in text for x in ('utm','dolphin','flycast','armsx2')):return 'legacy'
    if any(x in text for x in ('amethyst','melonx','melocaf','manic','dukex','applesauce','rpcs3','aetherps4','henge','husk','utsuro','xenios','andarium')):return 'universal'
    return None
