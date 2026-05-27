"""
Ballers Analytics — Self-Learning System
=========================================

5-mechanism feedback loop that improves predictions after every logged match.

Mechanisms:
  1. trade_logger          — SQLite store for every signal + outcome
  2. recalibrator          — Weekly variable weight updates (activates at 10 trades)
  3. drift_tracker         — Venue projection drift auto-correction (5/venue)
  4. ml_projection         — Gradient Boosting score model (activates at 100 trades)
  5. pattern_discovery     — 3-variable combo discovery (activates at 1000 trades)
  6. confidence_calibrator — Brier score + calibration curve + factor (always on)
  7. outcomes_bridge       — Syncs outcomes.json → trades.db in real time

Data pipeline:
  outcomes.json (manual log)
       ↓  outcomes_bridge.run_post_match_sync()   [on every insert_outcome()]
  trades.db    (learning store)
       ↓  recalibrator.recalibrate()              [weekly]
  variable_weights table
       ↓  recalibrator.get_variable_weight()      [on every signal generation]
  signal_generator.py                             [probability adjusted]
       ↓  confidence_calibrator.apply_calibration()
  final locked_prob                               [calibration-corrected]
"""
