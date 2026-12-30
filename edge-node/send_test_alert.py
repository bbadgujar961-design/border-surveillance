"""
Send test alerts to the surveillance system via MQTT.
Usage: python send_test_alert.py
"""

import paho.mqtt.client as mqtt
import json
from datetime import datetime
import time

# MQTT configuration
MQTT_BROKER = 'localhost'
MQTT_PORT = 1883
MQTT_TOPIC_PREFIX = 'surveillance/alerts'

def send_alert(alert_data):
    """Send a single alert via MQTT."""
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        
        topic = f"{MQTT_TOPIC_PREFIX}/{alert_data['camera_id']}"
        payload = json.dumps(alert_data)
        
        client.publish(topic, payload)
        print(f"✅ Alert sent: {alert_data['alert_id']} | {alert_data['detected_class']} | {alert_data['posture']}")
        
        client.disconnect()
        return True
    except Exception as e:
        print(f"❌ Error sending alert: {e}")
        return False


# Test Alert Templates
TEST_ALERTS = [
    {
        'alert_id': 'test-critical-001',
        'camera_id': 'CAM_01_NORTH_FENCE',
        'timestamp': datetime.utcnow().isoformat() + 'Z',
        'detected_class': 'Human',
        'posture': 'Crawling',
        'track_id': 42,
        'confidence': 0.89,
        'bounding_box': [120, 80, 280, 340],
        'crop_image_base64': ''
    },
    {
        'alert_id': 'test-high-002',
        'camera_id': 'CAM_02_EAST_GATE',
        'timestamp': '2026-09-04T23:30:00.000Z',  # Night time
        'detected_class': 'Human',
        'posture': 'Upright',
        'track_id': 43,
        'confidence': 0.92,
        'bounding_box': [200, 100, 400, 300],
        'crop_image_base64': ''
    },
    {
        'alert_id': 'test-medium-003',
        'camera_id': 'CAM_03_SOUTH_ROAD',
        'timestamp': datetime.utcnow().isoformat() + 'Z',
        'detected_class': 'Vehicle',
        'posture': 'Unknown',
        'track_id': 44,
        'confidence': 0.85,
        'bounding_box': [150, 90, 350, 280],
        'crop_image_base64': ''
    },
    {
        'alert_id': 'test-low-004',
        'camera_id': 'CAM_01_NORTH_FENCE',
        'timestamp': '2026-09-04T14:00:00.000Z',  # Day time
        'detected_class': 'Vehicle',
        'posture': 'Unknown',
        'track_id': 45,
        'confidence': 0.78,
        'bounding_box': [100, 50, 250, 200],
        'crop_image_base64': ''
    },
]


if __name__ == '__main__':
    print("=" * 60)
    print("  BORDER SURVEILLANCE - TEST ALERT SENDER")
    print("=" * 60)
    print(f"MQTT Broker: {MQTT_BROKER}:{MQTT_PORT}")
    print(f"Dashboard: http://localhost:3000")
    print("=" * 60)
    print()
    
    # Send all test alerts
    for i, alert in enumerate(TEST_ALERTS, 1):
        print(f"[{i}/{len(TEST_ALERTS)}] Sending alert...")
        success = send_alert(alert)
        
        if success and i < len(TEST_ALERTS):
            print(f"    Waiting 2 seconds before next alert...")
            time.sleep(2)
        
        print()
    
    print("=" * 60)
    print(f"✅ Sent {len(TEST_ALERTS)} test alerts!")
    print(f"👉 Check dashboard: http://localhost:3000")
    print("=" * 60)
