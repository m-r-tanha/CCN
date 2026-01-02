# Fuzzy Logic Based Handover for SDN Underwater AUV Networks

## Overview

This project implements a **Fuzzy Logic (FL) based handover decision system** for Autonomous Underwater Vehicles (AUVs) in a Software-Defined Networking (SDN) architecture. The system uses **Mamdani Fuzzy Inference** to handle uncertainty and make intelligent handover decisions based on multiple time-varying network parameters.

## Key Features

### 🎯 Fuzzy Logic Controller
- **Mamdani Fuzzy Inference System (FIS)**
- **5 Input Variables**: Signal strength, throughput, latency, packet loss, residual energy
- **1 Output Variable**: Fitness score [0-100]
- **27 Fuzzy Rules**: Expert knowledge encoded as IF-THEN rules
- **Triangular & Trapezoidal Membership Functions**

### 📊 Multi-Criteria Decision Making
- Handles uncertainty in underwater acoustic networks
- Considers multiple dynamic constraints simultaneously
- Adaptive to time-varying environment
- No training required (rule-based system)

### 🔄 Intelligent Handover Strategy
- Fitness-based AP selection
- Hysteresis threshold to prevent ping-pong effect
- Energy-aware decisions
- Optimal relay node selection

## Architecture

The FL-SDUAN (Fuzzy Logic-Based Software-Defined Underwater Acoustic Network) architecture consists of three layers:

```
┌─────────────────────────────────────────────────────┐
│       MAIN CONTROL LAYER (Surface Buoy)            │
│              USV-MC (Port 6653)                     │
│    - Fuzzy Inference Engine                        │
│    - Centralized Path Weight Calculation            │
│    - Global Network View                            │
└──────────────────┬──────────────────────────────────┘
                   │
        ┌──────────┴──────────┐
        │                     │
┌───────┴────────┐   ┌────────┴───────┐
│ LOCAL CONTROL  │   │ LOCAL CONTROL  │
│    ROV-LC1     │   │    ROV-LC2     │
│  (Port 6654)   │   │  (Port 6655)   │
└───────┬────────┘   └────────┬───────┘
        │                     │
   ┌────┴────┐           ┌────┴────┐
   │ ROV_AP1 │           │ ROV_AP2 │
   │ (rov1)  │           │ (rov2)  │
   └────┬────┘           └────┬────┘
        │                     │
   ┌────┴─────────────────────┴────┐
   │     DATA LAYER                │
   │  AUVs (auv1 - auv10)          │
   │  - Cluster Heads (CHs)        │
   │  - Data Nodes (DNs)           │
   └───────────────────────────────┘
```

## Fuzzy Logic Implementation

### Input Variables & Membership Functions

#### 1. Signal Strength (-100 to -30 dBm)
- **Very_Poor**: [-100, -85, -75]
- **Poor**: [-85, -70, -60]
- **Fair**: [-65, -55, -45]
- **Good**: [-50, -42, -35]
- **Excellent**: [-40, -32, -30]

#### 2. Throughput (0 to 100 Mbps)
- **Very_Low**: [0, 10, 20]
- **Low**: [15, 25, 35]
- **Medium**: [30, 45, 60]
- **High**: [55, 70, 85]
- **Very_High**: [80, 90, 100]

#### 3. Latency (0 to 500 ms)
- **Very_Low**: [0, 20, 50]
- **Low**: [30, 75, 120]
- **Medium**: [100, 175, 250]
- **High**: [225, 325, 425]
- **Very_High**: [400, 450, 500]

#### 4. Packet Loss (0 to 100%)
- **Very_Low**: [0, 2, 5]
- **Low**: [3, 10, 20]
- **Medium**: [15, 35, 55]
- **High**: [50, 70, 90]
- **Very_High**: [85, 95, 100]

#### 5. Residual Energy (0 to 100%)
- **Very_Low**: [0, 10, 20]
- **Low**: [15, 30, 45]
- **Medium**: [40, 55, 70]
- **High**: [65, 80, 90]
- **Very_High**: [85, 92, 100]

### Output Variable

#### Fitness Score (0 to 100)
- **Very_Unfit**: [0, 15, 25]
- **Unfit**: [20, 35, 50]
- **Moderate**: [45, 55, 65]
- **Fit**: [60, 75, 85]
- **Very_Fit**: [80, 90, 100]

