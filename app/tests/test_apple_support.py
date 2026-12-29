from unittest.mock import patch
import pytest
from jitguide import apple_support
from jitguide.driver_setup import DriverSetup, install_command, APPLE_DEVICES_ID
from PySide6.QtWidgets import QApplication

@pytest.mark.parametrize('driver,exists,status,install,start',[
    (True,True,'running',False,False),
    (True,True,'stopped',False,True),
    (False,True,'running',True,False),
    (True,False,'missing',True,False),
])
def test_probe_requires_usb_driver_and_mobile_service(driver,exists,status,install,start):
    with patch.object(apple_support,'driver_files_present',return_value=driver),patch.object(apple_support,'service_snapshot',return_value=(exists,status)):
        result=apple_support.probe_apple_support()
    assert result['needs_install']==install
    assert result['needs_start']==start

def test_uses_official_store_package_without_shell():
    cmd=install_command('winget.exe')
    assert APPLE_DEVICES_ID in cmd and 'msstore' in cmd
    assert '--download-directory' not in cmd

def test_missing_package_manager_is_not_success():
    app=QApplication.instance() or QApplication([])
    setup=DriverSetup();results=[];setup.finished.connect(lambda *args:results.append(args))
    with patch('jitguide.driver_setup.shutil.which',return_value=None):setup.start()
    assert results and results[0][0] is False and not setup.active
    setup.close()

def test_failed_and_cancelled_install_are_never_success():
    app=QApplication.instance() or QApplication([])
    setup=DriverSetup();results=[];setup.finished.connect(lambda *args:results.append(args))
    setup.active=True;setup.mode='install';setup._done(1602,None)
    assert results[-1][0] is False
    setup.active=True;setup.cancel();setup._done(0,None)
    assert len(results)==2 and results[-1][0] is False
    setup.close()

def test_startup_checks_automatically_and_installs_missing_components_once():
    from jitguide.ui.main_window import MainWindow
    app=QApplication.instance() or QApplication([])
    with patch('jitguide.ui.main_window.QTimer.singleShot') as scheduled:
        window=MainWindow()
        assert scheduled.call_args.args[1]==window._auto.queue
        window._state.set_env_check(False,'missing')
        window._state.evidence(1).data={'apple_support':{'needs_install':True,'architecture_supported':True}}
        with patch.object(window._driver_setup,'start') as start:
            window._on_state_changed()
            scheduled.call_args.args[1]()
            start.assert_called_once_with('install')
            window._on_driver_finished(True,'installer exited')
            assert not window._state.step_passed(1)
            assert scheduled.call_args.args[1]==window._controller.do_ping
            scheduled.reset_mock();window._on_state_changed();scheduled.assert_not_called()
        window.close()

def test_healthy_drivers_skip_installation():
    from jitguide.ui.main_window import MainWindow
    app=QApplication.instance() or QApplication([])
    with patch('jitguide.ui.main_window.QTimer.singleShot') as scheduled:
        window=MainWindow();scheduled.reset_mock()
        window._state.set_env_check(True,'ready')
        window._state.evidence(1).data={'apple_support':{'needs_install':False,'needs_start':False,'architecture_supported':True}}
        window._on_state_changed();scheduled.assert_not_called();window.close()
