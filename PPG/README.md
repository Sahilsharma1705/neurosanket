# MAX30100 PPG Sensor - Arduino & Python Setup

## 🔧 Hardware Connections

Connect MAX30100 to Arduino Uno:
- **VIN** → Arduino **5V**
- **GND** → Arduino **GND**
- **SDA** → Arduino **A4** (SDA)
- **SCL** → Arduino **A5** (SCL)

## 📋 Step-by-Step Setup

### 1. Install Arduino Library

1. Open Arduino IDE
2. Go to **Tools → Manage Libraries**
3. Search for **"MAX30100"**
4. Install **"MAX30100lib"** by sparkfun (or similar)

### 2. Upload Arduino Sketch

1. Open `arduino_max30100.ino` in Arduino IDE
2. Select board: **Tools → Board → Arduino Uno**
3. Select port: **Tools → Port → COM3** (or your port)
4. Click **Upload** (→ button)
5. Wait for "Done uploading" message

### 3. Test Serial Communication

**First, test if Arduino is sending data:**

```bash
python test_serial.py
```

This will show you:
- Raw serial data from Arduino
- Data format detection
- Connection status

**Expected output:**
```
[  3.45s] Line    1: 'IR: 12345, RED: 67890'
         → Detected: IR=12345, RED=67890
```

### 4. Run PPG Visualization

```bash
python PPG.py
```

This will:
- Connect to COM3
- Parse IR and RED values
- Display real-time graph
- Show debug information

## 🐛 Troubleshooting

### Problem: "Could not open serial port COM3"

**Solutions:**
1. Check Device Manager (Windows) to find correct COM port
2. Close Arduino IDE Serial Monitor (it locks the port)
3. Close any other programs using COM3
4. Unplug and replug Arduino USB cable
5. Try different USB port

### Problem: "No data received" but sensor LED is on

**Possible causes:**
1. **Arduino sketch not uploaded** - Upload `arduino_max30100.ino` again
2. **Wrong baud rate** - Check Arduino sketch uses 9600 baud
3. **Wrong data format** - Check Serial Monitor output format
4. **Sensor not initialized** - Check Serial Monitor for "SUCCESS" message

### Problem: "Bad line" or "Could not parse"

**Solutions:**
1. Open Arduino Serial Monitor (Tools → Serial Monitor)
2. Set baud rate to **9600**
3. Check what format Arduino is sending:
   - Good: `IR: 12345, RED: 67890`
   - Good: `12345, 67890`
   - Bad: `IR=12345 RED=67890` (no comma)

4. If format is different, modify `arduino_max30100.ino` to match expected format

### Problem: Sensor LED works but no readings

**Check:**
1. **Finger placement** - Place finger firmly on sensor
2. **LED current** - Try increasing LED current in Arduino sketch:
   ```cpp
   pox.setIRLedCurrent(MAX30100_LED_CURR_11_0MA);  // Increase from 7.6mA
   pox.setRedLedCurrent(MAX30100_LED_CURR_11_0MA);
   ```
3. **I2C connection** - Verify SDA/SCL wires are connected correctly
4. **Power** - Make sure VIN is connected to 5V (not 3.3V)

### Problem: Readings are all zeros or very low

**Solutions:**
1. **Increase LED current** (see above)
2. **Check finger placement** - Cover sensor completely
3. **Wait for sensor to stabilize** - May take 5-10 seconds
4. **Check Serial Monitor** - Verify Arduino is sending non-zero values

## 📊 Data Format

The Python script expects one of these formats:

1. **Preferred:** `IR: 12345, RED: 67890`
2. **Alternative:** `12345, 67890`
3. **Alternative:** `12345 67890`

To change format, edit `arduino_max30100.ino` and modify the `Serial.print()` statements.

## 🔍 Debug Mode

In `PPG.py`, set `DEBUG_MODE = True` to see:
- Raw serial lines received
- Parse attempts
- Connection status
- Sample counts

Set to `False` to reduce console output.

## 📝 Notes

- **Sensor needs finger contact** - LED alone doesn't mean readings
- **First readings may be unstable** - Wait 5-10 seconds
- **Arduino Serial Monitor** - Use 9600 baud, no line ending needed
- **Python dependencies:** `pyserial`, `matplotlib`, `numpy`

## 🚀 Quick Test Checklist

- [ ] Arduino sketch uploaded successfully
- [ ] Serial Monitor shows data (format: "IR: X, RED: Y")
- [ ] `test_serial.py` receives data
- [ ] Finger placed on sensor
- [ ] `PPG.py` shows graph with data

If all checked but still no readings, check:
1. Sensor LED current settings
2. I2C wiring (SDA/SCL)
3. Power supply (5V stable)
4. Sensor module quality (some clones have issues)






