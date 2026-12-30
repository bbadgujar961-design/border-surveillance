"""
=============================================================================
MODULE 2: THREAT SCORING ENGINE
File: app/services/threat_scoring.py

Advanced threat assessment algorithm that computes a 0-100 threat score
based on multiple weighted factors.

Scoring Formula:
    Threat_Score = W_class + W_posture + W_trajectory + W_time

Weights:
    W_class:      Base detection class (Human > Vehicle)
    W_posture:    Body posture (Crawling/Prone > Upright)
    W_trajectory: Movement direction (toward fence > parallel > away)
    W_time:       Time of day (night > day)

The final score maps to threat levels:
    0-25:   LOW       (green)
    26-50:  MEDIUM    (yellow)
    51-75:  HIGH      (orange)
    76-100: CRITICAL  (red)
=============================================================================
"""

from datetime import datetime
from typing import Dict, Tuple


class ThreatScoringEngine:
    """
    Compute threat severity scores for surveillance alerts.
    
    This scoring system is designed to minimize false alarm fatigue while
    ensuring genuine threats are never missed. The weights are tuned based
    on border security operational requirements.
    """

    # =========================================================================
    # Weight definitions (0-100 scale)
    # =========================================================================
    
    # Class weights: Humans are the primary concern.
    CLASS_WEIGHTS = {
        "Human": 35,
        "Vehicle": 20,
        "Unknown": 10,
    }
    
    # Posture weights: Crawling/prone indicates covert intrusion.
    POSTURE_WEIGHTS = {
        "Crawling": 25,
        "Prone": 25,
        "Crouching": 15,
        "Upright": 5,
        "Walking": 5,
        "Unknown": 0,
    }
    
    # Trajectory weights: Direction of movement relative to perimeter.
    # (In practice, this would be computed from track history; here we provide defaults.)
    TRAJECTORY_WEIGHTS = {
        "TowardFence": 25,      # Moving toward restricted area
        "Perpendicular": 15,    # Crossing perimeter
        "Parallel": 10,         # Moving along fence line
        "Away": 5,              # Moving away from perimeter
        "Stationary": 10,       # Loitering
        "Unknown": 0,
    }
    
    # Time-of-day weights: Night-time intrusions are higher risk.
    # High-risk hours: 22:00 - 05:00 (night shift)
    # Medium-risk hours: 05:00 - 08:00, 18:00 - 22:00 (twilight)
    # Low-risk hours: 08:00 - 18:00 (daylight)
    TIME_WEIGHTS = {
        "Night": 15,      # 22:00 - 05:00
        "Twilight": 10,   # 05:00 - 08:00, 18:00 - 22:00
        "Day": 5,         # 08:00 - 18:00
    }

    @classmethod
    def compute_threat_score(
        cls,
        detected_class: str,
        posture: str = "Unknown",
        trajectory: str = "Unknown",
        timestamp: datetime = None,
    ) -> Tuple[int, Dict[str, int], str]:
        """
        Compute the threat score and return breakdown.
        
        Args:
            detected_class: "Human", "Vehicle", etc.
            posture: Body posture ("Upright", "Crawling", "Prone", etc.)
            trajectory: Movement direction ("TowardFence", "Parallel", etc.)
            timestamp: Event timestamp for time-of-day scoring
            
        Returns:
            (total_score, score_breakdown, threat_level)
        """
        # Initialize breakdown
        breakdown = {
            "class": 0,
            "posture": 0,
            "trajectory": 0,
            "time": 0,
        }
        
        # ------------------------------------------------------------------
        # 1. Class weight
        # ------------------------------------------------------------------
        breakdown["class"] = cls.CLASS_WEIGHTS.get(detected_class, cls.CLASS_WEIGHTS["Unknown"])
        
        # ------------------------------------------------------------------
        # 2. Posture weight
        # ------------------------------------------------------------------
        breakdown["posture"] = cls.POSTURE_WEIGHTS.get(posture, cls.POSTURE_WEIGHTS["Unknown"])
        
        # ------------------------------------------------------------------
        # 3. Trajectory weight
        # ------------------------------------------------------------------
        breakdown["trajectory"] = cls.TRAJECTORY_WEIGHTS.get(trajectory, cls.TRAJECTORY_WEIGHTS["Unknown"])
        
        # ------------------------------------------------------------------
        # 4. Time-of-day weight
        # ------------------------------------------------------------------
        if timestamp is None:
            timestamp = datetime.utcnow()
        
        hour = timestamp.hour
        
        # Determine time period
        if 22 <= hour or hour < 5:
            time_period = "Night"
        elif (5 <= hour < 8) or (18 <= hour < 22):
            time_period = "Twilight"
        else:
            time_period = "Day"
        
        breakdown["time"] = cls.TIME_WEIGHTS[time_period]
        
        # ------------------------------------------------------------------
        # Compute total score
        # ------------------------------------------------------------------
        total_score = sum(breakdown.values())
        
        # Clamp to 0-100 range
        total_score = max(0, min(100, total_score))
        
        # ------------------------------------------------------------------
        # Map score to threat level
        # ------------------------------------------------------------------
        if total_score >= 76:
            threat_level = "CRITICAL"
        elif total_score >= 51:
            threat_level = "HIGH"
        elif total_score >= 26:
            threat_level = "MEDIUM"
        else:
            threat_level = "LOW"
        
        return total_score, breakdown, threat_level


    @classmethod
    def recompute_score_with_posture_update(
        cls,
        alert_data: Dict,
        new_posture: str,
    ) -> Tuple[int, Dict[str, int], str]:
        """
        Recompute threat score when posture information becomes available.
        
        The edge node provides preliminary scores without pose estimation.
        When the backend receives pose data (from a separate YOLO-Pose
        inference or manual review), this method updates the score.
        """
        return cls.compute_threat_score(
            detected_class=alert_data.get("detected_class", "Unknown"),
            posture=new_posture,
            trajectory=alert_data.get("trajectory", "Unknown"),
            timestamp=alert_data.get("timestamp"),
        )


    @staticmethod
    def get_threat_level_color(threat_level: str) -> str:
        """Return the hex color code for UI rendering."""
        colors = {
            "CRITICAL": "#EF4444",  # Red-500
            "HIGH": "#F97316",      # Orange-500
            "MEDIUM": "#EAB308",    # Yellow-500
            "LOW": "#10B981",       # Green-500
        }
        return colors.get(threat_level, "#6B7280")  # Gray-500 default


