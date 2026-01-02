# Quick Start Guide - Fuzzy Logic Based Handover

## 🚀 Quick Setup (5 Minutes)

### Step 1: Install Dependencies
```bash
cd CCN_Project_Fuzzy
pip3 install -r requirements.txt
```

### Step 2: Load Kernel Module
```bash
# Load WiFi simulation module (once per boot)
sudo modprobe mac80211_hwsim radios=0

# Verify
lsmod | grep mac80211_hwsim
```

### Step 3: Start Controllers
```bash
# Make script executable
chmod +x Controllers.sh

# Start controllers
./Controllers.sh

# Verify (should see 3 ports)
netstat -an | grep -E "6653|6654|6655"
```

### Step 4: Run Simulation
```bash
sudo python3 Network.py
```

**That's it!** ✨

---

## 📊 What You'll See

### During Simulation
```
TIME STEP 3
==============================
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
```

### Final Statistics
```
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

---

## 📁 Generated Files

After running, you'll get:

1. **Metrics_Fuzzy.json** - Complete metrics with fuzzy decisions
2. **fuzzy_model.pkl** - Controller state (reusable)
3. **network_3d_fuzzy_t*.png** - Network visualizations (8 images)
4. **auv*_metrics.log** - Individual AUV logs

---

## 🎓 Understanding Fuzzy Logic

### How It Works

```
1. FUZZIFICATION
   Crisp Input → Linguistic Variable
   RSSI: -52 dBm → "Fair" (0.7), "Good" (0.3)
   Throughput: 45 Mbps → "Medium" (1.0)

2. RULE EVALUATION
   IF Signal IS Fair AND Throughput IS Medium
   AND Latency IS Low AND Loss IS Low
   AND Energy IS High
   THEN Fitness IS Fit

3. DEFUZZIFICATION
   Fuzzy Output → Crisp Fitness Score
   "Fit" (0.8), "Moderate" (0.2) → 72.5

4. DECISION
   Compare fitness: 72.5 vs 65.0
   Difference: 7.5 < 10 (threshold)
   → STAY with current AP
```

### Key Parameters

- **5 Input Variables**: Signal, Throughput, Latency, Loss, Energy
- **27 Fuzzy Rules**: Expert knowledge
- **Hysteresis Threshold**: 10 points (prevents ping-pong)
- **Membership Functions**: Triangular & Trapezoidal

---

## 🔧 Quick Troubleshooting

### Problem: "No module named 'numpy'"
```bash
pip3 install numpy matplotlib pandas
```

### Problem: "mac80211_hwsim not found"
```bash
# Install for your kernel
sudo apt install linux-modules-extra-$(uname -r)
sudo reboot

# Then load
sudo modprobe mac80211_hwsim radios=0
```

### Problem: "Controllers not responding"
```bash
# Kill old processes
sudo pkill -f ryu-manager

# Restart
./Controllers.sh

# Wait 5 seconds, then run Network.py
```

---

## 🎮 Quick Experiments

### 1. Change Hysteresis Threshold

Edit `fuzzy_handover.py` (line ~455):
```python
HYSTERESIS_THRESHOLD = 15.0  # Higher = fewer handovers
```

### 2. Modify Rules

Edit `fuzzy_handover.py` in `setup_fuzzy_rules()`:
```python
# Add your rule
(['Excellent', 'Very_High', 'Very_Low', 'Very_Low', 'High'], 'Very_Fit'),
```

### 3. Longer Simulation

Edit `Network.py`:
```python
duration = 20  # More time steps
```

---

## 📊 Performance Indicators

### Good Performance ✅
- Fitness scores: 60-90 range
- Handover rate: 15-25%
- Fitness gain per handover: > 10 points
- Stable energy levels

### Issues to Watch ❌
- Fitness scores: < 40 (poor network)
- Handover rate: > 40% (too many)
- Fitness gain: < 5 (unnecessary handovers)

---

## 🆚 When to Use Fuzzy vs Other Methods

**Use Fuzzy Logic when:**
- ✅ You have expert knowledge
- ✅ Uncertainty is high
- ✅ Interpretability is important
- ✅ No training data available
- ✅ Real-time decisions needed

**Use Q-Learning when:**
- ✅ Environment is learnable
- ✅ Can afford training time
- ✅ Want automatic optimization

**Use Distance-Based when:**
- ✅ Simple scenarios
- ✅ Distance is primary concern
- ✅ Minimal computation needed

---

## 🎯 Next Steps

1. **Run the simulation** - See fuzzy logic in action
2. **Check visualizations** - Open the PNG files
3. **Read the logs** - Understand decisions
4. **Modify rules** - Experiment with different rules
5. **Compare methods** - Run all three versions

---

## 💡 Key Concepts

### Linguistic Variables
Instead of "RSSI = -52 dBm", fuzzy logic uses:
- "Signal is Fair" (70%)
- "Signal is Good" (30%)

### Fuzzy Rules
Human-readable logic:
- "IF signal is Good AND throughput is High THEN fitness is Fit"

### Defuzzification
Converts fuzzy output back to numbers:
- "Fit" → 72.5 fitness score

---

## 📚 Files Overview

```
CCN_Project_Fuzzy/
├── Network.py                     # Main simulation (450 lines)
├── fuzzy_handover.py              # Fuzzy controller (695 lines)
├── SDN_metrics_measurement.py     # Metrics collection
├── Controllers.sh                 # Start controllers
├── USV_MC.py, ROV_LC1.py, ROV_LC2.py  # SDN controllers
├── Position.json                  # Network positions
├── requirements.txt               # Dependencies
├── README.md                      # Full documentation
└── QUICKSTART.md                  # This file
```

---

## 🆘 Still Having Issues?

1. Check you're in the right directory:
   ```bash
   pwd  # Should show .../CCN_Project_Fuzzy
   ```

2. Verify all files exist:
   ```bash
   ls -la
   ```

3. Check Python version:
   ```bash
   python3 --version  # Should be 3.6+
   ```

4. Test imports:
   ```bash
   python3 -c "import numpy, ryu; print('OK')"
   ```

---

**Ready to go! Run the simulation and watch fuzzy logic make intelligent decisions! 🎉**

For detailed documentation, see [README.md](README.md)

