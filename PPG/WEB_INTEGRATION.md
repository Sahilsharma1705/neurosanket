# PPG Test Integration - Web Portal Guide

## Overview

The PPG (Photoplethysmography) test feature has been integrated into the Epilepsy Care web portal, allowing clinicians to perform live PPG readings and generate detailed reports for patients.

## Features

1. **Add PPG Test Button** - Available on patient detail page
2. **Live PPG Reading Page** - Real-time sensor data visualization
3. **PPG Result Report** - Comprehensive analysis with medical insights

## How to Use

### Step 1: Access PPG Test

1. Navigate to any patient's detail page
2. Click the **"Add PPG Test"** button (teal gradient button next to "Upload Test")
3. You'll be taken to the Live PPG Reading page

### Step 2: Prepare Sensor

1. Ensure MAX30100 sensor is connected to Arduino Uno on COM3
2. Upload the `arduino_max30100.ino` sketch to Arduino
3. Click **"Test Connection"** to verify sensor is working

### Step 3: Start Reading

1. Place patient's finger firmly on the MAX30100 sensor
2. Click **"Start PPG Reading"** button
3. Real-time graph will display IR and Red PPG signals
4. Monitor signal quality indicators:
   - ✓ Green = Good signal
   - ⚠ Yellow = Fair signal  
   - ✗ Red = Poor/No signal

### Step 4: Stop and Generate Report

1. Keep finger on sensor for at least 30 seconds for accurate readings
2. Click **"Stop & Save"** button
3. System will process data and redirect to PPG Result page

### Step 5: Review Results

The PPG Result page displays:
- **Heart Rate** (BPM)
- **SpO2** (Oxygen Saturation %)
- **Signal Quality** assessment
- **Peaks Detected** (heartbeats)
- **Signal Statistics** (IR/Red mean and std deviation)
- **Clinical Recommendations** (if any abnormalities detected)
- **Complete Signal Waveform** visualization

## Backend API Endpoints

### Start PPG Reading
```
POST /api/ppg/start?patient_id={id}
```

### Test Connection
```
GET /api/ppg/test-connection?patient_id={id}
```

### Get PPG Data
```
GET /api/ppg/data?patient_id={id}
```
Returns current samples from sensor

### Save PPG Data
```
POST /api/ppg/save
Body: {
  "patient_id": int,
  "ir_data": [int],
  "red_data": [int],
  "timestamps": [float],
  "sample_count": int,
  "duration": float
}
```

### View Result
```
GET /patients/{patient_id}/ppg/result/{ppg_test_id}
```

## Data Storage

- PPG test data is saved as JSON files in `patient_data/{patient_id}/ppg_test_{timestamp}.json`
- Test record is created in `tests` table with test_name "PPG Test - {timestamp}"
- Analysis results include heart rate, SpO2, signal quality, and recommendations

## Troubleshooting

### "Connection failed" error
- Check Arduino is connected to COM3
- Close Arduino IDE Serial Monitor
- Verify `arduino_max30100.ino` is uploaded

### No data received
- Ensure finger is properly placed on sensor
- Check sensor LED is active
- Try increasing LED current in Arduino sketch

### Poor signal quality
- Reposition finger on sensor
- Ensure good contact
- Wait for sensor to stabilize (5-10 seconds)

## Technical Notes

- Real-time data polling: 100ms intervals
- Chart displays up to 500 points for performance
- Analysis uses peak detection for heart rate calculation
- SpO2 calculation: Simplified formula (110 - 25 * R/IR ratio)
- Results are indicative and should be interpreted by qualified clinicians

## Future Enhancements

- Background serial reading service
- WebSocket for real-time updates
- Advanced signal processing algorithms
- Export PDF reports
- Historical trend analysis





