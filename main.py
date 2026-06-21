import M5
from M5 import Widgets
import time
import hardware

# ==========================================
# ⚙️ User Configuration Variables
# ==========================================
SPEED = 20            # Base Motor Speed (0 ~ 100)
PLAY_DURATION = 2000  # Execution time for each step (seconds -> converted to 2000ms)
START_DELAY = 2000    # Delay before starting after pressing Button A (seconds -> increased to 2000ms)
LED_BRIGHTNESS = 120  # LED Brightness (0 ~ 255)

# ==========================================
# System Constants
# ==========================================
BUGC_ADDR = 0x38

# Generate 16 combinations for 4 motors (-1 or 1)
# Format: [FL, FR, RL, RR]
COMBINATIONS = []
for fl in [-1, 1]:
    for fr in [-1, 1]:
        for rl in [-1, 1]:
            for rr in [-1, 1]:
                COMBINATIONS.append([fl, fr, rl, rr])

# Global state variables
current_step = 0        # 0 to 15 (corresponds to step 1 to 16)
state = "STOPPED"          # "STOPPED", "WAITING", "RUNNING"
state_start_time = 0

# Battery tracking variables
last_bat_time = 0
bat_check_interval_ms = 15000
prev_voltage_mv = -1
prev_percentage = -1

# UI Widgets
label_step = Widgets.Label("Step: --/16", 10, 20, 1.0, 0xffffff, 0x222222, Widgets.FONTS.Montserrat18)
label_comb = Widgets.Label("[--,--,--,--]", 10, 55, 1.0, 0xffffff, 0x222222, Widgets.FONTS.Montserrat18)
label_state = Widgets.Label("STOPPED", 10, 90, 1.0, 0xffffff, 0x222222, Widgets.FONTS.Montserrat18)
# Added battery labels
label_bat = Widgets.Label("----mV (--%)", 10, 125, 1.0, 0xffffff, 0x222222, Widgets.FONTS.Montserrat14)

i2c = None

def get_firmware_version():
    """Reads the firmware version from register 0xFE (as shown in the BugC2 example)"""
    try:
        # The BugC2 library accesses register 0xFE directly for device specifications/firmware
        data = i2c.readfrom_mem(BUGC_ADDR, 0xFE, 1)
        return int(data[0])
    except Exception as e:
        print(f"Error reading FW version: {e}")
        return "Unknown"

def get_battery_adc_8bit():
    """Reads the 8-bit Battery ADC value from register 0x20"""
    try:
        data = i2c.readfrom_mem(BUGC_ADDR, 0x20, 1)
        return int(data[0])
    except Exception as e:
        print(f"Error reading 8-bit ADC: {e}")
        return None

def get_battery_adc_12bit():
    """Reads the 12-bit Battery ADC value from register 0x30"""
    try:
        # Read 2 bytes from 0x30: index 0 (Low byte), index 1 (High byte)
        data = i2c.readfrom_mem(BUGC_ADDR, 0x30, 2)
        low_byte = data[0]
        high_byte = data[1]

        # Combine into a single 12-bit integer
        adc_value = (high_byte << 8) | low_byte
        return adc_value
    except Exception as e:
        print(f"Error reading 12-bit ADC: {e}")
        return None

def get_battery_voltage_mv():
    """
    Calculates the real battery voltage in mV using the 12-bit ADC value.
    Formula derived from empirical data:
    ADC 1639 maps to ~3903mV (Factor approx 2.3813)
    """
    adc_12 = get_battery_adc_12bit()
    if adc_12 is None or adc_12 == 0:
        return None

    # Standard translation ratio calculated from: 3903mV / 1639 ADC = ~2.38133
    voltage_mv = int(adc_12 * 2.38133)
    return voltage_mv

def get_battery_percentage():
    max_mv = 4200
    min_mv = 3400
    mv = get_battery_voltage_mv()
    if mv is None:
        return 0

    if mv >= max_mv: return 100
    if mv <= min_mv: return 0

    percentage = int((mv - min_mv) / (max_mv - min_mv) * 100)
    return percentage

def set_motors(fl, fr, rl, rr):
    """Control 4 motors (Invert right motors for symmetry correction)"""
    real_fr = -fr
    real_rr = -rr

    data = bytes([fl & 0xFF, real_fr & 0xFF, rl & 0xFF, real_rr & 0xFF])
    try:
        i2c.writeto_mem(BUGC_ADDR, 0x00, data)
    except Exception:
        pass

