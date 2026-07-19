#!/usr/bin/env python3
"""
AccessBot Local Demo Simulator

A Flask app that simulates the AccessBot inference pipeline with realistic
timing and configurable success rates. Perfect for demos without hardware.

Run: python3 demo_sim_local.py
Then: Open http://localhost:5001 in your browser
"""

from flask import Flask, render_template, jsonify, request
import threading
import time
import random
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, List

app = Flask(__name__, template_folder='templates', static_folder='static')

# =============================================================================
# Scenario Definitions
# =============================================================================

@dataclass
class Scenario:
    name: str
    object_type: str
    success_rate: float  # 0.0-1.0
    confidence_range: tuple  # (min, max)
    distance_range: tuple  # (min_mm, max_mm)
    approach_angles: List[str]
    grasp_points: List[str]

SCENARIOS = {
    "banana": Scenario(
        name="Banana at 1m",
        object_type="banana",
        success_rate=0.95,
        confidence_range=(0.88, 0.99),
        distance_range=(950, 1050),
        approach_angles=["0°", "45°", "90°"],
        grasp_points=["body", "end"]
    ),
    "keys": Scenario(
        name="Keys in Clutter",
        object_type="keys",
        success_rate=0.80,
        confidence_range=(0.65, 0.88),
        distance_range=(800, 1200),
        approach_angles=["15°", "45°", "75°"],
        grasp_points=["ring", "body"]
    ),
    "phone": Scenario(
        name="Phone Tilted",
        object_type="phone",
        success_rate=0.85,
        confidence_range=(0.80, 0.95),
        distance_range=(1100, 1400),
        approach_angles=["30°", "60°"],
        grasp_points=["body", "corner"]
    ),
    "wildcard": Scenario(
        name="Wild Card",
        object_type="mystery_object",
        success_rate=0.70,
        confidence_range=(0.55, 0.90),
        distance_range=(600, 1500),
        approach_angles=["0°", "45°", "90°", "135°"],
        grasp_points=["center", "edge", "corner"]
    ),
}

# =============================================================================
# Simulation State
# =============================================================================

@dataclass
class SimulationState:
    status: str  # IDLE, RUNNING, COMPLETE, ERROR
    selected_scenarios: List[str]
    results: List[dict]
    current_scenario: Optional[str]
    current_result: Optional[dict]
    start_time: Optional[float]
    elapsed_time: float

state = SimulationState(
    status="IDLE",
    selected_scenarios=[],
    results=[],
    current_scenario=None,
    current_result=None,
    start_time=None,
    elapsed_time=0.0
)

state_lock = threading.Lock()
simulator_thread = None

# =============================================================================
# Simulation Engine
# =============================================================================

def simulate_scenario(scenario_key: str) -> dict:
    """
    Simulate one scenario with realistic inference latency.

    Timeline:
    - 0-3s: Classifying
    - 3-4s: Found object (Claude vision)
    - 4-13s: Planning grasp (Molmo2-ER)
    - 13-15s: Ready to grasp
    """
    scenario = SCENARIOS[scenario_key]

    # Determine success/failure
    success = random.random() < scenario.success_rate

    # Generate realistic results
    confidence = random.uniform(*scenario.confidence_range) if success else random.uniform(0.3, 0.6)
    distance_mm = random.randint(*scenario.distance_range) if success else random.randint(1500, 2500)
    approach_angle = random.choice(scenario.approach_angles)
    grasp_point = random.choice(scenario.grasp_points)

    result = {
        "scenario": scenario_key,
        "object_type": scenario.object_type,
        "confidence": round(confidence, 2),
        "distance_mm": distance_mm,
        "distance_m": round(distance_mm / 1000, 2),
        "approach_angle": approach_angle,
        "grasp_point": grasp_point,
        "success": success,
        "timestamp": datetime.now().isoformat(),
        "narrative_stages": []
    }

    return result

