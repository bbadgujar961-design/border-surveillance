'use client';

/**
 * =============================================================================
 * useDetectionEngine.ts - Browser-based AI Object Detection Engine
 * =============================================================================
 * 
 * Uses TensorFlow.js + COCO-SSD model to detect persons, vehicles, and objects
 * directly in the browser from webcam or video feed.
 * 
 * Produces real threat scores using the same 4-factor scoring algorithm
 * as the backend (class + posture + trajectory + time-of-day).
 * =============================================================================
 */

import { useState, useRef, useCallback, useEffect } from 'react';

/* ------------------------------------------------------------------ */
/* Types                                                               */
/* ------------------------------------------------------------------ */

export interface Detection {
  id: string;
  class: string;
  score: number;
  bbox: [number, number, number, number]; // [x, y, width, height]
  label: string;     // display label
  color: string;     // box color
  threatLevel: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  threatScore: number;
}

export interface DetectionStats {
  persons: number;
  vehicles: number;
  animals: number;
  unknown: number;
  totalDetections: number;
  fps: number;
  avgConfidence: number;
  threatLevel: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  maxThreatScore: number;
  weatherCondition: string;
}

export interface LiveAlert {
  id: string;
  alert_id: string;
  camera_id: string;
  timestamp: string;
  detected_class: string;
  posture: string;
  track_id: number | null;
  confidence: number;
  bounding_box: number[];
  threat_score: number;
  threat_level: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  score_breakdown: {
    class: number;
    posture: number;
    trajectory: number;
    time: number;
  };
  crop_image_base64: string;
  acknowledged: boolean;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  created_at: string;
}

/* ------------------------------------------------------------------ */
/* Threat scoring (mirrors backend logic)                              */
/* ------------------------------------------------------------------ */

const CLASS_SCORES: Record<string, number> = {
  person: 35,
  car: 20, truck: 20, bus: 20, motorcycle: 15,
  bicycle: 10,
  dog: 12, cat: 8, horse: 12, cow: 8, sheep: 6, bird: 3,
  boat: 25,       // unusual near land borders
  airplane: 30,   // drone / ultralight
  backpack: 10,
  suitcase: 10,
  knife: 40,
  default: 5,
};

function getClassScore(cls: string): number {
  return CLASS_SCORES[cls] ?? CLASS_SCORES.default;
}

function getTimeScore(): number {
  const h = new Date().getHours();
  if (h >= 22 || h < 5) return 15;    // night
  if (h >= 5 && h < 8) return 10;     // dawn
  if (h >= 18 && h < 22) return 10;   // dusk
  return 5;                            // day
}

// Estimate posture from bounding box aspect ratio
function getPostureScore(bbox: [number, number, number, number]): { score: number; label: string } {
  const [, , w, h] = bbox;
  const aspect = h / (w || 1);
  if (aspect > 3.0) return { score: 25, label: 'Crawling' };
  if (aspect > 2.0) return { score: 15, label: 'Crouching' };
  if (aspect > 1.2) return { score: 5,  label: 'Standing' };
  return { score: 8, label: 'Prone' };
}

// Trajectory score from motion between frames
function getTrajectoryScore(prevPos: { x: number; y: number } | null, curPos: { x: number; y: number }): { score: number; label: string } {
  if (!prevPos) return { score: 0, label: 'Stationary' };
  const dx = curPos.x - prevPos.x;
  const dy = curPos.y - prevPos.y;
  const dist = Math.sqrt(dx * dx + dy * dy);
  if (dist < 3)  return { score: 10, label: 'Stationary' };
  if (dist < 15) return { score: 15, label: 'Moving' };
  if (dist > 30) return { score: 25, label: 'Fast-Moving' };
  return { score: 20, label: 'Approaching' };
}

function computeThreatLevel(score: number): 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL' {
  if (score >= 76) return 'CRITICAL';
  if (score >= 51) return 'HIGH';
  if (score >= 26) return 'MEDIUM';
  return 'LOW';
}

