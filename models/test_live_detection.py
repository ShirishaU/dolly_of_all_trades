"""
Integration tests for live detection and hedging system

Quick validation that all components work together
"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from models.live_detection import LiveMatchDetector, AnomalyDetected
from models.hedging_engine import HedgeEngine
from models.entry_tracker import EntryTracker, EntryValidator
from models.live_detection_backtest import LiveDetectionBacktester


def test_wicket_clustering_detection():
    """Test wicket clustering detector"""
    detector = LiveMatchDetector()

    # Simulate: 3 wickets in recent overs (suspicious)
    progression = [
        {"over": 1.0, "runs": 8, "wickets": 0},
        {"over": 2.0, "runs": 4, "wickets": 1},
        {"over": 3.0, "runs": 2, "wickets": 2},
        {"over": 4.0, "runs": 3, "wickets": 1},  # 3 wickets in 2 overs
    ]

    anomalies = detector.detect_anomalies(
        live_progression=progression,
        expected_progression={},
        match_data={}
    )

    assert len(anomalies) > 0, "Should detect wicket cluster"
    assert any(a.type == "WICKET_CLUSTER" for a in anomalies), "Should flag WICKET_CLUSTER"
    print("✓ Wicket clustering detection works")


def test_pace_change_detection():
    """Test pace change detector"""
    detector = LiveMatchDetector()

    # Simulate: Pace collapse (actual 2 RPO vs expected 8 RPO)
    progression = [
        {"over": 1.0, "runs": 8, "wickets": 0},
        {"over": 2.0, "runs": 2, "wickets": 0},  # Collapsed
        {"over": 3.0, "runs": 2, "wickets": 0},  # Still low
        {"over": 4.0, "runs": 2, "wickets": 0},  # Continues
    ]

    expected = {
        "pp_expected_rate": 8.5,
        "mid_expected_rate": 7.5,
        "death_expected_rate": 8.0,
    }

    anomalies = detector.detect_anomalies(
        live_progression=progression,
        expected_progression=expected,
        match_data={}
    )

    assert len(anomalies) > 0, "Should detect pace change"
    assert any(a.type == "PACE_CHANGE" for a in anomalies), "Should flag PACE_CHANGE"
    print("✓ Pace change detection works")


def test_phase_variance_detection():
    """Test phase variance detector"""
    detector = LiveMatchDetector()

    # Simulate: Powerplay significantly below expected
    progression = [
        {"over": 1.0, "runs": 5, "wickets": 0},
        {"over": 2.0, "runs": 4, "wickets": 0},
        {"over": 3.0, "runs": 3, "wickets": 0},
        {"over": 4.0, "runs": 2, "wickets": 0},
        {"over": 5.0, "runs": 3, "wickets": 0},
        {"over": 6.0, "runs": 2, "wickets": 0},
        # Total: 19 runs in powerplay vs expected 50
    ]

    expected = {
        "pp_runs": 50,
        "pp_expected_rate": 8.5,
        "pp_wickets": 1.2,
    }

    anomalies = detector.detect_anomalies(
        live_progression=progression,
        expected_progression=expected,
        match_data={}
    )

    assert len(anomalies) > 0, "Should detect phase variance"
    assert any(a.type == "PHASE_VARIANCE" for a in anomalies), "Should flag PHASE_VARIANCE"
    print("✓ Phase variance detection works")


def test_hedge_recommendation():
    """Test hedge engine decision logic"""
    engine = HedgeEngine()

    # Create high-severity anomalies
    anomalies = [
        AnomalyDetected(
            over=4.0,
            type="WICKET_CLUSTER",
            severity="HIGH",
            message="3 wickets in 2 overs",
            threshold_value=3,
            actual_value=3,
            recommended_action="HEDGE_IMMEDIATELY"
        )
    ]

    # Evaluate hedge
    recommendation = engine.evaluate_hedge_need(
        entry_odds=1.52,
        current_odds=1.48,
        anomalies=anomalies,
        match_phase="powerplay"
    )

    assert recommendation.should_hedge, "Should recommend hedge for HIGH severity"
    assert recommendation.trigger == "MANIPULATION_SUSPECTED", "Should flag manipulation"
    print("✓ Hedge recommendation works")


def test_entry_tracking():
    """Test entry tracking and outcome updates"""
    tracker = EntryTracker()

    # Record entry
    entry = tracker.record_entry_execution(
        match_id="test_match_001",
        locked_prob=0.68,
        entry_odds_back=1.52,
        entry_odds_lay=1.54,
        entry_stakes=1000.0
    )

    assert entry["entry_odds_back"] == 1.52, "Should record entry odds"
    assert entry["entry_stakes"] == 1000.0, "Should record stakes"
    assert entry["entry_edge"] > 0, "Should calculate positive edge"
    print("✓ Entry tracking works")


def test_entry_validation():
    """Test entry validation"""

    # Good edge: model 68% vs market 65.8% (1.52 odds)
    result = EntryValidator.validate_edge(
        model_prob=0.68,
        entry_odds=1.52,  # 65.8% market prob
        min_edge=0.02
    )
    assert result["valid"], "Should accept good edge"
    print("✓ Entry validation works (good edge)")

    # Poor edge: model 51% vs market 65.8% (negative edge)
    result = EntryValidator.validate_edge(
        model_prob=0.51,
        entry_odds=1.52,  # 65.8% market prob (mismatch)
        min_edge=0.02
    )
    assert not result["valid"], "Should reject poor edge"
    print("✓ Entry validation works (rejects poor edge)")


def test_pnl_calculation():
    """Test P&L calculations"""
    engine = HedgeEngine()

    # Backed team won
    pnl = engine.calculate_combined_pnl(
        entry_odds=1.52,
        entry_stakes=1000,
        exit_odds=1.48,
        winner_backed=True,
        hedge_odds=1.54,
        hedge_stakes=500,
        match_outcome="backed_won"
    )

    assert pnl.entry_pnl > 0, "Should profit on backed winner"
    assert pnl.hedge_pnl < 0, "Should lose on lay of backed winner"
    print("✓ P&L calculation works (backed won)")

    # Backed team lost
    pnl = engine.calculate_combined_pnl(
        entry_odds=1.52,
        entry_stakes=1000,
        exit_odds=1.55,
        winner_backed=False,
        hedge_odds=1.54,
        hedge_stakes=500,
        match_outcome="backed_lost"
    )

    assert pnl.entry_pnl < 0, "Should lose on backed loser"
    assert pnl.hedge_pnl > 0, "Should profit on lay of backed loser"
    assert pnl.net_pnl > pnl.entry_pnl, "Hedge should improve result"
    print("✓ P&L calculation works (backed lost, hedge helped)")


def test_anomaly_severity_cascade():
    """Test that multiple medium anomalies trigger hedge"""
    engine = HedgeEngine()

    anomalies = [
        AnomalyDetected(
            over=3.0,
            type="PACE_CHANGE",
            severity="MEDIUM",
            message="Pace change detected",
            threshold_value=0.40,
            actual_value=0.45,
            recommended_action="CHECK_MARKET"
        ),
        AnomalyDetected(
            over=4.0,
            type="BATTER_UNDERPERF",
            severity="MEDIUM",
            message="Batter underperforming",
            threshold_value=0.60,
            actual_value=0.50,
            recommended_action="MONITOR"
        ),
    ]

    recommendation = engine.evaluate_hedge_need(
        entry_odds=1.52,
        current_odds=1.50,
        anomalies=anomalies,
        match_phase="powerplay"
    )

    assert recommendation.should_hedge, "Should hedge on multiple medium anomalies"
    print("✓ Multiple medium anomalies trigger hedge")


def test_hedge_trigger_combinations():
    """Test different hedge triggers"""
    engine = HedgeEngine()

    # Trigger 1: Large divergence (>15%)
    recommendation = engine.evaluate_hedge_need(
        entry_odds=1.52,
        current_odds=1.28,  # 15.8% worse
        anomalies=[],
        match_phase="powerplay"
    )
    assert recommendation.should_hedge, "Should hedge on large divergence"
    assert "DIVERGENCE" in recommendation.trigger, "Should flag divergence"
    print("✓ Large divergence triggers hedge")

    # Trigger 2: No problems
    recommendation = engine.evaluate_hedge_need(
        entry_odds=1.52,
        current_odds=1.50,  # Minor change
        anomalies=[],
        match_phase="powerplay"
    )
    assert not recommendation.should_hedge, "Should not hedge when no issues"
    print("✓ No false hedges when clean")


def run_all_tests():
    """Run all tests"""
    print("\n" + "="*70)
    print("LIVE DETECTION SYSTEM - INTEGRATION TESTS")
    print("="*70 + "\n")

    tests = [
        ("Wicket Clustering", test_wicket_clustering_detection),
        ("Pace Change Detection", test_pace_change_detection),
        ("Phase Variance", test_phase_variance_detection),
        ("Hedge Recommendation", test_hedge_recommendation),
        ("Entry Tracking", test_entry_tracking),
        ("Entry Validation", test_entry_validation),
        ("P&L Calculation", test_pnl_calculation),
        ("Anomaly Cascading", test_anomaly_severity_cascade),
        ("Hedge Triggers", test_hedge_trigger_combinations),
    ]

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            print(f"✗ {test_name}: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ {test_name}: Unexpected error: {e}")
            failed += 1

    print("\n" + "="*70)
    print(f"RESULTS: {passed} passed, {failed} failed")
    print("="*70 + "\n")

    return failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    exit(0 if success else 1)
