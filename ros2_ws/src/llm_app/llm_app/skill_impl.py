# # Copyright (c) 2026 TODO. All rights reserved.






# Copyright (c) 2026 TODO. All rights reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

import re
import time
import rclpy

from rclpy.lifecycle import Node, State, TransitionCallbackReturn
from rcl_interfaces.msg import ParameterDescriptor
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.action import ActionServer, GoalResponse

from llm_app_skill_msgs.action import LlmApp
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from generic_arm_interfaces.srv import SavePose, GripperCommand
from std_srvs.srv import Trigger
from geometry_msgs.msg import PoseStamped
import requests
import json

# ---------------------------------------------------------------------------
# Configurazione LLM
# ---------------------------------------------------------------------------
OLLAMA_MODEL = "mistral"
OLLAMA_URL   = "http://localhost:11434/api/generate"

# ---------------------------------------------------------------------------
# Prompt NL → JSON ROS (Versione Ottimizzata)
# ---------------------------------------------------------------------------
# PROMPT = """
# You are an AI that converts natural language into ROS2 service calls for a robot arm and an RG2 gripper.

# You MUST output a STRICT JSON with these fields:
# {{
#   "intent": "save_pose" | "save_gripper" | "gripper" | "clear_poses" | "execute_tasks",
#   "save_mode": 0 | 1 | 2,
#   "task_name": "<string>",
#   "reference_frame": "<string or empty>",
#   "command": "open" | "close" | "move",
#   "position": <float 0.0 to 1.0>,
#   "gripper_type": "rg2"
# }}

# RULES FOR INTENT:
# 1. "save_pose": Use this ONLY if the user wants to save the ARM position (coordinates).
# 2. "save_gripper": Use this if the user wants to SAVE or RECORD a gripper action (open/close/move) to the sequence.
# 3. "gripper": Use this ONLY if the user wants the gripper to move IMMEDIATELY (no "save" or "record" in the sentence).
# 4. "clear_poses": To delete everything.
# 5. "execute_tasks": To run the saved sequence.

# GRIPPER COMMANDS (Applied to "gripper" or "save_gripper"):
# - If user says "open" or "apri" or "apertura" -> command="open", position=1.0
# - If user says "close" or "chiudi" or "chiusura" -> command="close", position=0.0
# - If user specifies a percentage or partial movement -> command="move", position=<value>
#   - "metà" (half) -> 0.5
#   - "20mm" -> 0.24 (since 85mm is 1.0)

# CRITICAL DISTINCTION:
# - "salva posizione robot" -> intent: "save_pose"
# - "salva apertura/chiusura/posizione pinza" -> intent: "save_gripper" (even if they use the word 'posizione', if it refers to 'pinza' it is a gripper task).

# - gripper_type: always "robotiq" unless "softhand","rg2" is mentioned.
# - Do NOT output any text besides valid JSON.

# User: "{command}"
# ONLY JSON.
# """
# ---------------------------------------------------------------------------
# Prompt NL → JSON ROS (100% English - Input & Output)
# ---------------------------------------------------------------------------