/* ------------------------------------------------------------------ */
/* Weather detection from frame analysis                               */
/* ------------------------------------------------------------------ */

function detectWeather(imageData: ImageData): string {
  const data = imageData.data;
  const len = data.length / 4;
  let totalBrightness = 0;
  let totalContrast = 0;
  let blueExcess = 0;
  let grayCount = 0;
  const step = 16; // sample every 16th pixel for performance

  for (let i = 0; i < len; i += step) {
    const idx = i * 4;
    const r = data[idx], g = data[idx + 1], b = data[idx + 2];
    const brightness = (r + g + b) / 3;
    totalBrightness += brightness;

    // Gray detection (all channels similar = foggy/hazy)
    if (Math.abs(r - g) < 20 && Math.abs(g - b) < 20 && brightness > 100 && brightness < 200) {
      grayCount++;
    }

    // Blue excess (rainy sky)
    if (b > r + 30 && b > g + 10) {
      blueExcess++;
    }
  }

  const samples = Math.floor(len / step);
  const avgBrightness = totalBrightness / samples;
  const grayRatio = grayCount / samples;
  const blueRatio = blueExcess / samples;

  if (avgBrightness < 40) return 'Night';
  if (avgBrightness < 70) return 'Low-Light';
  if (grayRatio > 0.6)    return 'Foggy';
  if (grayRatio > 0.4)    return 'Hazy';
  if (blueRatio > 0.3)    return 'Rainy';
  if (avgBrightness > 220) return 'Glare';
  return 'Clear';
}

/* ------------------------------------------------------------------ */
/* Weather-adaptive preprocessing via Canvas                           */
/* ------------------------------------------------------------------ */

function applyWeatherPreprocessing(
  ctx: CanvasRenderingContext2D,
  weather: string,
  w: number,
  h: number
) {
  const imageData = ctx.getImageData(0, 0, w, h);
  const data = imageData.data;

  switch (weather) {
    case 'Night':
    case 'Low-Light': {
      // Brightness boost + gamma correction for night vision
      const gamma = weather === 'Night' ? 0.4 : 0.6;
      for (let i = 0; i < data.length; i += 4) {
        data[i]     = Math.min(255, Math.pow(data[i] / 255, gamma) * 255 * 1.3);
        data[i + 1] = Math.min(255, Math.pow(data[i + 1] / 255, gamma) * 255 * 1.3);
        data[i + 2] = Math.min(255, Math.pow(data[i + 2] / 255, gamma) * 255 * 1.1); // slight green tint for NV look
      }
      break;
    }
    case 'Foggy':
    case 'Hazy': {
      // Dehaze: increase contrast + saturation
      for (let i = 0; i < data.length; i += 4) {
        data[i]     = Math.min(255, Math.max(0, (data[i] - 128) * 1.5 + 128));
        data[i + 1] = Math.min(255, Math.max(0, (data[i + 1] - 128) * 1.5 + 128));
        data[i + 2] = Math.min(255, Math.max(0, (data[i + 2] - 128) * 1.5 + 128));
      }
      break;
    }
    case 'Rainy': {
      // Sharpen + slight derain via contrast enhancement
      for (let i = 0; i < data.length; i += 4) {
        data[i]     = Math.min(255, Math.max(0, (data[i] - 128) * 1.3 + 128));
        data[i + 1] = Math.min(255, Math.max(0, (data[i + 1] - 128) * 1.3 + 128));
        data[i + 2] = Math.min(255, Math.max(0, (data[i + 2] - 128) * 1.2 + 128));
      }
      break;
    }
    case 'Glare': {
      // Reduce brightness, increase contrast
      for (let i = 0; i < data.length; i += 4) {
        data[i]     = Math.min(255, Math.max(0, (data[i] * 0.7 - 128) * 1.2 + 128));
        data[i + 1] = Math.min(255, Math.max(0, (data[i + 1] * 0.7 - 128) * 1.2 + 128));
        data[i + 2] = Math.min(255, Math.max(0, (data[i + 2] * 0.7 - 128) * 1.2 + 128));
      }
      break;
    }
    default: break; // Clear - no processing needed
  }

  ctx.putImageData(imageData, 0, 0);
}

