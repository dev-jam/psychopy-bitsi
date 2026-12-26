# Copyright (C) 2016-2026 Bob Rosbag <mail@bobrosbag.nl>
# SPDX-License-Identifier: GPL-3.0-or-later

"""The hardware classes with a simulated box (conftest.py)."""

import contextlib
import sys
import threading
import time
import types

import pytest
import serial
from psychopy import core
from psychopy.hardware.manager import DeviceManager
from serial.tools import list_ports
from serial.tools.list_ports_common import ListPortInfo

from psychopy_radboudbox import portcheck
from psychopy_radboudbox.radboudbox import (RadboudboxButtonGroup,
                                            RadboudboxDevice,
                                            RadboudboxError,
                                            RadboudboxSoundSensorGroup)

from conftest import ID_2014, ID_SIMPLE, FakeSerial

PORT = '/dev/fakebox0'


def wait_for(condition, timeout=1.0):
    end = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(0.005)
    return True


def test_open_extended_keeps_id_string(fake_box):
    fake_box(PORT)
    device = RadboudboxDevice(port=PORT)
    assert device.idString == 'BITSI_extend mode, Ready! w:2018'
    assert device.portInfo['id_string'] == device.idString
    assert device.portInfo['port'] == PORT
    assert device._thread.is_alive()
    device.close()
    assert not device._thread.is_alive()


def test_mode_mismatch_is_an_error(fake_box):
    fake_box(PORT, id_string=ID_SIMPLE)
    with pytest.raises(RadboudboxError, match='simple mode'):
        RadboudboxDevice(port=PORT, extendedMode=True)


def test_missing_id_string_warns_and_opens(fake_box):
    fake_box(PORT, id_string=None)
    device = RadboudboxDevice(port=PORT)
    assert device.idString == 'USB serial timeout'
    device.close()


@pytest.mark.parametrize('port', [PORT, ''])
def test_box_that_restarts_is_awaited(fake_box, monkeypatch, port):
    """A BITSI 2018 is gone for a moment after its port was closed."""
    from rusocsci import utils
    monkeypatch.setattr(utils, 'serialList', lambda: list(FakeSerial.boxes))
    timer = threading.Timer(0.5, fake_box, (PORT,))
    timer.start()
    try:
        device = RadboudboxDevice(port=port)
    finally:
        timer.join()
    assert device.port == PORT
    device.close()


def test_box_goes_away_while_it_is_opened(fake_box, monkeypatch):
    fake_box(PORT)
    lost = []

    def set_dtr(self, value, original=FakeSerial.setDTR):
        if not lost:
            lost.append(True)
            raise serial.SerialException('device disconnected')
        original(self, value)
    monkeypatch.setattr(FakeSerial, 'setDTR', set_dtr)
    device = RadboudboxDevice(port=PORT)
    assert lost and device.idString == 'BITSI_extend mode, Ready! w:2018'
    device.close()


@pytest.mark.parametrize('seconds, opens', [(0.5, True), (60, False)])
def test_port_that_cannot_be_opened_yet(fake_box, monkeypatch, seconds, opens):
    """Just after the box is back its port is there, but opening it fails."""
    fake_box(PORT)
    init = FakeSerial.__init__
    end = time.monotonic() + seconds

    def not_yet(self, port, *args, **kwargs):
        if time.monotonic() < end:
            raise serial.SerialException(f'could not open port {port}: '
                                         f'Permission denied')
        init(self, port, *args, **kwargs)
    monkeypatch.setattr(FakeSerial, '__init__', not_yet)
    start = time.monotonic()
    if opens:
        assert RadboudboxDevice(port=PORT).idString
        return
    with pytest.raises(RadboudboxError, match='Could not open port'):
        RadboudboxDevice(port=PORT)
    assert time.monotonic() - start < 4


