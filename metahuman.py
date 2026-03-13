import time
import socket
from pylivelinkface import PyLiveLinkFace, FaceBlendShape

# CONFIGURATION
UNREAL_IP = "127.0.0.1"  # Localhost for now (since running on same Mac)
UDP_PORT = 11111         # Default Live Link Port

# Initialize the "Virtual Face"
# The name "PythonFace" must be selected in Unreal later
face_sender = PyLiveLinkFace("PythonFace") 

# Create the socket
udp_client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

print(f"Streaming data to {UNREAL_IP}:{UDP_PORT}...")

try:
    while True:
        # EXAMPLE: Make the character blink and open mouth periodically
        
        # 1. Reset all values to 0 (neutral face)
        # In a real app, you would parse your incoming landmark data here
        # and map them to the 52 blendshapes.
        
        # 2. Set specific blendshapes (0.0 to 1.0)
        # Let's simulate a "talking" animation
        current_time = time.time()
        
        # Oscillate JawOpen using Sine wave for testing
        import math
        jaw_value = (math.sin(current_time * 5) + 1) / 2 * 0.5 # 0.0 to 0.5
        
        face_sender.set_blendshape(FaceBlendShape.JawOpen, jaw_value)
        
        # 3. Send the packet
        udp_client.sendto(face_sender.encode(), (UNREAL_IP, UDP_PORT))
        
        # 60 FPS (approx)
        time.sleep(1/60)

except KeyboardInterrupt:
    print("Streaming stopped.")