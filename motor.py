import select
import socket
import time
from dataclasses import dataclass
from datetime import datetime


class SCPIClient:
    def __init__(self, host, port):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(2.0)
        self.sock.connect((host, port))
        self.sock.settimeout(None)

    def write(self, cmd):
        if isinstance(cmd, (list, tuple)):
            for single_cmd in cmd:
                self.write(single_cmd)
            return

        full_cmd = cmd + "\n"
        DebugLogger.explicit_log(f'SCPI: write: "{full_cmd}"')
        self.sock.sendall(full_cmd.encode())

    # TODO: maybe there is an actual sock.flush, didnt find it, this works
    def _flush(self):
        while True:
            ready_to_read, _, _ = select.select([self.sock], [], [], 0.0)
            if ready_to_read:
                DebugLogger.log("SCPI: _flush: ready_to_read true, discarding data")
                discard = self.sock.recv(4096)
                DebugLogger.explicit_log(f"SCPI: _flush: data: {discard}")
                if not discard:
                    DebugLogger.log('SCPI: _flush: "not discard", break')
                    break
            else:
                DebugLogger.log("SCPI: _flush: ready_to_read false")
                break

    def query(self, cmd, timeout=5.0):
        DebugLogger.log(f'SCPI: query: cmd: "{cmd}"')
        # Clear out any previous junk
        DebugLogger.log("SCPI: query: Flushing...")
        self._flush()

        # Send the command (Ensure it ends with \n as SCPI requires it!)
        DebugLogger.log("SCPI: query: Writing...")
        self.write(cmd)

        buffer = ""

        # Read loop: Exit when \r\n or \n is detected
        while True:
            ready_to_read, _, _ = select.select([self.sock], [], [], timeout)

            if ready_to_read:
                DebugLogger.log(
                    "SCPI: query: ready_to_read true, receiving data chunk:"
                )
                chunk = self.sock.recv(4096).decode()
                DebugLogger.explicit_log(f"SCPI: query: chunk: {chunk}")
                if not chunk:
                    DebugLogger.log('SCPI: query: "not chunk"')
                    print("SCPI connection closed by instrument.")
                    break

                buffer += chunk

                # SCPI standard responses end in a newline.
                if buffer.endswith("\n"):
                    DebugLogger.log(
                        "SCPI: query: buffer ended with \\n, printing buffer: "
                    )
                    DebugLogger.explicit_log(f'"{buffer}"')
                    buffer = buffer[:-2]
                    DebugLogger.log("SCPI: query: From buffer the return value is: ")
                    DebugLogger.explicit_log(f'"{buffer}"')
                    break
            else:
                # If the device actually hangs, we don't block forever.
                DebugLogger.log(
                    f"SCPI: query: Device did not respond within specified timeout of {timeout}"
                )
                print(f"Query timeout reached for command: {cmd}")
                break

        return buffer

    def close(self):
        self.sock.close()


@dataclass(frozen=True)
class TranslationStage:
    microstepping = 4  # 1, 2, 4, 8, 16 ...
    steps_per_rev = 200
    pitch = 1  # mm
    max_travel = 75  # mm
    # -1 means its in the negative direction, +1 means its in the positive direction
    homing_dir = 1


class DebugLogger:
    on = False

    @classmethod
    def log(cls, msg):
        if cls.on:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            with open("motorlogs.log", "a", encoding="utf-8") as f:
                f.write(f"[{current_time}] {msg}\n")

    @classmethod
    def explicit_log(cls, msg):
        if cls.on:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            explicit_msg = str(msg).encode("unicode_escape").decode("utf-8")

            with open("motorlogs.log", "a", encoding="utf-8") as f:
                f.write(f"[{current_time}] {explicit_msg}\n")


