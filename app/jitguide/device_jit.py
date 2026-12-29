"""Reviewed provider routing and real device attach; upstream pymobiledevice3 API only."""
import asyncio
from contextlib import asynccontextmanager
from jitguide.compat import resolve_compat,CompatMethod,parse_ios_version
from jitguide.errors import ErrorCode
from jitguide.jit_ops import execute_jit_attach

@asynccontextmanager
async def developer_provider(lockdown,udid,version):
 major,minor=(parse_ios_version(version)+(0,0))[:2]
 if major<17:
  yield lockdown;return
 if major==17 and minor<4:
  from pymobiledevice3.tunneld.api import get_tunneld_device_by_udid
  try:provider=await get_tunneld_device_by_udid(udid)
  except Exception as e:raise RuntimeError('此版本需要管理员隧道。请按帮助中的 iOS 17.0–17.3 步骤启动官方 tunneld，再重试。') from e
  if provider is None:raise RuntimeError('管理员隧道没有发现所选设备，请检查连接后重试。')
  try:yield provider
  finally:await provider.close()
 else:
  from pymobiledevice3.remote.rsd_tunnel import PreferredRsdTunnel
  async with PreferredRsdTunnel(serial=udid,autopair=False) as provider:yield provider

async def enable_for_app(udid,bundle_id):
 if not udid or not bundle_id:return {'error':'请先选择设备和应用。','code':ErrorCode.APP_NOT_FOUND}
 from pymobiledevice3.lockdown import create_using_usbmux
 from pymobiledevice3.services.installation_proxy import InstallationProxyService
 from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
 from pymobiledevice3.services.dvt.instruments.process_control import ProcessControl
 async with await create_using_usbmux(serial=udid,autopair=False) as lockdown:
  product=str(lockdown.all_values.get('ProductType',''))
  if not product.startswith(('iPhone','iPad','iPod')):return {'error':'未能确认是受支持的 iPhone/iPad/iPod，请重新读取设备信息。','code':ErrorCode.JIT_NOT_SUPPORTED}
  version=lockdown.product_version;compat=resolve_compat(version)
  if compat.method in (CompatMethod.UNSUPPORTED,CompatMethod.STIKDEBUG,CompatMethod.JITSERVER):return {'error':compat.notes,'code':ErrorCode.JIT_NOT_SUPPORTED}
  if not lockdown.paired:return {'error':'请先在设备上信任本机并完成配对。','code':ErrorCode.PAIR_FAILED}
  async with InstallationProxyService(lockdown) as proxy:apps=await proxy.get_apps(bundle_identifiers=[bundle_id])
  app=apps.get(bundle_id)
  if app is None:return {'error':'所选应用不在此设备上，请重新选择。','code':ErrorCode.APP_NOT_FOUND}
  if (app.get('Entitlements') or {}).get('get-task-allow') is not True:return {'error':'应用未授予调试权限，不能授权。请使用支持 JIT 的开发签名版本。','code':ErrorCode.APP_NOT_DEBUGGABLE}
  major=parse_ios_version(version)[0]
  if major>=16:
   from pymobiledevice3.services.mobile_image_mounter import MobileImageMounterService
   async with MobileImageMounterService(lockdown) as mounter:
    if await mounter.query_developer_mode_status() is not True:return {'error':'设备尚未开启开发者模式，请完成手机端开关和重启确认。','code':ErrorCode.DEVELOPER_MODE_OFF}
  async with developer_provider(lockdown,udid,version) as provider:
   async with DvtProvider(provider) as dvt, ProcessControl(dvt) as pc:
    pid=await pc.process_identifier_for_bundle_identifier(bundle_id);started=False;authorized=False
    if pid<=0:pid=await pc.launch(bundle_id=bundle_id,kill_existing=False,start_suspended=True);started=True
    if not isinstance(pid,int) or pid<=0:raise RuntimeError('设备未返回有效的应用进程。')
    try:
     name='com.apple.internal.dt.remote.debugproxy' if major>=17 else 'com.apple.debugserver.DVTSecureSocketProxy'
     conn=await provider.start_lockdown_developer_service(name)
     try:result=await execute_jit_attach(conn,pid,bundle_id,timeout=15)
     finally:await conn.close()
     authorized=result.debug_authorized
     data=result.to_dict()
     if not authorized:return {'error':result.message,'code':result.error_code,'data':data}
     return data
    finally:
     if started and not authorized:
      try:await asyncio.wait_for(pc.resume(pid),2)
      except Exception:pass
