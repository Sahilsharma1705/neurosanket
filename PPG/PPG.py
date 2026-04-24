import serial
import time
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
import numpy as np
import re
import sys
from collections import deque

# Config
SERIAL_PORT = 'COM3'
BAUD_RATE = 9600
DATA_BUFFER_SIZE = 500
DEBUG_MODE = True  # Set to False to reduce console output

# Noise filtering configuration
HR_FILTER_WINDOW = 10
HR_MEDIAN_WINDOW = 5
SPO2_FILTER_WINDOW = 10
SPO2_MEDIAN_WINDOW = 5
MAX_HR_CHANGE_PER_SECOND = 20
MIN_HR = 30
MAX_HR = 220
MIN_SPO2 = 70
MAX_SPO2 = 100

# Serial init (same as before)
try:
    print(f"Attempting to connect to {SERIAL_PORT} at {BAUD_RATE} baud...")
    ser = serial.Serial(
        SERIAL_PORT, 
        BAUD_RATE, 
        timeout=2,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE
    )
    ser.flushInput()
    ser.flushOutput()
    print("Waiting for Arduino to initialize...")
    time.sleep(3)
    print(f"✓ Connected to {SERIAL_PORT}")
    print(f"  Port settings: {ser.baudrate} baud, {ser.bytesize} bits, {ser.parity}, {ser.stopbits} stop bits")
    print(f"  Waiting for data...\n")
except serial.SerialException as e:
    print(f"✗ ERROR: Could not open serial port {SERIAL_PORT}")
    print(f"  Details: {e}")
    print("\nTroubleshooting:")
    print("  1. Check if COM3 is correct (try Device Manager)")
    print("  2. Make sure Arduino IDE Serial Monitor is closed")
    print("  3. Check USB cable connection")
    print("  4. Try unplugging and replugging Arduino")
    sys.exit(1)
except Exception as e:
    print(f"✗ Unexpected error: {e}")
    sys.exit(1)

# Data buffers
ir_data = deque(maxlen=DATA_BUFFER_SIZE)
red_data = deque(maxlen=DATA_BUFFER_SIZE)
hr_data = deque(maxlen=DATA_BUFFER_SIZE)
spo2_data = deque(maxlen=DATA_BUFFER_SIZE)
last_update_time = time.time()
data_count = 0
filtered_hr = None
filtered_spo2 = None

# Buffers for filtering
hr_raw_buffer = deque(maxlen=HR_FILTER_WINDOW * 2)
spo2_raw_buffer = deque(maxlen=SPO2_FILTER_WINDOW * 2)
hr_timestamps = deque(maxlen=HR_FILTER_WINDOW * 2)

class NoiseFilter:
    def __init__(self, window_size=10, median_window=5, min_val=None, max_val=None, max_change_rate=None):
        self.window_size = window_size
        self.median_window = median_window
        self.min_val = min_val
        self.max_val = max_val
        self.max_change_rate = max_change_rate
        self.buffer = deque(maxlen=window_size)
        self.timestamps = deque(maxlen=window_size)
        self.last_filtered = None
        self.rejection_count = 0
        self.max_consecutive_rejections = 5
        
    def filter(self, value, timestamp=None):
        if timestamp is None:
            timestamp = time.time()
        rejected = False
        if self.min_val is not None and value < self.min_val:
            self.rejection_count += 1
            if DEBUG_MODE and self.rejection_count % 5 == 0:
                print(f"  ⚠ Value {value} below minimum {self.min_val}, rejection #{self.rejection_count}")
            rejected = True
        if self.max_val is not None and value > self.max_val:
            self.rejection_count += 1
            if DEBUG_MODE:
                print(f"  ⚠ Value {value} above maximum {self.max_val}, rejecting")
            rejected = True
        if rejected:
            if self.last_filtered is not None:
                if len(self.buffer) > 0:
                    buffer_avg = np.mean(self.buffer)
                    decay_factor = 0.99
                    self.last_filtered = self.last_filtered * decay_factor + buffer_avg * (1 - decay_factor)
                return self.last_filtered
            else:
                print(f"  ⚠ Accepting initial out-of-range value: {value}")
                rejected = False
        if not rejected and self.last_filtered is not None and self.max_change_rate is not None:
            if len(self.timestamps) > 0:
                time_diff = timestamp - self.timestamps[-1]
                if time_diff > 0:
                    max_change = self.max_change_rate * time_diff
                    if abs(value - self.last_filtered) > max_change:
                        self.rejection_count += 1
                        if DEBUG_MODE:
                            print(f"  ⚠ Change {abs(value - self.last_filtered):.2f} exceeds limit {max_change:.2f}, rejecting")
                        return self.last_filtered
                    self.rejection_count = 0
        if not rejected:
            self.buffer.append(value)
            self.timestamps.append(timestamp)
            self.rejection_count = 0
        if len(self.buffer) < 3:
            self.last_filtered = value
            return value
        median_window_data = list(self.buffer)[-self.median_window:]
        median_val = np.median(median_window_data)
        window_data = list(self.buffer)[-self.window_size:]
        filtered = np.mean(window_data)
        if abs(median_val - filtered) < abs(value - filtered):
            self.last_filtered = median_val
        else:
            self.last_filtered = filtered
        return self.last_filtered