# ---------------------------------------------------------------------------
# Nodo principale
# ---------------------------------------------------------------------------
class LlmAppSkillImpl(Node):

    def __init__(self) -> None:
        super().__init__('skill_llm_app')

        self.declare_parameter(
            'parameter_name', 'parameter_value',
            ParameterDescriptor(description='A parameter for the skill')
        )

        self.get_logger().info("Initialising...")
        self._timer       = None
        self._diag_pub    = None
        self._diag_timer  = None
        self._nb_requests = 0

        # ReentrantCallbackGroup condiviso da tutti i client e dall'action server.
        # Necessario affinché _wait_future() funzioni senza deadlock dentro
        # un callback con MultiThreadedExecutor.
        self._cb_group = ReentrantCallbackGroup()

        self.get_logger().info('Skill llm_app started, but not yet configured.')

    # ------------------------------------------------------------------
    # Helper: attesa non bloccante di un future
    # ------------------------------------------------------------------
    # rclpy.spin_until_future_complete(self, future) blocca lo spin del nodo
    # dall'interno di un callback — il future non può mai completare perché
    # il nodo è fermo ad aspettarlo → deadlock dopo la prima chiamata.
    #
    # Soluzione: loop time.sleep(0.01) che cede il controllo ogni 10 ms.
    # Funziona perché siamo in un ReentrantCallbackGroup con
    # MultiThreadedExecutor: gli altri thread continuano a girare.
    def _wait_future(self, future, timeout: float = 10.0):
        start = time.time()
        while not future.done():
            time.sleep(0.01)
            if time.time() - start > timeout:
                self.get_logger().warn(
                    f"Timeout ({timeout:.1f}s) attesa risposta servizio."
                )
                return None
        return future.result()

    # ------------------------------------------------------------------
    # Skill execution
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Classificatore deterministico (EN/IT), provato PRIMA di Ollama.
    #
    # Mistral-7B locale può sbagliare intent su frasi anche semplici (es.
    # "save position" letto come "gripper" invece di "save_pose", visto
    # in produzione). Per le formulazioni comuni non serve un LLM: bastano
    # poche parole chiave, deterministiche e istantanee (niente round-trip
    # a Ollama). Ollama resta il fallback per tutto ciò che non rientra
    # in questi pattern (frasi più libere/insolite).
    # ------------------------------------------------------------------
    # Stem con \w* finale per assorbire le flessioni (open/opened/opening,
    # chiudi/chiuso/chiusura, ...) - solo \b iniziale per non matchare dentro
    # ad altre parole (es. "handle" NON deve attivare "hand").
    _CLEAR_WORDS   = (r'\bclear\w*', r'\bcancell\w*', r'\bpulisc\w*', r'\breset\w*')
    _EXEC_WORDS    = (r'\bexecut\w*', r'\beseg\w*', r'\brun\w*')
    _SAVE_WORDS    = (r'\bsav\w*', r'\bsalv\w*', r'\brecord\w*', r'\bregistr\w*')
    _GRIPPER_WORDS = (r'\bgripper\w*', r'\bhand\b', r'\bpinz\w*', r'\bmano\b')
    _OPEN_WORDS    = (r'\bopen\w*', r'\bapr\w*')
    _CLOSE_WORDS   = (r'\bclos\w*', r'\bchiud\w*', r'\bchius\w*')
    _CAMERA_WORDS  = (r'\bcamera\w*', r'\btelecamer\w*')
    _MARKER_WORDS  = (r'\bmarker\w*', r'\baruco\w*', r'\bmarkator\w*')

    @staticmethod
    def _has_any(text: str, patterns) -> bool:
        return any(re.search(p, text) for p in patterns)

    def parse_intent_rule_based(self, text: str):
        t = text.lower().strip()

        is_save    = self._has_any(t, self._SAVE_WORDS)
        is_gripper = self._has_any(t, self._GRIPPER_WORDS)
        is_open    = self._has_any(t, self._OPEN_WORDS)
        is_close   = self._has_any(t, self._CLOSE_WORDS)

        if self._has_any(t, self._CLEAR_WORDS):
            return {"intent": "clear_poses"}

        if self._has_any(t, self._EXEC_WORDS):
            return {"intent": "execute_tasks"}

        if is_save and is_gripper:
            if is_open:
                return {"intent": "save_gripper", "command": "open",
                        "position": 1.0, "gripper_type": "auto"}
            if is_close:
                return {"intent": "save_gripper", "command": "close",
                        "position": 0.0, "gripper_type": "auto"}
            return None  # es. percentuali ("save gripper at 50%") -> serve l'LLM

        if is_save and not is_gripper:
            if self._has_any(t, self._CAMERA_WORDS):
                save_mode, reference_frame = 1, "camera_color_optical_frame"
            elif self._has_any(t, self._MARKER_WORDS):
                save_mode, reference_frame = 2, "aruco_marker"
            else:
                save_mode, reference_frame = 0, ""
            return {"intent": "save_pose", "save_mode": save_mode,
                    "task_name": "voice_saved_pose", "reference_frame": reference_frame}

        if is_gripper and (is_open or is_close):
            command = "open" if is_open else "close"
            return {"intent": "gripper", "command": command,
                    "position": 1.0 if command == "open" else 0.0,
                    "gripper_type": "auto"}

        return None  # frase non riconosciuta dalle regole -> fallback a Ollama

    def run_skill(self, skill_data: str):
        self.get_logger().info(f"Eseguendo skill con input: {skill_data}")
        json_data = self.parse_intent_rule_based(skill_data)
        if json_data:
            self.get_logger().info(f"Intent risolto senza LLM (regole): {json_data}")
        else:
            json_data = self.ask_ollama(skill_data)
        if not json_data:
            return "Nessun JSON valido ottenuto dal modello"
        result_msg = self.call_service(json_data)
        self.get_logger().info(f"Skill completata: {result_msg}")
        return result_msg

    def on_request_goal(self, goal_handle):
        if self._state_machine.current_state[1] != "active":
            self.get_logger().error("Skill is not active yet, rejecting goal")
            return GoalResponse.REJECT
        self.get_logger().info("Accepted a new goal")
        return GoalResponse.ACCEPT

    def on_request_exec(self, goal_handle):
        self.get_logger().info(
            f"Executing skill with data: {goal_handle.request.skill_data}"
        )
        result_msg = self.run_skill(goal_handle.request.skill_data)
        goal_handle.succeed()
        return LlmApp.Result(value=result_msg)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_configure(self, state: State) -> TransitionCallbackReturn:
        self._nb_requests = 0

        # Tutti i client usano _cb_group per permettere il wait non bloccante
        self.save_pose_client = self.create_client(
            SavePose, '/save_pose', callback_group=self._cb_group
        )
        while not self.save_pose_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /save_pose...")

        self.clear_poses_client = self.create_client(
            Trigger, '/clear_saved_poses', callback_group=self._cb_group
        )
        while not self.clear_poses_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /clear_saved_poses...")

        self.execute_tasks_client = self.create_client(
            Trigger, '/execute_saved_tasks', callback_group=self._cb_group
        )
        while not self.execute_tasks_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /execute_saved_tasks...")

        self.gripper_client = self.create_client(
            GripperCommand, '/gripper/command', callback_group=self._cb_group
        )
        


        # AGGIUNGI QUESTO: Client per SALVARE l'azione
        self.save_gripper_client = self.create_client(
            GripperCommand, '/save_gripper_action', callback_group=self._cb_group
        )




        while not self.gripper_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Attendo servizio /gripper/command...")

        self.skill_server = ActionServer(
            self,
            LlmApp,
            "/skill/llm_app",
            goal_callback=self.on_request_goal,
            execute_callback=self.on_request_exec,
            callback_group=self._cb_group,
        )

        self._diag_pub   = self.create_publisher(DiagnosticArray, '/diagnostics', 1)
        self._diag_timer = self.create_timer(1., self.publish_diagnostics)

        self.get_logger().info("Skill llm_app configured.")
        return TransitionCallbackReturn.SUCCESS

    def on_activate(self, state: State) -> TransitionCallbackReturn:
        self._timer = self.create_timer(1, self.run)
        self.get_logger().info("Skill llm_app active.")
        return super().on_activate(state)

    def on_deactivate(self, state: State) -> TransitionCallbackReturn:
        self.destroy_timer(self._timer)
        self.get_logger().info("Skill llm_app inactive.")
        return super().on_deactivate(state)

    def on_shutdown(self, state: State) -> TransitionCallbackReturn:
        self.skill_server.destroy()
        self.destroy_timer(self._diag_timer)
        self.destroy_publisher(self._diag_pub)
        self.get_logger().info("Skill llm_app finalized.")
        return TransitionCallbackReturn.SUCCESS

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    def publish_diagnostics(self):
        arr = DiagnosticArray()
        msg = DiagnosticStatus(
            level=DiagnosticStatus.OK,
            name="/skill/llm_app",
            message="skill llm_app is running",
            values=[
                KeyValue(key="Module name",             value="llm_app"),
                KeyValue(key="Current lifecycle state", value=self._state_machine.current_state[1]),
                KeyValue(key="# invokations",           value=str(self._nb_requests)),
            ],
        )
        arr.header.stamp = self.get_clock().now().to_msg()
        arr.status = [msg]
        self._diag_pub.publish(arr)
