'use client';

import { motion } from 'framer-motion';
import { formatTimestamp, getThreatColor } from '@/lib/utils';
import type { Alert } from '@/types/alert';

interface AlertCardProps {
  alert: Alert;
  onAcknowledge: (id: number) => void;
}

export function AlertCard({ alert, onAcknowledge }: AlertCardProps) {
  const threatColor = getThreatColor(alert.threat_level);
  const isHighThreat = alert.threat_level === 'CRITICAL' || alert.threat_level === 'HIGH';

  return (
    <motion.div
      initial={{ opacity: 0, x: 100 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -100 }}
      transition={{ type: 'spring', stiffness: 300, damping: 30 }}
      className={`
        relative overflow-hidden rounded-lg border-2 bg-[#111827] p-4 shadow-xl
        ${alert.acknowledged ? 'opacity-60 border-gray-700' : ''}
      `}
      style={{ borderColor: alert.acknowledged ? '#374151' : threatColor }}
    >
      {/* Threat level indicator */}
      <div className="absolute top-0 left-0 right-0 h-1" style={{ backgroundColor: threatColor }} />

      {/* Header */}
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2">
          <motion.div
            animate={isHighThreat && !alert.acknowledged ? { scale: [1, 1.2, 1] } : {}}
            transition={{ repeat: Infinity, duration: 2 }}
            className="w-3 h-3 rounded-full"
            style={{ backgroundColor: threatColor }}
          />
          <span className="text-sm font-semibold tracking-wider" style={{ color: threatColor }}>
            {alert.threat_level}
          </span>
        </div>
        <span className="text-xs text-gray-500 font-mono">#{alert.track_id || 'N/A'}</span>
      </div>

      {/* Content */}
      <div className="space-y-3">
        {/* Camera info */}
        <div>
          <p className="text-xs text-gray-400 uppercase tracking-wide">Camera</p>
          <p className="text-sm font-medium text-gray-200">{alert.camera_id}</p>
        </div>

        {/* Detection details */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <p className="text-xs text-gray-400 uppercase tracking-wide">Class</p>
            <p className="text-lg font-bold text-white">{alert.detected_class}</p>
          </div>
          <div>
            <p className="text-xs text-gray-400 uppercase tracking-wide">Posture</p>
            <p className="text-lg font-bold text-white">{alert.posture}</p>
          </div>
        </div>

        {/* Threat score */}
        <div>
          <p className="text-xs text-gray-400 uppercase tracking-wide mb-2">Threat Score</p>
          <div className="flex items-center gap-3">
            <div className="flex-1 h-3 bg-gray-800 rounded-full overflow-hidden">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${alert.threat_score}%` }}
                transition={{ duration: 1, ease: 'easeOut' }}
                className="h-full rounded-full"
                style={{ backgroundColor: threatColor }}
              />
            </div>
            <span className="text-2xl font-bold font-mono" style={{ color: threatColor }}>
              {alert.threat_score}
            </span>
          </div>
        </div>

        {/* Score breakdown */}
        <div className="grid grid-cols-4 gap-2 text-xs">
          <div className="text-center">
            <p className="text-gray-500">Class</p>
            <p className="font-mono text-gray-300">{alert.score_breakdown.class}</p>
          </div>
          <div className="text-center">
            <p className="text-gray-500">Posture</p>
            <p className="font-mono text-gray-300">{alert.score_breakdown.posture}</p>
          </div>
          <div className="text-center">
            <p className="text-gray-500">Traj</p>
            <p className="font-mono text-gray-300">{alert.score_breakdown.trajectory}</p>
          </div>
          <div className="text-center">
            <p className="text-gray-500">Time</p>
            <p className="font-mono text-gray-300">{alert.score_breakdown.time}</p>
          </div>
        </div>

        {/* Confidence */}
        <div>
          <p className="text-xs text-gray-400">
            Confidence: <span className="font-mono text-green-400">{(alert.confidence * 100).toFixed(1)}%</span>
          </p>
        </div>

        {/* Timestamp */}
        <div className="pt-2 border-t border-gray-800">
          <p className="text-xs text-gray-500 font-mono">{formatTimestamp(alert.timestamp)}</p>
        </div>

        {/* Actions */}
        {!alert.acknowledged && (
          <button
            onClick={() => onAcknowledge(alert.id)}
            className="w-full py-2 px-4 rounded-md bg-gray-800 hover:bg-gray-700 text-white text-sm font-medium transition-colors"
          >
            Acknowledge
          </button>
        )}
        {alert.acknowledged && (
          <div className="text-center py-2 text-xs text-green-400">
            ✓ Acknowledged
          </div>
        )}
      </div>
    </motion.div>
  );
}
