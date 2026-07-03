/*
 * AccessBot Motor + Servo Controller - Arduino Mega2560
 *
 * COMBINED firmware for controlling BOTH:
 * - Four drive motors (front-left, front-right, rear-left, rear-right)
 * - Gripper servo (Swaytail claw)
 *
 * All commands on single serial connection (9600 baud):
 *
 * MOTOR COMMANDS (3 speed levels each):
 *   move_forward_slow/normal/fast
 *   move_backward_slow/normal/fast
 *   turn_left_slow/normal/fast
 *   turn_right_slow/normal/fast
 *   stop
 *
 * SERVO COMMANDS:
 *   S0:XXX    - Move servo to angle XXX (0-180)
 *   PING      - Test connection
 *
 * ENCODER COMMANDS (rear-left / driver's-side-rear wheel only):
 *   GET_RPM         - Raw pulse count since last reset
 *   GET_DISTANCE    - Distance traveled in mm (pulse count * mm/pulse)
 *   RESET_DISTANCE  - Zero the pulse count
 *
 * RESPONSES:
 *   OK        - Motor command executed
 *   OK:S0:XXX - Servo moved to angle
 *   OK:RPM_COUNT:N        - Encoder raw pulse count
 *   OK:DISTANCE_MM:X.X    - Encoder-derived distance in mm
 *   OK:DISTANCE_RESET     - Pulse count zeroed
 *   ERROR:... - Command failed
 *   PONG      - Connection test response
 *   READY     - Startup complete
 */

/*
 * FIRMWARE VERSION: 4.3
 * - Fixed forward/backward motor directions (was reversed in v2)
 * - Fixed left/right turn DIRECTION (left/right were swapped in v3)
 * - v4.1: raised turn PWM (slow 50->80, normal 100->160, fast 180->240)
 *         so in-place turns have enough torque to overcome friction
 * - v4.2: added rear-left (driver's-side-rear) wheel encoder support
 *         (pin 3, GET_RPM/GET_DISTANCE/RESET_DISTANCE serial commands),
 *         initial constants (65mm wheel, 20 PPR) were rough estimates
 * - v4.3: calibrated encoder constants from bench testing (500mm/1m/2m/3m
 *         runs measured against tape): wheel re-measured at 67.5mm, PPR
 *         corrected 20->10 (~21.21mm/pulse). Residual error after
 *         calibration was consistently ~80mm absolute overshoot regardless
 *         of run length (coast/stopping distance + poll latency, not a
 *         constant error) — see accessbot_rear_left_encoder memory.
 */

#include <Servo.h>

// ============================================================================
// MOTOR PINS (Mecanum robot with 4 motors)
// ============================================================================

#define speedPinR 9    // Front Right PWM
#define RightMotorDirPin1  22   // Front Right dir pin 1
#define RightMotorDirPin2  24   // Front Right dir pin 2
#define LeftMotorDirPin1  26    // Front Left dir pin 1
#define LeftMotorDirPin2  28    // Front Left dir pin 2
#define speedPinL 10   // Front Left PWM

#define speedPinRB 11   // Rear Right PWM
#define RightMotorDirPin1B  5    // Rear Right dir pin 1
#define RightMotorDirPin2B 6     // Rear Right dir pin 2
#define LeftMotorDirPin1B 7      // Rear Left dir pin 1
#define LeftMotorDirPin2B 8      // Rear Left dir pin 2
#define speedPinLB 12   // Rear Left PWM

// ============================================================================
// SERVO PINS (Gripper)
// ============================================================================

#define PAN_PIN 2       // Gripper servo on pin 2 (PWM)
#define SERVO_MIN_ANGLE 0
#define SERVO_MAX_ANGLE 180
#define SERVO_NEUTRAL 90

// ============================================================================
// WHEEL ENCODER (rear-left / driver's-side-rear motor only, for now)
// ============================================================================
// Single-channel (non-quadrature) optical encoder: pulse count only, no
// direction. Direction is inferred from whichever motor command was sent,
// not from the encoder signal.

#define ENCODER_REAR_LEFT_PIN 3   // Hardware interrupt pin; pin 2 is taken by the gripper servo
#define WHEEL_DIAMETER_MM 67.5
#define ENCODER_PPR 10            // pulses per wheel revolution (slots on the disc) —
                                   // corrected from 20 after a 1000mm bench test measured
                                   // 2x the calculated distance (see encoder_distance_test.py)
#define MM_PER_PULSE (PI * WHEEL_DIAMETER_MM / ENCODER_PPR)  // ~21.21mm/pulse

volatile unsigned long encoderRearLeftPulseCount = 0;

void encoderRearLeftISR() {
  encoderRearLeftPulseCount++;
}

// ============================================================================
// MOTOR SPEED LEVELS
// ============================================================================

#define SPEED_SLOW 60
#define SPEED_NORMAL 130
#define SPEED_FAST 220

