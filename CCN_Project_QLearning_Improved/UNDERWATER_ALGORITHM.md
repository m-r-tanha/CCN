# Underwater-Specific Q-Learning Algorithm - Complete Implementation

## ✅ **Algorithm Updated!**

Changed from HSR (High-Speed Rail) to **Underwater Acoustic Network** specific algorithm.

---

## 🌊 **Underwater Network Challenges**

- ✅ Low bandwidth (~1-100 kbps typical)
- ✅ High latency (1500 m/s vs 300,000 km/s in air)
- ✅ Variable channel quality (multipath, Doppler, absorption)
- ✅ High bit error rates
- ✅ Limited transmission range

---

## 🎯 **Complete MDP Framework**

### **1. State Space (S)**

**Full State**: S = {d, SNR, BER, RSS, v, θ, ΔSNR, link_load, latency}

**Implemented** (practical subset):
```
S = {SNR, BER, distance, velocity, ΔSNR}

Where:
- SNR: Signal-to-Noise Ratio (signal - noise_floor)
- BER: Bit Error Rate (from packet loss)
- distance: Distance to AP (meters)
- velocity: AUV speed (m/s)
- ΔSNR: SNR variation rate (trend predictor)
```

**Discretization**:
- SNR: 5 levels (-10 to 30 dB)
- BER: 5 levels (0-100%)
- Distance: 5 levels (0-100 m)
- Velocity: 4 levels (0-10 m/s)
- ΔSNR: 3 levels (-5 to +5 dB/s)

**Total state space**: 5 × 5 × 5 × 4 × 3 = **1,500 states**

---

### **2. Action Space (A)**

```
A = {rov_ap1, rov_ap2}

Where:
- Selecting current AP = Stay
- Selecting different AP = Handover
```

---

### **3. Reward Function (R)** ⭐ **KEY INNOVATION**

**Formula**:
```
R_t = w₁·Throughput_t - w₂·BER_t - w₃·Delay_t - w₄·HO_cost_t

where:
  Throughput_t = log(1 + SNR_t)  ← Underwater acoustic capacity formula
```

**Component Breakdown**:

#### **w₁·Throughput** (weight = 0.4)
```python
SNR_linear = 10^(SNR_dB / 10)
Throughput = log(1 + SNR_linear)  # Shannon-Hartley for underwater
Normalized = Throughput / 5.0
Contribution = 0.4 × Normalized
```
**Range**: [0, 0.4]  
**Purpose**: Maximize data rate

#### **-w₂·BER** (weight = 0.2)
```python
BER = Packet_Loss / 100  # Use packet loss as BER proxy
Contribution = -0.2 × BER
```
**Range**: [-0.2, 0]  
**Purpose**: Minimize bit errors

#### **-w₃·Delay** (weight = 0.2)
```python
Delay = Latency / 1000  # Normalize ms to 0-1
Contribution = -0.2 × Delay
```
**Range**: [-0.2, 0]  
**Purpose**: Minimize communication delay

#### **-w₄·HO_cost** (weight = 0.2)
```python
HO_cost = 1 if handover else 0
Contribution = -0.2 × HO_cost
```
**Range**: [-0.2, 0]  
**Purpose**: Minimize handover frequency

**Total Reward Range**: [-0.6, 0.4]

---

### **4. Policy (π)** - ε-Greedy with Hysteresis

**Two-Stage Decision**:

#### **Stage 1: Calculate Q-values**
```python
Q(state, rov_ap1) = learned value
Q(state, rov_ap2) = learned value
```

#### **Stage 2: Apply Ping-Pong Prevention**

```python
# Check cooldown
if handover_within_last_2_steps:
    action = current_ap  # BLOCKED

# Check hysteresis
else if Q(other_ap) - Q(current_ap) > 0.5:
    action = other_ap  # APPROVED

else:
    action = current_ap  # PREVENTED (not enough benefit)
```

---

## 🔄 **Q-Learning Update Rule**

```
Q(s,a) ← Q(s,a) + α[r + γ·max Q(s',a') - Q(s,a)]

Parameters:
- α = 0.1 (learning rate)
- γ = 0.95 (discount factor)
- ε = 0.3 → 0.01 (exploration rate, decays)
```

---

## 📊 **Example Reward Calculation**