def set_led(l_rgb, r_rgb):
    """Control Left and Right Front LEDs independently"""
    try:
        left_led_data = bytes([0, l_rgb[0], l_rgb[1], l_rgb[2]])
        right_led_data = bytes([1, r_rgb[0], r_rgb[1], r_rgb[2]])
        i2c.writeto_mem(BUGC_ADDR, 0x10, left_led_data)
        i2c.writeto_mem(BUGC_ADDR, 0x10, right_led_data)
    except Exception:
        pass

def update_ui():
    """Updates the LCD labels with the current system state"""
    # Display 1-based index for user friendliness (1/16 to 16/16)
    label_step.setText(f"Step: {current_step + 1}/16")
    label_comb.setText(f"{COMBINATIONS[current_step]}")
    label_state.setText(f"{state}")

def update_battery_ui(force=False):
    """Reads battery status and updates UI only if values changed or forced"""
    global prev_voltage_mv, prev_percentage
    bat_mv = get_battery_voltage_mv()
    bat_per = get_battery_percentage()

    if bat_mv is not None:
        # Update only if values have actually changed (or during initial setup)
        if force or bat_mv != prev_voltage_mv or bat_per != prev_percentage:
            label_bat.setText(f"{bat_mv}mV ({bat_per}%)")
            prev_voltage_mv = bat_mv
            prev_percentage = bat_per

def stop_robot():
    """Safely halts all motors and turns off LEDs"""
    set_motors(0, 0, 0, 0)
    set_led((0, 0, 0), (0, 0, 0))

def setup():
    global i2c, last_bat_time
    M5.begin()
    print("=== M5 Begin===")

    # Initialize I2C
    i2c = hardware.SoftI2C(sda=0, scl=26, freq=400000)
    fw_ver = get_firmware_version()
    bat_mv = get_battery_voltage_mv()
    bat_per = get_battery_percentage()

    print(f"BugC Firmware Version: {fw_ver}")
    print(f"BugC Battery : {bat_mv}mv {bat_per}%")

    update_ui()
    update_battery_ui(force=True) # Initial battery draw
    last_bat_time = time.ticks_ms()

    set_led((100, 0, 0), (0, 0, 100))

def loop():
    global state, state_start_time, current_step, last_bat_time
    M5.update()

    # Use ticks_ms() for precise MicroPython timing
    current_time = time.ticks_ms()

    # -------------------------------------------------------------------------
    # Battery Update Handling
    # -------------------------------------------------------------------------
    if time.ticks_diff(current_time, last_bat_time) >= bat_check_interval_ms:
        update_battery_ui()
        last_bat_time = current_time

    # -------------------------------------------------------------------------
    # Button Input Handling
    # -------------------------------------------------------------------------
    if M5.BtnA.wasPressed():
        # Restart current step with a 1-second delay
        print(f"BtnA pressed. Preparing to start Step {current_step + 1}...")
        stop_robot()
        state = "WAITING"
        state_start_time = current_time
        update_ui()

    elif M5.BtnPWR.wasPressed():
        # Move to next step (Wraps around from 16 back to 1)
        print("BtnPWR pressed. Switching to next step.")
        stop_robot()
        current_step = (current_step + 1) % 16
        state = "STOPPED"
        update_ui()

    # -------------------------------------------------------------------------
    # State Machine Execution
    # -------------------------------------------------------------------------
    if state == "WAITING":
        # Wait for 1 second before executing the motor actions
        if time.ticks_diff(current_time, state_start_time) >= START_DELAY:
            state = "RUNNING"
            state_start_time = current_time
            update_ui()

            # Apply current combination directions multiplied by BASE SPEED
            comb = COMBINATIONS[current_step]
            fl_val = comb[0] * SPEED
            fr_val = comb[1] * SPEED
            rl_val = comb[2] * SPEED
            rr_val = comb[3] * SPEED

            print(f"Executing Step {current_step + 1}/16: {comb}")
            set_led((0, LED_BRIGHTNESS, 0), (0, LED_BRIGHTNESS, 0)) # Green LEDs while running
            set_motors(fl_val, fr_val, rl_val, rr_val)

    elif state == "RUNNING":
        # Stop after running for the specified play duration (2 seconds)
        if time.ticks_diff(current_time, state_start_time) >= PLAY_DURATION:
            print(f"Step {current_step + 1} complete. Stopping.")
            stop_robot()
            state = "STOPPED"
            update_ui()


if __name__ == '__main__':
    try:
        setup()
        while True:
            loop()
    except KeyboardInterrupt:
        print("Test Interrupted by User.")
        stop_robot()