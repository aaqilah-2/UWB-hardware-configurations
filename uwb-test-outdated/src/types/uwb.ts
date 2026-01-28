export interface Position {
  x: number;
  y: number;
  z: number;
}

export interface Anchor {
  id: string;
  position: Position;
  label: string;
}

export interface Tag {
  id: string;
  position: Position;
  label: string;
}

export interface DistanceData {
  tagId: string;
  anchorId: string;
  distance: number;
  timestamp: number;
}

export interface UWBData {
  tag: Tag;
  anchors: Anchor[];
  distances: DistanceData[];
}

// MQTT Sensor Data Format
export interface MQTTSensorData {
  anchor_id: number;
  tag_id: string;
  slot: number;
  distance_m: number;
  mask: string;
  kalman_enabled: number;
  last_seq: number;
  timestamp: number;
}