### **Scenario**: Good signal, no handover
```
Signal: -45 dBm
SNR: -45 - (-90) = 45 dB
SNR_linear: 10^4.5 = 31,623
Throughput: log(1 + 31,623) = 10.36
Throughput_normalized: 10.36 / 5 = 1.0 (capped)
Packet Loss: 2%
BER: 0.02
Latency: 50 ms
Delay: 0.05
HO: No (0)

Reward calculation:
  + 0.4 × 1.0     = +0.400 (Throughput)
  - 0.2 × 0.02    = -0.004 (BER)
  - 0.2 × 0.05    = -0.010 (Delay)
  - 0.2 × 0       = -0.000 (No HO)
  ========================
  Total Reward    = +0.386 ✅ EXCELLENT!
```

### **Scenario**: Poor signal, handover occurs
```
Signal: -75 dBm
SNR: 15 dB
SNR_linear: 31.6
Throughput: log(1 + 31.6) = 3.48
Throughput_normalized: 0.70
Packet Loss: 15%
BER: 0.15
Latency: 200 ms
Delay: 0.20
HO: Yes (1)

Reward calculation:
  + 0.4 × 0.70    = +0.280 (Throughput)
  - 0.2 × 0.15    = -0.030 (BER)
  - 0.2 × 0.20    = -0.040 (Delay)
  - 0.2 × 1       = -0.200 (HO penalty)
  ========================
  Total Reward    = +0.010 ✅ SLIGHTLY POSITIVE (marginal handover)
```

---

## 🆚 **Comparison with Previous Version**

| Feature | HSR Algorithm | Underwater Algorithm |
|---------|--------------|---------------------|
| **State Space** | Location + AP | **SNR + BER + Dist + Vel + ΔSNR** |
| **Reward Formula** | -HO + SINR + RSRP + ToS | **Tput - BER - Delay - HO** |
| **Throughput Calc** | Linear | **log(1 + SNR)** ← Acoustic |
| **BER Consideration** | No | **Yes** ← Critical underwater |
| **Delay Consideration** | Implicit | **Explicit** ← High latency |
| **Ping-Pong Prevention** | ToS + HO cost | **Hysteresis + Cooldown** |

---

## 🎯 **Why This is Better for Underwater**

### **1. Throughput = log(1 + SNR)**
- Based on Shannon-Hartley theorem
- Accurate for underwater acoustic channels
- Accounts for logarithmic relationship

### **2. Explicit BER Component**
- Underwater has high BER
- Critical to minimize errors
- Retransmissions waste limited bandwidth

### **3. Delay Component**
- Underwater has ~5x higher latency than RF
- Explicitly penalized in reward
- Important for real-time applications

### **4. Enhanced State Space**
- SNR: Direct signal quality
- BER: Error rate
- Distance: Proximity
- Velocity: Mobility
- ΔSNR: Trend prediction (getting better/worse)

---

## 🚀 **Running the Updated Algorithm**

```bash
cd ~/shared-folder/CCN_Project_QLearning_Improved

# Delete old model (uses old HSR algorithm)
rm qlearning_improved_model.pkl

# Run with new underwater algorithm
./Controllers.sh
sudo python3 Network_3AUV.py
```

---

## 📊 **Expected Output**

```
INITIALIZING IMPROVED Q-LEARNING HANDOVER AGENT
Reward Function: R = w₁·Throughput - w₂·BER - w₃·Delay - w₄·HO_cost
where Throughput = log(1 + SNR)
Weights: Throughput=0.4, BER=0.2, Delay=0.2, HO=0.2
State Space: {SNR, BER, distance, velocity, ΔSNR}

TIME STEP 3
  Processing auv1...
    State: (3, 0, 1, 1, 1)  ← (SNR, BER, dist, vel, ΔSNR)
    Q-values: rov_ap1=0.234, rov_ap2=0.189
    Reward: 0.325 (Tput:+0.360, BER:-0.006, Delay:-0.012, HO:0.000)
    SNR: 35.2 dB | Throughput: 45.2 Mbps
```

---

## 🔑 **Key Improvements**

✅ **Underwater-specific state** (SNR, BER, distance, velocity, ΔSNR)  
✅ **Acoustic capacity formula** (Throughput = log(1 + SNR))  
✅ **BER explicitly minimized** (critical for underwater)  
✅ **Delay explicitly minimized** (high underwater latency)  
✅ **Ping-pong prevention** (hysteresis + cooldown)  
✅ **ΔSNR trend prediction** (proactive decisions)  

---

## 🎊 **Summary**

✅ **Complete underwater algorithm implemented**  
✅ **State space: 5 dimensions, 1,500 states**  
✅ **Reward: 4 components, acoustically accurate**  
✅ **Ping-pong prevention included**  
✅ **Should eliminate t=7/t=8 oscillation**  
✅ **Optimized for underwater acoustic networks**  

**Ready to test! Should perform excellently in underwater scenarios! 🌊🚀**