def test_box_keeps_going_away(fake_box, monkeypatch):
    fake_box(PORT)

    def set_dtr(self, value):
        raise serial.SerialException('device disconnected')
    monkeypatch.setattr(FakeSerial, 'setDTR', set_dtr)
    with pytest.raises(RadboudboxError, match='Could not access.*'
                                              'disconnected'):
        RadboudboxDevice(port=PORT)


def test_missing_port_is_an_error(fake_box):
    with pytest.raises(RadboudboxError, match='Could not open port.*'
                       'Serial ports of this computer: '):
        RadboudboxDevice(port='/dev/nothing')


def windows(monkeypatch, ports, ports_of_drivers):
    """Windows with these devices (port, serial number), and the ports that
    the drivers made (None: can't be read).
    """
    found = []
    for port, serial_number in ports:
        info = ListPortInfo(port, skip_link_detection=True)
        info.vid, info.pid, info.serial_number = 0x16C0, 0x0483, serial_number
        info.description = f'USB Serial Device ({port})'
        found.append(info)
    monkeypatch.setattr(list_ports, 'comports', lambda: found)
    names = list(ports_of_drivers or ())

    def open_key(key, path):
        if ports_of_drivers is None:
            raise PermissionError(path)
        return contextlib.nullcontext()
    monkeypatch.setitem(sys.modules, 'winreg', types.SimpleNamespace(
        HKEY_LOCAL_MACHINE=None, OpenKey=open_key,
        QueryInfoKey=lambda key: (0, len(names), 0),
        EnumValue=lambda key, i: (f'device{i}', names[i], 1)))
    monkeypatch.setattr(portcheck, 'sys',
                        types.SimpleNamespace(platform='win32'))


def test_two_devices_with_one_name(fake_box, monkeypatch):
    fake_box('COM3')
    windows(monkeypatch, [('COM3', '1'), ('COM3', '2')], ['COM3'])
    with pytest.raises(RadboudboxError, match='More than one device has the '
                                              'port name COM3'):
        RadboudboxDevice(port='COM3')


@pytest.mark.parametrize('ports_of_drivers, message', [
    (['COM1', 'COM5'], 'Windows shows the Radboud Buttonbox as COM3'),
    (['COM3'], 'Could not open port COM3'),
    (None, 'Could not open port COM3')])
def test_port_that_only_has_a_name(fake_box, monkeypatch, ports_of_drivers,
                                   message):
    windows(monkeypatch, [('COM3', '1')], ports_of_drivers)
    monkeypatch.setattr(portcheck, 'port_exists', lambda port: True)
    with pytest.raises(RadboudboxError, match=message):
        RadboudboxDevice(port='COM3')


@pytest.mark.parametrize('kwargs, message', [
    ({'extendedMode': 'yes'}, 'extendedMode'),
    ({'wrongPortSettings': 'ignore'}, 'wrongPortSettings'),
    ({'port': 3}, 'port should be'),
    ({'deviceId': '0'}, 'deviceId'),
    ({'port': PORT, 'deviceId': 0}, 'not both'),
])
def test_invalid_settings(fake_box, kwargs, message):
    with pytest.raises(RadboudboxError, match=message):
        RadboudboxDevice(**kwargs)


def test_timestamps_while_python_code_runs(fake_box):
    # The frame loop runs Python code; with Python's default switch
    # interval (5 ms) the reader timestamped about 5 ms late
    import sys
    import threading
    before = sys.getswitchinterval()
    box = fake_box(PORT)
    # Presses without releases, faster than anybody can
    buttons = RadboudboxButtonGroup(port=PORT, debounceTime=0)
    assert sys.getswitchinterval() == 0.0005
    stop = threading.Event()

    def busy():
        while not stop.is_set():
            sum(i * i for i in range(2000))
    thread = threading.Thread(target=busy, daemon=True)
    thread.start()
    errors = []
    for i in range(50):
        time.sleep(0.003 + (i % 7) * 0.001)
        sent = core.getTime()
        box.press('A')
        time.sleep(0.004)
        errors += [r.t - sent for r in buttons.getResponses()]
    stop.set()
    thread.join()
    assert len(errors) == 50
    assert max(errors) < 0.002
    buttons.parent.close()
    assert sys.getswitchinterval() == before


