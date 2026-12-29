"""In-memory demonstration backend. It never starts Python workers or contacts devices."""
from PySide6.QtCore import QObject,Signal,QTimer
from jitguide.backend import BackendResponse
class DemoBackend(QObject):
 response_ready=Signal(object);error_occurred=Signal(object);process_finished=Signal(int);log_line=Signal(str)
 def __init__(self,scenario='success',**kwargs):super().__init__();self.scenario=scenario;self.running=False;self.epoch=0
 def start(self):self.running=True;return True
 def stop(self):self.running=False;self.epoch+=1
 def cancel(self):self.epoch+=1
 def send_request(self,request,timeout_ms=None):
  epoch=self.epoch
  def reply():
   if epoch!=self.epoch or not self.running:return
   cmd=request.command.value;data={'is_demo':True};status='success';msg='演示结果，不代表真机操作';code=''
   info={'udid':'DEMO-DEVICE-ONLY','name':'演示 iPhone','product_type':'iPhone Demo','ios_version':'28.0' if self.scenario=='not_supported' else '18.2'}
   apps=[{'bundle_id':'com.example.jit','display_name':'演示 JIT App','version':'1.0','debuggable':'yes'},{'bundle_id':'com.example.store','display_name':'普通 App（不可调试）','debuggable':'no'},{'bundle_id':'com.example.unknown','display_name':'权限未知 App','debuggable':'unknown'}]
   if cmd=='ping':data.update(pmd3_version='演示',usb_service_available=True)
   elif cmd=='detect_devices':
    devices=[] if self.scenario in ('no_device','disconnected') else [dict(info,connection_type='USB')];data.update(devices=devices,count=len(devices))
   elif cmd=='get_device_info':data.update(info)
   elif cmd=='pair_device':
    if self.scenario=='untrusted':status='fail';code='pair_failed';msg='演示：尚未在手机上点击信任。'
    else:data.update(paired=True,info=info)
   elif cmd=='check_developer_mode':data['developer_mode']='disabled' if self.scenario=='developer_mode_off' else 'enabled'
   elif cmd=='mount_developer_image':data['mounted']=True
   elif cmd=='list_apps':data.update(apps=apps,count=len(apps))
   elif cmd=='execute_jit':
    if self.scenario=='failure':status='fail';code='jit_attach_failed';msg='演示：目标应用拒绝调试授权。'
    else:data.update(debug_authorized=True,hardware_verified=False,pid=4242,bundle_id=request.params.get('bundle_id',''),message='演示授权完成，未操作真实设备。')
   self.response_ready.emit(BackendResponse(request_id=request.request_id,command=cmd,status=status,message=msg,data=data,error_code=code))
  QTimer.singleShot(30,reply)
