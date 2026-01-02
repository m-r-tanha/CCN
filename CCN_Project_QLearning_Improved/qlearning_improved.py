"""
Improved Q-Learning Handover Algorithm for Underwater Networks

Specifically designed for underwater acoustic networks with:
- Low bandwidth
- High latency
- Variable channel quality

Key Features:
1. Enhanced State Space: S = {SNR, BER, distance, velocity, ΔSNR}
2. Underwater-Specific Reward: R = w₁·Throughput - w₂·BER - w₃·Delay - w₄·HO_cost
3. Throughput = log(1 + SNR) for underwater acoustic channels
4. Ping-pong prevention (hysteresis + cooldown)
5. Adaptive learning with ε-greedy policy

Reference:
Q-learning based handover decision for underwater acoustic networks
"""

import numpy as np
import math
import pickle
import os
from collections import defaultdict

class ImprovedQLearningHandover:
    """
    Improved Q-Learning Handover for Underwater Networks
    
    MDP Components:
    - State (S): {SNR, BER, distance, velocity, ΔSNR}
    - Action (A): {stay, handover_to_AP1, handover_to_AP2}
    - Reward (R): w₁·Throughput - w₂·BER - w₃·Delay - w₄·HO_cost
      where Throughput = log(1 + SNR)
    - Policy (π): ε-greedy with hysteresis
    """
    
    def __init__(self, 
                 learning_rate=0.1,
                 discount_factor=0.95,
                 epsilon=0.3,
                 epsilon_decay=0.995,
                 epsilon_min=0.01,
                 # Reward weights for underwater networks
                 w_throughput=0.4,   # w₁ - Maximize throughput
                 w_ber=0.2,           # w₂ - Minimize BER
                 w_delay=0.2,         # w₃ - Minimize delay
                 w_ho_cost=0.2,       # w₄ - Minimize handover cost
                 # Ping-pong prevention
                 q_value_margin=0.1,  # RELAXED: Default reduced from 0.5 to 0.1
                 handover_cooldown=1):  # RELAXED: Default reduced from 2 to 1
        """
        Initialize Improved Q-Learning Agent
        
        Args:
            learning_rate: α (learning rate)
            discount_factor: γ (discount factor)
            epsilon: Initial exploration rate
            epsilon_decay: Rate of exploration decay
            epsilon_min: Minimum exploration rate
            w_throughput: Weight for throughput (w₁)
            w_ber: Weight for BER (w₂)
            w_delay: Weight for delay/latency (w₃)
            w_ho_cost: Weight for handover cost (w₄)
            q_value_margin: Q-value difference required for handover (hysteresis)
            handover_cooldown: Minimum time steps between handovers
        """
        self.learning_rate = learning_rate
        self.discount_factor = discount_factor
        self.epsilon = epsilon
        self.epsilon_decay = epsilon_decay
        self.epsilon_min = epsilon_min
        
        # Reward weights (store as-is, no normalization for underwater formula)
        self.w_throughput = w_throughput
        self.w_ber = w_ber
        self.w_delay = w_delay
        self.w_ho_cost = w_ho_cost
        
        # Ping-pong prevention
        self.q_value_margin = q_value_margin  # Hysteresis
        self.handover_cooldown = handover_cooldown  # Cooldown period
        self.last_handover_time = {}  # Track last handover time per AUV
        
        # Q-table: maps (state, action) to Q-value
        # State = (location_zone, current_ap)
        # Action = target_ap
        self.q_table = defaultdict(lambda: defaultdict(float))
        
        # Handover history and statistics
        self.handover_history = []
        self.reward_history = []
        self.episode_rewards = []
        self.state_visits = defaultdict(int)
        
        # Track which states have been initialized with distance-based values
        self.initialized_states = set()
        
        # Time of Stay tracking
        self.auv_ap_entry_time = {}  # Track when AUV entered current AP
        
        # Constants
        self.HO_COST = 1.0  # Cost of performing handover
        self.AP_RANGE = 0.03  # AP coverage range (kilometers) - 30m = 0.03 km
        
    def discretize_state(self, snr, ber, distance, velocity, delta_snr=0):
        """
        Discretize underwater network state
        
        State Space: S = {SNR, BER, distance, velocity, ΔSNR}
        
        Args:
            snr: Signal-to-Noise Ratio (dB)
            ber: Bit Error Rate (0-1 or from packet loss)
            distance: Distance to AP (kilometers)
            velocity: AUV velocity (m/s) - kept in m/s as standard unit
            delta_snr: SNR variation rate (trend)
            
        Returns:
            state: Discretized state tuple
        """
        # SNR discretization (-10 to 30 dB → 0-4)
        snr_discrete = min(4, max(0, int((snr + 10) / 10)))
        
        # BER discretization (0-100% → 0-4)
        ber_discrete = min(4, max(0, int(ber / 20)))
        
        # Distance discretization (0-0.1 km → 0-4) - 0.1 km = 100m, 0.02 km = 20m per level
        dist_discrete = min(4, max(0, int(distance / 0.02)))  # 0.02 km = 20m per level
        
        # Velocity discretization (0-10 m/s → 0-3)
        vel_discrete = min(3, max(0, int(velocity / 2.5)))
        
        # ΔSNR discretization (-5 to +5 dB/s → 0-2)
        delta_snr_discrete = min(2, max(0, int((delta_snr + 5) / 3.33)))
        
        return (snr_discrete, ber_discrete, dist_discrete, vel_discrete, delta_snr_discrete)
    
    def get_state(self, metrics, current_ap, auv_position, rov_positions, previous_metrics=None):
        """
        Extract and discretize state from network metrics
        
        Args:
            metrics: Current network metrics
            current_ap: Current serving AP
            auv_position: AUV position
            rov_positions: ROV positions
            previous_metrics: Previous metrics for ΔSNR calculation
            
        Returns:
            state: Discretized state tuple
        """
        # Calculate SNR from signal strength
        signal_str = metrics.get('Signal_Level', '-100 dBm')
        if isinstance(signal_str, list):
            signal_str = signal_str[0] if signal_str else '-100 dBm'
        try:
            signal_dbm = float(str(signal_str).replace(' dBm', '').strip())
        except:
            signal_dbm = -100.0
        
        # SNR estimation (signal - noise floor)
        noise_floor = -90  # Typical underwater acoustic noise
        snr = signal_dbm - noise_floor  # dB
        
        # BER estimation from packet loss
        packet_loss = metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss, list):
            packet_loss = packet_loss[0] if packet_loss else 100
        ber = float(packet_loss)  # Use packet loss as BER proxy
        
        # Distance to current AP
        ap_position = rov_positions[current_ap]
        distance = self.calculate_distance(auv_position, ap_position)
        
        # Velocity estimation (simplified - could use position delta)
        velocity = 2.0  # Default moderate velocity (m/s)
        # TODO: Calculate from position history
        
        # ΔSNR (SNR variation)
        delta_snr = 0
        if previous_metrics:
            prev_signal = previous_metrics.get('Signal_Level', '-100 dBm')
            if isinstance(prev_signal, list):
                prev_signal = prev_signal[0] if prev_signal else '-100 dBm'
            try:
                prev_signal_dbm = float(str(prev_signal).replace(' dBm', '').strip())
                prev_snr = prev_signal_dbm - noise_floor
                delta_snr = snr - prev_snr
            except:
                delta_snr = 0
        
        # Discretize state
        state = self.discretize_state(snr, ber, distance, velocity, delta_snr)
        
        return state
    
    def calculate_distance(self, pos1, pos2):
        """Calculate 3D Euclidean distance"""
        try:
            x1, y1, z1 = map(float, pos1.split(','))
            x2, y2, z2 = map(float, pos2.split(','))
            return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
        except:
            return 50.0
    
    def calculate_tos(self, auv_position, current_pos, next_pos, ap_position):
        """
        Calculate Time of Stay (ToS)
        
        Estimates how long AUV will remain in AP coverage based on:
        - Current position
        - Movement velocity (from current to next position)
        - Distance to AP
        
        Args:
            auv_position: Current AUV position
            current_pos: Position at current time
            next_pos: Position at next time (or estimated)
            ap_position: AP position
            
        Returns:
            tos: Estimated time of stay (normalized 0-1)
        """
        # Calculate velocity vector
        try:
            x1, y1, z1 = map(float, current_pos.split(','))
            x2, y2, z2 = map(float, next_pos.split(','))
            
            # Velocity magnitude
            velocity = math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
            if velocity == 0:
                velocity = 1.0  # Assume slow movement
            
            # Distance to AP
            dist_to_ap = self.calculate_distance(auv_position, ap_position)
            
            # Distance to AP boundary
            dist_to_boundary = max(0, self.AP_RANGE - dist_to_ap)
            
            # Estimated time to leave coverage (time = distance / velocity)
            if velocity > 0:
                tos_estimate = dist_to_boundary / velocity
            else:
                tos_estimate = 10.0  # High value if stationary
            
            # Normalize to 0-1 (higher is better)
            tos_normalized = min(1.0, tos_estimate / 5.0)  # Normalize to 0-1
            
            return tos_normalized
        except:
            return 0.5  # Default moderate value
    
    def calculate_sinr(self, signal_strength, interference=0.1):
        """
        Calculate SINR (Signal to Interference plus Noise Ratio)
        
        Args:
            signal_strength: Signal strength in dBm
            interference: Interference level (normalized)
            
        Returns:
            sinr: Normalized SINR (0-1)
        """
        # Convert dBm to linear scale
        signal_linear = 10 ** (signal_strength / 10)
        
        # Noise floor (typical underwater acoustic noise)
        noise_floor_dbm = -90
        noise_linear = 10 ** (noise_floor_dbm / 10)
        
        # SINR = Signal / (Interference + Noise)
        interference_linear = interference * signal_linear
        sinr_linear = signal_linear / (interference_linear + noise_linear)
        
        # Convert back to dB and normalize to 0-1
        sinr_db = 10 * math.log10(sinr_linear) if sinr_linear > 0 else -100
        sinr_normalized = (sinr_db + 50) / 70  # -50 to 20 dB → 0 to 1
        
        return max(0, min(1, sinr_normalized))
    
    def calculate_underwater_reward(self, metrics, handover_occurred):
        """
        Calculate underwater-specific reward based on ALL metrics
        
        R_t = w₁·Throughput_t - w₂·BER_t - w₃·Delay_t - w₄·HO_cost_t - distance_penalty
        
        where Throughput_t = log(1 + SNR_t)
        
        Distance is considered RELATIVE to communication range:
        - distance_ratio = distance / ROV_range
        - If distance_ratio > 1.0: Beyond range (penalty increases)
        - If distance_ratio > 2.0: Far beyond range (heavy penalty)
        - If distance_ratio > 10.0: Extremely far (maximum penalty)
        
        Args:
            metrics: Network metrics (includes distance, throughput, signal, etc.)
            handover_occurred: Boolean, did handover occur
            
        Returns:
            reward: Calculated reward value
            reward_details: Breakdown of reward components
        """
        # Extract signal strength and calculate SNR
        signal_str = metrics.get('Signal_Level', '-100 dBm')
        
        # Handle empty or list Signal_Level (happens after handover)
        if isinstance(signal_str, list):
            if signal_str:  # Non-empty list
                signal_str = signal_str[0]
            else:  # Empty list [] - connection not stable yet
                print(f"      ⚠️  WARNING: Signal_Level empty (connection unstable), using default -100 dBm")
                signal_str = '-100 dBm'
        
        try:
            signal_dbm = float(str(signal_str).replace(' dBm', '').strip())
        except Exception as e:
            print(f"      ⚠️  WARNING: Failed to parse signal '{signal_str}': {e}, using -100 dBm")
            signal_dbm = -100.0
        
        # SNR calculation (signal - noise floor)
        noise_floor = -90  # Typical underwater acoustic noise floor
        snr_db = signal_dbm - noise_floor  # SNR in dB
        snr_linear = 10 ** (snr_db / 10)  # Convert to linear scale
        
        # Component 1: Throughput = log(1 + SNR)
        # Also consider actual throughput from metrics if available
        actual_throughput = metrics.get('Throughput', 0)
        if isinstance(actual_throughput, list):
            actual_throughput = actual_throughput[0] if actual_throughput else 0
        actual_throughput = float(actual_throughput) if actual_throughput else 0
        
        throughput_value = math.log(1 + snr_linear)
        # Normalize to reasonable range (0-5)
        throughput_normalized = min(throughput_value / 5.0, 1.0)
        
        # If actual throughput is very low (< 1 kbps), heavily penalize
        if actual_throughput < 0.001:  # Less than 1 kbps
            throughput_normalized = 0.0  # Zero throughput = zero reward component
        
        # Component 2: BER (Bit Error Rate) - use packet loss as proxy
        packet_loss = metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss, list):
            packet_loss = packet_loss[0] if packet_loss else 100
        ber = float(packet_loss) / 100.0  # Normalize to 0-1
        
        # Heavily penalize high packet loss (>50%)
        if ber > 0.5:
            ber = min(ber * 1.5, 1.0)  # Amplify penalty for high packet loss
        
        # Component 3: Delay (latency)
        latency = metrics.get('Latency', 1000)
        if isinstance(latency, list):
            latency = latency[0] if latency else 1000
        delay = float(latency) / 1000.0  # Normalize to 0-1 (0-1000ms → 0-1)
        
        # Component 4: Distance Penalty (RELATIVE to communication range)
        # "Far" means: distance relative to ROV communication range (0.03 km = 30m)
        distance_penalty = 0.0
        distance_to_ap = metrics.get('distance_to_current_ap', 0.0)
        if isinstance(distance_to_ap, (int, float)) and distance_to_ap > 0:
            rov_range_km = 0.03  # ROV communication range from config
            distance_ratio = distance_to_ap / rov_range_km  # How many times beyond range?
            
            # Penalty increases with distance-to-range ratio
            if distance_ratio > 10.0:  # >300m (10x range) - Extremely far
                distance_penalty = 0.5  # Maximum penalty
            elif distance_ratio > 5.0:  # >150m (5x range) - Very far
                distance_penalty = 0.3
            elif distance_ratio > 2.0:  # >60m (2x range) - Beyond range
                distance_penalty = 0.15
            elif distance_ratio > 1.0:  # >30m (1x range) - Just beyond range
                distance_penalty = 0.05
            # If distance_ratio <= 1.0: Within range, no penalty
        
        # Component 5: Signal Quality - additional penalty for very poor signal
        signal_penalty = 0.0
        if signal_dbm < -80:  # Very poor signal
            signal_penalty = 0.3  # Additional penalty for poor signal
        elif signal_dbm < -70:  # Poor signal
            signal_penalty = 0.15
        
        # Component 6: HO Cost
        ho_cost = 1.0 if handover_occurred else 0.0
        
        # Calculate reward: R = w₁·Throughput - w₂·BER - w₃·Delay - w₄·HO_cost - distance_penalty - signal_penalty
        # This comprehensive reward considers ALL metrics:
        # - Throughput (from SNR + actual throughput)
        # - BER/Packet Loss
        # - Delay/Latency
        # - Distance (relative to communication range)
        # - Signal Quality
        # - Handover Cost
        reward = (
            self.w_throughput * throughput_normalized -
            self.w_ber * ber -
            self.w_delay * delay -
            self.w_ho_cost * ho_cost -
            distance_penalty -
            signal_penalty
        )
        
        # Store detailed components
        distance_to_ap = metrics.get('distance_to_current_ap', 0.0)
        distance_ratio = (distance_to_ap / 0.03) if distance_to_ap > 0 else 0.0  # Relative to ROV range
        
        reward_details = {
            'total_reward': reward,
            'throughput_component': self.w_throughput * throughput_normalized,
            'ber_component': -self.w_ber * ber,
            'delay_component': -self.w_delay * delay,
            'ho_cost_component': -self.w_ho_cost * ho_cost,
            'distance_penalty': -distance_penalty,
            'signal_penalty': -signal_penalty,
            'throughput_raw': throughput_normalized,
            'actual_throughput_kbps': actual_throughput,
            'ber_raw': ber,
            'delay_raw': delay,
            'ho_cost_raw': ho_cost,
            'distance_to_ap_km': distance_to_ap,
            'distance_ratio': distance_ratio,  # How many times beyond communication range
            'snr_db': snr_db,
            'snr_linear': snr_linear,
            'signal_dbm': signal_dbm
        }
        
        return reward, reward_details
    
    def initialize_q_values_with_distance(self, state, q_values, available_aps, current_ap, auv_position, rov_positions):
        """
        Initialize Q-values based on distance to APs when they are zero or uninitialized
        
        Q(AP) = 1.0 / (1.0 + distance_to_AP / 30)
        This gives higher Q-values to closer APs
        """
        for ap in available_aps:
            if q_values[ap] == 0.0:  # Only initialize if not learned yet
                try:
                    # Handle all 4 ROVs
                    if ap == 'rov_ap1':
                        rov_pos = list(map(float, rov_positions['rov_ap1'].split(',')))
                    elif ap == 'rov_ap2':
                        rov_pos = list(map(float, rov_positions['rov_ap2'].split(',')))
                    elif ap == 'rov_ap3':
                        rov_pos = list(map(float, rov_positions['rov_ap3'].split(',')))
                    elif ap == 'rov_ap4':
                        rov_pos = list(map(float, rov_positions['rov_ap4'].split(',')))
                    else:
                        continue  # Skip unknown AP
                    
                    auv_pos = list(map(float, auv_position.split(',')))
                    distance = np.sqrt(sum((a - r)**2 for a, r in zip(auv_pos, rov_pos)))
                    
                    # Distance-based Q-value initialization (distance in km)
                    # Closer APs get higher Q-values
                    distance_q_value = 1.0 / (1.0 + distance / 0.03)  # 0.03 km = 30m
                    q_values[ap] = distance_q_value
                    self.q_table[state][ap] = distance_q_value
                except (KeyError, ValueError, IndexError) as e:
                    print(f"    ⚠️  Warning: Could not initialize Q-value for {ap}: {e}")
                    # Use a default small positive value
                    default_q_value = 0.1
                    q_values[ap] = default_q_value
                    self.q_table[state][ap] = default_q_value
                
        return q_values
    
    def choose_action(self, state, available_aps, current_ap, auv_name=None, current_time=None, auv_position=None, rov_positions=None):
        """
        Choose action using ε-greedy policy with ping-pong prevention
        
        Args:
            state: Current state (location_zone, current_ap)
            available_aps: List of available APs
            current_ap: Current serving AP
            auv_name: AUV identifier (for cooldown tracking)
            current_time: Current time step (for cooldown tracking)
            
        Returns:
            tuple: (action, q_values_dict, in_cooldown, decision_reason)
        """
        # Get Q-values for all actions
        q_values = {ap: self.q_table[state][ap] for ap in available_aps}
        
        # Initialize Q-values with distance-based values ONLY for truly new states
        # This prevents overriding learned values when states change due to discretization
        if (auv_position and rov_positions and 
            all(q == 0.0 for q in q_values.values()) and 
            state not in self.initialized_states):
            print(f"    🆕 New state detected: {state}, initializing with distance-based Q-values")
            q_values = self.initialize_q_values_with_distance(state, q_values, available_aps, current_ap, auv_position, rov_positions)
            self.initialized_states.add(state)
        
        # Check cooldown
        in_cooldown = False
        decision_reason = "exploitation"  # Default
        
        if auv_name and current_time is not None:
            last_ho_time = self.last_handover_time.get(auv_name, -999)
            if current_time - last_ho_time < self.handover_cooldown:
                in_cooldown = True
        
        # If in cooldown, must stay
        if in_cooldown:
            action = current_ap
            decision_reason = "cooldown"
        # Exploration: random action
        elif np.random.random() < self.epsilon:
            action = np.random.choice(available_aps)
            decision_reason = "exploration"  # RANDOM CHOICE!
        # Exploitation with hysteresis
        else:
            best_ap = max(q_values, key=q_values.get)
            current_q = q_values[current_ap]
            best_q = q_values[best_ap]
            
            # HYSTERESIS: Require significant Q-value improvement for handover
            # Q-values are learned from rewards that consider ALL metrics (throughput, BER, delay, etc.)
            # So this decision is based on comprehensive metric evaluation, not just distance
            if best_ap != current_ap:
                q_difference = best_q - current_q
                if q_difference > self.q_value_margin:
                    action = best_ap  # Handover worth it based on learned Q-values
                    decision_reason = "q_value_improvement"
                else:
                    action = current_ap  # Not enough benefit, stay
                    decision_reason = "hysteresis_prevented"
            else:
                action = current_ap  # Already at best AP
                decision_reason = "already_best"
        
        return action, q_values, in_cooldown, decision_reason
    
    def update_q_value(self, state, action, reward, next_state, available_aps):
        """
        Update Q-value using Q-learning update rule
        
        Q(s,a) ← Q(s,a) + α[r + γ·max Q(s',a') - Q(s,a)]
        
        Args:
            state: Current state
            action: Action taken
            reward: Reward received
            next_state: Next state
            available_aps: Available APs in next state
        """
        current_q = self.q_table[state][action]
        
        # Max Q-value for next state
        if next_state in self.q_table:
            max_next_q = max([self.q_table[next_state][ap] for ap in available_aps])
        else:
            max_next_q = 0.0
        
        # Q-learning update
        new_q = current_q + self.learning_rate * (
            reward + self.discount_factor * max_next_q - current_q
        )
        
        self.q_table[state][action] = new_q
        
        # Track state visits
        self.state_visits[state] += 1
        
        # Store reward history
        self.reward_history.append(reward)
    
    def decay_epsilon(self):
        """Decay exploration rate"""
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)
    
    def save_model(self, filepath):
        """Save Q-learning model"""
        model_data = {
            'q_table': dict(self.q_table),
            'epsilon': self.epsilon,
            'reward_history': self.reward_history,
            'handover_history': self.handover_history,
            'state_visits': dict(self.state_visits),
            'last_handover_time': self.last_handover_time,
            'q_value_margin': self.q_value_margin,
            'handover_cooldown': self.handover_cooldown,
            'initialized_states': list(self.initialized_states),
            'weights': {
                'w_throughput': self.w_throughput,
                'w_ber': self.w_ber,
                'w_delay': self.w_delay,
                'w_ho_cost': self.w_ho_cost
            }
        }
        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)
        print(f"Improved Q-Learning model saved to {filepath}")
    
    def load_model(self, filepath):
        """Load Q-learning model"""
        if os.path.exists(filepath):
            with open(filepath, 'rb') as f:
                model_data = pickle.load(f)
            
            # Convert back to defaultdict
            q_table_dict = model_data.get('q_table', {})
            self.q_table = defaultdict(lambda: defaultdict(float))
            for state, actions in q_table_dict.items():
                for action, value in actions.items():
                    self.q_table[state][action] = value
            
            self.epsilon = model_data.get('epsilon', self.epsilon)
            self.reward_history = model_data.get('reward_history', [])
            self.handover_history = model_data.get('handover_history', [])
            self.state_visits = defaultdict(int, model_data.get('state_visits', {}))
            self.last_handover_time = model_data.get('last_handover_time', {})
            self.q_value_margin = model_data.get('q_value_margin', 0.5)
            self.handover_cooldown = model_data.get('handover_cooldown', 2)
            self.initialized_states = set(model_data.get('initialized_states', []))
            
            # Load weights if available
            weights = model_data.get('weights', {})
            self.w_throughput = weights.get('w_throughput', self.w_throughput)
            self.w_ber = weights.get('w_ber', self.w_ber)
            self.w_delay = weights.get('w_delay', self.w_delay)
            self.w_ho_cost = weights.get('w_ho_cost', self.w_ho_cost)
            
            print(f"Improved Q-Learning model loaded from {filepath}")
            return True
        return False
    
    def get_statistics(self):
        """Get training statistics"""
        if not self.reward_history:
            return {
                'total_decisions': 0,
                'total_handovers': 0,
                'avg_reward': 0,
                'total_states_explored': 0,
                'current_epsilon': self.epsilon
            }
        
        return {
            'total_decisions': len(self.reward_history),
            'total_handovers': len(self.handover_history),
            'avg_reward': np.mean(self.reward_history[-100:]) if self.reward_history else 0,
            'total_states_explored': len(self.q_table),
            'current_epsilon': self.epsilon,
            'reward_std': np.std(self.reward_history[-100:]) if self.reward_history else 0,
            'cumulative_reward': sum(self.reward_history),
            'handover_rate': len(self.handover_history) / len(self.reward_history) * 100 if self.reward_history else 0
        }
    
    def print_statistics(self):
        """Print training statistics"""
        stats = self.get_statistics()
        print("\n" + "="*60)
        print("IMPROVED Q-LEARNING HANDOVER STATISTICS")
        print("="*60)
        print(f"Total Decisions: {stats['total_decisions']}")
        print(f"Total Handovers: {stats['total_handovers']}")
        print(f"Handover Rate: {stats['handover_rate']:.1f}%")
        print(f"Average Reward (last 100): {stats['avg_reward']:.3f} ± {stats['reward_std']:.3f}")
        print(f"Cumulative Reward: {stats['cumulative_reward']:.2f}")
        print(f"States Explored: {stats['total_states_explored']}")
        print(f"Current Epsilon: {stats['current_epsilon']:.3f}")
        print(f"\nReward Weights:")
        print(f"  Throughput (w₁): {self.w_throughput:.2f}")
        print(f"  BER (w₂): {self.w_ber:.2f}")
        print(f"  Delay (w₃): {self.w_delay:.2f}")
        print(f"  HO Cost (w₄): {self.w_ho_cost:.2f}")
        print(f"\nPing-Pong Prevention:")
        print(f"  Q-value Margin: {self.q_value_margin}")
        print(f"  Handover Cooldown: {self.handover_cooldown}")
        print("="*60 + "\n")
    
    def make_decision(self, auv, ROVs, auv_dict_info, available_aps=None, auv_position=None, rov_positions=None, current_time=None):
        """
        Make handover decision using Q-Learning
        
        This method is called by Network.py to make handover decisions.
        It extracts metrics, determines state, chooses action, and returns decision.
        
        Args:
            auv: AUV node object
            ROVs: List of ROV access point nodes
            auv_dict_info: Dictionary containing current metrics and AP info
            available_aps: List of available APs (defaults to all 4 ROVs if not provided)
            auv_position: AUV position string "x,y,z" (optional)
            rov_positions: Dictionary of ROV positions (optional)
            current_time: Current time step (optional)
            
        Returns:
            dict: Decision dictionary with keys:
                - handover_decision: Target AP name (one of available_aps)
                - decision_reason: Reason for the decision
                - q_values: Q-values for each AP
                - state: Current state tuple
        """
        # Get current AP from auv_dict_info
        current_ap = auv_dict_info.get('current_ap', 'rov_ap1')
        
        # Available APs - use provided list or default to all 4 ROVs
        if available_aps is None:
            available_aps = ['rov_ap1', 'rov_ap2', 'rov_ap3', 'rov_ap4']
        
        # Try to get positions from various sources
        if not auv_position:
            # Try to get from node params
            try:
                auv_position = auv.params.get('position', None)
            except:
                pass
        
        if not rov_positions:
            rov_positions = {}
            try:
                # Try to get ROV positions from node params
                if len(ROVs) >= 1:
                    rov1_pos = getattr(ROVs[0], 'position', None) or ROVs[0].params.get('position', None)
                    if rov1_pos:
                        rov_positions['rov_ap1'] = rov1_pos
                if len(ROVs) >= 2:
                    rov2_pos = getattr(ROVs[1], 'position', None) or ROVs[1].params.get('position', None)
                    if rov2_pos:
                        rov_positions['rov_ap2'] = rov2_pos
            except:
                pass
        
        # If still no positions, use defaults
        if not auv_position:
            auv_position = '0,0,0'
        if 'rov_ap1' not in rov_positions:
            rov_positions['rov_ap1'] = '0,0,0'
        if 'rov_ap2' not in rov_positions:
            rov_positions['rov_ap2'] = '0,0,0'
        
        # Get current state from metrics
        # Use previous metrics if available (for delta SNR calculation)
        previous_metrics = getattr(self, '_previous_metrics', {}).get(auv.name, None)
        
        state = self.get_state(
            auv_dict_info,
            current_ap,
            auv_position,
            rov_positions,
            previous_metrics
        )
        
        # Store current metrics as previous for next iteration
        if not hasattr(self, '_previous_metrics'):
            self._previous_metrics = {}
        self._previous_metrics[auv.name] = auv_dict_info.copy()
        
        # Choose action using Q-learning
        action, q_values, in_cooldown, decision_reason = self.choose_action(
            state,
            available_aps,
            current_ap,
            auv_name=auv.name,
            current_time=current_time,
            auv_position=auv_position,
            rov_positions=rov_positions
        )
        
        # Determine if handover occurred
        handover_occurred = (action != current_ap)
        
        # Calculate reward (for learning, but we'll update Q-value later)
        reward, reward_details = self.calculate_underwater_reward(auv_dict_info, handover_occurred)
        
        # Get next state (for Q-learning update)
        # For now, use same state (will be updated after handover)
        next_state = state
        
        # Update Q-value if we have previous state
        if hasattr(self, '_previous_state') and auv.name in self._previous_state:
            prev_state = self._previous_state[auv.name]
            prev_action = self._previous_action.get(auv.name, current_ap)
            prev_reward = self._previous_reward.get(auv.name, 0.0)
            
            # Update Q-value for previous state-action pair
            self.update_q_value(prev_state, prev_action, prev_reward, state, available_aps)
        
        # Store current state/action/reward for next update
        if not hasattr(self, '_previous_state'):
            self._previous_state = {}
        if not hasattr(self, '_previous_action'):
            self._previous_action = {}
        if not hasattr(self, '_previous_reward'):
            self._previous_reward = {}
        
        self._previous_state[auv.name] = state
        self._previous_action[auv.name] = action
        self._previous_reward[auv.name] = reward
        
        # Update handover history if handover occurred
        if handover_occurred:
            self.last_handover_time[auv.name] = current_time if current_time is not None else 0
            self.handover_history.append({
                'time': current_time,
                'auv': auv.name,
                'from_ap': current_ap,
                'to_ap': action
            })
        
        # Decay epsilon
        self.decay_epsilon()
        
        # Return decision dictionary
        return {
            'handover_decision': action,
            'decision_reason': decision_reason,
            'q_values': q_values,
            'state': state,
            'reward': reward,
            'reward_details': reward_details,
            'in_cooldown': in_cooldown,
            'handover_occurred': handover_occurred
        }