def test_buttons_timestamped_on_arrival(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)
    clock = core.Clock()
    buttons.resetTimer(clock)
    box.press('A')
    t_press = clock.getTime()
    box.press('b')
    # Read much later than the press, as a Builder component one frame on
    time.sleep(0.1)
    responses = buttons.getResponses()
    assert [(r.channel, r.value) for r in responses] == [(0, True),
                                                         (1, False)]
    assert abs(responses[0].t - t_press) < 0.02
    # Not the time of getResponses()
    assert clock.getTime() - responses[0].t > 0.08


def press_with_bounce(box, bounce='aA'):
    """The first contact, and a bounce of 3 ms."""
    box.press('A')
    for character in bounce:
        time.sleep(0.003)
        box.press(character)


def test_debounce_time_is_on_by_default(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)
    assert buttons.debounceTime == 10
    # Read together: one time, also on a busy computer
    box.press('AaA')
    time.sleep(0.05)
    assert [r.value for r in buttons.getResponses()] == [True]


def test_bounces_stay_without_debounce_time(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT, debounceTime=0)
    press_with_bounce(box)
    time.sleep(0.05)
    assert [r.value for r in buttons.getResponses()] == [True, False, True]


def test_debounce_time_drops_bounces(fake_box):
    box = fake_box(PORT)
    # Much more than the sleeps of a busy computer
    buttons = RadboudboxButtonGroup(port=PORT, debounceTime=100)
    clock = core.Clock()
    buttons.resetTimer(clock)
    t_press = clock.getTime()
    press_with_bounce(box)
    # Every frame, as a component
    responses = []
    end = time.monotonic() + 0.2
    while time.monotonic() < end:
        responses += buttons.getResponses()
        time.sleep(0.001)
    assert [(r.channel, r.value) for r in responses] == [(0, True)]
    assert abs(responses[0].t - t_press) < 0.02
    assert buttons.getState(0) is True
    # The release that comes later
    box.press('a')
    time.sleep(0.05)
    assert [r.value for r in buttons.getResponses()] == [False]


def test_real_release_soon_after_the_press(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT, debounceTime=100)
    clock = core.Clock()
    buttons.resetTimer(clock)
    box.press('A')
    time.sleep(0.02)
    t_release = clock.getTime()
    box.press('a')
    time.sleep(0.02)
    assert [r.value for r in buttons.getResponses()] == [True]
    assert wait_for(lambda: buttons.getState(0) is False)
    released, = buttons.getResponses()
    assert abs(released.t - t_release) < 0.02


@pytest.mark.parametrize('clear', [
    lambda buttons: buttons.clearResponses(),
    lambda buttons: buttons.parent.clearEvents()])
def test_bounce_after_the_responses_were_cleared(fake_box, clear):
    """The next component starts between a press and its bounce."""
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT, debounceTime=100)
    box.press('A')
    time.sleep(0.01)
    clear(buttons)
    box.press('a')
    time.sleep(0.01)
    box.press('A')
    time.sleep(0.15)
    assert buttons.getResponses() == []


@pytest.mark.parametrize('value', [-1, 101, '10', None, True])
def test_wrong_debounce_time(fake_box, value):
    fake_box(PORT)
    with pytest.raises(RadboudboxError, match='debounceTime should be'):
        RadboudboxButtonGroup(port=PORT, debounceTime=value)


def test_reset_timer_when_interrupted(fake_box):
    """The computer does something else between the reads of the clocks."""
    fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)
    clock = core.Clock()
    exact = clock.getTime() - core.getTime()

    class Interrupted:
        reads = 0

        def getTime(self):
            t = clock.getTime()
            self.reads += 1
            if self.reads != 3:
                time.sleep(0.02)
            return t
    buttons.resetTimer(Interrupted())
    assert abs(buttons._timeAdjust - exact) < 0.005


