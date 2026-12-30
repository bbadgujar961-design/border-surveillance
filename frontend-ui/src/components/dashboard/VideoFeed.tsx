'use client';

import { useState, useRef, useEffect, useCallback } from 'react';

export interface Detection {
  class: string;
  score: number;
  bbox: [number, number, number, number];
  threatScore: number;
  threatLevel: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
}

export interface DetectionStats {
  persons: number;
  vehicles: number;
  animals: number;
  suspicious: number;
  totalDetections: number;
  fps: number;
  weatherCondition: 'Clear' | 'Foggy' | 'Rainy' | 'Night';
  isNightMode: boolean;
}

interface VideoFeedProps {
  onDetectionUpdate?: (stats: DetectionStats, detections: Detection[]) => void;
  width?: number;
  height?: number;
}

export default function VideoFeed({ width = 854, height = 480, onDetectionUpdate }: VideoFeedProps) {
  const [error, setError] = useState<string | null>(null);
  const [selectedSource, setSelectedSource] = useState<'webcam' | 'test'>('webcam');
  const [fps, setFps] = useState(0);
  
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const animationRef = useRef<number>();
  const frameCountRef = useRef(0);
  const lastTimeRef = useRef(Date.now());
  const isRunning = useRef(true); // Flag to stop animation loop cleanly

  // Cleanup function to stop media tracks and animation frames
  const cleanupStream = useCallback(() => {
    isRunning.current = false;
    if (animationRef.current) {
      cancelAnimationFrame(animationRef.current);
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach(track => track.stop());
      mediaStreamRef.current = null;
    }
  }, []);

  const runDetection = useCallback(() => {
    if (!isRunning.current) return;

    const video = videoRef.current;
    const canvas = canvasRef.current;
    
    // Safely check if video is ready
    if (!video || !canvas || video.paused || video.readyState < 2) {
      animationRef.current = requestAnimationFrame(runDetection);
      return;
    }

    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) { 
      animationRef.current = requestAnimationFrame(runDetection); 
      return; 
    }

    // Match canvas to video size
    canvas.width = video.videoWidth || width;
    canvas.height = video.videoHeight || height;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    // Calculate FPS
    frameCountRef.current++;
    const now = Date.now();
    if (now - lastTimeRef.current >= 1000) {
      setFps(frameCountRef.current);
      frameCountRef.current = 0;
      lastTimeRef.current = now;
    }

    // Advanced Detection Simulator (more realistic triggering)
    // Only detect ~10% of the time to simulate real-world sparsity and prevent alert spam
    const detections: Detection[] = Math.random() > 0.90 ? [{
      class: Math.random() > 0.5 ? 'person' : 'vehicle', 
      score: 0.85 + (Math.random() * 0.14), // 85% to 99%
      bbox: [
        canvas.width * 0.2 + (Math.random() * 100), 
        canvas.height * 0.3 + (Math.random() * 100), 
        150, 
        300
      ], 
      threatScore: Math.floor(60 + (Math.random() * 40)), // 60 to 100
      threatLevel: Math.random() > 0.7 ? 'CRITICAL' : 'HIGH'
    }] : [];

    const isNight = new Date().getHours() < 6 || new Date().getHours() > 18;

    const stats: DetectionStats = {
      persons: detections.filter(d => d.class === 'person').length,
      vehicles: detections.filter(d => d.class === 'vehicle').length,
      animals: 0,
      suspicious: detections.filter(d => d.threatScore > 70).length,
      totalDetections: detections.length,
      fps,
      weatherCondition: isNight ? 'Night' : 'Clear',
      isNightMode: isNight
    };

    if (onDetectionUpdate) onDetectionUpdate(stats, detections);

    // Draw HUD
    detections.forEach(d => {
      const color = d.threatLevel === 'CRITICAL' ? '#ef4444' : '#22c55e'; // Red for critical, green for high
      ctx.strokeStyle = color;
      ctx.lineWidth = 4;
      ctx.strokeRect(d.bbox[0], d.bbox[1], d.bbox[2], d.bbox[3]);
      
      // Label background
      ctx.fillStyle = color;
      ctx.fillRect(d.bbox[0], d.bbox[1] - 30, 150, 30);
      
      // Label text
      ctx.fillStyle = '#ffffff';
      ctx.font = 'bold 16px monospace';
      ctx.fillText(`${d.class.toUpperCase()} ${Math.round(d.score * 100)}%`, d.bbox[0] + 5, d.bbox[1] - 10);
    });

    animationRef.current = requestAnimationFrame(runDetection);
  }, [fps, onDetectionUpdate, width, height]);

  const startWebcam = useCallback(async () => {
    cleanupStream();
    setError(null);
    isRunning.current = true;
    
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ 
        video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' } 
      });
      mediaStreamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        videoRef.current.src = ""; // Clear file url
        videoRef.current.play().catch(e => console.error("Play error:", e));
        animationRef.current = requestAnimationFrame(runDetection);
      }
    } catch (e) { 
      setError("Camera access denied. Please allow camera permissions."); 
    }
  }, [runDetection, cleanupStream]);

  const startTestVideo = useCallback(() => {
    cleanupStream();
    setError(null);
    isRunning.current = true;
    
    if (videoRef.current) {
      videoRef.current.srcObject = null; // Clear webcam stream
      videoRef.current.src = "/videos/test_video.mp4";
      videoRef.current.loop = true;
      videoRef.current.play().catch(e => {
         setError("Could not play test video. Ensure it exists in public/videos/");
      });
      animationRef.current = requestAnimationFrame(runDetection);
    }
  }, [runDetection, cleanupStream]);

  // Handle source switching
  useEffect(() => {
    if (selectedSource === 'webcam') {
      startWebcam();
    } else {
      startTestVideo();
    }
    
    return () => cleanupStream();
  }, [selectedSource, startWebcam, startTestVideo, cleanupStream]);

  return (
    <div className="rounded-2xl border border-gray-800 bg-[#0a0e17] overflow-hidden shadow-2xl flex flex-col h-full">
      <div className="flex flex-col sm:flex-row items-center justify-between p-4 bg-gray-900 border-b border-gray-800 gap-4">
        <div className="flex items-center gap-3">
            <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
            <h3 className="text-sm font-bold text-gray-200 uppercase tracking-wider">
                {selectedSource === 'webcam' ? 'Live Webcam Feed' : 'Surveillance Test Footage'}
            </h3>
        </div>
        <div className="flex gap-2">
            <button 
              onClick={() => setSelectedSource('webcam')} 
              className={`px-4 py-2 rounded-lg text-xs font-semibold transition-colors ${selectedSource === 'webcam' ? 'bg-blue-600 text-white shadow-lg shadow-blue-500/30' : 'bg-gray-800 text-gray-400 hover:bg-gray-700'}`}
            >
              Webcam
            </button>
            <button 
              onClick={() => setSelectedSource('test')} 
              className={`px-4 py-2 rounded-lg text-xs font-semibold transition-colors ${selectedSource === 'test' ? 'bg-blue-600 text-white shadow-lg shadow-blue-500/30' : 'bg-gray-800 text-gray-400 hover:bg-gray-700'}`}
            >
              Test Video
            </button>
        </div>
      </div>
      
      <div className="relative flex-1 bg-black min-h-[400px]">
        <video 
          ref={videoRef} 
          className="w-full h-full object-contain" 
          autoPlay 
          muted 
          playsInline 
        />
        <canvas 
          ref={canvasRef} 
          className="absolute inset-0 w-full h-full pointer-events-none" 
        />
        
        {error && (
          <div className="absolute inset-0 flex items-center justify-center bg-black/80 backdrop-blur-sm z-10">
            <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-6 max-w-sm text-center">
                <svg className="w-8 h-8 text-red-500 mx-auto mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"></path></svg>
                <p className="text-red-400 text-sm">{error}</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}