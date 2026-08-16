"""
audio_diagnostic.py
-------------------
Esegui con:  python3 audio_diagnostic.py

Mostra tutti i dispositivi audio disponibili e i sample rate supportati.
Utile per configurare voice_command_node.py correttamente.
"""

import pyaudio

RATES_TO_TEST = [8000, 16000, 22050, 32000, 44100, 48000, 96000]

pa = pyaudio.PyAudio()

print("\n" + "="*60)
print("DISPOSITIVI AUDIO DISPONIBILI")
print("="*60)

input_devices = []

for i in range(pa.get_device_count()):
    info = pa.get_device_info_by_index(i)
    if info['maxInputChannels'] > 0:
        input_devices.append((i, info))
        print(f"\n[{i}] {info['name']}")
        print(f"    Canali input:    {info['maxInputChannels']}")
        print(f"    Sample rate def: {int(info['defaultSampleRate'])} Hz")

        supported = []
        for rate in RATES_TO_TEST:
            try:
                ok = pa.is_format_supported(
                    rate,
                    input_device=i,
                    input_channels=1,
                    input_format=pyaudio.paInt16,
                )
                if ok:
                    supported.append(rate)
            except Exception:
                pass
        print(f"    Rate supportati: {supported}")

pa.terminate()

print("\n" + "="*60)
if input_devices:
    best_idx, best_info = input_devices[0]
    print(f"SUGGERIMENTO: usa device_index={best_idx}")
    print(f"  sample_rate={int(best_info['defaultSampleRate'])}")
    print(f"\nAggiorna i parametri ROS del nodo:")
    print(f"  parameters=[{{")
    print(f"      'device_index': {best_idx},")
    print(f"      'sample_rate':  {int(best_info['defaultSampleRate'])},")
    print(f"  }}]")
print("="*60 + "\n")