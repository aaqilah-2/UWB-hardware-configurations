#!/usr/bin/env python3
"""
MQTT Subscriber to verify data being published by mqtt_publisher.py
Subscribes to all anchor topics and displays received messages
"""

import paho.mqtt.client as mqtt
import json

MQTT_BROKER = "broker.hivemq.com"
MQTT_PORT = 1883
MQTT_SUBSCRIBE_TOPIC = "sensor/anchor/#"  # Subscribe to all anchor topics


def on_connect(client, userdata, flags, rc):
    """Called when the client connects to the broker."""
    if rc == 0:
        print(f"✓ Connected to MQTT broker")
        print(f"   Host: {MQTT_BROKER}")
        print(f"   Port: {MQTT_PORT}")
        client.subscribe(MQTT_SUBSCRIBE_TOPIC)
        print(f"✓ Subscribed to: {MQTT_SUBSCRIBE_TOPIC}\n")
    else:
        print(f"✗ Failed to connect. Return code: {rc}")


def on_message(client, userdata, msg):
    """Called when a message is received."""
    print(f"📨 Topic: {msg.topic}")
    try:
        payload = json.loads(msg.payload.decode())
        for key, value in payload.items():
            print(f"   {key}: {value}")
    except json.JSONDecodeError:
        print(f"   Payload: {msg.payload.decode()}")
    print()


def on_disconnect(client, userdata, rc):
    """Called when the client disconnects from the broker."""
    if rc != 0:
        print(f"Unexpected disconnection. Return code: {rc}")


def main():
    mqtt_client = mqtt.Client()
    mqtt_client.on_connect = on_connect
    mqtt_client.on_message = on_message
    mqtt_client.on_disconnect = on_disconnect

    try:
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        mqtt_client.loop_forever()
    except Exception as e:
        print(f"✗ Error: {e}")
    finally:
        mqtt_client.disconnect()


if __name__ == "__main__":
    main()
