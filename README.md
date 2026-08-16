# Generic Arm Controller ROS2 - Multi-Robot Manipulation Platform

A comprehensive development environment for programming and controlling **multiple robotic arms** — currently **Universal Robots UR10e** and **Franka Research 3 (FR3)** — through a single, shared control stack. Robots can be equipped with **QB Softhand Industry**, **OnRobot**, or **Robotiq** grippers, and integrate artificial vision via **RealSense + ArUco** and human-robot interaction (HRI) systems, all drivable through natural language via an **LLM interface**.

Based on **ROS2 Humble** with **Vulcanexus** (eProsima) and containerized with **Docker** to ensure reproducibility and environment isolation.

The whole point of this repository is to let you go from **one robot to another** (or from **simulation to real hardware**) by changing a single launch argument, instead of maintaining a separate stack per robot. See [Multi-Robot Usage Guide](#-multi-robot-usage-guide) below — that is the core of this README.

---

## 🎯 Key Features

- **Multi-Robot Ready**: same control stack for **UR10e** and **Franka FR3**, selected with one `robot:=` argument — see [Multi-Robot Usage Guide](#-multi-robot-usage-guide)
- **Generic Arm Control**: robot-agnostic IK/FK, trajectory execution and task system (`generic_arm_controller`), driven by per-robot YAML profiles
- **Gazebo Bringup per Robot**: `arm_gz_bringup` provides one Gazebo simulation entry point per robot (camera, controllers, world)
- **Grasping**: QB Softhand Industry, OnRobot Gripper, Robotiq (RG2/RG6/2F)
- **Vision**: RealSense D435 with ArUco marker detection for dynamic picking
- **Manipulation**: MoveIt2 for motion planning
- **Simulation**: Gazebo (Ignition/GZ) for virtual environment testing, real robot drivers for hardware
- **Task System**: save/replay Cartesian pose sequences (absolute, camera-relative, ArUco-relative)
- **LLM Interface**: control the robot with natural-language commands (`llm_app`)
- **HRI**: Human-Robot Interaction support (ros4hri stack)
- **Mobile Platform Descriptions**: Olive components/AGV description package (`olvx_descriptions_module`) for future mobile-manipulation use cases
- **Docker**: Containerized environment with NVIDIA GPU support and real-time tuning (needed for Franka FCI)

---

## 🤖 Supported Robots

| Robot | Profile key | Description package | Real hardware | Status |
|-------|-------------|---------------------|----------------|--------|
| Universal Robots UR10e | `robot:=ur10e` | `ur_description` | `ur_robot_driver` (`ur_control.launch.py`) | ✅ Sim + Real |
| Franka Research 3 (FR3) | `robot:=fr3` | `franka_description` | `franka_ros2`/`libfranka` (needs FCI + PREEMPT_RT) | ✅ Sim, ⚠️ Real (RT kernel required) |

Adding a new arm (KUKA LBR, another UR variant, ...) only requires a new profile + launch file pair — no changes to the control logic. See [Adding a New Robot](#adding-a-new-robot) below.

---

## 📋 Prerequisites

### Operating System
- Linux (Ubuntu 22.04 recommended - Humble default)
- macOS or Windows with WSL2 (limited support)

### Required Software
- **Docker** 20.10+
- **Docker Compose** 2.0+
- **NVIDIA Docker Runtime** (optional, for GPU)

### Recommended Hardware
- Multi-core CPU (4+ cores)
- RAM: 8GB minimum, 16GB recommended
- NVIDIA GPU (optional for acceleration)

### Real Hardware — Franka FR3 (FCI)
Real Franka control needs more than the container: `libfranka`'s real-time control loop times out over UDP without it.
- The **host** kernel must be **PREEMPT_RT** patched (`cap_add: SYS_NICE, IPC_LOCK` and `ulimits: rtprio` in `docker-compose.yml` are necessary but not sufficient on their own).
- The robot is reached on its **dedicated FCI network** (default `franka_bringup` robot IP: `172.16.0.3`).

### Graphical Dependencies (Linux)
```bash
# For X11 visualization (RViz, Gazebo)
xhost +local:docker
```

---

## 🚀 Quick Start Installation

### 1. Clone the Repository
```bash
git clone https://github.com/LeoPits/Generic_arm_controller_ROS2.git
cd Generic_arm_controller_ROS2
```

### 2. Initialize Submodules
```bash
git submodule update --init --recursive
```

### 3. Build Docker Image
```bash
docker compose build
```

### 4. Start the Container
```bash
xhost +local:docker
docker compose up -d
```

### 5. Access the Container
```bash
docker exec -it ros2_humble_vulcanexus_v2 bash
```

---

## 📦 ROS2 Workspace Compilation

Once inside the container:

```bash
# Setup ROS2 environment
source /opt/ros/humble/setup.bash
cd ~/ros2_ws

# Clean previous builds (if needed)
rm -rf build/ install/ log/

# Compile with colcon
colcon build --symlink-install

# Source compiled packages
source install/setup.bash
```

### Common Build Options
```bash
# Selective build (specific package)
colcon build --packages-select <package_name>

# Parallel build (faster)
colcon build --parallel-workers <number>

# Detailed output
colcon build --event-handlers console_direct+

# Skip packages
colcon build --packages-ignore <package_name>
```

---

## 🐳 Docker Compose Configuration

The container is built from image `generic_arm_controller_ros2:v2`, container name `ros2_humble_vulcanexus_v2`, running with `privileged: true`, `network_mode: host` and `ipc: host` (avoids FastDDS shared-memory crashes). It also carries real-time tuning (`ulimits.rtprio`, `cap_add: SYS_NICE, IPC_LOCK`, `seccomp:unconfined`) required for **Franka FCI** control — these are host-side prerequisites too, see [Real Hardware — Franka FR3](#real-hardware--franka-fr3-fci) above.

### Start
```bash
docker compose up -d
```

### Stop
```bash
docker compose down
```

### Shell Access
```bash
docker exec -it ros2_humble_vulcanexus_v2 bash
```

### View Logs
```bash
docker compose logs -f
```

### Rebuild Image
```bash
docker compose build --no-cache
```

### Special Configurations

#### For RealSense USB Camera
```bash
docker run -it --rm --network host \
    --env="DISPLAY=$DISPLAY" \
    --volume="/tmp/.X11-unix:/tmp/.X11-unix:rw" \
    --privileged \
    --device=/dev/bus/usb \
    generic_arm_controller_ros2:v2
```

#### With NVIDIA GPU Support
The docker-compose configuration includes NVIDIA runtime. Ensure it's installed:
```bash
docker run --runtime=nvidia --gpus all nvidia/cuda:11.0-base nvidia-smi
```

---

## 📁 Project Structure

Vendor/third-party packages are grouped by category so they're visually separable from the project's own code — everything under `robots/`, `grippers/`, `vision/`, `hri/`, `mobile/` is a submodule pulled from an external repository; everything flat at `ros2_ws/src/` top level is developed in-house.

```
Generic_arm_controller_ROS2/
├── README.md                          # This file
├── Dockerfile                         # Docker image configuration
├── docker-compose.yml                 # Docker orchestration (RT-tuned for Franka FCI)
├── entrypoint.sh                      # Container startup script
│
└── ros2_ws/                           # ROS2 Workspace
    ├── src/                           # Package source code
    │   │
    │   ├── arm_gz_bringup/            # ── project-owned ── Per-robot Gazebo bringup (ur10e, fr3, ...)
    │   ├── generic_arm_controller/    # Robot-agnostic IK/FK/gripper/task control (submodule, project-owned)
    │   ├── generic_arm_interfaces/    # Shared srv definitions (GripperCommand, SavePose) - robot-agnostic
    │   ├── llm_app/                   # LLM natural-language application
    │   ├── llm_app_skill_msgs/        # LLM skill messages
    │   ├── task_result/               # Saved task/pose JSON files (generated at runtime, not a ROS package)
    │   │
    │   ├── robots/                    # ── vendor: arm descriptions/drivers/sim ──
    │   │   ├── ur/                    #   ur_msgs, ur_robot_driver*, Universal_Robots_ROS2_Description,
    │   │   │                          #   Universal_Robots_ROS2_GZ_Simulation
    │   │   └── franka/                #   franka_description, franka_ros2, libfranka
    │   │
    │   ├── grippers/                  # ── vendor: gripper descriptions/drivers ──
    │   │   ├── onrobot/               #   onrobot_description, onrobot_driver
    │   │   ├── qb_softhand/           #   qb_softhand_ros2, softhand_industry*
    │   │   └── robotiq/               #   ros2_robotiq_gripper
    │   │
    │   ├── vision/                    # ── vendor: cameras/markers/calibration ──
    │   │                              #   aruco_ros, handeye_ros2
    │   │
    │   ├── hri/                       # ── vendor: ROS4HRI + PAL launch utilities ──
    │   │                              #   hri_msgs, hri_rviz, std_skills, launch_pal,
    │   │                              #   hri_actions_msgs*, human_description*
    │   │
    │   └── mobile/                    # ── vendor: mobile platform descriptions ──
    │                                  #   olvx_descriptions_module (Olive AGV components)
    │
    ├── build/                         # Build artifacts (generated)
    ├── install/                       # Installed packages (generated)
    ├── log/                           # Build logs (generated)
    └── setup.bash                     # Setup script (generated)
```
`*` = declared in `.gitmodules` but not currently checked out (`git submodule update --init --recursive` to pull them).

### Submodule Descriptions

| Package | Location | Description | Repository |
|---------|----------|-------------|------------|
| `ur_msgs` | `robots/ur/` | UR message definitions | ros-industrial |
| `ur_robot_driver`* | `robots/ur/` | UR real-hardware driver | UniversalRobots |
| `Universal_Robots_ROS2_Description` | `robots/ur/` | UR URDF/xacro descriptions | UniversalRobots |
| `Universal_Robots_ROS2_GZ_Simulation` | `robots/ur/` | UR Gazebo (GZ/Ignition) simulation | UniversalRobots |
| `franka_description` | `robots/franka/` | Franka FR3/Panda URDF/xacro | frankarobotics |
| `franka_ros2` | `robots/franka/` | Franka real-hardware driver + Gazebo bringup | frankarobotics |
| `libfranka` | `robots/franka/` | Franka low-level real-time control (FCI) | frankarobotics |
| `onrobot_description` | `grippers/onrobot/` | OnRobot URDF and models | tonydle |
| `onrobot_driver` | `grippers/onrobot/` | OnRobot control driver | tonydle |
| `qb_softhand_ros2` | `grippers/qb_softhand/` | QB Softhand gripper driver | JOiiNT-LAB |
| `softhand_industry`* | `grippers/qb_softhand/` | QB Softhand Industry variant | JOiiNT-LAB |
| `ros2_robotiq_gripper` | `grippers/robotiq/` | Robotiq gripper description/driver | PickNikRobotics |
| `aruco_ros` | `vision/` | ArUco marker detection | pal-robotics |
| `handeye_ros2` | `vision/` | Hand-eye camera calibration | JOiiNT-LAB |
| `hri_msgs`, `hri_rviz` | `hri/` | Human-Robot Interaction modules | ros4hri |
| `hri_actions_msgs`* | `hri/` | HRI actions | ros4hri |
| `human_description`* | `hri/` | Human body URDF | ros4hri |
| `std_skills` | `hri/` | Robotics standard skills | ros4hri |
| `launch_pal` | `hri/` | PAL launch utilities (skill lifecycle, used by `llm_app`) | pal-robotics |
| `olvx_descriptions_module` | `mobile/` | Olive AGV component descriptions | olive-robotics |
| `generic_arm_controller` | top level | Robot-agnostic IK/FK/gripper/task control (project-owned) | JOiiNT-LAB |

`*` = declared in `.gitmodules` but not currently checked out.

---

## 🧭 Multi-Robot Usage Guide

This is the pattern the whole workspace is built around: **one command, `robot:=` selects everything** — the Gazebo world/controllers *and* the IK/FK/gripper/task logic, kept in two matching per-robot files:

```
arm_gz_bringup/launch/<robot>.launch.py                  → Gazebo sim + ros2_control for that robot
generic_arm_controller/config/robots/<robot>.yaml        → kinematics/topics profile for that robot
```

`arm_gz_bringup/launch/bringup.launch.py` is the orchestrator that includes both, given the same `robot:=` name.

### Launch any robot in simulation

```bash
# UR10e (default)
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e

# Franka Research 3
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3
```

Optional flags (same for every robot):

| Argument | Default | Effect |
|----------|---------|--------|
| `robot` | `ur10e` | Selects `arm_gz_bringup/launch/<robot>.launch.py` + `generic_arm_controller/config/robots/<robot>.yaml` |
| `enable_realsense` | `false` | Starts the RealSense RGB-D driver |
| `enable_qb` | `false` | Starts the QB Softhand Industry driver |
| `enable_llm` | `true` | Starts the LLM natural-language interface (`llm_app`), delayed 3s after control nodes |
| `open_chat` | `false` | Also opens `ros2 run llm_app chatlive` automatically in a new `terminator` window (8s delay). Requires X11/DISPLAY, same as RViz/Gazebo (`xhost +local:docker`) — only useful with `enable_llm:=true` |

Example — Franka with vision enabled, LLM interface off:
```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 enable_realsense:=true enable_llm:=false
```

Example — UR10e with the chat window opened automatically, no second terminal needed:
```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e open_chat:=true
```

Once running, the **same** commands (Cartesian pose publishing, pose saving, task execution, gripper control — see [Usage](#-usage) below) work identically regardless of which robot you launched, because `generic_arm_controller` only reads the fields declared in each robot's YAML profile (`base_frame`, `end_effector_frame`, `joint_names`, `action_server_name`, ...).

### Robot profile comparison

| Field | UR10e (`ur10e.yaml`) | Franka FR3 (`fr3.yaml`) |
|-------|----------------------|--------------------------|
| `urdf_package` | `ur_description` | `franka_description` |
| `base_frame` | `base_link` | `fr3_link0` |
| `end_effector_frame` | `tool0` | `fr3_hand_tcp` (with Franka Hand) |
| `default_gripper_type` | `robotiq` | `franka_hand` |
| `action_server_name` | `/joint_trajectory_controller/follow_joint_trajectory` | `/joint_trajectory_controller/follow_joint_trajectory` |

### Adding a New Robot

To bring up a new arm (e.g. KUKA LBR) through the same stack:

1. **Description**: make sure a `<robot>_description` package with URDF/xacro exists (submodule or local package).
2. **Gazebo bringup**: add `arm_gz_bringup/launch/<robot>.launch.py` that starts the sim + `ros2_control` controllers for that robot (see `ur10e.launch.py` / `fr3.launch.py` as references — note each existing driver bakes in its own quirks, e.g. Franka's example controller needing a runtime-spawned `joint_trajectory_controller`).
3. **Control profile**: add `generic_arm_controller/config/robots/<robot>.yaml` with the same keys as `ur10e.yaml`/`fr3.yaml` (`base_frame`, `end_effector_frame`, `joint_names`, `action_server_name`, IK tuning, ...).
4. Launch it: `ros2 launch arm_gz_bringup bringup.launch.py robot:=<robot>`.

No changes to `generic_arm_controller`'s nodes (`ik_trajectory_node`, `fk_node`, `gripper_node`, `task_executor_node_complete`) are needed — they are robot-agnostic and only consume the YAML profile.

### Real Hardware per Robot

```bash
# UR10e — real robot (also usable with use_fake_hardware:=true for a virtual test without Gazebo)
ros2 launch ur_robot_driver ur_control.launch.py \
  ur_type:=ur10e robot_ip:=192.168.56.100 \
  launch_rviz:=true initial_joint_controller:=scaled_joint_trajectory_controller
# UR+ Panel: External Control URCap → set PC IP to 192.168.56.1
```

```bash
# Franka FR3 — real robot via FCI (requires PREEMPT_RT host kernel, see Prerequisites)
ros2 launch franka_bringup franka.launch.py robot_type:=fr3 robot_ip:=172.16.0.3 load_gripper:=true
```

---

## 🎮 Usage

These commands work the same regardless of which robot was launched via `bringup.launch.py` (see [Multi-Robot Usage Guide](#-multi-robot-usage-guide)).

### RViz Visualization
```bash
source install/setup.bash
rviz2
```

### MoveIt2 Planning
```bash
ros2 launch ur_moveit_config ur_moveit.launch.py
```

### Cartesian Movement
```bash
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {stamp: {sec: 0, nanosec: 0}, frame_id: 'base_link'}, \
    pose: {position: {x: 0.5, y: 0.2, z: 0.4}, \
    orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
```

### Task System — Save & Replay Poses

Three save modes, so poses can be absolute, camera-relative, or ArUco-marker-relative:

```bash
# Mode 0: absolute (world/base frame) — fixed predefined positions
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'home_pose', reference_frame: ''}"

# Mode 1: camera-relative — for objects at variable positions in a fixed camera's FOV
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 1, task_name: 'pre_grasp_from_camera', reference_frame: ''}"

# Mode 2: ArUco-relative — dynamic picking of a labeled object, wherever it is
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 2, task_name: 'pick_aruco_dynamic', reference_frame: 'aruco_marker_frame'}"

# Execute all saved tasks in order
ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"

# Clear all saved poses
ros2 service call /clear_saved_poses std_srvs/srv/Trigger "{}"
```

Saved poses/backups are written under `ros2_ws/src/task_result/`.

### Vision — ArUco Detection
```bash
ros2 launch aruco_ros single.launch.py \
  image_topic:=/camera/color/image_raw \
  camera_info_topic:=/camera/color/camera_info \
  marker_size:=0.15 marker_id:=0 camera_frame:=camera_link
```

### Hand-Eye Calibration
```bash
ros2 launch hand_eye_calibration_ros2 calibrate.launch.py
```

### Gripper Control (generic — works for whichever gripper is configured)
```bash
ros2 service call /gripper/command generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"
ros2 service call /gripper/command generic_arm_interfaces/srv/GripperCommand "{command: 'open'}"
```

### QB Softhand Industry (direct control)
```bash
# Launch the gripper driver
ros2 launch qb_softhand_industry_driver softhand_industry_communication_handler.launch.py

# Activate motors
ros2 service call /qb_softhand_industry_communication_handler/activate_motors \
  qb_softhand_industry_srvs/srv/Trigger "{}"

# Close hand (position 0-3500, 3000 ≈ fully closed)
ros2 service call /qb_softhand_industry_communication_handler/set_command \
  qb_softhand_industry_srvs/srv/SetCommand \
  "{max_repeats: 1, set_commands: true, position_command: 3000}"

# Open hand (position 0)
ros2 service call /qb_softhand_industry_communication_handler/set_command \
  qb_softhand_industry_srvs/srv/SetCommand \
  "{max_repeats: 1, set_commands: true, position_command: 0}"
```
Documentation: https://index.ros.org/r/qb_softhand_industry/

### LLM Natural-Language Interface

Started automatically by `bringup.launch.py` (unless `enable_llm:=false`), or standalone:
```bash
ros2 run llm_app chatlive
```
Example commands: `"Save current position"`, `"Save position relative to camera/marker"`, `"Close gripper"` / `"Open gripper"`, `"Execute tasks"`, `"Clear poses"`. There is no "go to [x, y, z]" intent — direct Cartesian moves go through the `/target_cartesian_pose` topic (see [Usage](#-usage) below), not the chat.

Common phrasings (EN/IT) are resolved instantly by a keyword-based classifier in `skill_impl.py`, without waiting on Ollama; anything it doesn't recognize falls back to the local LLM (Mistral).

---

## 🔧 Configuration

### Robot Profile (per robot, drives IK/FK/gripper/task)
Edit `ros2_ws/src/generic_arm_controller/config/robots/<robot>.yaml`, e.g. `ur10e.yaml`:
```yaml
/**:
  ros__parameters:
    urdf_package: "ur_description"
    base_frame: "base_link"
    end_effector_frame: "tool0"
    default_gripper_type: "robotiq"
    ik_tolerance: 0.001
```

### Hand-Eye Calibration
Result consumed by `generic_arm_controller` at `ros2_ws/src/generic_arm_controller/calibration_results/hand_eye_transform.yaml`.

### Network Parameters
In `docker-compose.yml`:
```yaml
environment:
  - RMW_IMPLEMENTATION=rmw_fastrtps_cpp
  # ROS_DOMAIN_ID can be added here for multi-robot / multi-host setups
```

### NVIDIA GPU
If available, docker-compose will automatically use:
```yaml
runtime: nvidia
environment:
  - NVIDIA_VISIBLE_DEVICES=all
  - NVIDIA_DRIVER_CAPABILITIES=all
```

---

## 🐛 Troubleshooting

### Container won't start
```bash
docker compose logs -f
docker compose build --no-cache
docker compose up
```

### FastDDS shared memory error
```bash
# Automatic solution in docker-compose (ipc: host)
# If problem persists:
docker compose down
docker system prune -a
docker compose build --no-cache
```

### RViz/Gazebo not displaying
```bash
xhost +local:docker
# Inside container:
echo $DISPLAY  # Verify it's set
```

### Build fails
```bash
rm -rf build/ install/ log/
colcon build --event-handlers console_direct+
rosdep install --from-paths src --ignore-src -r -y
```

### RealSense issue
```bash
lsusb | grep RealSense
# In container, mount the device:
docker run ... --device=/dev/bus/usb ...
```

### UR robot connection
```bash
ping 192.168.56.100  # Robot IP
sudo iptables -L      # Check firewall
```

### Franka FCI timeout / real-time errors
- Check the **host** kernel is PREEMPT_RT (`uname -a` should show `PREEMPT_RT`), not just the container's `ulimits`/`cap_add`.
- Confirm the robot is reachable on its dedicated network (default `172.16.0.3`), not through `network_mode: host` NAT/other interfaces.
- In Gazebo, the default `gravity_compensation_example_controller` from `franka_gazebo_bringup` fails to activate (missing F/T state interface) — this is expected/harmless; `joint_state_broadcaster` still activates, and `arm_gz_bringup/launch/fr3.launch.py` spawns `joint_trajectory_controller` at runtime to compensate.

### Gazebo camera topic empty
The default `gz-sim` world (`empty.sdf`) does not load the `Sensors` plugin, so cameras defined in xacro never publish — `arm_gz_bringup` uses its own `worlds/empty_camera.sdf` for this reason. If you build a custom world, make sure the `Sensors` plugin is included.

---

## 📚 Module Documentation

- **UR Driver**: [Universal Robots ROS2 Driver](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver)
- **UR GZ Simulation**: [Universal_Robots_ROS2_GZ_Simulation](https://github.com/UniversalRobots/Universal_Robots_ROS2_GZ_Simulation)
- **Franka**: [franka_ros2](https://github.com/frankarobotics/franka_ros2), [libfranka](https://github.com/frankarobotics/libfranka)
- **QB Softhand**: [QB Industry Index](https://index.ros.org/r/qb_softhand_industry/)
- **OnRobot**: [tonydle/UR_OnRobot_ROS2](https://github.com/tonydle/UR_OnRobot_ROS2)
- **Robotiq**: [PickNikRobotics/ros2_robotiq_gripper](https://github.com/PickNikRobotics/ros2_robotiq_gripper)
- **ArUco**: [PAL Robotics ArUco ROS](https://github.com/pal-robotics/aruco_ros)
- **HRI**: [ROS4HRI Organization](https://github.com/ros4hri)
- **MoveIt2**: [MoveIt2 Documentation](https://moveit.picknik.ai/)
- **Gazebo**: [Gazebo Documentation](https://gazebosim.org/)
- **RealSense**: [Intel RealSense ROS2 Wrapper](https://github.com/IntelRealSense/realsense-ros)

---

## 🤝 Contributing

To add a new **vendor** module (an external robot/gripper/sensor driver or description), place it under the matching category — `robots/<vendor>/`, `grippers/<vendor>/`, `vision/`, `hri/`, or `mobile/` (add a new category folder if none fits):

```bash
git submodule add <repository-url> ros2_ws/src/<category>/<vendor>/<module-name>
git add .gitmodules ros2_ws/src/<category>/<vendor>/<module-name>
git commit -m "Add <module-name> submodule"
```

Project-owned code (robot-agnostic control logic, the LLM app, bringup orchestration — things you develop, not a third-party driver) stays flat at `ros2_ws/src/<module-name>`, matching `generic_arm_controller`, `arm_gz_bringup`, `llm_app`, etc.

Update existing submodules:
```bash
git submodule update --remote --merge
```

To add a new robot to the multi-robot stack, see [Adding a New Robot](#adding-a-new-robot).

---

## 📝 Licenses

This project integrates components from multiple sources:
- **ROS2 Humble**: Apache 2.0
- **Vulcanexus**: eProsima License
- **UR Drivers**: BSD/Apache 2.0
- **Franka (franka_ros2, libfranka)**: Apache 2.0
- **QB Robotics**: Proprietary
- **Robotiq**: BSD-2-Clause
- **PAL Robotics**: Apache 2.0
- **ros4hri**: Apache 2.0

---

## 👥 Authors

Main Maintainer: **Leandro Pits**

---

## 📞 Support

For issues and questions:
1. Check this README
2. Consult individual module documentation
3. Open an issue on GitHub

---

## 🧪 End-to-End Validation Tutorial (Move → Save → Execute)

A guided walkthrough to sanity-check the whole pipeline with dummy poses you send by hand, and to see how the pieces actually fit together: `/target_cartesian_pose` (motion) → `/save_pose` (task recording) → `/execute_saved_tasks` (replay). Use it as a smoke test after a fresh build, or as a tutorial to understand the script chain end to end.

### Automated version

The steps below can also be run by a single script that does the same move → confirm-arrival → save → replay → cleanup sequence and prints a PASS/FAIL summary (exit code 1 on any failure — usable as a CI/smoke test):
```bash
# after starting the stack (step 0 below), in a second terminal:
ros2 run generic_arm_controller validate_pipeline
```
Defaults match the UR10e poses used in the manual walkthrough. For any other robot, pass its base frame and two reachable poses (found by jogging `/target_cartesian_pose` by hand first, same as the manual version):
```bash
ros2 run generic_arm_controller validate_pipeline \
  --base-frame fr3_link0 --pose1 0.3,0.0,0.5 --pose2 0.3,0.0,0.3
```
Read on for the manual, step-by-step version — useful the first time, to actually see what each service call does.

### 0. Start the stack (simulation)
```bash
ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e enable_llm:=false
```
(`enable_llm:=false` keeps this run focused on the raw services — [step 5](#5-optional--same-test-through-the-llm-chat) redoes it through the chat instead.)

Open a **second terminal** for everything below:
```bash
docker exec -it ros2_humble_vulcanexus_v2 bash
source install/setup.bash
```

### 1. Send a few dummy Cartesian poses and watch the arm move
One `--once` publish per pose. The profile's `trajectory_duration` is 3s, so wait ~4s and confirm in Gazebo/RViz that the arm actually reached it before sending the next one.

```bash
# Pose A - "home", arm up
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.80}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once

# Pose B - lower, centered
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.40}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once

# Pose C - off to the side
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.50, y: 0.30, z: 0.30}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
```
✅ **Check**: the arm visibly moves to each pose in Gazebo, and `ros2 topic echo /fk_pose --once` reports coordinates close to what you sent.

### 2. Teach a sequence: Pose A → close gripper → Pose B, saving each step
```bash
# Return to Pose A and save it as an absolute pose
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.80}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
sleep 4
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'test_home', reference_frame: ''}"

# Close the gripper now, and record that same action in the sequence
ros2 service call /gripper/command generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"
ros2 service call /save_gripper_action generic_arm_interfaces/srv/GripperCommand "{command: 'close'}"

# Move to Pose B and save it too
ros2 topic pub /target_cartesian_pose geometry_msgs/msg/PoseStamped \
  "{header: {frame_id: 'base_link'}, pose: {position: {x: 0.70, y: 0.0, z: 0.40}, orientation: {x: 0.0, y: 1.0, z: 0.0, w: 0.0}}}" --once
sleep 4
ros2 service call /save_pose generic_arm_interfaces/srv/SavePose \
  "{save_mode: 0, task_name: 'test_lower', reference_frame: ''}"
```
✅ **Check**: every `/save_pose`/`/save_gripper_action` call returns `success: true`, and `ros2_ws/src/task_result/robot_poses_ws.json` grows by one entry per call, in order.

### 3. Replay the taught sequence automatically
```bash
ros2 service call /execute_saved_tasks std_srvs/srv/Trigger "{}"
```
✅ **Check**: the arm re-traces Pose A → gripper close → Pose B **on its own**, in the order you taught it, and the service returns `success: true`.

### 4. Reset before the next run
```bash
ros2 service call /clear_saved_poses std_srvs/srv/Trigger "{}"
```

### 5. Optional — same test through the LLM chat
Redo steps 1-3 with natural language instead of raw service calls, to validate that layer too:
```bash
ros2 run llm_app chatlive
```
```
Prompt >>> save current position
Prompt >>> close the gripper
Prompt >>> execute tasks
```

### What each step actually proves

| Step | Confirms |
|------|----------|
| 1 | `arm_gz_bringup` (Gazebo bringup for `robot:=`) + `ik_trajectory_node` IK/trajectory execution work |
| 2 | `/save_pose` + `/save_gripper_action` (`task_saving_node_complete`) persist correctly to `task_result/*.json` |
| 3 | `/execute_saved_tasks` (`task_executor_node_complete`) replays the saved sequence correctly |
| 5 | The LLM layer (`llm_app` → Ollama → same services) is wired correctly end to end |

The poses above are UR10e-specific (frame `base_link`/`tool0`). To run the same tutorial on `robot:=fr3`, first jog the arm by hand via `/target_cartesian_pose` and read `/fk_pose` back to find a few reachable coordinates for `fr3_link0`/`fr3_hand_tcp`, then repeat from step 2 with those.

---

**Last Updated**: August 2026
**ROS2 Distro**: Humble
**Docker Base**: eProsima Vulcanexus
**Supported Robots**: UR10e, Franka Research 3 (FR3)