#define TURN_SPEED_SLOW 80
#define TURN_SPEED_NORMAL 160
#define TURN_SPEED_FAST 240

// ============================================================================
// SERVO OBJECT
// ============================================================================

Servo gripperServo;
int gripperAngle = SERVO_NEUTRAL;

// ============================================================================
// SERIAL COMMAND BUFFER
// ============================================================================

#define BUFFER_SIZE 32
char commandBuffer[BUFFER_SIZE];
int bufferIndex = 0;

// ============================================================================
// MOTOR CONTROL FUNCTIONS (from m2_motor_controller.ino)
// ============================================================================

void go_advance(int speed) {
  // v3: wheel "_fwd" physically drove the base backward, so forward uses _bck.
  RL_bck(speed);
  RR_bck(speed);
  FR_bck(speed);
  FL_bck(speed);
}

void go_back(int speed) {
  // v3: swapped to _fwd to match the corrected forward direction above.
  RL_fwd(speed);
  RR_fwd(speed);
  FR_fwd(speed);
  FL_fwd(speed);
}

void left_turn(int speed) {
  // v4: left side forward, right side backward (swapped from v3 — turns were reversed).
  // (Driving only one side stalls — the un-driven gearmotors aren't
  //  backdrivable and act as a locked pivot the base can't rotate around.)
  RL_fwd(speed);
  FL_fwd(speed);
  RR_bck(speed);
  FR_bck(speed);
}

void right_turn(int speed) {
  // v4: left side backward, right side forward (swapped from v3).
  RL_bck(speed);
  FL_bck(speed);
  RR_fwd(speed);
  FR_fwd(speed);
}

void FR_fwd(int speed) {
  digitalWrite(RightMotorDirPin1, LOW);
  digitalWrite(RightMotorDirPin2, HIGH);
  analogWrite(speedPinR, speed);
}

void FR_bck(int speed) {
  digitalWrite(RightMotorDirPin1, HIGH);
  digitalWrite(RightMotorDirPin2, LOW);
  analogWrite(speedPinR, speed);
}

void FL_fwd(int speed) {
  digitalWrite(LeftMotorDirPin1, LOW);
  digitalWrite(LeftMotorDirPin2, HIGH);
  analogWrite(speedPinL, speed);
}

void FL_bck(int speed) {
  digitalWrite(LeftMotorDirPin1, HIGH);
  digitalWrite(LeftMotorDirPin2, LOW);
  analogWrite(speedPinL, speed);
}

void RR_fwd(int speed) {
  digitalWrite(RightMotorDirPin1B, LOW);
  digitalWrite(RightMotorDirPin2B, HIGH);
  analogWrite(speedPinRB, speed);
}

void RR_bck(int speed) {
  digitalWrite(RightMotorDirPin1B, HIGH);
  digitalWrite(RightMotorDirPin2B, LOW);
  analogWrite(speedPinRB, speed);
}

void RL_fwd(int speed) {
  digitalWrite(LeftMotorDirPin1B, LOW);
  digitalWrite(LeftMotorDirPin2B, HIGH);
  analogWrite(speedPinLB, speed);
}

void RL_bck(int speed) {
  digitalWrite(LeftMotorDirPin1B, HIGH);
  digitalWrite(LeftMotorDirPin2B, LOW);
  analogWrite(speedPinLB, speed);
}

void stop_Stop() {
  analogWrite(speedPinLB, 0);
  analogWrite(speedPinRB, 0);
  analogWrite(speedPinL, 0);
  analogWrite(speedPinR, 0);
}

void init_GPIO() {
  pinMode(RightMotorDirPin1, OUTPUT);
  pinMode(RightMotorDirPin2, OUTPUT);
  pinMode(speedPinL, OUTPUT);
  pinMode(LeftMotorDirPin1, OUTPUT);
  pinMode(LeftMotorDirPin2, OUTPUT);
  pinMode(speedPinR, OUTPUT);
  pinMode(RightMotorDirPin1B, OUTPUT);
  pinMode(RightMotorDirPin2B, OUTPUT);
  pinMode(speedPinLB, OUTPUT);
  pinMode(LeftMotorDirPin1B, OUTPUT);
  pinMode(LeftMotorDirPin2B, OUTPUT);
  pinMode(speedPinRB, OUTPUT);
  stop_Stop();
}

// ============================================================================
// COMMAND PROCESSING
// ============================================================================

