# PYNQ Stepper Motor Controller

A Python-based SCPI client and controller for high-precision translation stages via the PYNQ board. This library serves as a replacement for the university-provided MATLAB stepper motor package. 

By checking the PYNQ Matlab Library's code it was found that Matlab communicates to the PYNQ Board via the SCPI protocol. Using Wireshark these messages were intercepted, analyzed. Using python's builtin socket library the same messages were sent by python.

---

### Course and License Information
* **Course Context:** Created for course **31DAE** at **Eindhoven University of Technology (TU/e)**, Department of Applied Physics.
* **Maintenance:** **This code is completely unmaintained.** It is provided as-is, with no future updates, bug fixes, or official support planned.
* **License:** Free to use, share, and modify as you wish for educational, research, or personal projects.

---

## Key Enhancements Over MATLAB Package
Unlike the traditional MATLAB package, this Python module includes full state tracking and absolute positioning features:
* **Homing:** Automated homing using physical limit switches (endstops).
* **Absolute Positioning:** Ability to command the stage to precise metric coordinates (`move_abs`).
* **Real-time Position Tracking:** Query the current physical location of the stage in millimeters (`get_position`) at any point during operation.

---

## Hardware Configuration
This package was built and tested with:
* **Controller Board:** PYNQ Board running an SCPI server over a TCP/IP connection.
* **Default IP/Port:** Host `10.43.0.1`, Port `11008`.
* **Translation Stage Defaults:** Designed for a stage with 200 steps/revolution, 4x microstepping, 1 mm pitch, and 75 mm maximum travel.

---

## API Documentation

### Class: `MotorController`

The main interface used to command and monitor the stepper motor hardware.

#### `__init__(host="10.43.0.1", port=11008, pulse_pin="RBPI07", direction_pin="RBPI29", positive_endstop_pin="RBPI27", negative_endstop_pin="RBPI28", pwm_device="PWM0")`
Initializes the TCP/IP socket connection to the PYNQ board, resets GPIO registers, and maps pin configurations for the stepper driver and endstops. There are a lot of options, but the defaults should work out of the box.
* **Parameters:**
  * `host` (*str*): The IP address of the PYNQ board. Default is `"10.43.0.1"`.
  * `port` (*int*): The SCPI port number. Default is `11008`.
  * `pulse_pin` (*str*): PYNQ pin mapped to the motor pulse/step line. Default is `"RBPI07"`.
  * `direction_pin` (*str*): PYNQ pin mapped to the motor direction line. Default is `"RBPI29"`.
  * `positive_endstop_pin` (*str*): Pin connected to the positive travel limit switch. Default is `"RBPI27"`.
  * `negative_endstop_pin` (*str*): Pin connected to the negative travel limit switch. Default is `"RBPI28"`.
  * `pwm_device` (*str*): The hardware PWM generator on the PYNQ board. Default is `"PWM0"`.

#### `home()`
Performs a blocking hardware homing routine. The stage moves in the direction specified by `TranslationStage.homing_dir` until a hardware endstop transition is detected (`Low`). Once reached, the internal position counter is set (`0` or `max_travel`).
* **Note:** You must call this before using absolute positioning or position tracking methods.

#### `move_abs(position, period=20000, duty=2000, blocking=False)`
Moves the stage to an absolute position in millimeters along the axis.
* **Parameters:**
  * `position` (*float/int*): Target position in mm (must be between `0` and `75`).
  * `period` (*int*): PWM clock period determining speed (smaller period = faster speed). Default is `20000`.
  * `duty` (*int*): PWM duty cycle determining pulse duration. Default is `2000`.
  * `blocking` (*bool*): If `True`, the function sleeps and blocks execution until the target position is reached.
* **Raises:** Prints `"Must home first."` and cancels action if the controller hasn't been homed.

#### `move_rel(distance, period=20000, duty=2000, blocking=False)`
Moves the stage a relative distance in millimeters from its current position.
* **Parameters:**
  * `distance` (*float/int*): The distance to move in mm (positive for forward, negative for reverse).
  * `period` (*int*): PWM clock period (speed). Default is `20000`.
  * `duty` (*int*): PWM duty cycle. Default is `2000`.
  * `blocking` (*bool*): If `True`, blocks execution until movement completes.
* **Note:** Does not require homing before use.

#### `step(steps, period=20000, duty=2000, blocking=False)`
Low-level movement interface that commands the stage by an exact number of steps. Includes safety bounding checks if the system has been homed.
* **Parameters:**
  * `steps` (*int*): Number of steps to move. Positive integers change the position forward, negative backward.
  * `period` (*int*): Pulse period configuration. Default is `20000`.
  * `duty` (*int*): Pulse duty cycle configuration. Default is `2000`.
  * `blocking` (*bool*): If `True`, blocks until all steps are executed.

#### `get_position()`
Queries the controller to determine the stage's physical location.
* **Returns:** `float` representation of the stage position in millimeters, or `-1` if the axis has not been homed.

#### `stop()`
Abruptly terminates the current motion profile by zeroing out the active pulse sequence and clears any buffered instructions on the PYNQ board. Updates internal tracking variables with the exact steps completed up to the stop trigger.

#### `ping()`
Verifies connection integrity with the PYNQ hardware server.
* **Returns:** `bool` (`True` if the instrument responds successfully to an `*IDN?` query, `False` otherwise).

#### `destroy()`
Safely tears down the interface. Places the PYNQ hardware subsystem back into local control mode (`SYSTem:LOCal`) and closes the TCP network socket.

---

## Quick Start Example

```python
from motor import MotorController
import time

# Initialize the motor controller connection
motor = MotorController()

# Check connection status
if motor.ping():
    print("Successfully connected to the PYNQ board!")
else:
    print("Connection failed.")
    exit()

# System must be homed before absolute moves can be verified
print("Homing axis... Please wait.")
motor.home()
print(f"Homing complete. Current position: {motor.get_position()} mm")

# Move to an absolute position (blocking execution)
print("Moving to 25.5 mm absolute position...")
motor.move_abs(25.5, blocking=True)
print(f"Arrived. Current position: {motor.get_position()} mm")

# Perform a relative step backwards
print("Moving backwards by 10 mm...")
motor.move_rel(-10.0, blocking=True)
print(f"Current position: {motor.get_position()} mm")

# Clean up session and return board to local control
motor.destroy()
print("Session closed safely.")
