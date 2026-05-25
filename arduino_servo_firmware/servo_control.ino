/*
 * Swaytail Servo Control Firmware - Arduino Mega2560
 *
 * Controls two MG996R servos via serial commands from Jetson Orin Nano:
 * - Servo 0 (Pan): Left-right gripper positioning (pin 2)
 * - Servo 1 (Grip): Gripper open/close control (pin 3)
 *
 * Serial Protocol (9600 baud):
 *   S0:90   → Move pan servo to 90°
 *   S1:45   → Move gripper servo to 45°
 *   PING    → Test connection
 *
 * Responses:
 *   OK:S0:90      → Command executed successfully
 *   ERROR:BadFormat
 *   ERROR:InvalidAngle
 *   ERROR:BadServoID
 *   PONG          → Connection test response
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

// Current servo angles
int panAngle = SERVO_NEUTRAL;
int gripAngle = SERVO_NEUTRAL;

// ============================================================================
// Serial Command Buffer
// ============================================================================

#define BUFFER_SIZE 32
char commandBuffer[BUFFER_SIZE];
int bufferIndex = 0;

// ============================================================================
// Setup
// ============================================================================

void setup() {
  // Initialize serial communication (9600 baud, same as motor controller)
  Serial.begin(9600);

  // Attach servos to pins with frequency 50 Hz (standard servo)
  panServo.attach(PAN_PIN);
  gripServo.attach(GRIP_PIN);

  // Initialize servos to neutral position
  panServo.write(SERVO_NEUTRAL);
  gripServo.write(SERVO_NEUTRAL);

  // Small delay for servos to initialize
  delay(500);

  // Signal ready
  Serial.println("SERVO_READY");
}

// ============================================================================
// Main Loop
// ============================================================================

void loop() {
  // Listen for incoming serial data
  if (Serial.available() > 0) {
    char inChar = Serial.read();

    // Newline or carriage return signals end of command
    if (inChar == '\n' || inChar == '\r') {
      if (bufferIndex > 0) {
        commandBuffer[bufferIndex] = '\0';
        processCommand(commandBuffer);
        bufferIndex = 0;
      }
    }
    // Add character to buffer
    else if (bufferIndex < BUFFER_SIZE - 1) {
      commandBuffer[bufferIndex++] = inChar;
    }
    else {
      // Buffer overflow
      Serial.println("ERROR:BufferOverflow");
      bufferIndex = 0;
    }
  }
}

// ============================================================================
// Command Processing
// ============================================================================

void processCommand(char* cmd) {
  // Trim whitespace
  int len = strlen(cmd);
  while (len > 0 && (cmd[len-1] == ' ' || cmd[len-1] == '\t')) {
    cmd[--len] = '\0';
  }

  // Handle PING command
  if (strcmp(cmd, "PING") == 0) {
    Serial.println("PONG");
    return;
  }

  // Handle servo commands: S0:90 or S1:45
  // Format: S{servoID}:{angle}
  if (cmd[0] == 'S' && cmd[1] >= '0' && cmd[1] <= '1' && cmd[2] == ':') {
    int servoID = cmd[1] - '0';  // Convert char to int (0 or 1)

    // Parse angle
    int angle = -1;
    int parseResult = sscanf(&cmd[3], "%d", &angle);

    if (parseResult != 1) {
      Serial.print("ERROR:BadFormat");
      Serial.print(":");
      Serial.println(cmd);
      return;
    }

    // Validate angle
    if (angle < SERVO_MIN_ANGLE || angle > SERVO_MAX_ANGLE) {
      Serial.print("ERROR:InvalidAngle:");
      Serial.println(angle);
      return;
    }

    // Move servo based on ID
    if (servoID == 0) {
      // Pan servo
      panAngle = angle;
      panServo.write(angle);
      Serial.print("OK:S0:");
      Serial.println(angle);
    }
    else if (servoID == 1) {
      // Gripper servo
      gripAngle = angle;
      gripServo.write(angle);
      Serial.print("OK:S1:");
      Serial.println(angle);
    }
    else {
      Serial.print("ERROR:BadServoID:");
      Serial.println(servoID);
    }
    return;
  }

  // Unknown command
  Serial.print("ERROR:UnknownCommand:");
  Serial.println(cmd);
}

// ============================================================================
// Utility Functions
// ============================================================================

// Move servo with speed control (optional)
// Gradually move from current to target angle
void moveServoSmooth(Servo& servo, int currentAngle, int targetAngle, int delayMs) {
  int step = (targetAngle > currentAngle) ? 1 : -1;

  for (int angle = currentAngle; angle != targetAngle; angle += step) {
    servo.write(angle);
    delay(delayMs);
  }

  // Ensure we reach target
  servo.write(targetAngle);
}

// Get current pan angle
int getPanAngle() {
  return panAngle;
}

// Get current gripper angle
int getGripAngle() {
  return gripAngle;
}

// Status query (optional)
void printStatus() {
  Serial.print("STATUS:Pan=");
  Serial.print(panAngle);
  Serial.print("°,Grip=");
  Serial.print(gripAngle);
  Serial.println("°");
}
