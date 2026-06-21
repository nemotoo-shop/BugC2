import M5
from M5 import Widgets
import time
import hardware

# ==========================================
# ⚙️ User Configuration Variables
# ==========================================
SPEED = 20            # Base Motor Speed (0 ~ 100)
PLAY_DURATION = 2.0   # Execution time for each step (seconds)
START_DELAY = 1.0     # Delay before starting after pressing Button A (seconds)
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

# UI Widgets
label_step = Widgets.Label("Step: --/16", 10, 20, 1.0, 0xffffff, 0x222222, Widgets.FONTS.Montserrat18)
label_comb = Widgets.Label("[--,--,--,--]", 10, 55, 1.0, 0xffffff, 0x222222, Widgets.FONTS.Montserrat18)
label_state = Widgets.Label("STOPPED", 10, 90, 1.0, 0xffffff, 0x222222, Widgets.FONTS.Montserrat18)

i2c = None

def get_firmware_version():
    """Reads the firmware version from register 0xF0"""
    try:
        version_byte = i2c.readfrom_mem(BUGC_ADDR, 0xF0, 1)
        return int(version_byte[0])
    except Exception:
        return "Unknown"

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

def stop_robot():
    """Safely halts all motors and turns off LEDs"""
    set_motors(0, 0, 0, 0)
    set_led((0, 0, 0), (0, 0, 0))

def setup():
    global i2c
    M5.begin()
    print("=== M5 Begin===")
    
    # Initialize I2C
    i2c = hardware.I2C(0, sda=0, scl=26, freq=400000)
    fw_ver = get_firmware_version()
    print(f"BugC Firmware Version: {fw_ver}")
    update_ui()
    set_led((100, 0, 0), (0, 0, 100))

def loop():
    global state, state_start_time, current_step
    M5.update()
    
    current_time = time.time()  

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
        if current_time - state_start_time >= START_DELAY:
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
        if current_time - state_start_time >= PLAY_DURATION:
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