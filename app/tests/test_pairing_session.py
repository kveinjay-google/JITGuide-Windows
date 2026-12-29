import asyncio
from unittest.mock import patch
from jitguide.worker import pair_device

class Lock:
    def __init__(self,paired):
        self.paired=paired;self.calls=[];self.all_values={}
    async def __aenter__(self):return self
    async def __aexit__(self,*args):pass
    async def pair(self,timeout):self.calls.append('pair')
    async def validate_pairing(self):
        assert not self.paired,'duplicate StartSession'
        self.calls.append('validate');self.paired=True;return True

def test_existing_factory_session_is_reused():
    lock=Lock(True)
    async def create(**kw):return lock
    with patch('pymobiledevice3.lockdown.create_using_usbmux',create):
        result=asyncio.run(pair_device('test-device'))
    assert result['paired'] and lock.calls==[]

def test_new_pair_starts_exactly_one_session():
    lock=Lock(False)
    async def create(**kw):return lock
    with patch('pymobiledevice3.lockdown.create_using_usbmux',create):
        result=asyncio.run(pair_device('test-device'))
    assert result['paired'] and lock.calls==['pair','validate']

def test_automatic_recheck_never_creates_a_new_pairing_prompt():
    lock=Lock(False)
    async def create(**kw):return lock
    with patch('pymobiledevice3.lockdown.create_using_usbmux',create):
        result=asyncio.run(pair_device('test-device',check_only=True))
    assert 'error' in result and lock.calls==[]