# Initialize filters
hr_filter = NoiseFilter(window_size=HR_FILTER_WINDOW, median_window=HR_MEDIAN_WINDOW, min_val=MIN_HR, max_val=MAX_HR, max_change_rate=MAX_HR_CHANGE_PER_SECOND)
spo2_filter = NoiseFilter(window_size=SPO2_FILTER_WINDOW, median_window=SPO2_MEDIAN_WINDOW, min_val=MIN_SPO2, max_val=MAX_SPO2, max_change_rate=5)

# Updated regex patterns for new Arduino output
hr_spo2_patterns = [
    re.compile(r"HR=(\d+).*?SPO2=(\d+)", re.IGNORECASE),  # "HR=72, SPO2=98"
    re.compile(r"Heart\s+rate[:\s]*(\d+\.?\d*)\s*bpm.*?SpO2[:\s]*(\d+\.?\d*)%", re.IGNORECASE),  # Summary line
]
ppg_patterns = [
    re.compile(r"red=(\d+).*?ir=(\d+)", re.IGNORECASE),  # "red=12345, ir=67890"
]

def parse_line(line):
    line = line.strip()
    if DEBUG_MODE and line:
        print(f"Raw line: {repr(line)}")
    
    # Parse HR/SpO2
    for pattern in hr_spo2_patterns:
        match = pattern.search(line)
        if match and len(match.groups()) == 2:
            try:
                hr_val = float(match.group(1))
                spo2_val = float(match.group(2))
                return None, None, hr_val, spo2_val
            except ValueError:
                continue
    
    # Parse PPG (red/ir)
    for pattern in ppg_patterns:
        match = pattern.search(line)
        if match and len(match.groups()) == 2:
            try:
                red_val = int(match.group(1))
                ir_val = int(match.group(2))
                return ir_val, red_val, None, None  # Note: Swapped to ir first for consistency
            except ValueError:
                continue
    
    return None, None, None, None

# Plot setup: Two subplots - Top: PPG, Bottom: HR/SpO2 trends
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 10))
fig.suptitle('Real-time MAX30100 PPG, HR & SpO2 Monitor', fontsize=14, fontweight='bold')

# Top: PPG plot
line_ir, = ax1.plot([], [], label='IR PPG', color='#e63946', linewidth=1.5)
line_red, = ax1.plot([], [], label='Red PPG', color='#06d6a0', linewidth=1.5)
ax1.set_ylim(0, 70000)
ax1.set_xlabel('Samples')
ax1.set_ylabel('PPG Value')
ax1.set_title('IR & Red PPG Signals')
ax1.legend(loc='upper right')
ax1.grid(True, alpha=0.3)

# Bottom: HR/SpO2 trends (twin axes)
line_hr, = ax2.plot([], [], color='blue', label='HR (bpm)', linewidth=1.5)
ax_spo2 = ax2.twinx()
line_spo2, = ax_spo2.plot([], [], color='purple', label='SpO2 (%)', linewidth=1.5)
ax2.set_xlabel('Samples')
ax2.set_ylabel('HR (bpm)', color='blue')
ax_spo2.set_ylabel('SpO2 (%)', color='purple')
ax2.tick_params(axis='y', labelcolor='blue')
ax_spo2.tick_params(axis='y', labelcolor='purple')
ax2.set_ylim(0, 250)
ax_spo2.set_ylim(60, 110)
ax2.set_title('Heart Rate & SpO2 Trends')
ax2.grid(True, alpha=0.3)
ax2.legend(loc='upper left')
ax_spo2.legend(loc='upper right')

# Status text (overlay on bottom, but since twin, use text)
status_text = ax2.text(0.02, 0.02, 'Waiting for data...', 
                       ha='left', va='bottom', fontsize=10, transform=ax2.transAxes,
                       bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))

