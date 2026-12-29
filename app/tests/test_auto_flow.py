import time
from PySide6.QtWidgets import QApplication
from jitguide.ui.main_window import MainWindow
from jitguide.demo import create_demo_state,DemoScenario
from jitguide.models import DeviceInfo

APP=QApplication.instance() or QApplication([])
def pump(condition,timeout=4):
    end=time.monotonic()+timeout
    while not condition() and time.monotonic()<end:APP.processEvents();time.sleep(.005)
    APP.processEvents();assert condition()
def window(scenario='success'):
    w=MainWindow(is_demo=True,demo_state=create_demo_state(DemoScenario(scenario)),automatic=True)
    w.show();return w

def test_preparation_advances_without_any_click_but_never_selects_or_launches_app():
    w=window()
    try:
        pump(lambda:w._auto.blocked==6)
        assert all(w._state.step_passed(i) for i in range(1,6))
        assert w._state.current_step==6 and w._state.app_list
        assert w._state.selected_app is None and not w._state.step_passed(7)
        assert all(card.minimumHeight()>=76 for card in w._step_pages[6]._app_cards)
        assert all(b.property('phase')=='done' for b in w._nav_buttons[:5])
        assert all(b.text().startswith('✓') for b in w._nav_buttons[:5])
        w._on_select_app('com.example.jit');pump(lambda:w._state.current_step==7)
        assert not w._state.step_passed(7)
    finally:w.close()

def test_missing_developer_mode_stops_and_does_not_retry_in_a_tight_loop():
    w=window('developer_mode_off')
    try:
        pump(lambda:w._auto.blocked==4)
        generation=w._state.context_generation
        assert w._guidance.isVisible() and '开发者模式' in w._guidance_steps.text()
        for _ in range(15):APP.processEvents();time.sleep(.005)
        assert not w._state.busy and w._state.context_generation==generation
        assert not w._state.step_passed(5)
        w._controller._worker.scenario='success';w._auto.poll()
        pump(lambda:w._auto.blocked==6)
    finally:w.close()

def test_untrusted_device_stops_and_readonly_recheck_can_resume():
    w=window('untrusted')
    try:
        pump(lambda:w._auto.blocked==3)
        assert not w._state.step_passed(4)
        w._controller._worker.scenario='success';w._auto.poll();pump(lambda:w._auto.blocked==6)
    finally:w.close()

def test_no_device_is_polled_then_new_device_continues():
    w=window('no_device')
    try:
        pump(lambda:w._auto.blocked==2)
        assert w._state.selected_device is None
        w._controller._worker.scenario='success';w._auto.poll();pump(lambda:w._auto.blocked==6)
    finally:w.close()

def test_multiple_devices_require_explicit_selection():
    w=window()
    try:
        w._auto.pause();w._controller.start_worker();w._state.set_env_check(True)
        w._state.set_device_list([{'udid':'A'},{'udid':'B'}]);w._auto.scanned=True;w._auto.active=True;w._auto.queue()
        pump(lambda:w._auto.blocked==2)
        assert w._state.selected_device is None and '多台' in w._flow_status.text()
    finally:w.close()

def test_cancel_or_manual_review_pauses_automatic_actions():
    w=window()
    try:
        pump(lambda:w._auto.blocked==6);w._on_nav_click(3)
        assert not w._auto.active and w._state.current_step==3
        w._auto.poll();APP.processEvents();assert w._state.current_step==3
        w._auto.start();pump(lambda:w._state.current_step==6)
    finally:w.close()

def test_unsupported_version_stops_before_mounting_or_jit():
    w=window('not_supported')
    try:
        pump(lambda:w._auto.blocked==5)
        assert not w._state.step_passed(5) and not w._state.step_passed(7)
        assert '尚无' in w._flow_status.text()
    finally:w.close()

def test_sidebar_styles_and_repeated_list_refresh_keep_readable_card_space():
    w=window()
    try:
        pump(lambda:w._auto.blocked==6)
        page=w._step_pages[6];count=page._content_layout.count();cards=list(page._app_cards)
        for _ in range(8):page.refresh()
        assert page._content_layout.count()==count
        assert page._app_cards==cards
        style=w._nav_buttons[0].styleSheet()
        assert 'color:#1d1d1f' in style and 'color:#245b3b' in style and 'color:#ffffff' in style
    finally:w.close()

def test_execution_failure_keeps_instructions_visible_without_automatic_retry():
    w=window('failure')
    try:
        pump(lambda:w._auto.blocked==6);w._on_select_app('com.example.jit')
        pump(lambda:w._state.current_step==7);w._on_execute_jit();pump(lambda:w._auto.blocked==7)
        assert w._guidance.isVisible() and '兼容' in w._guidance_steps.text()
        generation=w._state.context_generation;w._auto.poll();APP.processEvents()
        assert w._state.context_generation==generation and not w._state.step_passed(7)
    finally:w.close()

def test_background_connection_poll_does_not_disable_the_search_page():
    w=window()
    try:
        pump(lambda:w._auto.blocked==6);page=w._step_pages[6];page._search.setText('example')
        signals=[];w._controller.busy_changed.connect(lambda busy,action:signals.append(busy))
        refreshes = []
        w._controller.state_changed.connect(lambda: refreshes.append(True))
        w._controller.do_detect_devices(background=True)
        assert w._state.busy and page.isEnabled() and True not in signals
        pump(lambda:not w._state.busy)
        assert page._search.text()=='example' and page.isEnabled()
        assert not refreshes
    finally:w.close()


def test_select_app_during_background_poll_releases_busy_and_advances():
    w = window()
    try:
        pump(lambda: w._auto.blocked == 6)
        w._controller.do_detect_devices(background=True)
        assert w._state.busy
        w._on_select_app('com.example.jit')
        pump(lambda: not w._state.busy and w._state.current_step == 7)
        assert w._state.selected_app.bundle_id == 'com.example.jit'
        assert w._step_pages[7].isEnabled()
        assert not w._state.step_passed(7)
    finally:
        w.close()


def test_background_poll_still_detects_disconnect():
    w = window()
    try:
        pump(lambda: w._auto.blocked == 6)
        w._controller._worker.scenario = 'disconnected'
        w._controller.do_detect_devices(background=True)
        pump(lambda: w._auto.blocked == 2)
        assert w._state.selected_device is None
        assert not w._state.app_list
    finally:
        w.close()


def test_search_filters_existing_cards_and_survives_inventory_refresh():
    w = window()
    try:
        pump(lambda: w._auto.blocked == 6)
        page = w._step_pages[6]
        cards = list(page._app_cards)
        for query in ('演示', '  EXAMPLE.JIT  ', 'JIT App'):
            page._search.setText(query)
            assert [card for card in cards if not card.isHidden()] == [cards[0]]
        page._search.setText('no-match')
        assert page._empty_label.isVisible()
        page._search.clear()
        assert page._app_cards == cards and all(not c.isHidden() for c in cards)
        page._search.setText('演示')
        w._state.set_apps(w._state.app_list[1:])
        page.refresh()
        assert page._empty_label.isVisible() and all(c.isHidden() for c in page._app_cards)
    finally:
        w.close()