def test_response_before_reset_timer_is_negative(fake_box):
    # A component that starts later, without discarding earlier responses
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)
    box.press('A')
    time.sleep(0.1)
    clock = core.Clock()
    buttons.resetTimer(clock)
    responses = buttons.getResponses()
    assert len(responses) == 1
    assert -0.12 < responses[0].t < -0.08


def test_get_responses_filters_state_and_channel(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)
    box.press('AaBbC')
    assert wait_for(lambda: buttons.parent._characters)
    time.sleep(0.02)
    presses = buttons.getResponses(state=True, channel=[0, 2])
    assert [r.channel for r in presses] == [0, 2]
    rest = buttons.getResponses()
    assert [(r.channel, r.value) for r in rest] == [(0, False), (1, True),
                                                    (1, False)]


def test_channels_limits_buttons(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT, channels=2)
    box.press('ABC')
    time.sleep(0.05)
    assert [r.channel for r in buttons.getResponses()] == [0, 1]


def test_clear_responses_drops_earlier(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)
    box.press('A')
    time.sleep(0.05)
    buttons.clearResponses()
    box.press('B')
    time.sleep(0.05)
    assert [r.channel for r in buttons.getResponses()] == [1]


def test_send_marker_extended_and_simple(fake_box):
    box = fake_box(PORT)
    device = RadboudboxDevice(port=PORT)
    device.sendMarker(5)
    assert bytes(box.written) == b'M\x05'
    device.close()
    box = fake_box('/dev/fakebox1', id_string=ID_SIMPLE)
    device = RadboudboxDevice(port='/dev/fakebox1', extendedMode=False)
    device.sendMarker(255)
    assert bytes(box.written) == b'\xff'
    device.close()


@pytest.mark.parametrize('value', [256, -1, True, '1', 1.0, None])
def test_send_marker_rejects(fake_box, value):
    fake_box(PORT)
    device = RadboudboxDevice(port=PORT)
    with pytest.raises(RadboudboxError, match='0 to 255'):
        device.sendMarker(value)
    device.close()


def test_commands(fake_box):
    box = fake_box(PORT)
    device = RadboudboxDevice(port=PORT)
    device.sendCommand('Tone')
    device.sendCommand('Pulse Time', 100)
    device.sendCommand('LEDs Input')
    assert bytes(box.written) == b'TXdLI'
    with pytest.raises(RadboudboxError, match='takes no value'):
        device.sendCommand('Tone', 3)
    with pytest.raises(RadboudboxError, match='0 to 255'):
        device.sendCommand('Marker Out', 300)
    with pytest.raises(RadboudboxError, match='Unknown command'):
        device.sendCommand('Beep')
    device.close()


def test_commands_need_extended_mode(fake_box):
    fake_box(PORT, id_string=ID_SIMPLE)
    device = RadboudboxDevice(port=PORT, extendedMode=False)
    with pytest.raises(RadboudboxError, match='extended mode'):
        device.sendCommand('Tone')
    device.close()


def test_pulse_needs_newer_firmware(fake_box):
    fake_box(PORT, id_string=ID_2014)
    device = RadboudboxDevice(port=PORT)
    with pytest.raises(RadboudboxError, match='2014 firmware'):
        device.sendCommand('Pulse Out', 3)
    device.close()


def test_analog_in_while_buttons_arrive(fake_box):
    box = fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)
    box.press('A')
    assert buttons.sendCommand('Analog In 2') == 512
    assert bytes(box.written) == b'A2'
    box.press('a')
    time.sleep(0.05)
    # The digits are not buttons
    assert [(r.channel, r.value) for r in buttons.getResponses()] == [
        (0, True), (0, False)]


