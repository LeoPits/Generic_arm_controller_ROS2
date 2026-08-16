#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from llm_app_skill_msgs.action import LlmApp
from generic_arm_interfaces.srv import SavePose, GripperCommand
from std_srvs.srv import Trigger
import threading
import sys
import requests

# Tenuto in sync con OLLAMA_MODEL in skill_impl.py
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL = "mistral"

# Terminal colors for professional look
class Colors:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

class LlmChatClient(Node):
    def __init__(self):
        super().__init__('llm_chat_client')
        self._action_client = ActionClient(self, LlmApp, '/skill/llm_app')
        # Solo per il health-check di avvio: verificano che i servizi che
        # skill_impl.py chiama davvero siano registrati, PRIMA che l'utente
        # scopra il problema mandando un comando e non vedendo risposta.
        self._save_pose_client = self.create_client(SavePose, '/save_pose')
        self._gripper_client = self.create_client(GripperCommand, '/gripper/command')
        self._execute_client = self.create_client(Trigger, '/execute_saved_tasks')

    def check_ros_services(self, timeout_sec: float = 2.0):
        """Ritorna [(nome, ok), ...] per l'action server e i servizi usati da skill_impl.py."""
        checks = [
            ('/skill/llm_app (action server)', lambda: self._action_client.wait_for_server(timeout_sec=timeout_sec)),
            ('/save_pose', lambda: self._save_pose_client.wait_for_service(timeout_sec=timeout_sec)),
            ('/gripper/command', lambda: self._gripper_client.wait_for_service(timeout_sec=timeout_sec)),
            ('/execute_saved_tasks', lambda: self._execute_client.wait_for_service(timeout_sec=timeout_sec)),
        ]
        return [(name, check()) for name, check in checks]

    def send_prompt(self, text):
        if not self._action_client.server_is_ready():
            print(f"{Colors.FAIL}❌ Error: LLM skill server is not available.{Colors.ENDC}")
            return

        goal_msg = LlmApp.Goal()
        goal_msg.skill_data = text
        
        print(f"{Colors.YELLOW}⚙️  Processing command...{Colors.ENDC}")
        self._action_client.send_goal_async(goal_msg).add_done_callback(self.goal_response_callback)

    def goal_response_callback(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            print(f"{Colors.FAIL}❌ Goal rejected by the robot.{Colors.ENDC}")
            return
        goal_handle.get_result_async().add_done_callback(self.get_result_callback)

    def get_result_callback(self, future):
        result = future.result().result
        print(f"\n{Colors.BLUE}{Colors.BOLD}🤖 Robot Response:{Colors.ENDC} {result.value}\n")
        print(f"{Colors.BOLD}Prompt >>> {Colors.ENDC}", end='', flush=True)

def check_ollama():
    """Ritorna (server_ok, model_ok, detail). Non blocca la chat se fallisce -
    serve solo a dare una diagnosi immediata invece di un timeout muto."""
    try:
        requests.get(f"{OLLAMA_BASE_URL}/api/version", timeout=2).raise_for_status()
    except Exception as e:
        return False, False, f"Ollama non raggiungibile su {OLLAMA_BASE_URL} ({e})"

    try:
        resp = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2)
        resp.raise_for_status()
        models = [m.get('name', '') for m in resp.json().get('models', [])]
        model_ok = any(OLLAMA_MODEL in m for m in models)
        detail = "" if model_ok else f"modello '{OLLAMA_MODEL}' non trovato tra: {models or 'nessuno'}"
        return True, model_ok, detail
    except Exception as e:
        return True, False, f"Impossibile leggere l'elenco modelli ({e})"


def run_health_check(chat_node: LlmChatClient):
    print(f"{Colors.BOLD}🩺 Health check...{Colors.ENDC}")
    all_ok = True

    server_ok, model_ok, detail = check_ollama()
    for label, ok, extra in (
        ("Ollama server", server_ok, "" if server_ok else detail),
        (f"Modello '{OLLAMA_MODEL}'", model_ok, "" if model_ok else detail),
    ):
        all_ok &= ok
        mark = f"{Colors.GREEN}[OK]  {Colors.ENDC}" if ok else f"{Colors.FAIL}[FAIL]{Colors.ENDC}"
        print(f"  {mark} {label}" + (f" - {extra}" if extra else ""))

    for name, ok in chat_node.check_ros_services():
        all_ok &= ok
        mark = f"{Colors.GREEN}[OK]  {Colors.ENDC}" if ok else f"{Colors.FAIL}[FAIL]{Colors.ENDC}"
        detail = "" if ok else "non trovato entro il timeout"
        print(f"  {mark} {name}" + (f" - {detail}" if detail else ""))

    print()
    if all_ok:
        print(f"{Colors.GREEN}✅ Tutti i controlli superati.{Colors.ENDC}\n")
    else:
        print(f"{Colors.YELLOW}⚠️  Alcuni controlli sono falliti: i comandi corrispondenti "
              f"potrebbero non rispondere. Verifica che 'bringup.launch.py' sia stato lanciato "
              f"con enable_llm:=true e che tutti i nodi abbiano fatto in tempo ad avviarsi."
              f"{Colors.ENDC}\n")


