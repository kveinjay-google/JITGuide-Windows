"""Exercise cancellation and retry without launching a Windows installer."""
from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication

from jitguide.driver_setup import DriverSetup


@pytest.fixture
def installer():
    app = QApplication.instance() or QApplication([])
    setup = DriverSetup()
    results = []
    setup.finished.connect(lambda ok, message: results.append(ok))
    process = MagicMock(spec=QProcess)
    process.state.return_value = QProcess.NotRunning
    with patch.object(setup, "process", process), patch("pathlib.Path.mkdir"), \
            patch("jitguide.driver_setup.shutil.which", return_value="winget.exe"):
        setup.start()
        process.state.return_value = QProcess.Running
        try:
            yield setup, process, results
        finally:
            setup.close()


def test_cancel_then_retry_waits_for_exit_and_does_not_kill_new_run(installer):
    setup, process, results = installer
    setup.cancel()
    process.terminate.assert_called_once()
    assert not setup.active and setup._kill_timer.isActive()
    setup.start()
    process.start.assert_called_once()
    assert results == [False, False]

    process.state.return_value = QProcess.NotRunning
    setup._done(0, QProcess.NormalExit)
    assert not setup._kill_timer.isActive() and results == [False, False]
    setup.start()
    process.state.return_value = QProcess.Running
    assert setup.active and process.start.call_count == 2
    setup._kill_timer.timeout.emit()
    process.kill.assert_not_called()
    process.state.return_value = QProcess.NotRunning
    setup._done(0, QProcess.NormalExit)
    assert results == [False, False, True]


def test_timeout_kills_unresponsive_process_without_duplicate_completion(installer):
    setup, process, results = installer
    setup.timer.timeout.emit()
    assert not setup.timer.isActive() and setup._kill_timer.isActive()
    setup._kill_timer.timeout.emit()
    process.kill.assert_called_once()
    process.state.return_value = QProcess.NotRunning
    setup._done(1, QProcess.CrashExit)
    assert results == [False]
