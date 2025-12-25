import React, { useRef } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, Grid, Box, Sphere, Line, Text } from '@react-three/drei';
import { motion } from 'framer-motion';
import './Visualization3D.css';
import type { Anchor, Tag } from '../types/uwb';
import * as THREE from 'three';

interface Visualization3DProps {
  anchors: Anchor[];
  tag: Tag;
  singleAnchorMode?: boolean;
}

const Platform = ({ width = 2 }: { width?: number }) => {
  return (
    <Box args={[width, 0.05, 0.4]} position={[width / 2, -0.025, 0]}>
      <meshStandardMaterial
        color="#1a1a2e"
        transparent
        opacity={0.6}
        emissive="#00ffff"
        emissiveIntensity={0.1}
      />
    </Box>
  );
};

interface AnchorMarkerProps {
  anchor: Anchor;
}

const AnchorMarker: React.FC<AnchorMarkerProps> = ({ anchor }) => {
  const meshRef = useRef<THREE.Mesh>(null);

  useFrame(() => {
    if (meshRef.current) {
      meshRef.current.rotation.y += 0.01;
    }
  });

  return (
    <group position={[anchor.position.x, anchor.position.y, anchor.position.z]}>
      <Sphere ref={meshRef} args={[0.05, 16, 16]}>
        <meshStandardMaterial
          color="#ff00ff"
          emissive="#ff00ff"
          emissiveIntensity={0.5}
        />
      </Sphere>
      <Text
        position={[0, 0.15, 0]}
        fontSize={0.04}
        color="#ffffff"
        anchorX="center"
        anchorY="middle"
      >
        {anchor.label}
      </Text>
    </group>
  );
};

interface TagMarkerProps {
  tag: Tag;
}

const TagMarker: React.FC<TagMarkerProps> = ({ tag }) => {
  const meshRef = useRef<THREE.Mesh>(null);

  useFrame((state) => {
    if (meshRef.current) {
      meshRef.current.rotation.y = state.clock.elapsedTime * 2;
      const scale = 1 + Math.sin(state.clock.elapsedTime * 3) * 0.1;
      meshRef.current.scale.set(scale, scale, scale);
    }
  });

  return (
    <group position={[tag.position.x, tag.position.y, tag.position.z]}>
      <Sphere ref={meshRef} args={[0.06, 32, 32]}>
        <meshStandardMaterial
          color="#00ffff"
          emissive="#00ffff"
          emissiveIntensity={0.8}
          metalness={0.8}
          roughness={0.2}
        />
      </Sphere>
      <Text
        position={[0, 0.15, 0]}
        fontSize={0.05}
        color="#00ffff"
        anchorX="center"
        anchorY="middle"
      >
        {tag.label}
      </Text>
    </group>
  );
};

interface ConnectionLineProps {
  start: [number, number, number];
  end: [number, number, number];
}

const ConnectionLine: React.FC<ConnectionLineProps> = ({ start, end }) => {
  return (
    <Line
      points={[start, end]}
      color="#00ffff"
      lineWidth={2}
      transparent
      opacity={0.4}
      dashed
      dashSize={0.2}
      gapSize={0.1}
    />
  );
};

