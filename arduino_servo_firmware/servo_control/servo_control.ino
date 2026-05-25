/*
 * Swaytail Grip Servo Control Firmware - Arduino Mega2560
 *
 * Controls single MG996R servo for gripper claw:
 * - Servo (Grip): Claw open/close control (pin 2)
 *
 * Serial Protocol (9600 baud):
 *   S0:0    → Close claw
 *   S0:90   → Neutral (half-open)
 *   S0:180  → Fully open
 *   STOP    → Halt servo (cuts power, stops all movement)
 *   PING    → Test connection
 *
 * Responses:
 *   OK:S0:90      → Command executed successfully
 *   STOPPED       → Servo halted
 *   ERROR:BadFormat
 *   ERROR:InvalidAngle
 *   PONG          → Connection test response
 */

#include <Servo.h>

// ============================================================================
// Servo Configuration
// ============================================================================

#define GRIP_PIN 2      // Grip servo on pin 2 (PWM)

#define SERVO_MIN_ANGLE 0
#define SERVO_MAX_ANGLE 180
#define SERVO_NEUTRAL 90

// Servo object
Servo gripServo;

// Current servo angle
int gripAngle = SERVO_NEUTRAL;

// Servo state
boolean servoStopped = false;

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
  // Initialize serial communication (9600 baud)
  Serial.begin(9600);

  // Attach servo to pin with frequency 50 Hz (standard servo)
  gripServo.attach(GRIP_PIN);

  // Initialize servo to neutral position
  gripServo.write(SERVO_MIN_ANGLE);

  // Small delay for servo to initialize
  delay(500);

  // Signal ready
  Serial.println("GRIP_READY");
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

  // Handle STOP command
  if (strcmp(cmd, "STOP") == 0) {
    if (!servoStopped) {
      gripServo.detach();  // Cut power to servo
      servoStopped = true;
    }
    Serial.println("STOPPED");
    return;
  }

  // Handle grip servo command: S0:90
  // Format: S0:{angle}
  if (cmd[0] == 'S' && cmd[1] == '0' && cmd[2] == ':') {
    // Parse angle
    int angle = -1;
    int parseResult = sscanf(&cmd[3], "%d", &angle);

    if (parseResult != 1) {
      Serial.print("ERROR:BadFormat:");
      Serial.println(cmd);
      return;
    }

    // Validate angle
    if (angle < SERVO_MIN_ANGLE || angle > SERVO_MAX_ANGLE) {
      Serial.print("ERROR:InvalidAngle:");
      Serial.println(angle);
      return;
    }

    // Re-attach servo if it was stopped
    if (servoStopped) {
      gripServo.attach(GRIP_PIN);
      servoStopped = false;
    }

    // Move servo (invert angle: 0° becomes 180°, 180° becomes 0°)
    int invertedAngle = 180 - angle;
    gripAngle = angle;
    gripServo.write(invertedAngle);
    Serial.print("OK:S0:");
    Serial.println(angle);
    return;
  }

  // Unknown command
  Serial.print("ERROR:UnknownCommand:");
  Serial.println(cmd);
}

// ============================================================================
// Utility Functions
// ============================================================================

// Get current grip angle
int getGripAngle() {
  return gripAngle;
}

// Move servo with smooth motion (optional)
// Gradually move from current to target angle
void moveServoSmooth(int targetAngle, int delayMs) {
  int step = (targetAngle > gripAngle) ? 1 : -1;

  for (int angle = gripAngle; angle != targetAngle; angle += step) {
    gripServo.write(angle);
    delay(delayMs);
  }

  // Ensure we reach target
  gripServo.write(targetAngle);
  gripAngle = targetAngle;
}