### Fuzzy Rules (Examples)

```
Rule 1: IF Signal IS Excellent AND Throughput IS Very_High 
        AND Latency IS Very_Low AND Packet_Loss IS Very_Low 
        AND Energy IS Very_High 
        THEN Fitness IS Very_Fit

Rule 2: IF Signal IS Good AND Throughput IS High 
        AND Latency IS Low AND Packet_Loss IS Low 
        AND Energy IS High 
        THEN Fitness IS Fit

Rule 3: IF Signal IS Fair AND Throughput IS Medium 
        AND Latency IS Medium AND Packet_Loss IS Medium 
        AND Energy IS Medium 
        THEN Fitness IS Moderate

Rule 4: IF Signal IS Poor AND Throughput IS Low 
        AND Latency IS High AND Packet_Loss IS High 
        AND Energy IS Low 
        THEN Fitness IS Unfit

Rule 5: IF Signal IS Very_Poor AND Throughput IS Very_Low 
        AND Latency IS Very_High AND Packet_Loss IS Very_High 
        AND Energy IS Very_Low 
        THEN Fitness IS Very_Unfit

... (27 total rules)
```

### Fuzzy Inference Process

```
┌──────────────┐
│ Crisp Inputs │
│ - RSSI: -52  │
│ - Tput: 45   │
│ - Lat: 30    │
│ - Loss: 5    │
│ - Energy: 85 │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ Fuzzification│ → Convert to linguistic variables
│              │   RSSI → "Fair" (0.7), "Good" (0.3)
│              │   Tput → "Medium" (1.0)
│              │   ...
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ Rule         │ → Apply IF-THEN rules
│ Evaluation   │   Calculate firing strength
│              │   Aggregate outputs
└──────┬───────┘
       │
       ▼
┌──────────────┐
│Defuzzification│ → Center of Gravity (CoG)
│              │   Fuzzy → Crisp
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ Fitness: 72.5│ → Decision: Handover or Stay
└──────────────┘
```

### Handover Decision Logic

```python
# Compare fitness scores
fitness_current = fuzzy_inference(current_AP_metrics)
fitness_alternative = fuzzy_inference(alternative_AP_metrics)

# Apply hysteresis (10 points threshold)
if fitness_alternative > (fitness_current + 10):
    decision = HANDOVER to alternative_AP
else:
    decision = STAY with current_AP
```

## Installation & Setup

### Prerequisites

```bash
# Install Python dependencies
pip3 install numpy matplotlib pandas seaborn

# Install Ryu SDN Controller
sudo pip3 install ryu

# Mininet-WiFi should already be installed
```

### Load WiFi Module

```bash
sudo modprobe mac80211_hwsim radios=0
```

## Running the Simulation

### Step 1: Start SDN Controllers

```bash
cd CCN_Project_Fuzzy
./Controllers.sh
```

### Step 2: Run Fuzzy Network Simulation

```bash
sudo python3 Network.py
```

### Expected Output

```
INITIALIZING FUZZY LOGIC HANDOVER CONTROLLER
============================================================
✓ Starting with new fuzzy controller

STARTING FUZZY LOGIC BASED HANDOVER SIMULATION
============================================================

TIME STEP 1
============================================================

  Processing auv1...
    AP: rov_ap1 | Decision: Stay
    Fitness (Current): 73.25 | Fitness (Alternative): 65.10
    Signal: -48 dBm | Throughput: 45.2 Mbps

  Processing auv2...
    🔄 FUZZY HANDOVER: auv2 switching from rov_ap1 to rov_ap2
    ✓ Handover complete: Connected to rov2
    AP: rov_ap2 | Decision: Handover
    Fitness (Current): 55.80 | Fitness (Alternative): 70.15
    Signal: -62 dBm | Throughput: 38.5 Mbps

...

FUZZY LOGIC HANDOVER CONTROLLER STATISTICS
============================================================
Total Decisions Made: 80
Total Handovers: 15
Handover Rate: 18.8%
Avg Fitness (Current AP): 68.45
Avg Fitness (Alternative AP): 64.23
Avg Fitness Gain from Handover: 12.34
============================================================
```

## Output Files

