'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { useWebSocket } from '@/hooks/useWebSocket';
import { AlertCard } from '@/components/dashboard/AlertCard';
import VideoFeed from '@/components/dashboard/VideoFeed';
import type { Detection, DetectionStats } from '@/components/dashboard/VideoFeed';
import { AnimatePresence } from 'framer-motion';
import type { Alert } from '@/types/alert';

let alertCounter = 0;

function detectionToAlert(det: Detection): Alert {
  alertCounter++;
  const now = new Date().toISOString();
  const threatScore = det.threatScore;

  return {
    id: alertCounter,
    alert_id: `LOCAL-${Date.now()}-${alertCounter}`,
    camera_id: 'CAM-DASHBOARD-01',
    timestamp: now,
    detected_class: det.class,
    posture: det.class === 'person' ? 'Standing' : 'Moving',
    track_id: alertCounter,
    confidence: det.score,
    bounding_box: det.bbox,
    threat_score: threatScore,
    threat_level: det.threatLevel,
    score_breakdown: {
      class: Math.round(threatScore * 0.4),
      posture: Math.round(threatScore * 0.2),
      trajectory: Math.round(threatScore * 0.25),
      time: Math.round(threatScore * 0.15),
    },
    crop_image_base64: '',
    acknowledged: false,
    acknowledged_by: null,
    acknowledged_at: null,
    created_at: now,
  };
}

// Custom hook to prevent hydration mismatch for dates
function useClientTime() {
  const [time, setTime] = useState<string>('');
  
  useEffect(() => {
    setTime(new Date().toLocaleTimeString('en-US', { hour12: false }));
    const id = setInterval(() => {
      setTime(new Date().toLocaleTimeString('en-US', { hour12: false }));
    }, 1000);
    return () => clearInterval(id);
  }, []);
  
  return time;
}