class MotorController:
    _SCPI_COMMANDS = {
        "ping": ["*IDN?"],
        "pynq_init": [
            ":GPIO:RST",
            ":SWITCHBOX:RST",
            ":GPIO:DIR LD0,Out;DIR LD1,Out;DIR LD2,Out;DIR LD3,Out",
            ":GPIO:DIR LD4R,Out;DIR LD4G,Out;DIR LD4B,Out;DIR LD5R,Out;DIR LD5G,Out;DIR LD5B,Out",
            ":GPIO:DIR BTN0,In;DIR BTN1,In;DIR BTN2,In;DIR BTN3,In;DIR SW0,In;DIR SW1,In",
            ":SYSTEM:Timeset '20260428154601'",  # TODO: maybe update the time to the correct one?
            ":GPIO:LEVEL LD0, HIGH",  # TODO: figure out what these do
            ":GPIO:LEVEL LD1, HIGH",
            ":GPIO:LEVEL LD2, HIGH",
            ":GPIO:LEVEL LD3, HIGH",
            ":GPIO:LEVEL LD0, LOW",
            ":GPIO:LEVEL LD1, LOW",
            ":GPIO:LEVEL LD2, LOW",
            ":GPIO:LEVEL LD3, LOW",
        ],
        "stepper_init": lambda pulse_pin, dir_pin, endstop1_pin, endstop2_pin, pwm_device: [
            ":PWM0:PERIOD 0",  # ???? TODO using PWM0
            ":PWM0:DUTY 0",
            ":PWM0:STEPS 0",
            f":SWITCHBOX:MAP {pulse_pin},{pwm_device}",  # pulse pin, PWM device - default: RBPI07, PWM0
            f":SWITCHBOX:MAP {dir_pin},GPIO",  # dir pin - default: RBPI29
            f":SWITCHBOX:MAP {endstop1_pin},GPIO",  # endswitch1pin - default: RBPI27
            f":SWITCHBOX:MAP {endstop2_pin},GPIO",  # eindswitch2pin - default: RBPI28
            f":GPIO:DIR {dir_pin}, OUT",
            f":GPIO:DIR {endstop1_pin}, IN",
            f":GPIO:DIR {endstop2_pin}, IN",
            # f":{pwm_device}:PERIOD 0",  replace the first 3 lines with this <-- forgot to test the code like that, but should work
            # f":{pwm_device}:DUTY 0",
            # f":{pwm_device}:STEPS 0",
        ],
        "move": lambda pwm_device, direction_pin, direction, period, duty, steps: [
            f":GPIO:LEVEL {direction_pin}, {direction}",
            f":{pwm_device}:PERIOD {period}",
            f":{pwm_device}:DUTY {duty}",
            f":{pwm_device}:STEPS {steps}",
        ],
        "destroy": ["SYSTem:LOCal"],
        "read_gpio": lambda pin: [f":GPIO:LEVEL? {pin}"],
        "get_remaining_steps": lambda pwm_device: [f":{pwm_device}:STEPS?"],
    }

    _POSITIVE_DIR_SIGNAL = "LOW"
    _NEGATIVE_DIR_SIGNAL = "HIGH"

    _DEFAULT_PERIOD = 20000
    _DEFAULT_DUTY = 0.1 * _DEFAULT_PERIOD

    def __init__(
        self,
        host="10.43.0.1",
        port=11008,
        pulse_pin="RBPI07",
        direction_pin="RBPI29",
        positive_endstop_pin="RBPI27",
        negative_endstop_pin="RBPI28",
        pwm_device="PWM0",
    ):
        DebugLogger.log("New init called \n\n\n\n")
        DebugLogger.log(
            "========================== PYNQ INIT =========================="
        )
        self._host = host
        self._port = port
        self._positive_endstop_pin = positive_endstop_pin
        self._negative_endstop_pin = negative_endstop_pin
        self._direction_pin = direction_pin
        self._pwm_device = pwm_device
        self._pos: int = -1
        self._max_travel_in_steps = self._mm_to_step(TranslationStage.max_travel)
        # This is only important if you homed, then the last travel direciton is the homing direction
        self._last_travel_direction = TranslationStage.homing_dir

        self._scpi_client = SCPIClient(self._host, self._port)
        self._scpi_client.write(self._SCPI_COMMANDS["pynq_init"])
        DebugLogger.log(
            "========================== STEPPER INIT =========================="
        )
        self._scpi_client.write(
            self._SCPI_COMMANDS["stepper_init"](
                pulse_pin,
                direction_pin,
                positive_endstop_pin,
                negative_endstop_pin,
                pwm_device,
            )
        )
        DebugLogger.log(
            "========================== INIT DONE =========================="
        )

    def _step_to_mm(self, steps) -> float:
        # (distance per rotation) * (rotation amount = steps / step per revolution)
        return (TranslationStage.pitch) * (
            steps / (TranslationStage.steps_per_rev * TranslationStage.microstepping)
        )

    def _mm_to_step(self, mm) -> int:
        """
        Warning: this rounds the value, as steps are integers!
        """
        # (Number of rotations) * (Steps per rotation)
        return round(
            (mm / TranslationStage.pitch)
            * (TranslationStage.microstepping * TranslationStage.steps_per_rev)
        )

    def _step(self, steps, period, duty):
        if steps == 0:
            direction = self._POSITIVE_DIR_SIGNAL  # arbitrary
        elif steps > 0:
            direction = self._POSITIVE_DIR_SIGNAL
            self._last_travel_direction = 1
        else:
            direction = self._NEGATIVE_DIR_SIGNAL
            self._last_travel_direction = -1

        self._scpi_client.write(
            self._SCPI_COMMANDS["move"](
                self._pwm_device,
                self._direction_pin,
                direction,
                int(period),
                int(duty),
                int(abs(steps)),
            )
        )

    def _get_remaining_steps(self) -> int:
        DebugLogger.log("MotorController: _get_remaining_steps")
        query: str | None = self._scpi_client.query(
            self._SCPI_COMMANDS["get_remaining_steps"](self._pwm_device)
        )
        DebugLogger.log(f"MotorController: _get_remaining_steps: query: {query}")

        try:  # Shouldnt need but whatever
            query_int = int(query)
            DebugLogger.log(
                f"MotorController: _get_remaining_steps: query_int: {query_int}"
            )

        except:
            print(f"Could not convert {query} to int")
            DebugLogger.log(
                "MotorController: _get_remaining_steps: couldn't convert to int"
            )
            DebugLogger.explicit_log(
                f'MotorController: _get_remaining_steps: query was "{query}"'
            )
            self._pos = -1  # if you can't get the remaining steps then you don't know where you are --> not homed
            return 0

        return query_int * self._last_travel_direction

    def _positive_endstop_hit(self) -> bool:
        answer = self._scpi_client.query(
            self._SCPI_COMMANDS["read_gpio"](self._positive_endstop_pin)
        )
        if answer == "Low":
            self._pos = self._mm_to_step(TranslationStage.max_travel)  # Just to be sure
            self.clear_pynq_buffer()
            return True
        return False

    def _negative_endstop_hit(self) -> bool:
        answer = self._scpi_client.query(
            self._SCPI_COMMANDS["read_gpio"](self._negative_endstop_pin)
        )
        if answer == "Low":
            self._pos = 0
            self.clear_pynq_buffer()
            return True
        return False

    def _any_endstop_hit(self) -> bool:
        return self._positive_endstop_hit() or self._negative_endstop_hit()

    def clear_pynq_buffer(self):
        DebugLogger.log("MotorController: clear_pynq_buffer")

        while self._get_remaining_steps() != 0:
            DebugLogger.log("MotorController: clear_pynq_buffer: clearing...")

            self._step(100000, 1, 0)
            # high amount of steps, low period, 0 duty cycle --> motor doesnt move, but clears the buffer
            time.sleep(0.01)

    def move_abs(
        self, position, period=_DEFAULT_PERIOD, duty=_DEFAULT_DUTY, blocking=False
    ):
        """
        Does absolute moves. Must home first.
        """
        if self._pos < 0:  # not homed
            print("Must home first.")
            return
        relative_movement = position - self.get_position()
        self.step(self._mm_to_step(relative_movement), period, duty, blocking)

    def move_rel(
        self, distance, period=_DEFAULT_PERIOD, duty=_DEFAULT_DUTY, blocking=False
    ):
        """
        Does relative moves. Homing not required.
        """
        in_steps = self._mm_to_step(distance)
        self.step(in_steps, period, duty, blocking)

    def step(self, steps, period=_DEFAULT_PERIOD, duty=_DEFAULT_DUTY, blocking=False):
        # Make sure that motor isn't moving, and update the position if it was still moving
        DebugLogger.log(
            f"MotorController: step, args: steps={steps}, period={period}, duty={duty}, blocking={blocking}"
        )
        self.stop()

        if steps == 0:  # This could break stuff, so just make sure
            return

        # If its homed update the position
        if self._pos >= 0:
            # The motor has homed
            moveto = self._pos + steps
            # Check if the movement is in range
            if moveto < 0 or moveto > self._max_travel_in_steps:
                # Movement is not in range
                print(
                    "Warning: Requested movement is out of range, motor will only move to endstop."
                )
                if steps > 0:
                    # If you are moving forward, then the new position is just max_travel
                    steps = self._max_travel_in_steps - self._pos
                    self._pos = self._max_travel_in_steps
                else:  # If you are moving backwards, then the new position is just 0
                    steps = -self._pos
                    self._pos = 0

            else:
                # Movement is in range
                self._pos = moveto

        # Execute steps
        self._step(steps, period, duty)

        if blocking:
            self._get_remaining_steps()
            while self._get_remaining_steps() != 0:
                time.sleep(0.1)
        DebugLogger.log("MotorController: end step")

    def stop(self):
        DebugLogger.log("MotorController: stop")
        self._step(0, 0, 0)
        if self._pos >= 0:  # homed
            remaining_steps = self._get_remaining_steps()
            self._pos -= remaining_steps

        self.clear_pynq_buffer()
        DebugLogger.log("MotorController: end stop")

    def get_position(self):
        DebugLogger.log("MotorController: get_position")
        if self._pos < 0:  # not homed
            print("Must home axis first.")
            return -1
        pos_in_steps = self._pos - self._get_remaining_steps()
        DebugLogger.log(
            f"MotorController: get_position: reported position: {self._step_to_mm(pos_in_steps)} mm, {pos_in_steps} step"
        )
        DebugLogger.log("MotorController: end get_position")
        return self._step_to_mm(pos_in_steps)

    def ping(self) -> bool:
        DebugLogger.log("MotorController: ping")

        response = self._scpi_client.query(self._SCPI_COMMANDS["ping"])
        if not response:
            return False
        return True

    # TODO: implement non blocking homing
    def home(self):
        DebugLogger.log("MotorController: home")

        direction = self._POSITIVE_DIR_SIGNAL
        self._pos = self._mm_to_step(TranslationStage.max_travel)
        endstop_func = self._positive_endstop_hit
        if TranslationStage.homing_dir < 0:
            direction = self._NEGATIVE_DIR_SIGNAL
            endstop_func = self._negative_endstop_hit
            self._pos = 0
        self._scpi_client.write(
            self._SCPI_COMMANDS["move"](
                self._pwm_device,
                self._direction_pin,
                direction,
                self._DEFAULT_PERIOD,
                self._DEFAULT_DUTY,
                -1,  # for continous movement
            )
        )

        while not endstop_func():
            time.sleep(0.1)

        self.clear_pynq_buffer()

    def destroy(self):
        self._scpi_client.write(self._SCPI_COMMANDS["destroy"])
        self._scpi_client.close()
