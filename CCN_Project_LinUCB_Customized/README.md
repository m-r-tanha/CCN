# Customized LinUCB for Underwater Communication

## Overview

This project implements a **step-by-step LinUCB algorithm** for underwater handover decisions, following a rigorous mathematical approach.

## Step-by-Step Implementation

### STEP 0 — Problem Setup
- **Goal**: Decide whether to STAY on current link or perform HANDOVER
- **Action space**: A = {0: Stay, 1: Handover}
- **Context dimension**: d = 10
- **One LinUCB model per action** (critical)

### STEP 1 — Build the 10D Context Vector x

Given real-time underwater link measurements:

1. **Signal strength (dBm)**: `x1 = clip((signal + 100) / 70, 0, 1)`
2. **Throughput (Mbps)**: `x2 = min(throughput / 100, 1)`
3. **Latency (ms)**: `x3 = max(1 - latency / 500, 0)`
4. **Packet loss (%)**: `x4 = max(1 - packet_loss / 100, 0)`
5. **Distance to current AP (km)**: `x5 = max(1 - dist_current / 100, 0)`
6. **Distance to alternative AP (km)**: `x6 = max(1 - dist_alternative / 100, 0)`
7. **Jitter (ms)**: `x7 = max(1 - jitter / 50, 0)`
8. **Link quality (0–70)**: `x8 = clip(link_quality / 70, 0, 1)`
9. **Bias term**: `x9 = 1.0`
10. **Interaction feature**: `x10 = x1 * x2`

Final context vector: `x ∈ ℝ¹⁰`, all entries in [0, 1]

### STEP 2 — Initialize LinUCB Models (Per Action)

For each action a ∈ {0,1}:
- `A_a = λ I_d` (10×10 matrix, λ = 1.0)
- `b_a = 0_d` (10×1 vector)

### STEP 3 — Parameter Estimation

For each action a: `θ̂_a = A_a⁻¹ b_a`

This is ridge regression (online).

### STEP 4 — Decision Rule (UCB)

For current context x, compute for each action:

```
UCB_a(x) = θ̂_aᵀ x + α √(xᵀ A_a⁻¹ x)
```

Decision: `a* = argmax_a UCB_a(x)`

- If a* = 0 → Stay
- If a* = 1 → Handover

### STEP 5 — Execute Action

- Apply chosen action in the underwater system
- Observe post-decision metrics
- Measure actual outcome

### STEP 6 — Compute Reward

Design reward to be approximately linear:

```
reward = + w1 * throughput
        - w2 * latency
        - w3 * packet_loss
        - w4 * handover_cost (if action = handover)
```

**Reward Components:**
- Signal Strength: weight 2.0
- Throughput: weight 3.0 (highest)
- Latency: weight 2.0
- Packet Loss: weight 2.0
- Jitter: weight 1.0
- Distance: weight 2.5
- Handover Cost: -0.2 (if handover)

**Maximum Reward**: 12.5

### STEP 7 — Update LinUCB Model

Only update the model of the chosen action a*:

```
A_a* ← A_a* + x xᵀ
b_a* ← b_a* + reward · x
```

Do NOT update the other action.

### STEP 8 — Repeat Online

Repeat Steps 1–7 at every decision epoch.

## Key Design Rules

- ✅ One LinUCB model per action (Stay / Handover)
- ✅ Context must remain fixed-dimension (10D)
- ✅ Features must be normalized
- ✅ Reward must be close to linear in context
- ✅ Interaction term allowed, but keep model linear
- ✅ Avoid oscillatory handovers via reward penalty

## Configuration

Parameters in `Data/config.json`:

```json
"linucb_customized": {
  "alpha": 1.0,
  "lambda_reg": 1.0,
  "context_dim": 10
}
```

## Usage

### Quick Start

1. **Start SDN controllers** (in a separate terminal):
   ```bash
   cd CCN_Project_LinUCB_Customized
   ./Controllers.sh
   ```
   
   Or from project root:
   ```bash
   cd /home/mohammad/SharedF/CCN_Project_LinUCB_Customized
   ./Controllers.sh
   ```

2. **Run simulation** (from project root):
   ```bash
   cd /home/mohammad/SharedF
   sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 1auv
   ```

### Available Modes

- **1auv mode** (single AUV):
  ```bash
  sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 1auv
  ```

- **3auv mode** (three AUVs):
  ```bash
  sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 3auv
  ```

- **full mode** (all 10 AUVs):
  ```bash
  sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode full
  ```

### Complete Example

```bash
# Terminal 1: Start controllers
cd /home/mohammad/SharedF/CCN_Project_LinUCB_Customized
./Controllers.sh

# Terminal 2: Run simulation
cd /home/mohammad/SharedF
sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 1auv
```

### Alternative: Run Network.py directly

If you prefer to run Network.py directly (after starting controllers):

```bash
cd /home/mohammad/SharedF/CCN_Project_LinUCB_Customized
sudo python3 Network.py --mode 1auv
```

## Files

- `linucb_customized.py`: Core LinUCB implementation following step-by-step approach
- `Network.py`: Network simulation integration
- `Controllers.sh`: SDN controller startup script
- `README.md`: This file

## Advantages

✓ Sample-efficient  
✓ Robust to noisy channels  
✓ No state discretization  
✓ Low computational complexity  
✓ Online learning

## Failure Mode to Watch

If reward is highly nonlinear → LinUCB converges fast but wrong.  
Validate by plotting: predicted reward vs actual reward.