export default function DashboardPage() {
  const { alerts: wsAlerts, isConnected, acknowledgeAlert: wsAcknowledge } = useWebSocket();
  const currentTime = useClientTime();
  const [localAlerts, setLocalAlerts] = useState<Alert[]>([]);
  const [isClient, setIsClient] = useState(false);
  
  const [detectionStats, setDetectionStats] = useState<DetectionStats>({
    persons: 0, vehicles: 0, animals: 0, suspicious: 0,
    totalDetections: 0, fps: 0, weatherCondition: 'Clear', isNightMode: false,
  });
  
  const lastAlertTimeRef = useRef(0);

  // Fix hydration issues by only rendering complex client components after mount
  useEffect(() => {
    setIsClient(true);
  }, []);

  const acknowledgeAlert = useCallback((alertId: number) => {
    wsAcknowledge(alertId);
    setLocalAlerts(prev => prev.map(a =>
      a.id === alertId ? { ...a, acknowledged: true } : a
    ));
  }, [wsAcknowledge]);

  const handleDetectionUpdate = useCallback((stats: DetectionStats, detections: Detection[]) => {
    setDetectionStats(stats);

    const now = Date.now();
    // Throttle alerts to prevent spam (max 1 every 4 seconds)
    if (now - lastAlertTimeRef.current < 4000) return;

    const threats = detections.filter(d => d.threatLevel === 'CRITICAL' || d.threatLevel === 'HIGH');
    if (threats.length > 0) {
      const worst = threats.reduce((a, b) => a.threatScore > b.threatScore ? a : b);
      const alert = detectionToAlert(worst);
      setLocalAlerts(prev => [alert, ...prev].slice(0, 30));
      lastAlertTimeRef.current = now;
    }
  }, []);

  const allAlerts = [...wsAlerts, ...localAlerts]
    .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
    .slice(0, 50);

  const stats = {
    total: allAlerts.length,
    critical: allAlerts.filter(a => a.threat_level === 'CRITICAL').length,
    high: allAlerts.filter(a => a.threat_level === 'HIGH').length,
    medium: allAlerts.filter(a => a.threat_level === 'MEDIUM').length,
    low: allAlerts.filter(a => a.threat_level === 'LOW').length,
    unacknowledged: allAlerts.filter(a => !a.acknowledged).length,
  };

  if (!isClient) return <div className="min-h-screen bg-[#0a0e17] flex items-center justify-center text-gray-500">Loading Command Center...</div>;

  return (
    <div className="min-h-screen bg-[#0a0e17] text-white antialiased flex flex-col">
      <header className="border-b border-gray-800/80 bg-[#0d1117] sticky top-0 z-50 shadow-md">
        <div className="max-w-[1920px] mx-auto px-6 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-black tracking-tight bg-gradient-to-r from-blue-400 to-indigo-400 bg-clip-text text-transparent">
              Border Surveillance Command Center
            </h1>
            <p className="text-xs text-gray-400 mt-1 uppercase tracking-wider font-semibold">
              AI-Powered Threat Detection &middot; SIH 2026
            </p>
          </div>
          
          <div className="flex items-center gap-6">
            <div className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold shadow-inner ${
              isConnected ? 'bg-emerald-950/50 text-emerald-400 border border-emerald-800/50' : 'bg-amber-950/50 text-amber-500 border border-amber-800/50'
            }`}>
              <span className={`w-2 h-2 rounded-full ${isConnected ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500 animate-pulse'}`} />
              {isConnected ? 'LIVE (MQTT)' : 'STANDALONE MODE'}
            </div>

            <div className="text-right border-l border-gray-800 pl-6">
              <p className="text-[10px] text-gray-500 uppercase tracking-widest font-bold">System Time</p>
              <p className="text-sm font-mono text-gray-200">{currentTime || '--:--:--'}</p>
            </div>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-[1920px] w-full mx-auto px-6 py-8 space-y-8">
        <div className="grid grid-cols-1 xl:grid-cols-4 gap-8">
          
          {/* Main Video Area (3/4 width) */}
          <div className="xl:col-span-3 flex flex-col h-full">
            <div className="flex-1 min-h-[500px]">
               <VideoFeed onDetectionUpdate={handleDetectionUpdate} />
            </div>
            
            {/* Quick Stats Bar under video */}
            <div className="mt-6 grid grid-cols-4 gap-4">
                {[
                  { label: 'Total Threats', value: stats.total, color: 'text-white' },
                  { label: 'Critical', value: stats.critical, color: 'text-red-500' },
                  { label: 'High Priority', value: stats.high, color: 'text-orange-500' },
                  { label: 'Requires Action', value: stats.unacknowledged, color: 'text-blue-400' },
                ].map(s => (
                  <div key={s.label} className="bg-[#0d1117] rounded-xl p-4 border border-gray-800/60 shadow-lg flex items-center justify-between">
                    <span className="text-xs text-gray-500 uppercase tracking-wider font-semibold">{s.label}</span>
                    <span className={`text-2xl font-black tabular-nums ${s.color}`}>{s.value}</span>
                  </div>
                ))}
            </div>
          </div>

          {/* Tactical Sidebar (1/4 width) */}
          <div className="xl:col-span-1 rounded-2xl bg-[#0d1117] border border-gray-800/80 p-6 shadow-xl flex flex-col h-full">
            <div className="flex items-center gap-3 mb-6 pb-4 border-b border-gray-800">
                <div className="p-2 bg-indigo-500/10 rounded-lg border border-indigo-500/20">
                   <svg className="w-5 h-5 text-indigo-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                </div>
                <h2 className="text-lg font-bold">Tactical Overview</h2>
            </div>

            <div className="space-y-6 flex-1">
              <div>
                  <h3 className="text-[10px] text-gray-500 uppercase tracking-widest mb-4 font-bold">Environment</h3>
                  <div className="space-y-3">
                      <SidebarRow label="Condition" value={detectionStats.weatherCondition} isText />
                      <SidebarRow label="Time of Day" value={detectionStats.isNightMode ? 'Night Ops' : 'Daylight'} isText cls={detectionStats.isNightMode ? 'text-indigo-400' : 'text-amber-400'} />
                      <SidebarRow label="Stream FPS" value={detectionStats.fps.toString()} isText cls={detectionStats.fps > 10 ? 'text-emerald-400' : 'text-red-400'} />
                  </div>
              </div>

              <div>
                  <h3 className="text-[10px] text-gray-500 uppercase tracking-widest mb-4 font-bold border-t border-gray-800 pt-6">Live Camera Detections</h3>
                  <div className="space-y-3">
                      <SidebarRow label="Persons" value={detectionStats.persons.toString()} isText cls="text-white" />
                      <SidebarRow label="Vehicles" value={detectionStats.vehicles.toString()} isText cls="text-white" />
                      <SidebarRow label="Suspicious" value={detectionStats.suspicious.toString()} isText cls={detectionStats.suspicious > 0 ? 'text-red-400' : 'text-gray-400'} />
                  </div>
              </div>
            </div>
          </div>
        </div>

        {/* Alert Feed Section */}
        <section className="pt-4">
          <div className="flex items-center justify-between mb-6 pb-2 border-b border-gray-800/60">
            <div>
              <h2 className="text-xl font-bold flex items-center gap-2">
                <svg className="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path></svg>
                Live Alert Feed
              </h2>
            </div>
            <span className="text-xs font-semibold text-gray-500 bg-gray-900 px-3 py-1 rounded-full border border-gray-800">
                {allAlerts.length} Active Tracks
            </span>
          </div>

          {allAlerts.length === 0 ? (
            <div className="text-center py-24 rounded-2xl bg-[#0d1117] border border-gray-800/40 shadow-inner">
              <div className="inline-flex items-center justify-center w-20 h-20 rounded-full bg-emerald-500/10 border border-emerald-500/20 mb-6">
                <svg className="w-10 h-10 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                </svg>
              </div>
              <h3 className="text-xl font-bold text-gray-200 mb-2">Perimeter Secure</h3>
              <p className="text-sm text-gray-500 max-w-md mx-auto">
                No active threats detected in the surveillance zones. AI monitoring remains active.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6">
              <AnimatePresence mode="popLayout">
                {allAlerts.map(alert => (
                  <AlertCard key={alert.alert_id} alert={alert} onAcknowledge={acknowledgeAlert} />
                ))}
              </AnimatePresence>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

function SidebarRow({ label, value, cls = 'text-gray-300', isText = false }: { label: string; value: string | number; cls?: string, isText?: boolean }) {
  return (
    <div className="flex items-center justify-between p-2 rounded-lg hover:bg-white/5 transition-colors">
      <span className="text-sm font-medium text-gray-400">{label}</span>
      <span className={`text-sm font-bold ${isText ? '' : 'tabular-nums'} ${cls}`}>{value}</span>
    </div>
  );
}