const Scene: React.FC<{ anchors: Anchor[]; tag: Tag; singleAnchorMode?: boolean }> = ({ anchors, tag, singleAnchorMode = false }) => {
  const platformWidth = singleAnchorMode ? 2 : 0.8;
  const gridSize = singleAnchorMode ? 2 : 0.8;
  const gridPosition: [number, number, number] = singleAnchorMode ? [0, 0.001, 0] : [0.4, 0.001, 0];
  
  return (
    <>
      <ambientLight intensity={0.5} />
      <pointLight position={[10, 10, 10]} intensity={1} color="#00ffff" />
      <pointLight position={[-10, 10, -10]} intensity={0.5} color="#ff00ff" />

      <Platform width={platformWidth} />
      
      <Grid
        args={[gridSize, gridSize]}
        cellSize={0.1}
        cellThickness={0.5}
        cellColor="#00ffff"
        sectionSize={0.5}
        sectionThickness={1.5}
        sectionColor="#0099ff"
        fadeDistance={5}
        fadeStrength={1}
        position={gridPosition}
      />

      {singleAnchorMode ? (
        <>
          {/* Single anchor mode - tag moves along X axis only (max 1m) */}
          <AnchorMarker anchor={anchors[0]} />
          <ConnectionLine
            start={[anchors[0].position.x, anchors[0].position.y, anchors[0].position.z]}
            end={[tag.position.x, anchors[0].position.y, anchors[0].position.z]}
          />
          {/* Draw a visual line showing the measurement axis (1m) */}
          <Line
            points={[[0, 0.02, 0], [1, 0.02, 0]]}
            color="#ffffff"
            lineWidth={3}
            transparent
            opacity={0.5}
          />
          {/* Add axis markers for X, Y, Z (1m each) */}
          <Line
            points={[[0, 0, 0], [1, 0, 0]]}
            color="#ff0000"
            lineWidth={2}
            transparent
            opacity={0.3}
          />
          <Line
            points={[[0, 0, 0], [0, 1, 0]]}
            color="#00ff00"
            lineWidth={2}
            transparent
            opacity={0.3}
          />
          <Line
            points={[[0, 0, 0], [0, 0, 1]]}
            color="#0000ff"
            lineWidth={2}
            transparent
            opacity={0.3}
          />
          <TagMarker tag={tag} />
        </>
      ) : (
        <>
          {/* Multi-anchor mode - full 2D/3D positioning */}
          {/* Draw visual line showing the distance between anchors (0.68m) */}
          <Line
            points={[[0, 0.02, 0], [0.68, 0.02, 0]]}
            color="#ffffff"
            lineWidth={3}
            transparent
            opacity={0.5}
          />
          {/* Add axis markers for reference */}
          <Line
            points={[[0, 0, 0], [0.8, 0, 0]]}
            color="#ff0000"
            lineWidth={2}
            transparent
            opacity={0.3}
          />
          <Line
            points={[[0, 0, 0], [0, 0.5, 0]]}
            color="#00ff00"
            lineWidth={2}
            transparent
            opacity={0.3}
          />
          {anchors.map((anchor) => (
            <React.Fragment key={anchor.id}>
              <AnchorMarker anchor={anchor} />
              <ConnectionLine
                start={[tag.position.x, tag.position.y, tag.position.z]}
                end={[anchor.position.x, anchor.position.y, anchor.position.z]}
              />
            </React.Fragment>
          ))}
          <TagMarker tag={tag} />
        </>
      )}

      <OrbitControls
        enablePan={true}
        enableZoom={true}
        enableRotate={true}
        minDistance={singleAnchorMode ? 1.5 : 0.8}
        maxDistance={singleAnchorMode ? 5 : 3}
      />
    </>
  );
};

const Visualization3D: React.FC<Visualization3DProps> = ({ anchors, tag, singleAnchorMode = false }) => {
  return (
    <motion.div
      className="visualization-3d"
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.4 }}
    >
      <div className="viz-header">
        <h3 className="viz-title">{singleAnchorMode ? '3D Range Measurement' : '3D Position Tracking'}</h3>
        <div className="viz-controls">
          <span className="control-hint">🖱️ Drag to rotate • Scroll to zoom</span>
        </div>
      </div>
      <div className="canvas-3d-container">
        <Canvas camera={{ position: singleAnchorMode ? [2, 1.5, 2] : [0.5, 0.8, 1.2], fov: 50 }}>
          <color attach="background" args={['#0a0a15']} />
          <fog attach="fog" args={['#0a0a15', 5, 15]} />
          <Scene anchors={anchors} tag={tag} singleAnchorMode={singleAnchorMode} />
        </Canvas>
      </div>
    </motion.div>
  );
};

export default Visualization3D;
