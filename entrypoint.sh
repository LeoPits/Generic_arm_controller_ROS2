#!/bin/bash
set -e

echo "[ENTRYPOINT] Avvio container ROS 2 con Ollama..."

# Configura PulseAudio per il microfono
export PULSE_SERVER=unix:/run/user/1000/pulse/native
mkdir -p /home/rosuser/.config/pulse
ln -sf /run/user/1000/pulse/native /home/rosuser/.config/pulse/native

# Avvia Ollama server in background
echo "[ENTRYPOINT] Avvio Ollama server..."
ollama serve > /tmp/ollama.log 2>&1 &
sleep 3

# Verifica Ollama
if curl -s http://localhost:11434/api/version > /dev/null; then
    echo "[ENTRYPOINT] ✅ Ollama server attivo!"
else
    echo "[ENTRYPOINT] ⚠️ Ollama non risponde. Controlla /tmp/ollama.log"
fi

# Scarica modello Mistral se non esiste
if ! ollama list | grep -q mistral; then
    echo "[ENTRYPOINT] Scarico modello 'mistral'..."
    ollama pull mistral || echo "[ENTRYPOINT] ⚠️ Impossibile scaricare Mistral"
else
    echo "[ENTRYPOINT] Modello 'mistral' già presente ✅"
fi

# Source ROS 2
source /opt/ros/humble/setup.bash
if [ -f "/home/rosuser/ros2_ws/install/setup.bash" ]; then
    source /home/rosuser/ros2_ws/install/setup.bash
fi

# Imposta percorsi Gazebo per i modelli ArUco
export GAZEBO_MODEL_PATH=/home/rosuser/ros2_ws/aruco_gazebo:$GAZEBO_MODEL_PATH
export GAZEBO_RESOURCE_PATH=/home/rosuser/ros2_ws/aruco_gazebo:$GAZEBO_RESOURCE_PATH

# Imposta percorsi per Ignition Gazebo (model:// URI resolution)
export IGN_GAZEBO_RESOURCE_PATH=/home/rosuser/ros2_ws/install/ur_description/share:/home/rosuser/ros2_ws/install/robotiq_description/share:$IGN_GAZEBO_RESOURCE_PATH

echo "[ENTRYPOINT] ROS 2 environment attivo!"
echo "[ENTRYPOINT] GAZEBO_MODEL_PATH impostato: $GAZEBO_MODEL_PATH"
echo "----------------------------------------------"

exec bash
