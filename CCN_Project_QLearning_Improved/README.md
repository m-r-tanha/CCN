# Improved Q-Learning Handover for SDN Underwater AUV Networks

## Overview

**Improved Q-Learning** handover system based on High-Speed Rail (HSR) 5G algorithms, adapted for underwater SDN AUV networks. Uses advanced reward function with **4 weighted components** to optimize handover decisions.

## Key Improvements Over Basic Q-Learning

### 🎯 **Enhanced Reward Function**

**Basic Q-Learning** (original):
```
R = signal + throughput - latency - packet_loss
```

**Improved Q-Learning** (this implementation):
```
R = -ω₁×HOcost + ω₂×SINR + ω₃×RSRP + ω₄×ToS

Where:
- ω₁ = 0.2 (HO Cost weight)
- ω₂ = 0.3 (SINR weight)
- ω₃ = 0.3 (RSRP weight)
- ω₄ = 0.2 (Time of Stay weight)
- Σω = 1.0 (normalized)
```

### 📊 **MDP Framework**

Modeled as Markov Decision Process (MDP) with 4-tuples: ⟨S, A, R, π⟩

#### **1. State (S)**
- **Location Zone**: Discretized 3D position (5×5×3 grid = 75 zones)
- **Current AP**: Currently serving access point
- **State**: (location_zone, current_ap)

**Example State**:
```
AUV at position (25, 30, 4) connected to rov_ap1
→ State = ((1, 2, 0), 'rov_ap1')
```

#### **2. Action (A)**
- **Action Space**: {rov_ap1, rov_ap2}
- **Meaning**: Select which AP to connect to
- **Stay**: Select current AP
- **Handover**: Select different AP

#### **3. Reward (R)**
Multi-objective reward with 4 components:

**Component 1: HO Cost** (ω₁ = 0.2)
- **Purpose**: Penalize handover execution
- **Value**: 0 (no HO) or 1 (HO occurred)
- **Impact**: Reduces unnecessary handovers

**Component 2: SINR** (ω₂ = 0.3)
- **Purpose**: Signal quality considering interference
- **Calculation**: Signal / (Interference + Noise)
- **Range**: 0-1 (normalized)

**Component 3: RSRP** (ω₃ = 0.3)
- **Purpose**: Reference signal strength
- **Source**: Signal_Level from metrics
- **Range**: 0-1 (normalized from -100 to -30 dBm)

**Component 4: ToS (Time of Stay)** (ω₄ = 0.2)
- **Purpose**: Avoid handover if staying time is short
- **Calculation**: Based on velocity, distance to AP boundary
- **Impact**: Prevents ping-pong effect

#### **4. Policy (π)**
- **ε-greedy algorithm**
- **Exploration**: Random action with probability ε
- **Exploitation**: Best Q-value action with probability (1-ε)
- **Adaptive**: ε decays over time (0.3 → 0.01)

### 🔄 **Q-Learning Update Rule**

```
Q(s,a) ← Q(s,a) + α[r + γ·max Q(s',a') - Q(s,a)]
        
Where:
- α = 0.1 (learning rate)
- r = calculated reward
- γ = 0.95 (discount factor)
- Q(s,a) = value of taking action a in state s
```

## Comparison with Basic Q-Learning

| Feature | Basic Q-Learning | Improved Q-Learning |
|---------|-----------------|---------------------|
| **State Space** | Simple discretization | Location zones + AP |
| **Reward Components** | 4 separate | 4 weighted unified |
| **HO Cost** | Implicit penalty | **Explicit -ω₁** |
| **Signal Quality** | Single metric | **SINR + RSRP** |
| **ToS Consideration** | No | **Yes (ω₄×ToS)** |
| **Reward Weighting** | Fixed ratios | **Tunable weights** |
| **Ping-Pong Prevention** | Basic | **ToS + HO cost** |

## Expected Performance

### **Advantages**:
- ✅ **Fewer unnecessary handovers** (HO cost penalty)
- ✅ **Better signal quality** (SINR + RSRP consideration)
- ✅ **Smarter timing** (ToS prevents short-stay handovers)
- ✅ **Reduced ping-pong** (ToS + HO cost)
- ✅ **Multi-objective optimization** (balanced weights)