def update_plot(frame):
    global ir_data, red_data, hr_data, spo2_data, last_update_time, data_count, filtered_hr, filtered_spo2
    
    bytes_read = 0
    current_time = time.time()
    
    while ser.in_waiting > 0:
        raw = ser.readline()
        bytes_read += len(raw)
        line = raw.decode('utf-8', errors='ignore').strip()
        if not line:
            continue
        ir_val, red_val, hr_val, spo2_val = parse_line(line)
        
        # Handle PPG
        if ir_val is not None and red_val is not None:
            ir_data.append(ir_val)
            red_data.append(red_val)
            data_count += 1
            last_update_time = current_time
            if DEBUG_MODE and data_count % 20 == 0:
                print(f"PPG Sample {data_count}: IR={ir_val}, RED={red_val}")
        
        # Handle HR/SpO2
        if hr_val is not None and spo2_val is not None:
            old_hr = filtered_hr
            old_spo2 = filtered_spo2
            filtered_hr = hr_filter.filter(hr_val, current_time)
            filtered_spo2 = spo2_filter.filter(spo2_val, current_time)
            hr_data.append(filtered_hr)
            spo2_data.append(filtered_spo2)
            if hr_filter.rejection_count < hr_filter.max_consecutive_rejections:
                hr_raw_buffer.append(hr_val)
                spo2_raw_buffer.append(spo2_val)
            hr_timestamps.append(current_time)
            data_count += 1
            last_update_time = current_time
            if DEBUG_MODE:
                rejection_note = f" (rejected {hr_filter.rejection_count})" if hr_filter.rejection_count > 0 else ""
                print(f"HR: {hr_val:.1f} → {filtered_hr:.1f} bpm{rejection_note} | SpO2: {spo2_val:.1f} → {filtered_spo2:.1f}%")
            if old_hr is not None and abs(filtered_hr - old_hr) < 1:
                print(f"  ⚠ Filtered HR stuck at {filtered_hr:.1f}")
    
    # Status update
    time_since = time.time() - last_update_time
    if filtered_hr is not None and filtered_spo2 is not None:
        status_msg = f"HR: {filtered_hr:.1f} bpm | SpO2: {filtered_spo2:.1f}% (Last: {time_since:.1f}s ago)"
        if len(hr_raw_buffer) > 0:
            status_msg += f" | Raw: {hr_raw_buffer[-1]:.1f}/{spo2_raw_buffer[-1]:.1f}"
        status_text.set_text(status_msg)
        status_text.set_color('green' if time_since < 2 else 'orange')
    elif data_count > 0:
        status_msg = f"Receiving PPG data | Samples: {data_count} | Last: {time_since:.1f}s ago"
        status_text.set_text(status_msg)
        status_text.set_color('green' if time_since < 2 else 'orange')
    else:
        status_text.set_text(f"No data yet | Bytes: {bytes_read}")
        status_text.set_color('red')
    
    # Update PPG plot (top)
    if len(ir_data) > 0:
        x = np.arange(len(ir_data))
        line_ir.set_data(x, list(ir_data))
        line_red.set_data(x, list(red_data))
        if len(ir_data) > 10:
            all_vals = list(ir_data) + list(red_data)
            y_min = max(0, min(all_vals) - 1000)
            y_max = max(all_vals) + 1000
            ax1.set_ylim(y_min, y_max)
        ax1.set_xlim(0, max(100, len(ir_data)))
    
    # Update HR/SpO2 plot (bottom)
    if len(hr_data) > 0:
        x = np.arange(len(hr_data))
        line_hr.set_data(x, list(hr_data))
        line_spo2.set_data(x, list(spo2_data))
        ax2.set_xlim(0, max(100, len(hr_data)))
    
    ax1.relim()
    ax1.autoscale_view()
    ax2.relim()
    ax2.autoscale_view(scaley=False)
    ax_spo2.relim()
    ax_spo2.autoscale_view(scaley=False)
    
    return line_ir, line_red, line_hr, line_spo2, status_text

# Animation
ani = FuncAnimation(fig, update_plot, interval=50, blit=False, cache_frame_data=False)

print("=" * 60)
print("MAX30100 Real-time Monitor (Fixed)")
print("=" * 60)
print(f"Port: {SERIAL_PORT} | Baud: {BAUD_RATE} | Debug: {DEBUG_MODE}")
print("\nExpected output: 'red=XXXX, ir=XXXX, HR=XX, SPO2=XX' or 'Heart rate:XXbpm / SpO2:XX%'")
print("Close plot to stop.\n")

try:
    plt.show()
except KeyboardInterrupt:
    print("\nStopped by user")

ser.close()
print(f"✓ Closed. Total samples: {data_count}")