# ------------------------------------------------------------------
    # LLM
    # ------------------------------------------------------------------
    def ask_ollama(self, text):
        prompt_template = """
You are an AI that converts natural language instructions into ROS2 service calls for a robot arm and a gripper.

You MUST output a STRICT JSON with these fields:
{
  "intent": "save_pose" | "save_gripper" | "gripper" | "clear_poses" | "execute_tasks",
  "save_mode": 0 | 1 | 2,
  "task_name": "<string>",
  "reference_frame": "<string or empty>",
  "command": "open" | "close" | "move",
  "position": <float 0.0 to 1.0>,
  "gripper_type": "robotiq" | "rg2" | "softhand"
}

RULES FOR INTENT:
1. "save_pose": Use this ONLY if the user wants to save the ARM position (coordinates).
2. "save_gripper": Use this if the user wants to SAVE or RECORD a gripper action (open/close/move) to the sequence.
3. "gripper": Use this ONLY if the user wants the gripper to move IMMEDIATELY (no "save" or "record" keywords).
4. "clear_poses": To delete all saved poses / clear the sequence.
5. "execute_tasks": To run the saved sequence.

STRICT RULES FOR SAVE_MODE & REFERENCE_FRAME (Only applicable when intent is "save_pose"):
- save_mode = 0 (Absolute / Base): Triggered when the user wants to save the position globally relative to the robot base (e.g., "save position", "record pose", "save home") WITHOUT specifying any external object, marker, or camera.
  * reference_frame MUST be exactly ""
- save_mode = 1 (Camera Relative): Triggered ONLY if the user explicitly mentions the camera (e.g., "relative to the camera", "camera relative", "with respect to the camera").
  * reference_frame MUST be exactly "camera_color_optical_frame"
- save_mode = 2 (Marker Relative): Triggered ONLY if the user explicitly mentions the marker or object (e.g., "relative to the marker", "above the marker", "with respect to the marker").
  * reference_frame MUST be exactly "aruco_marker"

CRITICAL DISTINCTIONS & EXAMPLES:
- User: "save current position" -> {"intent": "save_pose", "save_mode": 0, "reference_frame": ""}
- User: "save pose relative to the camera" -> {"intent": "save_pose", "save_mode": 1, "reference_frame": "camera_color_optical_frame"}
- User: "save position with respect to the marker" -> {"intent": "save_pose", "save_mode": 2, "reference_frame": "aruco_marker"}

RULES FOR SAVING GRIPPER STATES (Applicable when intent is "save_gripper"):
- "save open" or "record open" -> {"intent": "save_gripper", "command": "open", "position": 1.0}
- "save closed" or "record closed" -> {"intent": "save_gripper", "command": "close", "position": 0.0}
- "save gripper at 50 percent" -> {"intent": "save_gripper", "command": "move", "position": 0.5}

TASK_NAME GENERATION:
- Extract or infer a short, clear snake_case name in English (e.g., "save_home", "gripper_open", "approach_marker").

ADDITIONAL CONSTRAINTS:
- gripper_type: default is "robotiq".
- Do NOT output any conversational text. Output ONLY valid JSON.

User: "{USER_COMMAND}"
ONLY JSON.
"""
        # 2. Usa replace invece di format
        prompt = prompt_template.replace("{USER_COMMAND}", text)
        collected = ""

        try:
            response = requests.post(
                OLLAMA_URL,
                json={
                    "model": OLLAMA_MODEL,
                    "prompt": prompt
                },
                stream=True,
                timeout=60,
            )
        except Exception as e:
            self.get_logger().error(f"Errore richiesta LLM: {e}")
            return None

        for line in response.iter_lines():
            if not line:
                continue

            try:
                decoded = line.decode("utf-8")
                data = json.loads(decoded)
                collected += data.get("response", "")
            except Exception as e:
                self.get_logger().error(f"Errore parsing chunk: {e}")

        start = collected.find("{")
        end = collected.rfind("}") + 1

        if start == -1 or end == 0:
            self.get_logger().error(f"Nessun JSON nell'output LLM: {collected}")
            return None

        try:
            json_text = collected[start:end]
            return json.loads(json_text)
        except Exception as e:
            self.get_logger().error(f"Errore parsing JSON finale: {e}")
            return None
    # ------------------------------------------------------------------
    # Dispatch servizi ROS
    # ------------------------------------------------------------------
    def call_service(self, json_data):
        intent = json_data.get("intent")
        self._nb_requests += 1

        # ---- save_pose ------------------------------------------------
        if intent == "save_pose":
            req = SavePose.Request()
            req.save_mode       = json_data.get("save_mode", 0)
            req.task_name       = json_data.get("task_name", "default_pose")
            req.reference_frame = json_data.get("reference_frame", "")
            res = self._wait_future(self.save_pose_client.call_async(req))
            if res is None:
                return "Error: Timeout during save_pose"
            return res.message if res.success else f"Error in save_pose: {res.message}"

        # ---- gripper --------------------------------------------------
        elif intent == "gripper":
            req          = GripperCommand.Request()
            req.command  = json_data.get("command", "open")
            raw_pos      = json_data.get("position", None)
            req.position = float(raw_pos) if raw_pos is not None else (
                1.0 if req.command == "open" else 0.0
            )
            req.gripper_type = json_data.get("gripper_type", "auto")

            self.get_logger().info(
                f"Gripper call → cmd={req.command}, "
                f"position={req.position:.2f}, type={req.gripper_type}"
            )
            res = self._wait_future(self.gripper_client.call_async(req))
            if res is None:
                return "Error: Timeout during gripper command"
            return res.message if res.success else f"Error in gripper: {res.message}"

        # ---- clear_poses ----------------------------------------------
        elif intent == "clear_poses":
            res = self._wait_future(
                self.clear_poses_client.call_async(Trigger.Request())
            )
            if res is None:
                return "Error: Timeout during clear_poses"
            return res.message if res.success else f"Error in clear_poses: {res.message}"

        # ---- execute_tasks --------------------------------------------
        elif intent == "execute_tasks":
            res = self._wait_future(
                self.execute_tasks_client.call_async(Trigger.Request()),
                timeout=60.0,
            )
            if res is None:
                return "Error: Timeout during execute_tasks"
            return res.message if res.success else f"Error in execute_tasks: {res.message}"

        # ---- save_gripper ---------------------------------------------
        elif intent == "save_gripper":
            req = GripperCommand.Request()
            req.command = json_data.get("command", "open")
            raw_pos = json_data.get("position", None)
            req.position = float(raw_pos) if raw_pos is not None else (
                1.0 if req.command == "open" else 0.0
            )
            req.gripper_type = json_data.get("gripper_type", "rg2")

            self.get_logger().info(f"Saving Gripper action → {req.command} ({req.position})")
            
            res = self._wait_future(self.save_gripper_client.call_async(req))
            
            if res is None:
                return "Error: Timeout during save_gripper"
            return res.message if res.success else f"Error: {res.message}"
        
        else:
            return f"Error: Intent '{intent}' not recognized."

    # ------------------------------------------------------------------
    # Background task
    # ------------------------------------------------------------------

    def run(self) -> None:
        self.get_logger().info("skill llm_app: performing background task...")