### **Expected Metrics vs Basic Q-Learning**:
- Throughput: +5-10% (smarter handover timing)
- Latency: -10-15% (fewer unnecessary handovers)
- Handover Rate: -20-30% (ToS prevents short handovers)
- Handover Quality: +30-40% (each handover more beneficial)

## Running

### **Fast Mode** (3 AUVs - Recommended for testing):
```bash
cd CCN_Project_QLearning_Improved
./Controllers.sh
sudo python3 Network_3AUV.py
```

**Time**: ~3 minutes  
**Output**: `Metrics_QLearning_Improved_3AUV.json`

## Reward Function Details

### **Formula**:
```
R = -ω₁×HOcost + ω₂×SINR + ω₃×RSRP + ω₄×ToS

R = -0.2×HOcost + 0.3×SINR + 0.3×RSRP + 0.2×ToS
```

### **Component Ranges**:
- **HOcost**: {0, 1} → Contribution: -0.2 (if HO) or 0 (if stay)
- **SINR**: [0, 1] → Contribution: [0, 0.3]
- **RSRP**: [0, 1] → Contribution: [0, 0.3]
- **ToS**: [0, 1] → Contribution: [0, 0.2]

### **Total Reward Range**: [-0.2, 0.8]

### **Interpretation**:
- **R > 0.5**: Excellent (strong signal, long ToS, no HO or beneficial HO)
- **R > 0.3**: Good (decent signal, reasonable ToS)
- **R > 0**: Acceptable (positive overall)
- **R < 0**: Poor (likely just performed unnecessary HO)

## Tuning Weights

Edit `Network_3AUV.py` to adjust reward priorities:

```python
q_agent = ImprovedQLearningHandover(
    # Focus more on avoiding handovers
    w_ho_cost=0.3,  # Increase HO penalty
    w_sinr=0.25,
    w_rsrp=0.25,
    w_tos=0.2
)

# Or focus more on signal quality
q_agent = ImprovedQLearningHandover(
    w_ho_cost=0.15,  # Reduce HO penalty
    w_sinr=0.35,     # Increase SINR importance
    w_rsrp=0.35,     # Increase RSRP importance
    w_tos=0.15
)
```

## Output Files

- `Metrics_QLearning_Improved_3AUV.json` - Complete metrics with reward details
- `qlearning_improved_model.pkl` - Trained model
- `network_3d_qlearning_improved_t*.png` - Topology visualizations

## Expected Behavior

### **Handover Decision Example**:

**Scenario**: AUV moving near AP boundary

**Basic Q-Learning**:
```
High SINR from other AP → Handover
(May handover even if staying time would be short)
```

**Improved Q-Learning**:
```
High SINR: +0.27
High RSRP: +0.28
Low ToS (moving fast through area): +0.05
HO Cost: -0.20
Total Reward: +0.40

Decision: DON'T handover (ToS too low, not worth HO cost)
```

## Key Innovation

The **Time of Stay (ToS)** component prevents handovers to cells where the AUV won't stay long:

```python
if (ToS is short) AND (HO cost is high):
    Reward is low → Don't handover
    (Even if signal is good, not worth switching for short time)

if (ToS is long) AND (Signal is good):
    Reward is high → Handover
    (Worth the HO cost for long-term benefit)
```

## Algorithm Flow

```
For each time step:
    For each AUV:
        1. Get state (location_zone, current_ap)
        2. Choose action using ε-greedy
        3. Execute action (handover if needed)
        4. Calculate reward:
           - HOcost (did we handover?)
           - SINR (signal quality with interference)
           - RSRP (signal strength)
           - ToS (how long will we stay?)
        5. Update Q-table
        6. Decay ε
```

## Advantages for Underwater Networks

✅ **HO Cost** - Acknowledges that underwater handovers are expensive  
✅ **SINR** - Important due to high underwater acoustic interference  
✅ **RSRP** - Acoustic signal strength is critical  
✅ **ToS** - AUV missions have specific durations in areas  

## Reference

Adapted from: "Improved handover decision algorithm based on Q-learning for high-speed railway wireless communication systems"

Modified for underwater acoustic networks with considerations for:
- Acoustic propagation
- Limited bandwidth
- High latency
- Movement patterns of AUVs

---

**Ready to test the most advanced Q-Learning handover algorithm! 🚀**