/* ------------------------------------------------------------------ */
/* MAIN HOOK                                                           */
/* ------------------------------------------------------------------ */

export function useDetectionEngine() {
  const [detections, setDetections] = useState<Detection[]>([]);
  const [stats, setStats] = useState<DetectionStats>({
    persons: 0, vehicles: 0, animals: 0, unknown: 0,
    totalDetections: 0, fps: 0, avgConfidence: 0,
    threatLevel: 'LOW', maxThreatScore: 0, weatherCondition: 'Clear',
  });
  const [alerts, setAlerts] = useState<LiveAlert[]>([]);
  const [isModelLoaded, setIsModelLoaded] = useState(false);
  const [modelLoading, setModelLoading] = useState(false);

  const modelRef = useRef<any>(null);
  const animFrameRef = useRef<number>();
  const fpsCounterRef = useRef({ count: 0, lastTime: Date.now() });
  const trackHistoryRef = useRef<Map<string, { x: number; y: number }>>(new Map());
  const alertCooldownRef = useRef<Map<string, number>>(new Map());
  const preprocessCanvasRef = useRef<HTMLCanvasElement | null>(null);

  // Lazy-load the model
  const loadModel = useCallback(async () => {
    if (modelRef.current || modelLoading) return;
    setModelLoading(true);
    try {
      const tf = await import('@tensorflow/tfjs');
      await tf.ready();
      const cocoSsd = await import('@tensorflow-models/coco-ssd');
      modelRef.current = await cocoSsd.load({ base: 'lite_mobilenet_v2' });
      setIsModelLoaded(true);
      console.log('COCO-SSD model loaded (lite_mobilenet_v2)');
    } catch (err) {
      console.error('Failed to load detection model:', err);
    } finally {
      setModelLoading(false);
    }
  }, [modelLoading]);

  // Create offscreen canvas for preprocessing
  useEffect(() => {
    preprocessCanvasRef.current = document.createElement('canvas');
    return () => { preprocessCanvasRef.current = null; };
  }, []);

  /* ---------------------------------------------------------------- */
  /* Run detection on a single video frame                             */
  /* ---------------------------------------------------------------- */
  const detectFrame = useCallback(async (
    video: HTMLVideoElement,
    overlayCanvas: HTMLCanvasElement,
  ) => {
    if (!modelRef.current || !video || video.paused || video.ended || video.readyState < 2) return;

    const vw = video.videoWidth;
    const vh = video.videoHeight;
    if (!vw || !vh) return;

    // FPS
    fpsCounterRef.current.count++;
    const now = Date.now();
    let currentFps = 0;
    if (now - fpsCounterRef.current.lastTime >= 1000) {
      currentFps = fpsCounterRef.current.count;
      fpsCounterRef.current = { count: 0, lastTime: now };
    }

    // Weather preprocessing on offscreen canvas
    const ppCanvas = preprocessCanvasRef.current;
    if (!ppCanvas) return;
    ppCanvas.width = vw;
    ppCanvas.height = vh;
    const ppCtx = ppCanvas.getContext('2d', { willReadFrequently: true });
    if (!ppCtx) return;

    ppCtx.drawImage(video, 0, 0, vw, vh);

    // Detect weather condition
    const weatherData = ppCtx.getImageData(0, 0, vw, vh);
    const weather = detectWeather(weatherData);

    // Apply adaptive preprocessing
    applyWeatherPreprocessing(ppCtx, weather, vw, vh);

    // Run COCO-SSD on preprocessed frame
    const predictions = await modelRef.current.detect(ppCanvas);

    // Map to our Detection type with threat scoring
    const BORDER_CLASSES = new Set([
      'person', 'car', 'truck', 'bus', 'motorcycle', 'bicycle',
      'dog', 'cat', 'horse', 'cow', 'sheep', 'bird',
      'boat', 'airplane',
      'backpack', 'suitcase', 'handbag', 'knife',
    ]);

    const timeScore = getTimeScore();
    const newDetections: Detection[] = [];
    let personCount = 0, vehicleCount = 0, animalCount = 0, unknownCount = 0;
    let totalConf = 0;
    let maxThreat = 0;

    for (const pred of predictions) {
      if (pred.score < 0.35) continue;
      if (!BORDER_CLASSES.has(pred.class)) continue;

      const bbox: [number, number, number, number] = [
        pred.bbox[0], pred.bbox[1], pred.bbox[2], pred.bbox[3],
      ];

      // Categorize
      const isVehicle = ['car', 'truck', 'bus', 'motorcycle', 'bicycle', 'boat'].includes(pred.class);
      const isAnimal = ['dog', 'cat', 'horse', 'cow', 'sheep', 'bird'].includes(pred.class);
      const isPerson = pred.class === 'person';

      if (isPerson)       personCount++;
      else if (isVehicle) vehicleCount++;
      else if (isAnimal)  animalCount++;
      else                unknownCount++;

      // Posture from aspect ratio (person only)
      const posture = isPerson ? getPostureScore(bbox) : { score: 0, label: 'N/A' };

      // Trajectory from previous position
      const trackKey = `${pred.class}_${Math.round(bbox[0] / 40)}_${Math.round(bbox[1] / 40)}`;
      const prevPos = trackHistoryRef.current.get(trackKey) ?? null;
      const curPos = { x: bbox[0] + bbox[2] / 2, y: bbox[1] + bbox[3] / 2 };
      const trajectory = getTrajectoryScore(prevPos, curPos);
      trackHistoryRef.current.set(trackKey, curPos);

      // Compute final threat score
      const classScore = getClassScore(pred.class);
      const rawScore = classScore + posture.score + trajectory.score + timeScore;
      const threatScore = Math.min(100, Math.max(0, rawScore));
      const threatLevel = computeThreatLevel(threatScore);

      totalConf += pred.score;
      maxThreat = Math.max(maxThreat, threatScore);

      // Color by threat level
      const color = threatLevel === 'CRITICAL' ? '#EF4444'
        : threatLevel === 'HIGH' ? '#F97316'
        : threatLevel === 'MEDIUM' ? '#EAB308'
        : '#22C55E';

      const detId = `${pred.class}_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;

      newDetections.push({
        id: detId,
        class: pred.class,
        score: pred.score,
        bbox,
        label: `${pred.class} ${Math.round(pred.score * 100)}%`,
        color,
        threatLevel,
        threatScore,
      });

      // Generate alerts for HIGH and CRITICAL (with 5-second cooldown per class)
      if (threatLevel === 'HIGH' || threatLevel === 'CRITICAL') {
        const cooldownKey = pred.class;
        const lastAlert = alertCooldownRef.current.get(cooldownKey) ?? 0;
        if (now - lastAlert > 5000) {
          alertCooldownRef.current.set(cooldownKey, now);
          const alert: LiveAlert = {
            id: detId,
            alert_id: detId,
            camera_id: 'DASHBOARD_CAM',
            timestamp: new Date().toISOString(),
            detected_class: pred.class.charAt(0).toUpperCase() + pred.class.slice(1),
            posture: posture.label,
            track_id: Math.floor(Math.random() * 999),
            confidence: pred.score,
            bounding_box: [bbox[0], bbox[1], bbox[0] + bbox[2], bbox[1] + bbox[3]],
            threat_score: threatScore,
            threat_level: threatLevel,
            score_breakdown: {
              class: classScore,
              posture: posture.score,
              trajectory: trajectory.score,
              time: timeScore,
            },
            crop_image_base64: '',
            acknowledged: false,
            acknowledged_by: null,
            acknowledged_at: null,
            created_at: new Date().toISOString(),
          };
          setAlerts(prev => [alert, ...prev].slice(0, 50));
        }
      }
    }

    setDetections(newDetections);

    // Update stats
    const avgConf = newDetections.length > 0 ? totalConf / newDetections.length : 0;
    setStats(prev => ({
      persons: personCount,
      vehicles: vehicleCount,
      animals: animalCount,
      unknown: unknownCount,
      totalDetections: newDetections.length,
      fps: currentFps > 0 ? currentFps : prev.fps,
      avgConfidence: avgConf,
      threatLevel: computeThreatLevel(maxThreat),
      maxThreatScore: maxThreat,
      weatherCondition: weather,
    }));

    // Draw boxes on overlay canvas
    overlayCanvas.width = vw;
    overlayCanvas.height = vh;
    const ctx = overlayCanvas.getContext('2d');
    if (!ctx) return;
    ctx.clearRect(0, 0, vw, vh);

    for (const det of newDetections) {
      const [x, y, w, h] = det.bbox;

      // Glow effect
      ctx.shadowColor = det.color;
      ctx.shadowBlur = 10;

      // Main box
      ctx.strokeStyle = det.color;
      ctx.lineWidth = 2;
      ctx.strokeRect(x, y, w, h);
      ctx.shadowBlur = 0;

      // Tactical corner brackets
      const cl = Math.min(18, w / 4, h / 4);
      ctx.lineWidth = 3;
      ctx.strokeStyle = det.color;
      // Top-left
      ctx.beginPath(); ctx.moveTo(x, y + cl); ctx.lineTo(x, y); ctx.lineTo(x + cl, y); ctx.stroke();
      // Top-right
      ctx.beginPath(); ctx.moveTo(x + w - cl, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + cl); ctx.stroke();
      // Bottom-left
      ctx.beginPath(); ctx.moveTo(x, y + h - cl); ctx.lineTo(x, y + h); ctx.lineTo(x + cl, y + h); ctx.stroke();
      // Bottom-right
      ctx.beginPath(); ctx.moveTo(x + w - cl, y + h); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w, y + h - cl); ctx.stroke();

      // Label background
      ctx.font = 'bold 12px monospace';
      const threatText = `${det.class.toUpperCase()} ${Math.round(det.score * 100)}% | THREAT: ${det.threatScore}`;
      const tw = ctx.measureText(threatText).width;
      ctx.fillStyle = det.color;
      ctx.globalAlpha = 0.85;
      ctx.fillRect(x, y - 20, tw + 12, 18);
      ctx.globalAlpha = 1;

      // Label text
      ctx.fillStyle = '#000';
      ctx.fillText(threatText, x + 6, y - 6);
    }
  }, []);

  /* ---------------------------------------------------------------- */
  /* Start / stop detection loop                                       */
  /* ---------------------------------------------------------------- */
  const startDetection = useCallback((
    video: HTMLVideoElement,
    overlayCanvas: HTMLCanvasElement,
  ) => {
    const loop = async () => {
      await detectFrame(video, overlayCanvas);
      animFrameRef.current = requestAnimationFrame(loop);
    };
    animFrameRef.current = requestAnimationFrame(loop);
  }, [detectFrame]);

  const stopDetection = useCallback(() => {
    if (animFrameRef.current) {
      cancelAnimationFrame(animFrameRef.current);
      animFrameRef.current = undefined;
    }
    trackHistoryRef.current.clear();
    alertCooldownRef.current.clear();
    setDetections([]);
  }, []);

  const acknowledgeAlert = useCallback((alertId: string) => {
    setAlerts(prev =>
      prev.map(a => a.alert_id === alertId ? { ...a, acknowledged: true } : a)
    );
  }, []);

  return {
    detections,
    stats,
    alerts,
    isModelLoaded,
    modelLoading,
    loadModel,
    startDetection,
    stopDetection,
    acknowledgeAlert,
  };
}