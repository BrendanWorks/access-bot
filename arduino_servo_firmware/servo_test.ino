/*
 * Swaytail Servo Test Firmware - Arduino Mega2560
 *
 * Standalone test sketch for validating servo hardware without Jetson.
 * Cycles each servo through full range (0° → 90° → 180°) and logs to serial monitor.
 *
 * Upload this sketch to test servos independently. No external serial commands needed.
 * Monitor on Serial Monitor at 9600 baud.
 *
 * Expected output:
 *   Pan servo: 0° → 90° → 180° → ...
 *   Grip servo: 0° → 90° → 180° → ...
 */

#include <Servo.h>

// ============================================================================
// Servo Configuration
// ============================================================================

#define PAN_PIN 2       // Pan servo on pin 2 (PWM)
#define GRIP_PIN 3      // Gripper servo on pin 3 (PWM)

#define SERVO_MIN_ANGLE 0
#define SERVO_MAX_ANGLE 180
#define SERVO_NEUTRAL 90

// Servo objects
Servo panServo;
Servo gripServo;

// Test timing
#define MOVE_DURATION_MS 1000   // Time for servo to move (ms)
#define DWELL_TIME_MS 500       // Time to hold position (ms)
#define CYCLE_INTERVAL_MS 3500  // Time between full cycles (ms)

// Test state
int testCycleCount = 0;
unsigned long lastCycleTime = 0;

// ============================================================================
// Setup
// ============================================================================

void setup() {
  // Initialize serial for monitoring
  Serial.begin(9600);

  // Wait for serial monitor to connect (optional, helps with early print())
  delay(1000);

  Serial.println("================================================");
  Serial.println("Swaytail Servo Test - Arduino Mega2560");
  Serial.println("================================================");
  Serial.println();

  // Attach servos
  Serial.println("Attaching servos...");
  panServo.attach(PAN_PIN);
  gripServo.attach(GRIP_PIN);
  Serial.println("  ✓ Pan servo attached to pin 2");
  Serial.println("  ✓ Grip servo attached to pin 3");
  Serial.println();

  // Initialize to neutral
  Serial.println("Initializing to neutral position (90°)...");
  panServo.write(SERVO_NEUTRAL);
  gripServo.write(SERVO_NEUTRAL);
  delay(500);
  Serial.println("  ✓ Both servos ready at 90°");
  Serial.println();

  // Ready for testing
  Serial.println("Starting continuous test cycle...");
  Serial.println("Press Ctrl+C to stop, or monitor servo movement below.");
  Serial.println();

  lastCycleTime = millis();
}

// ============================================================================
// Main Loop - Continuous Test
// ============================================================================

void loop() {
  // Get current time
  unsigned long currentTime = millis();

  // Every ~3.5 seconds, run a full cycle
  if (currentTime - lastCycleTime >= CYCLE_INTERVAL_MS) {
    testCycleCount++;

    Serial.print("=== Cycle ");
    Serial.print(testCycleCount);
    Serial.println(" ===");

    // Test pan servo
    testServo(panServo, "Pan", PAN_PIN);

    delay(500);  // Small delay between servo tests

    // Test grip servo
    testServo(gripServo, "Grip", GRIP_PIN);

    Serial.println();

    lastCycleTime = currentTime;
  }
}

// ============================================================================
// Servo Test Function
// ============================================================================

void testServo(Servo& servo, const char* servoName, int pin) {
  Serial.print(servoName);
  Serial.print(" servo (pin ");
  Serial.print(pin);
  Serial.println("): ");

  // Test position 1: 0 degrees
  Serial.print("  Moving to 0°...");
  servo.write(SERVO_MIN_ANGLE);
  delay(MOVE_DURATION_MS);
  Serial.println(" ✓");

  // Test position 2: 90 degrees (neutral)
  Serial.print("  Moving to 90°...");
  servo.write(SERVO_NEUTRAL);
  delay(MOVE_DURATION_MS);
  Serial.println(" ✓");

  // Test position 3: 180 degrees
  Serial.print("  Moving to 180°...");
  servo.write(SERVO_MAX_ANGLE);
  delay(MOVE_DURATION_MS);
  Serial.println(" ✓");

  // Return to neutral
  Serial.print("  Returning to 90°...");
  servo.write(SERVO_NEUTRAL);
  delay(MOVE_DURATION_MS);
  Serial.println(" ✓");
}

// ============================================================================
// Alternative: Smooth Sweep Test (uncomment setup() below to use)
// ============================================================================

/*
// Uncomment this setup() to test smooth sweeps instead of discrete angles
void setup_smooth_sweep() {
  Serial.begin(9600);
  delay(1000);

  Serial.println("Servo Smooth Sweep Test");
  Serial.println();

  panServo.attach(PAN_PIN);
  gripServo.attach(GRIP_PIN);
  Serial.println("Servos attached. Starting smooth sweep...");

  lastCycleTime = millis();
}

void loop_smooth_sweep() {
  unsigned long currentTime = millis();

  if (currentTime - lastCycleTime >= 5000) {  // Every 5 seconds
    testCycleCount++;

    // Pan servo: sweep 0 → 180 → 0
    Serial.print("Pan sweep ");
    Serial.print(testCycleCount);
    Serial.print(": ");
    for (int angle = 0; angle <= 180; angle += 5) {
      panServo.write(angle);
      Serial.print(angle);
      Serial.print(" ");
      delay(20);
    }
    for (int angle = 180; angle >= 0; angle -= 5) {
      panServo.write(angle);
      Serial.print(angle);
      Serial.print(" ");
      delay(20);
    }
    Serial.println("✓");

    delay(1000);

    // Grip servo: sweep 0 → 180 → 0
    Serial.print("Grip sweep ");
    Serial.print(testCycleCount);
    Serial.print(": ");
    for (int angle = 0; angle <= 180; angle += 5) {
      gripServo.write(angle);
      Serial.print(angle);
      Serial.print(" ");
      delay(20);
    }
    for (int angle = 180; angle >= 0; angle -= 5) {
      gripServo.write(angle);
      Serial.print(angle);
      Serial.print(" ");
      delay(20);
    }
    Serial.println("✓");

    lastCycleTime = currentTime;
  }
}
*/