def run_simulation_worker(selected: List[str]):
    """
    Background worker that runs selected scenarios sequentially.
    Updates shared state with progress.
    """
    global state, simulator_thread

    with state_lock:
        state.status = "RUNNING"
        state.selected_scenarios = selected
        state.results = []
        state.start_time = time.time()
        state.elapsed_time = 0.0

    try:
        for scenario_key in selected:
            # Check if we should stop
            with state_lock:
                if state.status == "IDLE":  # User clicked stop
                    break
                state.current_scenario = scenario_key

            # Simulate the inference pipeline with realistic timing
            start = time.time()
            while time.time() - start < 15.0:  # 15 second simulation
                elapsed = time.time() - start

                with state_lock:
                    state.elapsed_time = elapsed

                # Simulate inference stages
                if elapsed < 3.0:
                    stage_text = "I'm looking for your item..."
                elif elapsed < 4.0:
                    stage_text = f"I found a {SCENARIOS[scenario_key].object_type}..."
                    if not state.current_result or "confidence" not in state.current_result:
                        result = simulate_scenario(scenario_key)
                        with state_lock:
                            state.current_result = result
                            if "found" not in result.get("narrative_stages", []):
                                result["narrative_stages"].append("found")
                elif elapsed < 13.0:
                    if state.current_result:
                        stage_text = f"I'll approach from {state.current_result['approach_angle']} using {state.current_result['grasp_point']} grip..."
                        if "planning" not in state.current_result.get("narrative_stages", []):
                            with state_lock:
                                state.current_result["narrative_stages"].append("planning")
                    else:
                        stage_text = "Planning grasp..."
                else:  # 13-15s
                    if state.current_result:
                        stage_text = "Ready to grasp" if state.current_result["success"] else "Could not grasp - retrying..."
                        if "complete" not in state.current_result.get("narrative_stages", []):
                            with state_lock:
                                state.current_result["narrative_stages"].append("complete")
                    else:
                        stage_text = "Complete"

                time.sleep(0.1)  # Update 10x per second

            # Finalize this scenario
            with state_lock:
                if state.current_result:
                    state.results.append(state.current_result)
                    state.current_result = None

        with state_lock:
            state.status = "COMPLETE" if state.status != "IDLE" else "IDLE"
            state.current_scenario = None

    except Exception as e:
        print(f"❌ Simulation error: {e}")
        with state_lock:
            state.status = "ERROR"
            state.current_scenario = None
    finally:
        simulator_thread = None

# =============================================================================
# Flask Routes
# =============================================================================

@app.route("/")
def index():
    """Serve the demo UI"""
    return render_template("demo_ui.html")

@app.route("/api/scenarios", methods=["GET"])
def get_scenarios():
    """Return available scenarios"""
    return jsonify({
        "scenarios": [
            {
                "id": key,
                "name": scenario.name,
                "success_rate": f"{int(scenario.success_rate * 100)}%"
            }
            for key, scenario in SCENARIOS.items()
        ]
    })

@app.route("/api/state", methods=["GET"])
def get_state():
    """Return current simulation state"""
    with state_lock:
        return jsonify({
            "status": state.status,
            "elapsed_time": round(state.elapsed_time, 1),
            "current_scenario": state.current_scenario,
            "results": state.results,
            "current_result": state.current_result,
            "total_scenarios": len(state.selected_scenarios),
            "completed_scenarios": len(state.results)
        })

@app.route("/api/start", methods=["POST"])
def start_simulation():
    """Start a new simulation with selected scenarios"""
    global simulator_thread

    data = request.get_json()
    selected = data.get("scenarios", [])

    if not selected:
        return jsonify({"error": "No scenarios selected"}), 400

    # Stop any running simulation
    with state_lock:
        if state.status == "RUNNING":
            state.status = "IDLE"
            time.sleep(0.1)  # Give worker time to stop

    # Start new simulation
    simulator_thread = threading.Thread(
        target=run_simulation_worker,
        args=(selected,),
        daemon=True
    )
    simulator_thread.start()

    return jsonify({"status": "started"})

@app.route("/api/stop", methods=["POST"])
def stop_simulation():
    """Stop the current simulation"""
    with state_lock:
        if state.status == "RUNNING":
            state.status = "IDLE"

    return jsonify({"status": "stopped"})

@app.route("/api/reset", methods=["POST"])
def reset_simulation():
    """Reset the simulation to initial state"""
    global state

    with state_lock:
        state.status = "IDLE"
        state.selected_scenarios = []
        state.results = []
        state.current_scenario = None
        state.current_result = None
        state.start_time = None
        state.elapsed_time = 0.0

    return jsonify({"status": "reset"})

# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    print("""
    ╔═══════════════════════════════════════════════════════════╗
    ║         AccessBot Local Demo Simulator                    ║
    ║                                                           ║
    ║  🚀 Starting Flask server on http://localhost:5001       ║
    ║                                                           ║
    ║  Scenarios:                                              ║
    ║    • Banana at 1m (95% success rate)                    ║
    ║    • Keys in Clutter (80% success rate)                 ║
    ║    • Phone Tilted (85% success rate)                    ║
    ║    • Wild Card (70% success rate)                       ║
    ║                                                           ║
    ║  Each scenario takes ~15 seconds to simulate             ║
    ║  (realistic inference latency: 3-4s Claude + 10-11s Molmo)
    ║                                                           ║
    ║  Press Ctrl+C to stop                                    ║
    ╚═══════════════════════════════════════════════════════════╝
    """)

    app.run(host="0.0.0.0", port=5001, debug=False)