def test_analog_in_2014_firmware_without_line_end(fake_box):
    fake_box(PORT, analog_answer=b'37')
    device = RadboudboxDevice(port=PORT)
    assert device.sendCommand('Analog In 1') == 37
    device.close()


def test_analog_in_without_answer(fake_box):
    fake_box(PORT, analog_answer=None)
    device = RadboudboxDevice(port=PORT)
    with pytest.raises(RadboudboxError, match='did not answer'):
        device.sendCommand('Analog In 1')
    device.close()


def test_sound_sensor_detects_after_clear(fake_box):
    box = fake_box(PORT)
    start = time.monotonic()
    voice = RadboudboxSoundSensorGroup(port=PORT, sensor='voice')
    # Calibrated: 1 s of silence
    assert time.monotonic() - start >= 1.0
    assert bytes(box.written) == b'CV'
    voice.clearResponses()
    assert bytes(box.written) == b'CVDV'
    box.press('SV')
    time.sleep(0.05)
    responses = voice.getResponses(state=True)
    assert [(r.channel, r.value) for r in responses] == [(0, True)]


def test_sound_sensor_needs_extended_mode(fake_box):
    fake_box(PORT, id_string=ID_SIMPLE)
    with pytest.raises(RadboudboxError, match='extended mode'):
        RadboudboxSoundSensorGroup(port=PORT, extendedMode=False)


def test_groups_share_the_box(fake_box):
    box = fake_box(PORT)
    buttons = DeviceManager.addDevice(
        deviceClass='psychopy_radboudbox.radboudbox.RadboudboxButtonGroup',
        deviceName='buttons', port=PORT)
    sound = DeviceManager.addDevice(
        deviceClass='psychopy_radboudbox.radboudbox.RadboudboxSoundSensorGroup',
        deviceName='sound', port='', calibrate=False)
    assert sound.parent is buttons.parent
    box.press('AS')
    time.sleep(0.05)
    # Each group gets its own characters, whichever reads first
    assert [r.value for r in sound.getResponses()] == [True]
    assert [r.channel for r in buttons.getResponses()] == [0]


def test_groups_with_other_extended_mode(fake_box):
    fake_box(PORT)
    RadboudboxButtonGroup(port=PORT)
    with pytest.raises(RadboudboxError, match='same extended mode'):
        RadboudboxButtonGroup(port=PORT, extendedMode=False)


def test_reader_error_is_raised_in_main_thread(fake_box):
    fake_box(PORT)
    buttons = RadboudboxButtonGroup(port=PORT)

    def broken_read(size=1):
        raise OSError('device disconnected')
    buttons.parent._box._device.read = broken_read
    assert wait_for(lambda: not buttons.parent._thread.is_alive())
    # Each call gives the cause, not only the first
    for call in (buttons.getResponses, buttons.getResponses,
                 lambda: buttons.sendMarker(0)):
        with pytest.raises(RadboudboxError, match='device disconnected'):
            call()


@pytest.mark.parametrize('extended', [True, False])
def test_write_error_names_the_box(fake_box, extended):
    fake_box(PORT, id_string=ID_2014 if extended else ID_SIMPLE)
    buttons = RadboudboxButtonGroup(port=PORT, extendedMode=extended)

    def broken_write(data):
        raise serial.SerialException('write failed: Input/output error')
    buttons.parent._box._device.write = broken_write
    calls = [lambda: buttons.sendMarker(1)]
    if extended:
        calls.append(lambda: buttons.sendCommand('Tone'))
    for call in calls:
        with pytest.raises(RadboudboxError, match=f'Writing to the Radboud '
                                                  f'Buttonbox on {PORT} '
                                                  f'failed: write failed'):
            call()


def test_available_devices_never_fail(monkeypatch):
    from serial.tools import list_ports

    def broken():
        raise OSError('no access')
    monkeypatch.setattr(list_ports, 'comports', broken)
    assert RadboudboxButtonGroup.getAvailableDevices() == []