## Overview

This project implements a **step-by-step LinUCB algorithm** for underwater handover decisions, following a rigorous mathematical approach.

## Step-by-Step Implementation

### STEP 0 — Problem Setup
- **Goal**: Decide whether to STAY on current link or perform HANDOVER
- **Action space**: A = {0: Stay, 1: Handover}
- **Context dimension**: d = 10
- **One LinUCB model per action** (critical)

### STEP 1 — Build the 10D Context Vector x

Given real-time underwater link measurements:

1. **Signal strength (dBm)**: `x1 = clip((signal + 100) / 70, 0, 1)`
2. **Throughput (Mbps)**: `x2 = min(throughput / 100, 1)`
3. **Latency (ms)**: `x3 = max(1 - latency / 500, 0)`
4. **Packet loss (%)**: `x4 = max(1 - packet_loss / 100, 0)`
5. **Distance to current AP (km)**: `x5 = max(1 - dist_current / 100, 0)`
6. **Distance to alternative AP (km)**: `x6 = max(1 - dist_alternative / 100, 0)`
7. **Jitter (ms)**: `x7 = max(1 - jitter / 50, 0)`
8. **Link quality (0–70)**: `x8 = clip(link_quality / 70, 0, 1)`
9. **Bias term**: `x9 = 1.0`
10. **Interaction feature**: `x10 = x1 * x2`

Final context vector: `x ∈ ℝ¹⁰`, all entries in [0, 1]

### STEP 2 — Initialize LinUCB Models (Per Action)

For each action a ∈ {0,1}:
- `A_a = λ I_d` (10×10 matrix, λ = 1.0)
- `b_a = 0_d` (10×1 vector)

### STEP 3 — Parameter Estimation

For each action a: `θ̂_a = A_a⁻¹ b_a`

This is ridge regression (online).

### STEP 4 — Decision Rule (UCB)

For current context x, compute for each action:

```
UCB_a(x) = θ̂_aᵀ x + α √(xᵀ A_a⁻¹ x)
```

Decision: `a* = argmax_a UCB_a(x)`

- If a* = 0 → Stay
- If a* = 1 → Handover

### STEP 5 — Execute Action

- Apply chosen action in the underwater system
- Observe post-decision metrics
- Measure actual outcome

### STEP 6 — Compute Reward

Design reward to be approximately linear:

```
reward = + w1 * throughput
        - w2 * latency
        - w3 * packet_loss
        - w4 * handover_cost (if action = handover)
```

**Reward Components:**
- Signal Strength: weight 2.0
- Throughput: weight 3.0 (highest)
- Latency: weight 2.0
- Packet Loss: weight 2.0
- Jitter: weight 1.0
- Distance: weight 2.5
- Handover Cost: -0.2 (if handover)

**Maximum Reward**: 12.5

### STEP 7 — Update LinUCB Model

Only update the model of the chosen action a*:

```
A_a* ← A_a* + x xᵀ
b_a* ← b_a* + reward · x
```

Do NOT update the other action.

### STEP 8 — Repeat Online

Repeat Steps 1–7 at every decision epoch.

## Key Design Rules

- ✅ One LinUCB model per action (Stay / Handover)
- ✅ Context must remain fixed-dimension (10D)
- ✅ Features must be normalized
- ✅ Reward must be close to linear in context
- ✅ Interaction term allowed, but keep model linear
- ✅ Avoid oscillatory handovers via reward penalty

## Configuration

Parameters in `Data/config.json`:

```json
"linucb_customized": {
  "alpha": 1.0,
  "lambda_reg": 1.0,
  "context_dim": 10
}
```

## Usage

### Quick Start

1. **Start SDN controllers** (in a separate terminal):
   ```bash
   cd CCN_Project_LinUCB_Customized
   ./Controllers.sh
   ```
   
   Or from project root:
   ```bash
   cd /home/mohammad/SharedF/CCN_Project_LinUCB_Customized
   ./Controllers.sh
   ```

2. **Run simulation** (from project root):
   ```bash
   cd /home/mohammad/SharedF
   sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 1auv
   ```

### Available Modes

- **1auv mode** (single AUV):
  ```bash
  sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 1auv
  ```

- **3auv mode** (three AUVs):
  ```bash
  sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 3auv
  ```

- **full mode** (all 10 AUVs):
  ```bash
  sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode full
  ```

### Complete Example

```bash
# Terminal 1: Start controllers
cd /home/mohammad/SharedF/CCN_Project_LinUCB_Customized
./Controllers.sh

# Terminal 2: Run simulation
cd /home/mohammad/SharedF
sudo python3 Network_all.py --project CCN_Project_LinUCB_Customized --mode 1auv
```

### Alternative: Run Network.py directly

If you prefer to run Network.py directly (after starting controllers):

```bash
cd /home/mohammad/SharedF/CCN_Project_LinUCB_Customized
sudo python3 Network.py --mode 1auv
```

## Files

- `linucb_customized.py`: Core LinUCB implementation following step-by-step approach
- `Network.py`: Network simulation integration
- `Controllers.sh`: SDN controller startup script
- `README.md`: This file

## Advantages

✓ Sample-efficient  
✓ Robust to noisy channels  
✓ No state discretization  
✓ Low computational complexity  
✓ Online learning

## Failure Mode to Watch

If reward is highly nonlinear → LinUCB converges fast but wrong.  
Validate by plotting: predicted reward vs actual reward.
