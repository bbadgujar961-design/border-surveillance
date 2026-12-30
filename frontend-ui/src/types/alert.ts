// TypeScript types for alerts
export interface Alert {
  id: number;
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

export interface WebSocketMessage {
  type: 'alert' | 'heartbeat' | 'connected' | 'pong';
  data?: Alert;
  message?: string;
}
