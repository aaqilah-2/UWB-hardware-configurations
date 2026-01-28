# UWB Sensor Visualization Dashboard

A futuristic, real-time UWB (Ultra-Wideband) sensor visualization dashboard built with React, TypeScript, and Three.js.

## Features

### Experiment 01 - Single Anchor Ranging
- Real-time MQTT integration with multiple broker support
- Simulation mode with toggle for real sensor data
- Distance measurement (0.1m - 1.0m range)
- 2D linear visualization along X-axis
- 3D immersive view with realistic scaling
- Live connection status monitoring

### Experiment 02 - Dual Anchor Positioning
- Two anchors positioned 68cm apart
- Real-time distance measurements from both anchors
- 2D triangulation for tag positioning
- Position display showing tag location in centimeters
- MQTT wildcard subscription for multiple anchors
- Side-by-side distance widgets with unified panel
- Synchronized 2D and 3D visualizations

### Experiment 03 - Multi-Anchor Triangulation
- 3-anchor setup for full 2D positioning
- X-Y position tracking with triangulation
- 3D visualization with multiple anchors

## Tech Stack

- **React 18** - UI framework
- **TypeScript** - Type-safe development
- **Vite** - Lightning-fast build tool
- **Three.js** - 3D graphics library
- **@react-three/fiber** - React renderer for Three.js
- **@react-three/drei** - Useful helpers for React Three Fiber
- **MQTT.js** - MQTT client for real-time sensor data
- **Framer Motion** - Animation library

## MQTT Integration

### Data Format

The dashboard accepts UWB sensor data in JSON format via MQTT:

```json
{
  "anchor_id": 1,
  "tag_id": "0x0000",
  "distance_m": 0.2609,
  "timestamp": 1766618687.0323339
}
```

**Required Field**: `distance_m` - Distance in meters

### MQTT Topics

- **Experiment 01**: `sensor/anchor/1/range`
- **Experiment 02**: `sensor/anchor/+/range` (wildcard for both anchors)
- **Experiment 03**: `sensor/anchor/+/range`

### Supported Brokers

Built-in support for 6 public MQTT brokers:
- **HiveMQ** - `broker.hivemq.com:8000` (WS) / `8884` (WSS)
- **Mosquitto** - `test.mosquitto.org:8080` (WS) / `8081` (WSS)
- **EMQX** - `broker.emqx.io:8083` (WS) / `8084` (WSS)

💡 Use secure WebSocket (WSS) brokers for better firewall compatibility.

### Publishing Test Data

```bash
mosquitto_pub -h broker.hivemq.com -t 'sensor/anchor/1/range' \
  -m '{"distance_m": 0.5, "anchor_id": 1, "tag_id": "0x0000"}'
```

## Getting Started

### Installation

```bash
npm install
```

### Development

```bash
npm run dev
```

The application will start at `http://localhost:5173`

### Build

```bash
npm run build
```

## Project Structure

```
src/
├── components/
│   ├── Sidebar.tsx             # Navigation sidebar
│   ├── DistanceWidget.tsx      # Distance measurement display
│   ├── Visualization2D.tsx     # 2D canvas visualization
│   ├── Visualization3D.tsx     # 3D Three.js visualization
│   ├── DataSourceToggle.tsx    # Simulation/Real Data toggle
│   ├── BrokerSelector.tsx      # MQTT broker selection
│   ├── Experiment01.tsx        # Single anchor experiment
│   ├── Experiment02.tsx        # Dual anchor experiment
│   └── Experiment03.tsx        # Multi-anchor experiment
├── services/
│   └── mqttService.ts          # MQTT client with WebSocket
├── types/
│   └── uwb.ts                  # TypeScript definitions
├── App.tsx                     # Main app component
└── main.tsx                    # Entry point
```

## License

MIT
