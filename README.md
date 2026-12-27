PsychoPy Plugin: BITSI
==========

*A PsychoPy plugin for the BITSI buttonbox of the Radboud University: button responses, sound and voice key, and stimulus synchronization triggers to data acquisition systems.*

Copyright (C) 2016-2026 Bob Rosbag

This plugin makes use of the RuSocSci python package developed by Wilbert van Ham. The BITSI (Radboud Buttonbox) is developed by Pascal de Water. The plugin started as the PsychoPy version of [opensesame-plugin-radboudbox](https://github.com/dev-jam/opensesame-plugin-radboudbox), and was called psychopy-radboudbox before version 0.3.0.

For OpenSesame there is [opensesame-plugin-bitsi](https://github.com/dev-jam/opensesame-plugin-bitsi). That plugin reads the box in a process of its own; this one reads it in a thread of the experiment (see [Timing](#foreground-and-background-items-are-not-needed-in-psychopy)).


## About

The Technical Support Group (Radboud University, Social Sciences) developed a USB Arduino based Buttonbox which can be used for time accurate (1ms) button press, voice key, sound key registration and sending parallel port like triggers.
Upper case A, B, C, D, E (, F, G, H) are used for key presses, and lower case a, b, c, d, e (, f, g, h) are used for key releases. Uppercase S is used for sound key detection and uppercase V for voice key.

For more information:

<https://tsgdoc.socsci.ru.nl/index.php/ButtonBox>


## What the plugin adds

The plugin works the way PsychoPy handles response hardware since 2026.1: a *device* is set up once in Builder's **Device Manager**, and components in a Routine use it by its label. The plugin adds:

- **Device backends** for PsychoPy's own components:
  - *BITSI buttonbox* for the **Button Box** component: buttons A-H are buttons 0-7; *Register button press on* Press is A-H, Release is a-h.
  - *BITSI sound/voice key* for the **Sound Sensor** component (extended mode).
- Two components (category I/O):
  - **BITSI Trigger** sends a trigger value when it starts and a stop value (default 0) when it stops, e.g. a 50 ms pulse. It replaces radboudbox_send_trigger with its pulse mode.
  - **BITSI Control** sends a control command when it starts (Calibrate Sound/Voice, Detect Sound/Voice, Marker Out, Pulse Out, Pulse Time, Analog Out 1/2, Tone, Analog In 1-4, LEDs Off/Input/Output; see the table in the README of opensesame-plugin-radboudbox for the firmware that has them). Analog In logs the answer as `[name].analogIn`. Calibrate waits 1 s (be silent): put it in a Routine of its own.
- Hardware classes for Coder (`psychopy_bitsi.bitsi`): `BitsiButtonGroup`, `BitsiSoundSensorGroup` and `BitsiDevice`.

The Trigger and Control components use a device of either backend; one box can have both a buttons device and a sound/voice key device (they share the port; set the same *Bitsi extended mode* for both).

Install:

    pip install psychopy-bitsi

or in PsychoPy: Tools > Plugins/packages manager. PsychoPy Studio can't install it yet: its plugin manager only offers the plugins registered in PsychoPy's plugin index and has no install from a file. The plugin needs Python 3.10 or later and the [RuSocSci](https://pypi.org/project/RuSocSci/) package, which is installed with it.

**PsychoPy version.** The Builder part needs PsychoPy 2026.1 or later: Device Manager's device backends got their current form (`psychopy.experiment.devices`) in 2026.1; in 2025.2 they named the device label differently. Tested with PsychoPy 2026.2.5: with a simulated box (Linux), and with a BITSI 2018 sound key in the Builder GUI (Debian trixie; see [Development](#development)); not yet confirmed on Windows, nor tested on macOS.


## Foreground and background items are not needed in PsychoPy

opensesame-plugin-radboudbox has a foreground item (radboudbox_collect_buttons_fg) and background items (bg_start, bg_wait, bg_stop); in opensesame-plugin-bitsi it is a setting of bitsi_collect_buttons. The PsychoPy plugin has neither, and doesn't need them:

- **OpenSesame** runs the items of a sequence one after another: an item that waits for a button holds up the next item, e.g. the stimulus. To collect buttons while a stimulus is shown, the plugin needed a thread that a start item starts and a wait or stop item ends.
- **PsychoPy** Builder runs all components of a Routine at the same time: each frame, every component checks its start and stop time and does its part (draw a stimulus, read responses). A Button Box component reads the box while a Text or Image component in the same Routine is shown. *Force end of Routine* gives the foreground behaviour (wait for the response); a start and a stop time give the background behaviour (collect for a time window, also while other stimuli change).

| OpenSesame item | PsychoPy |
|---|---|
| radboudbox_init | a device in Device Manager (port, Bitsi extended mode, Wrong port settings, Debounce time) |
| radboudbox_collect_buttons_fg | Button Box component, *Force end of Routine* on, duration empty |
| radboudbox_collect_buttons_bg_start/_wait/_stop | Button Box component with a start and stop time in the Routine of the stimuli; its duration is the timeout |
| radboudbox_send_trigger (pulse mode) | BITSI Trigger (start value, stop value 0, duration = pulse time) |
| radboudbox_send_control | BITSI Control |
| Detect Sound/Voice + collect S/V | Sound Sensor component (it starts detection itself) |

What stays in the background is the **reading**: the box sends no times, so a response is only as exact as the moment it is read. A Builder component asks for responses once per frame (16.7 ms at 60 Hz); timestamped then, a response would be up to a frame late. So `BitsiDevice` runs one reader thread per box for the whole experiment: it reads each character the moment it arrives and timestamps it then (`psychopy.core.getTime()`); the components get these timestamps, converted to their clock. The thread also keeps the answer of Analog In apart from the buttons, so Analog In works while buttons are collected.

**Timing.** The frame rate decides when a component *sees* a response (e.g. when *Force end of Routine* ends the Routine: at the next frame), not the time that is logged: `[name].rt` and the times of the Sound Sensor are the moments the characters arrived, as in the OpenSesame plugin. One thing in Python can delay the reader thread: a thread that runs Python code (the frame loop) keeps Python's interpreter lock for up to its *switch interval*, 5 ms by default. While a box is open, the plugin sets the switch interval to 0.5 ms (`sys.setswitchinterval()`; restored when the last box is closed, logged at level info). Measured with a simulated box and a busy Python thread: the timestamp was median 5.2 ms (max 5.4 ms) late with 5 ms, median 0.7 ms (max 0.9 ms) with 0.5 ms; without load 0.1 ms (max 0.3 ms). Not yet measured with a real box: the USB latency of the box comes on top (BITSI 2015: latency timer 1 ms, checked by the device).

**Bounces.** The contacts of a button can bounce: one press then gives several presses and releases within a few ms (on button E of one of our boxes 17 of 109 presses, within 6 ms). A bounce while pressing leaves the first press and its time right, but *Store* all then has an extra response, *Store* last a later time, and *Register on* release a release just after the press. A button can also bounce when it is released: a component that starts while the button is still down then gets a press that nobody made. *Debounce time* of the buttons in Device Manager (`debounceTime` in Coder; ms, default 10, 0 is off) drops a change of a button within this time of its previous change, together with the change that undoes it. The time of a press stays that of its first contact. A real press or release that is followed by nothing within this time is kept; the component gets it that much later, with its own time. The log (level exp) has a line for each bounce that was dropped.

Responses that span several Routines (start in one, end in a later one) are kept by the device: a Button Box component with *Discard previous* off also gets the responses that came before it started and that no component took, with their own times (before its start: negative). In Coder, `getResponses()` can be called at any moment.


## Builder

1. Device Manager (in Builder: Tools > Device Manager, or *Device manager* in the toolbar): add a device, choose *BITSI buttonbox*, give it a label, e.g. `bitsi`. *Port* empty takes the first buttonbox found. Devices are stored in the PsychoPy settings of each computer: set them up again on the lab computer, with the same label.
2. Add a **Button Box** component to the trial Routine and choose the device. *Allowed buttons*: e.g. `0, 1` for A and B (empty: all). *Correct answer*: a button number, e.g. `$corrAns` with 0 or 1 in the conditions file.
3. For a trigger at the stimulus onset: a **BITSI Trigger** component with the same start time as the stimulus and *Sync timing with screen refresh* on (the default): the value is sent at the flip that shows the stimulus.

**Known PsychoPy issues** (2026.2.5, also in the release and dev branches on GitHub; not of this plugin):

- The Button Box component saves `[name].rt` from an attribute it never fills: the reaction times in the data file stay empty. Add a Code component after it, *End Routine*: `thisExp.addData('buttonBox.rt', buttonBox.rt)` (with the name of the component).
- The Button Box component uses the first button device in Device Manager, whatever device is chosen. With only a BITSI device this doesn't matter; don't add a Keyboard Button Box device next to it.
- The Button Box component with *Store* first replaces button A by a later press, because its number is 0 (seen in 2026.2.5; the other buttons are right). With *Force end of Routine* on, only a press in the same frame can do that. With it off, use *Store* all and take the first one.
- The Sound Sensor component with *Store* first response keeps the last one.

**Testing without a box:** PsychoPy's own *Keyboard Button Box* backend of the Button Box component uses keys as buttons (the dummy mode of the OpenSesame plugin). The Trigger and Control components need a box.


## Demo: audio latency tester

`demo/bitsi_latency_audio_tester.psyexp` (in the repository, not in the pip package) is the PsychoPy version of the OpenSesame audio latency tester of the lab-validation-toolbox (`OpenSesame_-_latency_audio_tester_-_default_sampler_-_v12.4.osexp`): a beep of 2000 Hz (100 ms) plays from the speaker, the sound key of the box hears it and sends S, and the time between them is the audio latency. The six beep files and their conditions are those of the OpenSesame tester (2 channels; 16 and 32 bit; 48, 96 and 192 kHz).

Set up once on the lab computer, in Device Manager: a device *BITSI sound/voice key* with the label `soundkey`, *Key* sound, *Calibrate at the start* off (the tester calibrates after a key press, as the OpenSesame tester). Put the microphone of the sound key at the speaker.

The tester asks, as the OpenSesame one, for feedback on each trial (1 yes, 2 no) and N (1, 30, 100 or 300 beeps per condition), calibrates the sound key (be silent for 1 s), and then plays the beeps. Each trial: a Sound component plays the beep, a Sound Sensor component starts detection (Detect Sound) in the same frame and waits up to 1 s for S, and a Code component computes `audio_latency` (ms) = the time S arrived − the requested onset of the beep. Per trial, the data file has `audio_latency`, the statistics of the condition so far (`latency_mean`, `latency_std`, `latency_rms` (RMS of successive differences), `latency_min`, `latency_max`, `latency_range`, computed as in the OpenSesame tester), `n_trials`, `n_timeouts`, `speaker_sample_rate`, the session timer (`beeps_done`, `time_passed`, `time_left`), the system (`os_version`, `kernel`, `os_build`) and the box (`bitsi_type`, `bitsi_port`, `bitsi_id_string`, `bitsi_port_settings`, ...).

Differences with the OpenSesame tester:

- **Onset.** The latency is measured from the *requested* onset: the flip at which the Sound component plays the beep (`play(when=win)`: PsychoPy's audio library schedules the start for that moment). In the OpenSesame tester it is the moment the sampler item starts the sound. So here the latency is what is left after PsychoPy's own scheduling: ideally close to 0, plus the delay of the sound key.
- **Sample rate.** PsychoPy (2026, audio library ptb) opens one audio stream per sound card, at the card's default rate, and resamples each file to it when it is loaded. The six files therefore don't change the rate of the card, as they do with the OpenSesame default sampler; `speaker_sample_rate` in the data file is the rate that was used.
- **Audio library.** The tester uses PsychoPy's preference (*Audio library*, default ptb). The OpenSesame default sampler of the tester used PsychoPy's sound with sounddevice; set the preference to sounddevice to compare the same library.
- **Timeouts.** No S within 1 s is counted in `n_timeouts` and is not a latency (not in the statistics).
- **Feedback** of a trial is shown during the next trial; there is no processing latency (`processing_duration`).

**Timing columns.** `audio_latency` (ms) is measured from the moment the Sound component calls `beep.play()`, as the OpenSesame tester measures from the sampler; the statistics use it. Where that time goes: `play_to_flip` (from `play()` to the flip the beep is scheduled for; with sync with the screen refresh), `latency_from_flip` (from that flip to the S of the box), `ptb_start_after_play` (when Psychtoolbox says the beep really started, after `play()`, from its own status of the beep, PsychPortAudio `GetStatus`), `ptb_start_delay` (with sync only: how late Psychtoolbox started after the flip), `latency_from_ptb_start` (from that start to the S: the sound key, USB and the plugin's reader), `ptb_predicted_latency`, `ptb_xruns`, `ptb_sample_rate` (the rate the card runs at) and `sync` (yes/no). The Psychtoolbox columns are empty with another audio library than ptb. In the info dialog, *hamming* no loads the beep without the Sound component's hamming ramp, so it starts at full volume (the column `hamming`). With *Resample* off (a speaker in Device Manager), a file is played at the card's rate as it is: a file of another rate then sounds at another pitch and length.

Tested here only with a simulated box and a simulated speaker that the box hears 8 ms after the flip (`tests/test_demo.py`, 180 beeps): measured median 8.5 ms, never less than 8 ms. The plugin's own part of the error (the time S arrived − the time the simulated box sent it) was median 0.14 ms, 95% within 1.7 ms, max 4.0 ms, in a container with 4 virtual CPUs and software OpenGL (Xvfb), where the simulated box itself was up to 4.5 ms late. With a real box: pilot runs with a BITSI 2018 sound key on Debian trixie (see [Development](#development)); no lab test yet.


## Coder

```python
from psychopy import core
from psychopy.hardware import DeviceManager

buttons = DeviceManager.addDevice(
    deviceClass='psychopy_bitsi.bitsi.BitsiButtonGroup',
    deviceName='bitsi', port='', extendedMode=True)
clock = core.Clock()
buttons.resetTimer(clock)
buttons.clearResponses()
buttons.sendMarker(1)            # trigger value 1
core.wait(0.05)
buttons.sendMarker(0)
core.wait(2)
for response in buttons.getResponses(state=True):   # presses only
    print('ABCDEFGH'[response.channel], response.t)
print(buttons.sendCommand('Analog In 1'))
```

The Trigger and Control components use `BitsiSender(device='bitsi')`: its own status per component, and `sendMarker()` and `sendCommand()` of the device. `BitsiSoundSensorGroup(sensor='voice')` is the voice key: `clearResponses()` starts detection, the box then sends one response at the next sound. `BitsiDevice.portInfo` has the box and its port settings (the log variables of the OpenSesame plugin, without `bitsi_`).


## Buttonboxes

| | BITSI 2015 | BITSI 2018 |
|---|---|---|
| Board | Arduino Duemilanove, FTDI USB (0403:6001) | Teensy 3.6 (USB vendor 16C0) |
| Port on Linux | /dev/ttyUSB*, /dev/serial/by-id/usb-FTDI_* | /dev/ttyACM* |
| Simple mode | hold A+H while connecting | hold A+E while connecting |
| Extended mode | hold B+H while connecting | hold B+E while connecting |

**Mode.** The box stores its mode (simple or extended) itself. *Bitsi extended mode* of the device must match it: a box in the other mode sends wrong triggers. The device checks this with the ID string the box sends when it starts, and raises an error when the modes differ. When the ID string doesn't arrive in time, the mode can't be checked; there is a warning in the log.

**Port settings.** As the OpenSesame plugin, the device checks the port settings that make the timing wrong, and stops the experiment with an error that says how to fix them (*Wrong port settings*: error; warning only logs it, for tests): the latency timer of the BITSI 2015 (1 ms; on Linux also the udev rule), on Windows the COM port number (COM1-COM9) and for the BITSI 2018 the FIFO buffers. On Linux, a warning when ModemManager may use the BITSI 2018. When the port settings can't be read (the registry on Windows, the latency timer of the BITSI 2015 on Linux), a warning lists the settings the port should have and where to check them; on Linux it gives the commands to set the latency timer. See the README of the OpenSesame plugin for the details.

**COM port number (Windows).** Two devices can't have the same COM port number: that is an error. After changing a number in the Windows Device Manager, disconnect the box and connect it again, or restart the computer: until then the port may not exist under its new name, and the error says so.

**Two boxes on one computer.** Set *Port* of each device: a BITSI 2018 restarts after each run and can then count as connected last, so an empty *Port* can take the other box. On Linux, a name in `/dev/serial/by-id/` always means the same box.

**Windows.** Switch off what can run in between during an experiment, such as Windows Update.

**Triggers.** BITSI Trigger works on all boxes, in both modes and with all firmware.


## Development

- `tools/make_icons.py` makes the component icons, a PNG of 48 and 96 px per Builder theme (`psychopy_bitsi/components/<theme>/`): Builder looks for them there, and does not open without them.
- `tools/build_demo.py` builds `demo/bitsi_latency_audio_tester.psyexp` with the Builder API; the code of its Code components is in `tools/demo_code/`. Change the demo there and build it again, or edit the `.psyexp` in Builder (then the script is out of date).
- Tests (need PsychoPy and a display; on Linux without a screen use `xvfb-run`; a simulated box, no hardware):

      xvfb-run -a python -m pytest tests

  `test_hardware.py` tests the hardware classes, `test_builder.py` saves, loads, compiles and runs an experiment, `test_demo.py` runs the demo with a simulated speaker and scripted keys.
- Tested with a real box: the demo in the Builder GUI of PsychoPy 2026.2.5 with a BITSI 2018 sound key, on two similar computers with Debian trixie. On the first the beeps played and the sound key detected them (Detect Sound), without timeouts in the pilot runs; on the second the demo hung after the first beep (cause not known yet).
- Not tested so far: a BITSI 2015, the buttons and triggers of a real box, a lab test of the timing, Windows (not confirmed to work yet), macOS and PsychoPy Studio (the plugin can't be installed there yet).


## License

This plugin is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version (GPL-3.0-or-later).

The full license text is in the file `COPYING`, and is also available at <https://www.gnu.org/licenses/gpl-3.0.html>.
