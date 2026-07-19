<img width="515" height="267" alt="image" src="https://github.com/user-attachments/assets/556e64b2-476d-4d53-a587-476686854513" />


AccessBot
A robot that finds dropped objects and picks them up. It costs less than $1,000 to build. It uses AI2's Molmo models. It works.
The Problem
I work in paratransit. Someone drops a pen. A phone. Their keys. Because they can't physically bend down, that simple task becomes impossible without help.
This robot solves that. It finds your stuff and picks it up. Even if it's never seen your stuff before.
How It Works
MolmoPoint (AI2) looks at the camera image and does two things at once: identifies what the object is and finds its pixel location in the frame. That's the detection.
Molmo2-ER (AI2) takes that same image and that pixel location and plans how to grasp the object. It answers a hard question: given this object at this location and this context, how do I actually grab it? Most vision models describe scenes. Few plan physical actions. Molmo2-ER does both.
The robot executes that plan. It measures distance to the object using a depth camera. It drives forward using wheel encoder feedback. When it gets close, the gripper closes.
That's the whole thing. No complicated state estimation. No inverse kinematics. Just: detect, reason, execute.
What Makes This Real
This isn't a simulation or a benchmark. It runs on a Jetson Orin Nano with 8GB of VRAM. The depth camera is a consumer Orbbec Astra Pro. The gripper is a $26 hobby servo kit. The chassis is a $38 robot platform.
Everything is off-the-shelf. Everything is sourced from standard hobby robotics suppliers. Nothing is custom-manufactured.
The inference runs through Modal because the Jetson can't fit Molmo's weights locally. That's honest—if you're running larger models, you accept cloud inference. The code handles that cleanly: async job submission, persistent polling, graceful fallbacks if inference times out.
The Architecture
<img width="1363" height="624" alt="image" src="https://github.com/user-attachments/assets/e952cfa2-83b7-418e-a620-d86405bdebd2" />
Camera captures RGB and depth frames. MolmoPoint inference identifies the object and returns pixel coordinates (x, y) in RGB space. Those coordinates get mapped to depth space using the camera's intrinsics. The depth value at that pixel is the approach distance. Molmo2-ER runs in parallel and outputs grasp reasoning—angle, grip strength, approach speed. The autonomy state machine chains detection → panning (if the object is off-center, the robot pans until it's centered where depth coverage is reliable) → approach (using wheel encoder feedback to drive the exact measured distance) → alignment (servo-driven pan/tilt to the detected angle) → grasp (gripper closes) → retreat (back away) → drop (gripper opens).
At each step, if something is invalid (no detection, no depth, encoder stall), the sequence either retries or falls back safely. The robot never moves without confidence.
Why This Matters
The technology for this exists today. Molmo models are available. Jetson hardware is $100. Depth cameras are cheap. Grippers are $26.
The barrier isn't capability. It's someone building it, documenting it, and making it work end-to-end on real hardware with real constraints. That's the work.
Most AI projects live in notebooks. This one moves things. That requires systems thinking: camera integration, motor control, real-time feedback loops, fault tolerance, and a UI that shows what's happening.
Getting Started
Clone the repo. MAP.md explains the repo layout (live code vs. legacy/). Setup and hardware guides are in docs/guides/ (see ASSEMBLY_AND_BRINGUP.md and DEPTH_CAMERA_SETUP.md). See AUTONOMY_README.md for the state machine logic.
To test inference locally:
bashpip install -r requirements.txt
modal token new
python scripts/test_inference.py data/test_images/example.jpg
To run the full system on hardware:
bashcd ~/porch-patrol
source venv/bin/activate
python3 -u control_ui.py
# Open Safari to http://[jetson-ip]:5002
Status
Full autonomy pipeline implemented and tested on hardware. Single-object grasping verified. Depth camera integration solid. Encoder odometry calibrated. PAN_CENTER state handles off-center objects by automatically recentering before approach. Threading fixed for concurrent UI polling and autonomy reads.
Known issues: depth_wrapper subprocess occasionally stalls during long inference calls (watchdog restarts it automatically). Investigating correlation with Modal inference load.
Why Open Source
People with disabilities shouldn't be dependent on a startup's roadmap or a company's pricing. Someone in a makerspace should be able to build an AccessBot. Someone in a hospital should be able to modify it for their patients.
That only happens if it's open source.
License
MIT. Build your own. Modify it. Share it.




