"""
Test script to check serial communication with Arduino MAX30100
Run this first to verify Arduino is sending data correctly
"""
import serial
import time
import sys

SERIAL_PORT = 'COM3'
BAUD_RATE = 9600

print("=" * 60)
print("MAX30100 Serial Communication Test")
print("=" * 60)

try:
    print(f"\nConnecting to {SERIAL_PORT} at {BAUD_RATE} baud...")
    ser = serial.Serial(
        SERIAL_PORT,
        BAUD_RATE,
        timeout=2,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE
    )
    
    # Flush buffers
    ser.flushInput()
    ser.flushOutput()
    
    print("✓ Connected!")
    print(f"  Port: {ser.port}")
    print(f"  Baudrate: {ser.baudrate}")
    print(f"  Timeout: {ser.timeout}")
    print("\nWaiting for Arduino to initialize...")
    time.sleep(3)
    
    print("\n" + "=" * 60)
    print("Reading serial data (Press Ctrl+C to stop)")
    print("=" * 60 + "\n")
    
    start_time = time.time()
    line_count = 0
    byte_count = 0
    
    while True:
        if ser.in_waiting > 0:
            raw = ser.readline()
            byte_count += len(raw)
            line = raw.decode('utf-8', errors='ignore').strip()
            
            if line:
                line_count += 1
                elapsed = time.time() - start_time
                print(f"[{elapsed:6.2f}s] Line {line_count:4d}: {repr(line)}")
                
                # Try to detect format
                if ',' in line or ' ' in line:
                    parts = line.replace(',', ' ').split()
                    if len(parts) >= 2:
                        try:
                            val1 = int(parts[0])
                            val2 = int(parts[1])
                            print(f"         → Detected: IR={val1}, RED={val2}")
                        except ValueError:
                            pass
        else:
            # Check if we've been waiting too long
            elapsed = time.time() - start_time
            if elapsed > 10 and line_count == 0:
                print("\n⚠ WARNING: No data received for 10 seconds!")
                print("  Possible issues:")
                print("  1. Arduino not sending data")
                print("  2. Wrong COM port")
                print("  3. Wrong baud rate")
                print("  4. Arduino sketch not uploaded")
                print("\n  Check Arduino Serial Monitor to verify data is being sent.")
                break
            
            time.sleep(0.1)

except serial.SerialException as e:
    print(f"\n✗ ERROR: Could not open serial port")
    print(f"  {e}")
    print("\nTroubleshooting:")
    print("  1. Check Device Manager for correct COM port")
    print("  2. Close Arduino IDE Serial Monitor")
    print("  3. Close any other programs using COM3")
    print("  4. Try unplugging and replugging Arduino USB")
    sys.exit(1)

except KeyboardInterrupt:
    elapsed = time.time() - start_time
    print(f"\n\nStopped by user")
    print(f"Total lines: {line_count}")
    print(f"Total bytes: {byte_count}")
    print(f"Time elapsed: {elapsed:.2f}s")
    if line_count > 0:
        print(f"Average rate: {line_count/elapsed:.2f} lines/sec")

except Exception as e:
    print(f"\n✗ Unexpected error: {e}")
    import traceback
    traceback.print_exc()

finally:
    if 'ser' in locals() and ser.is_open:
        ser.close()
        print("\n✓ Serial port closed")






