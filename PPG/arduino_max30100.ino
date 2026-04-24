/*
 * MAX30100 PPG Sensor - Arduino Sketch
 * Clean raw data output for ML processing
 * 
 * Hardware Connections:
 * MAX30100 VIN -> Arduino 5V
 * MAX30100 GND -> Arduino GND
 * MAX30100 SDA -> Arduino A4 (SDA)
 * MAX30100 SCL -> Arduino A5 (SCL)
 * 
 * Install MAX30100 library:
 * Tools -> Manage Libraries -> Search "MAX30100" -> Install "MAX30100lib" by sparkfun
 * 
 * Output format: IR=XXXXX,RED=YYYYY (one sample per line, no extra text)
 */

#include <Wire.h>
#include "MAX30100_PulseOximeter.h"

// Sampling configuration: 50-100 Hz (10-20ms period)
#define SAMPLE_PERIOD_MS     20  // 20ms = 50 Hz sampling rate

PulseOximeter pox;
uint32_t tsLastSample = 0;

void setup()
{
    Serial.begin(9600);
    
    // Wait for serial port to initialize
    delay(2000);
    
    // Initialize sensor
    if (!pox.begin()) {
        // Silent failure - just stop (no serial output to avoid noise)
        for(;;);
    }
    
    // Configure sensor for stable readings
    // Set LED currents for good signal-to-noise ratio
    pox.setIRLedCurrent(MAX30100_LED_CURR_11_0MA);  // 11.0mA for IR
    pox.setRedLedCurrent(MAX30100_LED_CURR_11_0MA); // 11.0mA for RED
    
    // Disable beat detection callback to avoid text noise
    pox.setOnBeatDetectedCallback(NULL);
    
    // Sensor is ready - start sampling
    tsLastSample = millis();
}

void loop()
{
    // Update sensor (handles DC removal and ambient light cancellation internally)
    pox.update();
    
    // Sample at configured rate (50 Hz = 20ms period)
    if (millis() - tsLastSample >= SAMPLE_PERIOD_MS) {
        // Get raw IR and RED values
        uint32_t ir = pox.getIR();
        uint32_t red = pox.getRed();
        
        // Send ONLY raw data in exact format: IR=XXXXX,RED=YYYYY
        Serial.print("IR=");
        Serial.print(ir);
        Serial.print(",RED=");
        Serial.println(red);
        
        tsLastSample = millis();
    }
}