def main():
    rclpy.init()
    chat_node = LlmChatClient()

    # English Welcome Message
    print(f"\n{Colors.HEADER}{'='*50}")
    print(f"{Colors.BOLD}🤖 ROS2 LLM AI ROBOTIC ASSISTANT{Colors.ENDC}")
    print(f"{Colors.HEADER}{'='*50}{Colors.ENDC}")
    print(f"{Colors.BLUE}Welcome! You can send natural language commands to the robot.{Colors.ENDC}")
    print("\n" + f"{Colors.BOLD}Supported commands:{Colors.ENDC}")
    print(" • Arm: 'save position', 'save relative to camera', 'save relative to marker'")
    print(" • Gripper: 'open gripper', 'close gripper', 'save open', 'save close'")
    print(" • Workflow: 'execute tasks', 'clear poses'")
    print("-" * 50)
    print(f"{Colors.YELLOW}Tip: Always specify if you want to 'save' or 'execute'.{Colors.ENDC}")
    print(f"{Colors.YELLOW}Type 'exit' or 'quit' to finish.{Colors.ENDC}\n")

    thread = threading.Thread(target=rclpy.spin, args=(chat_node,), daemon=True)
    thread.start()

    run_health_check(chat_node)

    try:
        while rclpy.ok():
            try:
                user_input = input(f"{Colors.BOLD}Prompt >>> {Colors.ENDC}")
                if user_input.lower() in ['exit', 'quit']:
                    break
                if user_input.strip():
                    chat_node.send_prompt(user_input)
            except EOFError:
                break
    except KeyboardInterrupt:
        pass
    
    print(f"\n{Colors.YELLOW}Shutting down chat...{Colors.ENDC}")
    
    # Correct shutdown logic
    chat_node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()
    thread.join()

if __name__ == '__main__':
    main()





































# import rclpy
# from rclpy.node import Node
# from rclpy.action import ActionClient
# from llm_app_skill_msgs.action import LlmApp
# import sys

# class LlmChatClient(Node):
#     def __init__(self):
#         super().__init__('llm_chat_client')
#         self._action_client = ActionClient(self, LlmApp, '/skill/llm_app')

#     def send_prompt(self, text):
#         if not self._action_client.wait_for_server(timeout_sec=2.0):
#             self.get_logger().error('Server non disponibile! Assicurati che start_skill sia attivo.')
#             return

#         goal_msg = LlmApp.Goal()
#         goal_msg.skill_data = text
        
#         self.get_logger().info(f'Inviando comando: "{text}"...')
#         self._send_goal_future = self._action_client.send_goal_async(goal_msg)
#         self._send_goal_future.add_done_callback(self.goal_response_callback)

#     def goal_response_callback(self, future):
#         goal_handle = future.result()
#         if not goal_handle.accepted:
#             print("❌ Comando rifiutato dal robot.")
#             return

#         self._get_result_future = goal_handle.get_result_async()
#         self._get_result_future.add_done_callback(self.get_result_callback)

#     def get_result_callback(self, future):
#         result = future.result().result
#         print(f"\n🤖 Risposta Robot: {result.value}\n")
#         print("Prompt >>> ", end='', flush=True)

# def main():
#     rclpy.init()
#     chat_node = LlmChatClient()
    
#     print("-" * 30)
#     print("ROS2 LLM INTERACTIVE CHAT")
#     print("Scrivi un comando (es: 'save pose' o 'execute task')")
#     print("Digita 'exit' per uscire")
#     print("-" * 30)

#     import threading
#     # Spin in un thread separato per non bloccare l'input()
#     thread = threading.Thread(target=rclpy.spin, args=(chat_node,), daemon=True)
#     thread.start()

#     try:
#         while rclpy.ok():
#             user_input = input("Prompt >>> ")
#             if user_input.lower() in ['exit', 'quit']:
#                 break
#             if user_input.strip():
#                 chat_node.send_prompt(user_input)
#     except KeyboardInterrupt:
#         pass
    
#     chat_node.destroy_node()
#     rclpy.shutdown()

# if __name__ == '__main__':
#     main()