// Sensor wiring: GND, A0 (analog out), 5V (VCC), D2 (digital out)
const int moisturePin = A0;
const int moistureDigitalPin = 2;

void setup() {
  pinMode(moistureDigitalPin, INPUT);
  Serial.begin(9600);      // For debugging to PC
  Serial1.begin(9600);     // To KINEIS module (adjust pins as per dev kit)
  delay(2000);
  Serial.println("Starting SewerCast IoT...");
}

void loop() {
  int sensorValue = analogRead(moisturePin);
  // Convert 0-1023 to a percentage (0-100%)
  int moisturePercent = map(sensorValue, 1023, 0, 0, 100); 
  
  Serial.print("Soil Moisture: ");
  Serial.print(moisturePercent);
  Serial.println("%");

  // Send to KINEIS (Check your specific dev kit documentation for exact AT command)
  // Usually looks something like this:
  Serial1.print("AT+SEND=");
  Serial1.println(moisturePercent); 

  delay(5000); // Demo cadence: 5 s between sends. Bump to 600000 (10 min) for power/bandwidth savings in the field.
}
