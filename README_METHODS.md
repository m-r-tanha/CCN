# Handover Methods Explained - Complete Guide

## 📚 Overview

This document provides a comprehensive explanation of all handover methods/algorithms implemented in the SDN Underwater AUV Network project. Each method uses a different approach to make handover decisions, with varying complexity, performance characteristics, and use cases.

---

## 🎯 Table of Contents

1. [Distance-Based Handover](#1-distance-based-handover)
2. [Fuzzy Logic Handover](#2-fuzzy-logic-handover)
3. [LinUCB Contextual Bandit Handover](#3-linucb-contextual-bandit-handover)
4. [Improved Q-Learning Handover](#4-improved-q-learning-handover)
5. [Method Comparison](#method-comparison)
6. [When to Use Each Method](#when-to-use-each-method)

---

## 1. Distance-Based Handover

**Project Location:** `CCN_Project/`  
**Algorithm Type:** Rule-Based / Deterministic  
**Complexity:** Low  
**Training Required:** No

### How It Works

The Distance-Based method is the simplest and most straightforward approach. It makes handover decisions based solely on the Euclidean distance between the AUV and the available access points (ROVs).

#### Algorithm Flow:

```
1. Get current AUV position (x, y, z)
2. Get ROV positions (rov_ap1, rov_ap2)
3. Calculate distance to each ROV:
   distance_to_rov1 = |rov1_x - auv_x|
   distance_to_rov2 = |rov2_x - auv_x|
4. Choose the ROV with minimum distance
5. If chosen ROV ≠ current ROV → Perform handover
```

#### Decision Criterion:

```python
if abs(distance_to_rov2) < abs(distance_to_rov1):
    selected_ap = 'rov_ap2'
else:
    selected_ap = 'rov_ap1'
```

### Key Features

- ✅ **Simple Implementation**: Easy to understand and debug
- ✅ **Fast Execution**: O(1) complexity - instant decisions
- ✅ **No Training**: Works immediately without learning phase
- ✅ **Predictable**: Deterministic behavior, easy to verify
- ✅ **Low Resource Usage**: Minimal computational overhead

### Advantages

- **Simplicity**: Easiest to implement and maintain
- **Speed**: Fastest decision-making (no computation needed)
- **Reliability**: No learning curve or convergence issues
- **Baseline**: Good reference point for comparing other methods

### Disadvantages

- ❌ **Single Criterion**: Only considers distance, ignores other factors
- ❌ **Not Adaptive**: Cannot learn from experience
- ❌ **No Multi-Objective**: Doesn't optimize throughput, latency, etc.
- ❌ **Oversimplified**: Real networks have many factors affecting performance

### Use Cases

- **Baseline Comparison**: Use as reference to evaluate other methods
- **Simple Scenarios**: When distance is the primary concern
- **Testing**: Quick validation of network setup
- **Educational**: Teaching basic handover concepts

### Technical Details

**Decision Time:** < 1ms  
**Memory Usage:** Minimal  
**State Space:** None (stateless)  
**Parameters:** None

---

## 2. Fuzzy Logic Handover

**Project Location:** `CCN_Project_Fuzzy/`  
**Algorithm Type:** Expert System / Rule-Based  
**Complexity:** Medium  
**Training Required:** No (but rules can be tuned)

### How It Works

Fuzzy Logic uses linguistic variables and IF-THEN rules to handle uncertainty and make decisions based on multiple network metrics. It's inspired by human reasoning and expert knowledge.

#### Algorithm Flow:

```
1. Fuzzification: Convert crisp inputs to fuzzy sets
   - Input: Signal strength, throughput, latency, packet loss, distance
   - Output: Linguistic terms (Low, Medium, High)

2. Rule Evaluation: Apply fuzzy IF-THEN rules
   - Example: IF signal IS Low AND distance IS Far THEN handover IS Recommended
   - 27 rules total (3^5 combinations)

3. Aggregation: Combine rule outputs
   - Use Mamdani inference method

4. Defuzzification: Convert fuzzy output to crisp decision
   - Use Center of Gravity (CoG) method
   - Output: Fitness score for each AP

5. Decision: Compare fitness scores
   - If fitness(alternative) > fitness(current) + hysteresis → Handover
```

#### Fuzzy Variables:

**Input Variables (5):**
- **Signal Strength**: Low, Medium, High
- **Throughput**: Low, Medium, High
- **Latency**: Low, Medium, High
- **Packet Loss**: Low, Medium, High
- **Distance**: Near, Medium, Far

**Output Variable:**
- **Handover Fitness**: Very Low, Low, Medium, High, Very High

#### Example Rule:

```
IF Signal_Strength IS High 
   AND Throughput IS High 
   AND Latency IS Low 
   AND Packet_Loss IS Low 
   AND Distance IS Near
THEN Handover_Fitness IS Very_High
```

### Key Features

- ✅ **Handles Uncertainty**: Natural representation of imprecise data
- ✅ **Multi-Criteria**: Considers 5 different network metrics
- ✅ **Interpretable**: Rules can be understood and modified
- ✅ **Expert Knowledge**: Encodes domain expertise
- ✅ **No Training**: Works immediately with predefined rules
- ✅ **Hysteresis**: Prevents ping-pong handovers

### Advantages

- **Interpretability**: Decisions can be explained through rules
- **Robustness**: Handles noisy and uncertain measurements
- **Multi-Objective**: Optimizes multiple criteria simultaneously
- **Expert Knowledge**: Incorporates domain expertise
- **Stability**: Hysteresis prevents oscillation

### Disadvantages

- ❌ **Rule Design**: Requires expert knowledge to design rules
- ❌ **Tuning Complexity**: Many parameters to adjust
- ❌ **Not Adaptive**: Rules don't learn from experience
- ❌ **Computational Cost**: Higher than distance-based (but still fast)

### Use Cases

- **Uncertain Environments**: When measurements are noisy
- **Multi-Criteria Optimization**: Need to balance multiple objectives
- **Expert Systems**: When domain knowledge is available
- **Interpretable AI**: When decisions need to be explainable

### Technical Details

**Inference Method:** Mamdani  
**Defuzzification:** Center of Gravity (CoG)  
**Number of Rules:** 27 (3^5 combinations)  
**Membership Functions:** Triangular and Trapezoidal  
**Decision Time:** ~5-10ms  
**Hysteresis Margin:** Configurable (default: 0.1)

### Tuning Parameters

```python
# Adjust membership function parameters
# Modify fuzzy_handover.py to change:
- Membership function shapes
- Rule weights
- Hysteresis margin
- Defuzzification method
```

---

## 3. LinUCB Contextual Bandit Handover

**Project Location:** `CCN_Project_LinUCB/`  
**Algorithm Type:** Contextual Bandit / Online Learning  
**Complexity:** Medium-High  
**Training Required:** No (learns online)

### How It Works

LinUCB (Linear Upper Confidence Bound) is a contextual bandit algorithm that balances exploration and exploitation. It uses context (network state) to make decisions and maintains confidence bounds on expected rewards.

#### Algorithm Flow:

```
1. Observe Context (10-dimensional feature vector):
   - Signal strength, throughput, latency, packet loss
   - Distance to both APs, jitter, link quality
   - Bias term, interaction term

2. Compute UCB for each action (Stay/Handover):
   UCB(a) = θᵃᵀx + α√(xᵀAₐ⁻¹x)
   where:
   - θᵃ = Aₐ⁻¹bₐ (learned parameter vector)
   - x = context vector
   - α = exploration parameter
   - Aₐ = feature covariance matrix
   - bₐ = reward-weighted feature vector

3. Apply Ping-Pong Prevention:
   - Hysteresis: UCB(handover) - UCB(stay) > margin
   - Cooldown: time_since_last_handover ≥ cooldown

4. Choose Action:
   - If UCB(handover) > UCB(stay) + margin AND not in cooldown → Handover
   - Otherwise → Stay

5. Observe Reward:
   - Calculate reward based on network metrics

6. Update Model:
   Aₐ ← Aₐ + xxᵀ  (update covariance)
   bₐ ← bₐ + rx    (update reward-weighted features)
```

#### Context Features (10 dimensions):

1. Signal strength (current AP)
2. Throughput
3. Latency
4. Packet loss
5. Distance to current AP
6. Distance to alternative AP
7. Jitter
8. Link quality
9. Bias term (1.0)
10. Interaction term

#### UCB Formula:

```
UCB(action) = Expected_Reward + Confidence_Bound

Expected_Reward = θᵀx
Confidence_Bound = α√(xᵀA⁻¹x)

Higher UCB = Higher expected reward + Higher uncertainty
```

### Key Features

- ✅ **Contextual**: Uses network state for decisions
- ✅ **Online Learning**: Learns during operation (no training phase)
- ✅ **Theoretical Guarantees**: Provable regret bounds
- ✅ **Fast Decisions**: O(d²) complexity where d=context dimension
- ✅ **Adaptive**: Continuously improves with experience
- ✅ **Ping-Pong Prevention**: Hysteresis + cooldown mechanisms

### Advantages

- **No Training Phase**: Works immediately, learns online
- **Theoretical Foundation**: Provable performance guarantees
- **Context-Aware**: Adapts to current network conditions
- **Balanced Exploration**: Explores new actions while exploiting known good ones
- **Fast**: Efficient computation for real-time decisions

### Disadvantages

- ❌ **Initial Performance**: May make suboptimal decisions initially
- ❌ **Parameter Tuning**: α (exploration) needs careful tuning
- ❌ **Context Design**: Requires good feature engineering
- ❌ **Memory Usage**: Stores matrices for each action

### Use Cases

- **Online Learning**: When you can't pre-train
- **Dynamic Environments**: When network conditions change frequently
- **Theoretical Guarantees**: When you need provable performance
- **Context-Rich Scenarios**: When multiple metrics matter

### Technical Details

**Algorithm Type:** Contextual Bandit  
**Learning Method:** Online (no training phase)  
**Context Dimension:** 10 features  
**Actions:** 2 (Stay, Handover)  
**Update Rule:** Ridge regression (A⁻¹b)  
**Decision Time:** ~10-20ms  
**Memory:** O(d²) per action

### Tuning Parameters

```python
linucb_controller = LinUCBHandover(
    alpha=1.0,              # Exploration parameter (higher = more exploration)
    context_dim=10,          # Number of context features
    hysteresis_margin=2.0,   # UCB difference required for handover
    handover_cooldown=2     # Time steps between handovers
)
```

**Parameter Effects:**
- **α (alpha)**: 
  - Low (0.5): Less exploration, faster convergence
  - High (2.0): More exploration, slower convergence
- **Hysteresis Margin**:
  - Low (1.0): More handovers, may cause ping-pong
  - High (3.0): Fewer handovers, more stable
- **Cooldown**:
  - Low (1): More responsive, may oscillate
  - High (3): More stable, slower to adapt

---

## 4. Improved Q-Learning Handover

**Project Location:** `CCN_Project_QLearning_Improved/`  
**Algorithm Type:** Reinforcement Learning  
**Complexity:** High  
**Training Required:** Yes (but can start with distance-based initialization)

### How It Works

Improved Q-Learning is a reinforcement learning algorithm adapted from High-Speed Rail (HSR) 5G handover systems. It learns an optimal policy by estimating Q-values (expected future rewards) for state-action pairs.

#### Algorithm Flow:

```
1. Observe State:
   - Extract state features: SNR, BER, distance, velocity, ΔSNR
   - State = (SNR_level, BER_level, distance_level, velocity_level, ΔSNR_level)

2. Choose Action (ε-greedy):
   - With probability ε: Random action (exploration)
   - With probability (1-ε): Best action based on Q-values (exploitation)
   
3. Apply Ping-Pong Prevention:
   - Q-value Margin: Q(handover) - Q(stay) > margin
   - Cooldown: time_since_last_handover ≥ cooldown
   - If prevented → Force stay action

4. Execute Action:
   - If handover: Switch to new AP
   - If stay: Remain on current AP

5. Observe Reward:
   R = w₁·Throughput - w₂·BER - w₃·Delay - w₄·HO_cost
   where:
   - Throughput = log(1 + SNR)
   - HO_cost = penalty if handover occurred

6. Update Q-Value:
   Q(s,a) ← Q(s,a) + α[r + γ·max(Q(s',a')) - Q(s,a)]
   where:
   - α = learning rate
   - γ = discount factor
   - s' = next state

7. Decay Exploration:
   ε ← ε × decay_rate
```

#### State Space:

**5-Dimensional State:**
- **SNR Level**: Discretized signal-to-noise ratio
- **BER Level**: Discretized bit error rate
- **Distance Level**: Discretized distance to AP
- **Velocity Level**: Discretized AUV velocity
- **ΔSNR Level**: Change in SNR from previous step

**State Discretization:**
- Each dimension divided into levels (e.g., Low, Medium, High)
- Total states = product of all dimension levels

#### Reward Function:

```
R = w₁·Throughput - w₂·BER - w₃·Delay - w₄·HO_cost

Components:
- Throughput = log(1 + SNR)  [Maximize]
- BER = Bit Error Rate       [Minimize]
- Delay = Network Latency     [Minimize]
- HO_cost = -0.2 if handover occurred [Minimize handovers]

Weights (default):
- w₁ = 0.4 (Throughput)
- w₂ = 0.2 (BER)
- w₃ = 0.2 (Delay)
- w₄ = 0.15 (Handover cost)
```

#### Q-Value Update (Bellman Equation):

```
Q(s,a) ← Q(s,a) + α[r + γ·max(Q(s',a')) - Q(s,a)]

Where:
- s = current state
- a = chosen action
- r = immediate reward
- s' = next state
- α = learning rate (0.1)
- γ = discount factor (0.95)
```

### Key Features

- ✅ **Learns Optimal Policy**: Improves decisions over time
- ✅ **Multi-Objective**: Optimizes throughput, BER, delay, and handover cost
- ✅ **Distance Initialization**: Starts with distance-based Q-values
- ✅ **Ping-Pong Prevention**: Q-value margin + cooldown
- ✅ **Model Persistence**: Saves and loads learned Q-table
- ✅ **Adaptive Exploration**: Epsilon decays over time

### Advantages

- **Optimal Performance**: Learns best policy through experience
- **Multi-Objective**: Balances multiple competing goals
- **Adaptive**: Improves with more experience
- **Handover Awareness**: Explicitly penalizes unnecessary handovers
- **Underwater-Specific**: Adapted for acoustic network characteristics

### Disadvantages

- ❌ **Training Required**: Needs time to learn optimal policy
- ❌ **State Space Complexity**: Large state space requires exploration
- ❌ **Black-Box**: Hard to interpret learned Q-values
- ❌ **Parameter Sensitivity**: Many hyperparameters to tune
- ❌ **Initial Performance**: May make poor decisions initially

### Use Cases

- **Long-Term Operation**: When system runs for extended periods
- **Complex Scenarios**: When multiple objectives must be balanced
- **Learning Systems**: When you want the system to improve over time
- **Optimal Performance**: When you need the best possible decisions

### Technical Details

**Algorithm Type:** Model-Free Reinforcement Learning  
**Learning Method:** Temporal Difference (TD) Learning  
**State Space:** Discrete (5 dimensions)  
**Action Space:** 2 (Stay, Handover)  
**Exploration:** ε-greedy with decay  
**Update Rule:** Q-Learning (off-policy)  
**Decision Time:** ~5-15ms  
**Memory:** O(|S| × |A|) where S=states, A=actions

### Tuning Parameters

```python
q_agent = ImprovedQLearningHandover(
    learning_rate=0.1,        # How fast to learn (0.0-1.0)
    discount_factor=0.95,     # Future reward importance (0.0-1.0)
    epsilon=0.05,             # Exploration rate (0.0-1.0)
    epsilon_decay=0.995,      # Exploration decay per step
    epsilon_min=0.01,         # Minimum exploration
    w_throughput=0.4,         # Throughput weight in reward
    w_ber=0.2,                # BER weight in reward
    w_delay=0.2,              # Delay weight in reward
    w_ho_cost=0.15,           # Handover cost weight
    q_value_margin=0.3,       # Q-difference required for handover
    handover_cooldown=1       # Time steps between handovers
)
```

**Parameter Effects:**
- **Learning Rate (α)**:
  - Low (0.01): Slow learning, stable
  - High (0.5): Fast learning, may oscillate
- **Discount Factor (γ)**:
  - Low (0.5): Short-sighted, immediate rewards
  - High (0.99): Long-sighted, future rewards
- **Epsilon (ε)**:
  - Low (0.01): Mostly exploitation, may miss better actions
  - High (0.3): More exploration, slower convergence
- **Q-Value Margin**:
  - Low (0.1): More handovers, may cause ping-pong
  - High (0.5): Fewer handovers, more stable

---

## Method Comparison

### Quick Comparison Table

| Feature | Distance-Based | Fuzzy Logic | LinUCB | Improved Q-Learning |
|---------|---------------|-------------|--------|-------------------|
| **Complexity** | Low | Medium | Medium-High | High |
| **Training** | None | None | Online | Required |
| **Speed** | Fastest | Fast | Fast | Medium |
| **Adaptability** | None | Low | High | Very High |
| **Multi-Criteria** | ❌ | ✅ | ✅ | ✅ |
| **Interpretability** | High | High | Medium | Low |
| **Initial Performance** | Good | Good | Medium | Poor |
| **Long-Term Performance** | Static | Static | Good | Best |
| **Memory Usage** | Minimal | Low | Medium | High |
| **Parameter Tuning** | None | Medium | Medium | High |

### Performance Characteristics

#### Distance-Based
- **Decision Time:** < 1ms
- **Accuracy:** Good for simple scenarios
- **Scalability:** Excellent (O(1))
- **Resource Usage:** Minimal

#### Fuzzy Logic
- **Decision Time:** 5-10ms
- **Accuracy:** Good for uncertain environments
- **Scalability:** Good (O(rules))
- **Resource Usage:** Low

#### LinUCB
- **Decision Time:** 10-20ms
- **Accuracy:** Improves over time
- **Scalability:** Good (O(d²))
- **Resource Usage:** Medium

#### Improved Q-Learning
- **Decision Time:** 5-15ms
- **Accuracy:** Best after training
- **Scalability:** Depends on state space
- **Resource Usage:** High

### Decision Quality Over Time

```
Distance-Based:  ████████████████████ (constant)
Fuzzy Logic:     ████████████████████ (constant)
LinUCB:          ████░░░░░░░░░░░░████ (improves over time)
Q-Learning:      ██░░░░░░░░░░░░░░████ (improves significantly)
```

---

## When to Use Each Method

### Use Distance-Based When:

- ✅ You need a simple baseline for comparison
- ✅ Distance is the primary concern
- ✅ You want fastest possible decisions
- ✅ You're testing network setup
- ✅ You need predictable, deterministic behavior

**Example:** Initial network testing, educational purposes, baseline comparison

### Use Fuzzy Logic When:

- ✅ Measurements are noisy or uncertain
- ✅ You need to balance multiple objectives
- ✅ You want interpretable decisions
- ✅ You have domain expertise to encode
- ✅ You need good performance without training

**Example:** Real-world deployment with uncertain measurements, multi-criteria optimization

### Use LinUCB When:

- ✅ You can't pre-train the system
- ✅ Network conditions change frequently
- ✅ You need theoretical performance guarantees
- ✅ You want online learning
- ✅ You have rich context features

**Example:** Dynamic environments, online adaptation, context-rich scenarios

### Use Improved Q-Learning When:

- ✅ You need optimal long-term performance
- ✅ System will run for extended periods
- ✅ You can tolerate initial learning phase
- ✅ Multiple objectives must be balanced
- ✅ You want the system to improve over time

**Example:** Long-term deployments, optimal performance requirements, learning systems

---

## Algorithm Selection Guide

### Decision Tree

```
Do you need immediate good performance?
├─ YES → Do you have expert knowledge?
│   ├─ YES → Use Fuzzy Logic
│   └─ NO → Use Distance-Based
│
└─ NO → Can you pre-train?
    ├─ YES → Use Improved Q-Learning
    └─ NO → Use LinUCB
```

### By Use Case

**Research & Comparison:**
1. Start with Distance-Based (baseline)
2. Compare with Fuzzy Logic (interpretable)
3. Compare with LinUCB (online learning)
4. Compare with Q-Learning (optimal)

**Production Deployment:**
- **Simple Networks:** Distance-Based or Fuzzy Logic
- **Dynamic Networks:** LinUCB
- **Long-Term Systems:** Improved Q-Learning

**Educational:**
- **Basic Concepts:** Distance-Based
- **Expert Systems:** Fuzzy Logic
- **Online Learning:** LinUCB
- **Reinforcement Learning:** Improved Q-Learning

---

## Technical Implementation Details

### Common Components

All methods share:
- **SDN Metrics Measurement**: Collects network metrics
- **Position Tracking**: Tracks AUV and ROV positions
- **Handover Execution**: Performs actual AP switching
- **3D Visualization**: Creates network topology plots
- **Metrics Logging**: Saves results to JSON files

### Method-Specific Components

**Distance-Based:**
- Simple distance calculation
- No additional modules

**Fuzzy Logic:**
- `fuzzy_handover.py`: Fuzzy controller with rules
- Membership functions
- Defuzzification methods

**LinUCB:**
- `linucb_handover.py`: Contextual bandit implementation
- Matrix operations (A⁻¹, b updates)
- UCB calculation

**Improved Q-Learning:**
- `qlearning_improved.py`: Q-Learning agent
- Q-table storage and updates
- Reward calculation
- State discretization

---

## Performance Metrics

### Metrics Collected

All methods collect the same metrics for fair comparison:
- **Signal Strength** (dBm)
- **Throughput** (Mbps)
- **Latency** (ms)
- **Packet Loss** (%)
- **Jitter** (ms)
- **SNR** (dB)
- **BER** (Bit Error Rate)
- **Handover Events** (count)
- **Handover Decision Reason**

### Evaluation Criteria

1. **Handover Frequency**: Number of handovers per simulation
2. **Network Performance**: Throughput, latency, packet loss
3. **Stability**: Ping-pong prevention effectiveness
4. **Adaptability**: Performance improvement over time
5. **Resource Usage**: CPU, memory, decision time

---

## References

### Distance-Based
- Traditional cellular handover algorithms
- Proximity-based network selection

### Fuzzy Logic
- Mamdani, E.H. (1974). "Application of fuzzy algorithms for control of simple dynamic plant"
- Zadeh, L.A. (1965). "Fuzzy sets"

### LinUCB
- Li, L., Chu, W., Langford, J., & Schapire, R.E. (2010). "A contextual-bandit approach to personalized news article recommendation"
- Contextual bandit theory

### Improved Q-Learning
- Watkins, C.J.C.H. (1989). "Learning from delayed rewards"
- HSR 5G handover algorithms
- Reinforcement learning for wireless networks

---

## Conclusion

Each handover method has its strengths and is suited for different scenarios:

- **Distance-Based**: Simple, fast, good baseline
- **Fuzzy Logic**: Interpretable, handles uncertainty, multi-criteria
- **LinUCB**: Online learning, theoretical guarantees, context-aware
- **Improved Q-Learning**: Optimal performance, adaptive, multi-objective

Choose the method that best fits your requirements for complexity, performance, interpretability, and adaptability.

---

**Last Updated:** 2024  
**Version:** 1.0