### Metrics & State
- **Metrics_Fuzzy.json**: Complete network metrics with fuzzy decisions
- **fuzzy_model.pkl**: Controller state (energy levels, decision history)

### Visualizations
- **network_3d_fuzzy_t[1-8].png**: 3D network topology at each time step
  - Handover events highlighted in green with asterisk (*)

### Logs
- **auv[1-10]_metrics.log**: Individual AUV performance logs

## Key Advantages of Fuzzy Logic

### 1. Handles Uncertainty
- Underwater acoustic channels are highly variable
- Signal strength, link quality fluctuate continuously
- Fuzzy logic naturally handles imprecise information

### 2. Expert Knowledge Integration
- Rules encode domain expertise
- No need for training data
- Interpretable decisions

### 3. Multi-Criteria Optimization
- Simultaneously considers 5 different metrics
- Trade-off between conflicting objectives
- Balanced decision making

### 4. Computational Efficiency
- Rule-based inference is fast
- Suitable for real-time decisions
- Low computational overhead

### 5. Robustness
- Performs well in dense and sparse networks
- Adapts to dynamic conditions
- No overfitting issues

## Comparison with Other Approaches

| Feature | Distance-Based | Q-Learning | Fuzzy Logic |
|---------|---------------|------------|-------------|
| **Decision Criteria** | Distance only | Learned policy | Expert rules |
| **Training Required** | No | Yes | No |
| **Adaptability** | Low | High | Medium-High |
| **Interpretability** | High | Low | High |
| **Uncertainty Handling** | Poor | Medium | Excellent |
| **Computational Cost** | Very Low | Medium | Low |
| **Multi-Criteria** | No | Yes | Yes |
| **Real-time** | Excellent | Good | Excellent |

## Performance Metrics

The system tracks:
- **Fitness Scores**: Quantitative measure of AP quality
- **Handover Rate**: Percentage of decisions resulting in handover
- **Fitness Gain**: Improvement achieved by handover
- **Energy Levels**: Residual energy of each node
- **Network QoS**: Throughput, latency, packet loss, signal strength

## Troubleshooting

### Module Not Found
```bash
pip3 install numpy matplotlib
```

### Controllers Not Starting
```bash
sudo pkill -f ryu-manager
./Controllers.sh
```

### WiFi Module Error
```bash
sudo modprobe mac80211_hwsim radios=0
lsmod | grep mac80211_hwsim
```

## Advanced Usage

### Modify Membership Functions

Edit `fuzzy_handover.py`:

```python
# Change signal strength membership functions
self.signal_mf = {
    'Very_Poor': ('trap', [-100, -100, -90, -80]),  # Wider range
    'Poor': ('tri', [-85, -65, -50]),
    # ...
}
```

### Add New Fuzzy Rules

```python
self.fuzzy_rules = [
    # Add your custom rule
    (['Excellent', 'High', 'Low', 'Very_Low', 'Medium'], 'Fit'),
    # ...
]
```

### Adjust Hysteresis Threshold

In `fuzzy_handover.py`, modify:

```python
HYSTERESIS_THRESHOLD = 15.0  # Higher = fewer handovers
```

## Research Applications

This implementation is suitable for:
- **Performance Studies**: Compare fuzzy vs other algorithms
- **Education**: Demonstrate FL in networking
- **Research**: Foundation for hybrid FL systems
- **Simulation**: Test underwater network scenarios

## References

1. Zadeh, L.A. (1965). "Fuzzy sets". Information and Control.
2. Mamdani, E.H. (1974). "Application of fuzzy algorithms for control of simple dynamic plant".
3. Lin, C. et al. (2020). "An SDN Architecture for AUV-Based Underwater Wireless Networks". IEEE Wireless Communications.
4. Mohammadi, R. et al. (2021). "An SDN-based framework for QoS routing in internet of underwater things". Springer Nature.

## Future Enhancements

- [ ] Adaptive Neuro-Fuzzy Inference System (ANFIS)
- [ ] Type-2 Fuzzy Logic for higher uncertainty
- [ ] Fuzzy-Q-Learning hybrid
- [ ] Real-time rule optimization
- [ ] Multi-objective fuzzy optimization

## License

Part of the CCN (Computer Communication Networks) research project.

---

**Fuzzy Logic: Intelligent decisions under uncertainty! 🌊**

