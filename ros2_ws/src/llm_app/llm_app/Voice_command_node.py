"""
voice_command_node.py
---------------------
Nodo ROS 2 STT con Whisper.
- Sample rate rilevato automaticamente dal dispositivo
- Ricampionamento a 16000 Hz per Whisper (np.interp, no scipy)
- device_index e sample_rate configurabili come parametri ROS
"""

import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor

from llm_app_skill_msgs.action import LlmApp

import numpy as np
import threading
import time

try:
    import pyaudio
    PYAUDIO_OK = True
except ImportError:
    PYAUDIO_OK = False

try:
    import whisper
    WHISPER_OK = True
except ImportError:
    WHISPER_OK = False



WHISPER_SR = 16000   # Whisper vuole sempre 16 kHz
CHUNK      = 1024


class VoiceCommandNode(Node):

    def __init__(self):
        super().__init__('voice_command_node')
        self._cb_group = ReentrantCallbackGroup()

        self.declare_parameter('whisper_model',  'base')
        self.declare_parameter('rms_threshold',  600)
        self.declare_parameter('silence_sec',    1.5)
        self.declare_parameter('min_speech_sec', 1.0)
        self.declare_parameter('language',       'en')
        # -1 = usa il dispositivo di default del sistema
        self.declare_parameter('device_index',   -1)
        # 0  = rileva automaticamente dal dispositivo
        self.declare_parameter('sample_rate',    0)

        model_name     = self.get_parameter('whisper_model').value
        self._rms_th   = self.get_parameter('rms_threshold').value
        self._sil_s    = self.get_parameter('silence_sec').value
        self._min_s    = self.get_parameter('min_speech_sec').value
        self._lang     = self.get_parameter('language').value or None
        self._dev_idx  = self.get_parameter('device_index').value
        self._sr_param = self.get_parameter('sample_rate').value

        if not PYAUDIO_OK:
            self.get_logger().error("pyaudio non trovato: pip install pyaudio")
            return
        if not WHISPER_OK:
            self.get_logger().error("openai-whisper non trovato: pip install openai-whisper")
            return


        # Rileva sample rate supportato
        self._sample_rate = self._detect_sample_rate()
        if self._sample_rate is None:
            self.get_logger().error(
                "Nessun sample rate supportato trovato. "
                "Esegui audio_diagnostic.py e imposta il parametro 'sample_rate'."
            )
            return

        self.get_logger().info(
            f"Caricamento modello Whisper '{model_name}'..."
        )
        self._model = whisper.load_model(model_name)
        self.get_logger().info("Modello Whisper caricato.")

        self._action_client = ActionClient(
            self, LlmApp, '/skill/llm_app',
            callback_group=self._cb_group,
        )
        self.get_logger().info("Attendo action server /skill/llm_app...")
        self._action_client.wait_for_server()
        self.get_logger().info("Action server pronto.")

        self._running      = True
        self._listen_thread = threading.Thread(
            target=self._listen_loop, daemon=True
        )
        self._listen_thread.start()

        self.get_logger().info(
            f"Voice node pronto — microfono a {self._sample_rate} Hz "
            f"(ricampionato a {WHISPER_SR} Hz per Whisper). Parla!"
        )

    # ------------------------------------------------------------------
    # Rilevamento automatico sample rate
    # ------------------------------------------------------------------

    def _detect_sample_rate(self) -> int:
        pa = pyaudio.PyAudio()

        # Se l'utente ha passato un valore esplicito, usalo direttamente
        if self._sr_param > 0:
            pa.terminate()
            self.get_logger().info(
                f"Sample rate da parametro: {self._sr_param} Hz"
            )
            return self._sr_param

        dev_idx = None if self._dev_idx < 0 else self._dev_idx

        # Recupera il default rate del dispositivo
        try:
            if dev_idx is None:
                info = pa.get_default_input_device_info()
            else:
                info = pa.get_device_info_by_index(dev_idx)
            default_sr = int(info['defaultSampleRate'])
            dev_idx    = int(info['index'])
            self.get_logger().info(
                f"Dispositivo: [{dev_idx}] {info['name']} "
                f"— default rate: {default_sr} Hz"
            )
        except Exception as e:
            self.get_logger().error(f"Errore lettura info dispositivo: {e}")
            pa.terminate()
            return None

        # Prova prima il default rate, poi i comuni
        candidates = [default_sr, 48000, 44100, 32000, 22050, 16000, 8000]
        chosen     = None
        for rate in candidates:
            try:
                ok = pa.is_format_supported(
                    rate,
                    input_device=dev_idx,
                    input_channels=1,
                    input_format=pyaudio.paInt16,
                )
                if ok:
                    chosen = rate
                    break
            except Exception:
                continue

        pa.terminate()

        if chosen:
            self.get_logger().info(f"Sample rate scelto: {chosen} Hz")
        else:
            self.get_logger().error("Nessun sample rate supportato trovato.")
        return chosen

    # ------------------------------------------------------------------
    # Loop di ascolto
    # ------------------------------------------------------------------

    def _listen_loop(self):
        pa     = pyaudio.PyAudio()
        kwargs = dict(
            format=pyaudio.paInt16,
            channels=1,
            rate=self._sample_rate,
            input=True,
            frames_per_buffer=CHUNK,
        )
        if self._dev_idx >= 0:
            kwargs['input_device_index'] = self._dev_idx

        try:
            stream = pa.open(**kwargs)
        except Exception as e:
            self.get_logger().error(
                f"Impossibile aprire stream audio: {e}\n"
                "Esegui audio_diagnostic.py per trovare i parametri corretti."
            )
            pa.terminate()
            return

        self.get_logger().info(
            f"Microfono aperto. Soglia RMS={self._rms_th}"
        )

        while self._running:
            frames        = []
            recording     = False
            silence_start = None

            while self._running:
                try:
                    data = stream.read(CHUNK, exception_on_overflow=False)
                except Exception as e:
                    self.get_logger().warn(f"Errore lettura microfono: {e}")
                    time.sleep(0.1)
                    continue

                rms = self._rms(data)

                if rms > self._rms_th:
                    if not recording:
                        self.get_logger().info("🎙️  Ascolto...")
                        recording = True
                    frames.append(data)
                    silence_start = None

                elif recording:
                    frames.append(data)
                    if silence_start is None:
                        silence_start = time.time()
                    elif time.time() - silence_start >= self._sil_s:
                        break   # fine frase

            if not frames:
                continue

            duration = len(frames) * CHUNK / self._sample_rate
            if duration < self._min_s:
                self.get_logger().debug(
                    f"Parlato troppo breve ({duration:.2f}s), ignorato."
                )
                continue

            text = self._transcribe(frames)
            if text and self._is_valid_command(text):
                self.get_logger().info(f"Trascritto: '{text}'")
                self._send_to_llm(text)

        stream.stop_stream()
        stream.close()
        pa.terminate()

    # ------------------------------------------------------------------
    # RMS
    # ------------------------------------------------------------------

    def _rms(self, data: bytes) -> float:
        samples = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        return float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0.0

    # ------------------------------------------------------------------
    # Trascrizione con ricampionamento
    # ------------------------------------------------------------------

    def _transcribe(self, frames: list) -> str:
        raw   = b"".join(frames)
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

        # Ricampiona a 16 kHz se necessario — interpolazione lineare NumPy
        # (evita scipy che ha problemi con NumPy 2.x)
        if self._sample_rate != WHISPER_SR:
            orig_len   = len(audio)
            target_len = int(orig_len * WHISPER_SR / self._sample_rate)
            audio      = np.interp(
                np.linspace(0, orig_len - 1, target_len),
                np.arange(orig_len),
                audio,
            ).astype(np.float32)

        self.get_logger().info("Trascrizione in corso...")
        try:
            result = self._model.transcribe(
                audio,
                language=self._lang,
                fp16=False,
            )
            return result.get("text", "").strip()
        except Exception as e:
            self.get_logger().error(f"Errore Whisper: {e}")
            return ""

    # ------------------------------------------------------------------
    # Invio a llm_app
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Filtro qualità trascrizione
    # ------------------------------------------------------------------

    # Parole che Whisper genera spesso per rumore/silenzio — vanno scartate
    _NOISE_PHRASES = {
        "you", "you.", "thank you", "thank you.", "thanks", "bye", "bye.",
        "oh", "oh.", "hmm", "hmm.", "uh", "uh.", "ah", "ah.",
        ".", "..", "...", " ", "",
    }

    def _is_valid_command(self, text: str) -> bool:
        """Scarta trascrizioni troppo corte o generate da rumore."""
        clean = text.strip().lower()

        # Scarta frasi note da allucinazione Whisper
        if clean in self._NOISE_PHRASES:
            self.get_logger().info(
                f"Trascrizione scartata (rumore/allucinazione): '{text}'"
            )
            return False

        # Scarta se meno di 2 parole reali (len > 1 char)
        words = [w for w in clean.split() if len(w) > 1]
        if len(words) < 2:
            self.get_logger().info(
                f"Trascrizione scartata (troppo corta): '{text}'"
            )
            return False

        return True

    def _send_to_llm(self, text: str):
        goal            = LlmApp.Goal()
        goal.skill_data = text

        self.get_logger().info(f"Invio a llm_app: '{text}'")

        future = self._action_client.send_goal_async(goal)
        start  = time.time()
        while not future.done():
            time.sleep(0.01)
            if time.time() - start > 10.0:
                self.get_logger().warn("Timeout invio goal.")
                return

        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().warn("Goal rifiutato da llm_app.")
            return

        result_future = goal_handle.get_result_async()
        start = time.time()
        while not result_future.done():
            time.sleep(0.01)
            if time.time() - start > 60.0:
                self.get_logger().warn("Timeout risultato llm_app.")
                return

        result = result_future.result()
        self.get_logger().info(f"🤖 Risposta Robot: {result.result.value}")

    def destroy_node(self):
        self._running = False
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = VoiceCommandNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.remove_node(node)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()