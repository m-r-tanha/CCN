# LinUCB Contextual Bandit for SDN Underwater AUV Networks

## Overview

LinUCB (Linear Upper Confidence Bound) Contextual Bandit handover system for underwater SDN networks. Unlike simple bandits, LinUCB uses **context** (network state) to make decisions and provides **theoretical regret bounds**.

## Key Features

- ✅ **Contextual Decision Making** - Uses 10-dimensional context
- ✅ **No Training Phase** - Learns online during operation
- ✅ **Theoretical Guarantees** - Provable regret bounds
- ✅ **Fast Decisions** - O(d²) complexity
- ✅ **Adaptive** - Continuously improves
- ✅ **Ping-Pong Prevention** - Hysteresis + cooldown mechanisms

## How It Works

```
1. Observe Context (10 features):
   - Signal strength, throughput, latency, packet loss
   - Distance to both APs, jitter, link quality
   - Bias term, interaction term

2. Compute UCB for each action:
   UCB(a) = θᵃᵀx + α√(xᵀAₐ⁻¹x)
   where θᵃ = Aₐ⁻¹bₐ

3. Apply Ping-Pong Prevention:
   - Check hysteresis: UCB(handover) - UCB(stay) > margin
   - Check cooldown: time_since_last_handover ≥ cooldown
   
4. Choose action:
   - If UCB difference > margin AND not in cooldown → Handover
   - Otherwise → Stay

5. Observe reward

6. Update model:
   Aₐ ← Aₐ + xxᵀ
   bₐ ← bₐ + rx
```

## Ping-Pong Prevention

Two mechanisms prevent unnecessary back-and-forth switching:

### 1. **Hysteresis Margin** (default: 2.0)
- Handover must be **significantly better** than staying
- `UCB(handover) - UCB(stay) > 2.0` required
- Prevents switching on small fluctuations

### 2. **Handover Cooldown** (default: 2 time steps)
- After handover, must wait 2 time steps before next handover
- Prevents rapid oscillation
- Allows network to stabilize after handover

### Tuning Parameters

Edit `Network.py` to adjust:
```python
linucb_controller = LinUCBHandover(
    alpha=1.0,
    hysteresis_margin=3.0,  # Increase for fewer handovers
    handover_cooldown=3      # Increase for more stability
)
```

## Running

```bash
cd CCN_Project_LinUCB
./Controllers.sh
sudo python3 Network.py
```

## Output

- `Metrics_LinUCB.json` - Complete metrics
- `linucb_model.pkl` - Model state
- `network_3d_linucb_t*.png` - Topology plots

## Expected Performance

- Throughput: +25-35% vs Distance-Based
- Latency: -20-30% vs Distance-Based
- Handover Rate: ~18-22% (balanced)

