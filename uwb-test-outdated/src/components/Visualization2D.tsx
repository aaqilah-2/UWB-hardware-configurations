import React, { useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import './Visualization2D.css';
import type { Anchor, Tag } from '../types/uwb';

interface Visualization2DProps {
  anchors: Anchor[];
  tag: Tag;
  singleAnchorMode?: boolean;
}

const Visualization2D: React.FC<Visualization2DProps> = ({ anchors, tag, singleAnchorMode = false }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animationRef = useRef<number | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    // Scale: single anchor uses auto-scaling, dual anchor uses 400px/m for better visibility
    const scale = singleAnchorMode ? Math.min(width, height) / 12 : 400;
    const centerX = width / 2;
    const centerY = height / 2;

    const draw = () => {
      ctx.clearRect(0, 0, width, height);

      if (singleAnchorMode) {
        // Single anchor mode - show linear distance measurement
        const anchorX = 100;
        const anchorY = height / 2;
        
        // Calculate distance
        const distance = Math.sqrt(
          Math.pow(tag.position.x - anchors[0].position.x, 2) +
          Math.pow(tag.position.y - anchors[0].position.y, 2)
        );
        // Scale for 1 meter max distance (400 pixels per meter)
        const tagX = anchorX + distance * 400;
        const tagY = anchorY;

        // Draw horizontal axis line
        ctx.strokeStyle = 'rgba(0, 255, 255, 0.2)';
        ctx.lineWidth = 2;
        ctx.setLineDash([10, 5]);
        ctx.beginPath();
        ctx.moveTo(anchorX, anchorY);
        ctx.lineTo(anchorX + 420, anchorY);
        ctx.stroke();
        ctx.setLineDash([]);

        // Draw distance markers (0.1m intervals up to 1m)
        for (let i = 1; i <= 10; i++) {
          const markerX = anchorX + (i * 0.1) * 400;
          ctx.strokeStyle = 'rgba(0, 255, 255, 0.3)';
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(markerX, anchorY - 10);
          ctx.lineTo(markerX, anchorY + 10);
          ctx.stroke();
          
          // Label every 0.2m
          if (i % 2 === 0) {
            ctx.fillStyle = 'rgba(255, 255, 255, 0.5)';
            ctx.font = '11px monospace';
            ctx.fillText(`${(i * 0.1).toFixed(1)}m`, markerX - 15, anchorY + 25);
          }
        }

        // Draw connection line
        ctx.strokeStyle = 'rgba(0, 255, 255, 0.5)';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(anchorX, anchorY);
        ctx.lineTo(tagX, tagY);
        ctx.stroke();

        // Distance label
        const midX = (anchorX + tagX) / 2;
        ctx.fillStyle = '#00ffff';
        ctx.font = 'bold 14px monospace';
        ctx.fillText(`${distance.toFixed(2)}m`, midX - 25, anchorY - 15);

        // Draw anchor
        const anchorGradient = ctx.createRadialGradient(anchorX, anchorY, 0, anchorX, anchorY, 20);
        anchorGradient.addColorStop(0, 'rgba(255, 0, 255, 0.5)');
        anchorGradient.addColorStop(1, 'rgba(255, 0, 255, 0)');
        ctx.fillStyle = anchorGradient;
        ctx.fillRect(anchorX - 20, anchorY - 20, 40, 40);

        ctx.fillStyle = '#ff00ff';
        ctx.strokeStyle = '#fff';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(anchorX, anchorY, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#fff';
        ctx.font = 'bold 12px monospace';
        ctx.fillText(anchors[0].label, anchorX - 30, anchorY - 30);

        // Draw tag
        const tagGradient = ctx.createRadialGradient(tagX, tagY, 0, tagX, tagY, 30);
        tagGradient.addColorStop(0, 'rgba(0, 255, 255, 0.6)');
        tagGradient.addColorStop(1, 'rgba(0, 255, 255, 0)');
        ctx.fillStyle = tagGradient;
        ctx.fillRect(tagX - 30, tagY - 30, 60, 60);

        ctx.fillStyle = '#00ffff';
        ctx.strokeStyle = '#fff';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(tagX, tagY, 12, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#fff';
        ctx.font = 'bold 14px monospace';
        ctx.fillText(tag.label, tagX - 20, tagY + 35);
      } else {
        // Multi-anchor mode - zoomed in view for dual anchors
        // Position Anchor 1 at left side (like EXP 01), Anchor 2 to the right
        const offsetX = -150; // Shift everything left so Anchor 1 starts from left
        
        // Draw finer grid (0.1m intervals)
        ctx.strokeStyle = 'rgba(0, 255, 255, 0.1)';
        ctx.lineWidth = 1;
        for (let i = -10; i <= 10; i++) {
          const gridSpacing = scale * 0.1; // 0.1m intervals
          ctx.beginPath();
          ctx.moveTo(centerX + offsetX + i * gridSpacing, 0);
          ctx.lineTo(centerX + offsetX + i * gridSpacing, height);
          ctx.stroke();
          ctx.beginPath();
          ctx.moveTo(0, centerY + i * gridSpacing);
          ctx.lineTo(width, centerY + i * gridSpacing);
          ctx.stroke();
        }
        
        // Draw thicker lines every 0.5m
        ctx.strokeStyle = 'rgba(0, 255, 255, 0.2)';
        ctx.lineWidth = 2;
        for (let i = -2; i <= 2; i++) {
          const majorGridSpacing = scale * 0.5;
          ctx.beginPath();
          ctx.moveTo(centerX + offsetX + i * majorGridSpacing, 0);
          ctx.lineTo(centerX + offsetX + i * majorGridSpacing, height);
          ctx.stroke();
          ctx.beginPath();
          ctx.moveTo(0, centerY + i * majorGridSpacing);
          ctx.lineTo(width, centerY + i * majorGridSpacing);
          ctx.stroke();
        }

        // Draw connections from tag to anchors
        anchors.forEach((anchor) => {
          const anchorX = centerX + offsetX + anchor.position.x * scale;
          const anchorY = centerY - anchor.position.y * scale;
          const tagX = centerX + offsetX + tag.position.x * scale;
          const tagY = centerY - tag.position.y * scale;

          ctx.strokeStyle = 'rgba(0, 255, 255, 0.3)';
          ctx.lineWidth = 2;
          ctx.setLineDash([5, 5]);
          ctx.beginPath();
          ctx.moveTo(tagX, tagY);
          ctx.lineTo(anchorX, anchorY);
          ctx.stroke();
          ctx.setLineDash([]);

          const distance = Math.sqrt(
            Math.pow(tag.position.x - anchor.position.x, 2) +
            Math.pow(tag.position.y - anchor.position.y, 2)
          );
          const midX = (tagX + anchorX) / 2;
          const midY = (tagY + anchorY) / 2;
          
          ctx.fillStyle = '#00ffff';
          ctx.font = '12px monospace';
          ctx.fillText(`${distance.toFixed(2)}m`, midX + 5, midY - 5);
        });

        // Draw anchors
        anchors.forEach((anchor) => {
          const x = centerX + offsetX + anchor.position.x * scale;
          const y = centerY - anchor.position.y * scale;

          const gradient = ctx.createRadialGradient(x, y, 0, x, y, 20);
          gradient.addColorStop(0, 'rgba(255, 0, 255, 0.5)');
          gradient.addColorStop(1, 'rgba(255, 0, 255, 0)');
          ctx.fillStyle = gradient;
          ctx.fillRect(x - 20, y - 20, 40, 40);

          ctx.fillStyle = '#ff00ff';
          ctx.strokeStyle = '#fff';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(x, y, 8, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = '#fff';
          ctx.font = 'bold 12px monospace';
          ctx.fillText(anchor.label, x + 15, y + 5);
        });

        // Draw tag
        const tagX = centerX + offsetX + tag.position.x * scale;
        const tagY = centerY - tag.position.y * scale;

        const tagGradient = ctx.createRadialGradient(tagX, tagY, 0, tagX, tagY, 30);
        tagGradient.addColorStop(0, 'rgba(0, 255, 255, 0.6)');
        tagGradient.addColorStop(1, 'rgba(0, 255, 255, 0)');
        ctx.fillStyle = tagGradient;
        ctx.fillRect(tagX - 30, tagY - 30, 60, 60);

        ctx.fillStyle = '#00ffff';
        ctx.strokeStyle = '#fff';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(tagX, tagY, 12, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#fff';
        ctx.font = 'bold 14px monospace';
        ctx.fillText(tag.label, tagX + 20, tagY + 5);
      }

      animationRef.current = requestAnimationFrame(draw);
    };

    draw();

    return () => {
      if (animationRef.current) {
        cancelAnimationFrame(animationRef.current);
      }
    };
  }, [anchors, tag, singleAnchorMode]);

  return (
    <motion.div
      className="visualization-2d"
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.2 }}
    >
      <div className="viz-header">
        <h3 className="viz-title">{singleAnchorMode ? '2D Range Measurement' : '2D Position Tracking'}</h3>
        <div className="viz-legend">
          <div className="legend-item">
            <span className="legend-icon anchor"></span>
            <span>Anchor</span>
          </div>
          <div className="legend-item">
            <span className="legend-icon tag"></span>
            <span>Tag</span>
          </div>
        </div>
      </div>
      <div className="canvas-container">
        <canvas ref={canvasRef} width={600} height={350} />
      </div>
    </motion.div>
  );
};

export default Visualization2D;