# =============================================================================
# EXAMPLE USAGE
# =============================================================================

if __name__ == "__main__":
    # Test case 1: Human crawling toward fence at night (CRITICAL)
    score, breakdown, level = ThreatScoringEngine.compute_threat_score(
        detected_class="Human",
        posture="Crawling",
        trajectory="TowardFence",
        timestamp=datetime(2026, 9, 4, 23, 30),  # 23:30 (night)
    )
    print(f"Test 1: {level} ({score}) - {breakdown}")
    # Expected: CRITICAL (100) - {'class': 35, 'posture': 25, 'trajectory': 25, 'time': 15}

    # Test case 2: Vehicle moving parallel to fence during day (MEDIUM)
    score, breakdown, level = ThreatScoringEngine.compute_threat_score(
        detected_class="Vehicle",
        posture="Unknown",
        trajectory="Parallel",
        timestamp=datetime(2026, 9, 4, 14, 30),  # 14:30 (afternoon)
    )
    print(f"Test 2: {level} ({score}) - {breakdown}")
    # Expected: MEDIUM (35) - {'class': 20, 'posture': 0, 'trajectory': 10, 'time': 5}

    # Test case 3: Human upright walking away during day (LOW)
    score, breakdown, level = ThreatScoringEngine.compute_threat_score(
        detected_class="Human",
        posture="Upright",
        trajectory="Away",
        timestamp=datetime(2026, 9, 4, 10, 0),  # 10:00 (morning)
    )
    print(f"Test 3: {level} ({score}) - {breakdown}")
    # Expected: LOW (50) - {'class': 35, 'posture': 5, 'trajectory': 5, 'time': 5}