void processCommand(char* cmd) {
  // Trim whitespace
  int len = strlen(cmd);
  while (len > 0 && (cmd[len-1] == '\n' || cmd[len-1] == '\r' || cmd[len-1] == ' ')) {
    cmd[--len] = '\0';
  }

  // ========== MOTOR COMMANDS ==========
  if (strcmp(cmd, "move_forward_slow") == 0) {
    go_advance(SPEED_SLOW);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "move_forward_normal") == 0 || strcmp(cmd, "move_forward") == 0) {
    go_advance(SPEED_NORMAL);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "move_forward_fast") == 0) {
    go_advance(SPEED_FAST);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "move_backward_slow") == 0) {
    go_back(SPEED_SLOW);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "move_backward_normal") == 0 || strcmp(cmd, "move_backward") == 0) {
    go_back(SPEED_NORMAL);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "move_backward_fast") == 0) {
    go_back(SPEED_FAST);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "turn_left_slow") == 0) {
    left_turn(TURN_SPEED_SLOW);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "turn_left_normal") == 0 || strcmp(cmd, "turn_left") == 0) {
    left_turn(TURN_SPEED_NORMAL);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "turn_left_fast") == 0) {
    left_turn(TURN_SPEED_FAST);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "turn_right_slow") == 0) {
    right_turn(TURN_SPEED_SLOW);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "turn_right_normal") == 0 || strcmp(cmd, "turn_right") == 0) {
    right_turn(TURN_SPEED_NORMAL);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "turn_right_fast") == 0) {
    right_turn(TURN_SPEED_FAST);
    Serial.println("OK");
    return;
  }
  else if (strcmp(cmd, "stop") == 0) {
    stop_Stop();
    Serial.println("OK");
    return;
  }

  // ========== SERVO COMMANDS ==========
  else if (strcmp(cmd, "PING") == 0) {
    Serial.println("PONG");
    return;
  }
  // Simple servo aliases for testing
  else if (strcmp(cmd, "OPEN") == 0) {
    gripperAngle = 0;
    gripperServo.write(0);
    Serial.println("OK:OPEN");
    return;
  }
  else if (strcmp(cmd, "CLOSE") == 0) {
    gripperAngle = 180;
    gripperServo.write(180);
    Serial.println("OK:CLOSE");
    return;
  }
  else if (strcmp(cmd, "NEUTRAL") == 0) {
    gripperAngle = 90;
    gripperServo.write(90);
    Serial.println("OK:NEUTRAL");
    return;
  }
  else if (strcmp(cmd, "STOP") == 0 || strcmp(cmd, "SERVO_STOP") == 0) {
    // Stop servo by holding current position (no-op, servo maintains angle)
    Serial.println("OK:STOP");
    return;
  }

  // ========== ENCODER COMMANDS (rear-left / driver's-side-rear) ==========
  else if (strcmp(cmd, "GET_RPM") == 0) {
    noInterrupts();
    unsigned long count = encoderRearLeftPulseCount;
    interrupts();
    Serial.print("OK:RPM_COUNT:");
    Serial.println(count);
    return;
  }
  else if (strcmp(cmd, "GET_DISTANCE") == 0) {
    noInterrupts();
    unsigned long count = encoderRearLeftPulseCount;
    interrupts();
    float distance_mm = count * MM_PER_PULSE;
    Serial.print("OK:DISTANCE_MM:");
    Serial.println(distance_mm, 1);
    return;
  }
  else if (strcmp(cmd, "RESET_DISTANCE") == 0) {
    noInterrupts();
    encoderRearLeftPulseCount = 0;
    interrupts();
    Serial.println("OK:DISTANCE_RESET");
    return;
  }

  // Handle servo commands: S0:XXX (angle control)
  else if (cmd[0] == 'S' && cmd[1] == '0' && cmd[2] == ':') {
    int angle = -1;
    int parseResult = sscanf(&cmd[3], "%d", &angle);

    if (parseResult != 1) {
      Serial.print("ERROR:BadFormat:");
      Serial.println(cmd);
      return;
    }

    if (angle < SERVO_MIN_ANGLE || angle > SERVO_MAX_ANGLE) {
      Serial.print("ERROR:InvalidAngle:");
      Serial.println(angle);
      return;
    }

    // Move servo
    gripperAngle = angle;
    gripperServo.write(angle);
    Serial.print("OK:S0:");
    Serial.println(angle);
    return;
  }

  // Unknown command
  Serial.print("ERROR:unknown_command:");
  Serial.println(cmd);
}

// ============================================================================
// SETUP
// ============================================================================

void setup() {
  // Initialize motors
  init_GPIO();

  // Initialize rear-left wheel encoder
  pinMode(ENCODER_REAR_LEFT_PIN, INPUT);
  attachInterrupt(digitalPinToInterrupt(ENCODER_REAR_LEFT_PIN), encoderRearLeftISR, RISING);

  // Initialize servo
  gripperServo.attach(PAN_PIN);
  gripperServo.write(SERVO_NEUTRAL);
  delay(500);

  // Initialize serial
  Serial.begin(9600);
  Serial.println("READY");
  Serial.println("FIRMWARE_VERSION:4.3");  // 4.3 = 4.2 + calibrated encoder constants (67.5mm/10PPR)
}

// ============================================================================
// MAIN LOOP
// ============================================================================

void loop() {
  if (Serial.available() > 0) {
    char inChar = Serial.read();

    // Newline signals end of command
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
      Serial.println("ERROR:buffer_overflow");
      bufferIndex = 0;
    }
  }
}
