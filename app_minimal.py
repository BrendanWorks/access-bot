from flask import Flask, jsonify
import cv2
from bot.inference_client import DroppedObjectClient
from bot.depth_camera import DepthCamera, DepthFrame
from ultralytics import YOLO

app = Flask(__name__)

@app.route('/api/state')
def get_state():
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    print("Starting with YOLO...")
    app.run(host='0.0.0.0', port=5000)
