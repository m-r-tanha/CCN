"""
Customized LinUCB for Underwater Communication - Stay vs Handover

This implementation follows a step-by-step approach as specified:
- One LinUCB model per action (Stay/Handover)
- 10D context vector with specific normalization
- Ridge regression with λ = 1.0
- Online learning with UCB decision rule
"""

import numpy as np
import pickle
import os
from collections import defaultdict


class CustomizedLinUCB:
    """
    Customized LinUCB for underwater handover decisions
    
    STEP-BY-STEP IMPLEMENTATION:
    - Step 0: Problem Setup (Stay vs Handover)
    - Step 1: Build 10D Context Vector
    - Step 2: Initialize LinUCB Models (Per Action)
    - Step 3: Parameter Estimation
    - Step 4: Decision Rule (UCB)
    - Step 5: Execute Action
    - Step 6: Compute Reward
    - Step 7: Update LinUCB Model
    - Step 8: Repeat Online
    """
    
    def __init__(self, alpha=1.0, lambda_reg=1.0, context_dim=10):
        """
        Initialize Customized LinUCB
        
        Args:
            alpha: Exploration coefficient (0.3-1.0)
            lambda_reg: Ridge regularization parameter (λ = 1.0)
            context_dim: Context vector dimension (d = 10)
        """
        self.alpha = alpha
        self.lambda_reg = lambda_reg
        self.context_dim = context_dim
        
        # STEP 2: Initialize LinUCB Models (Per Action)
        # For each action a ∈ {0,1}:
        # A_a = λ I_d (10×10 matrix)
        # b_a = 0_d (10×1 vector)
        self.A = {
            0: lambda_reg * np.identity(context_dim),  # Stay action
            1: lambda_reg * np.identity(context_dim)    # Handover action
        }
        self.b = {
            0: np.zeros((context_dim, 1)),  # Stay action
            1: np.zeros((context_dim, 1))   # Handover action
        }
        
        # Statistics
        self.decision_history = []
        self.rewards_history = []
        self.ucb_history = []
        
        # Action names
        self.action_names = {0: "Stay", 1: "Handover"}
    
    def build_context_vector(self, metrics, current_ap, alternative_ap, 
                            auv_position, rov_positions):
        """
        STEP 1: Build the 10D Context Vector x
        
        Given real-time underwater link measurements, construct normalized
        context vector with all entries in [0, 1].
        
        Args:
            metrics: Current network metrics
            current_ap: Current AP name
            alternative_ap: Alternative AP name
            auv_position: AUV position string "x,y,z"
            rov_positions: Dictionary of ROV positions
            
        Returns:
            x: Context vector (10×1 numpy array)
        """
        x = []
        
        # 1) Signal strength (dBm)
        signal_str = metrics.get('Signal_Level', '-100 dBm')
        if isinstance(signal_str, list):
            signal_str = signal_str[0] if signal_str else '-100 dBm'
        try:
            signal = float(str(signal_str).replace(' dBm', '').strip())
            x1 = np.clip((signal + 100) / 70, 0, 1)
        except:
            x1 = 0.0
        x.append(x1)
        
        # 2) Throughput (Mbps)
        throughput_val = metrics.get('Throughput', 0)
        if isinstance(throughput_val, list):
            throughput_val = throughput_val[0] if throughput_val else 0
        throughput = float(throughput_val)
        x2 = min(throughput / 100, 1)
        x.append(x2)
        
        # 3) Latency (ms)
        latency_val = metrics.get('Latency', 1000)
        if isinstance(latency_val, list):
            latency_val = latency_val[0] if latency_val else 1000
        latency = float(latency_val)
        x3 = max(1 - latency / 500, 0)
        x.append(x3)
        
        # 4) Packet loss (%)
        packet_loss_val = metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss_val, list):
            packet_loss_val = packet_loss_val[0] if packet_loss_val else 100
        packet_loss = float(packet_loss_val)
        x4 = max(1 - packet_loss / 100, 0)
        x.append(x4)
        
        # 5) Distance to current AP (km)
        dist_current = self._calculate_distance(auv_position, rov_positions[current_ap])
        dist_current_km = dist_current / 1000.0  # Convert meters to km
        x5 = max(1 - dist_current_km / 100, 0)
        x.append(x5)
        
        # 6) Distance to alternative AP (km)
        dist_alt = self._calculate_distance(auv_position, rov_positions[alternative_ap])
        dist_alt_km = dist_alt / 1000.0  # Convert meters to km
        x6 = max(1 - dist_alt_km / 100, 0)
        x.append(x6)
        
        # 7) Jitter (ms)
        jitter_val = metrics.get('Jitter', 100)
        if isinstance(jitter_val, list):
            jitter_val = jitter_val[0] if jitter_val else 100
        jitter = float(jitter_val)
        x7 = max(1 - jitter / 50, 0)
        x.append(x7)
        
        # 8) Link quality (0–70)
        link_quality = metrics.get('Link_Quality', '0/70')
        if isinstance(link_quality, list):
            link_quality = link_quality[0] if link_quality else '0/70'
        try:
            quality_val = float(str(link_quality).split('/')[0]) / 70
            x8 = np.clip(quality_val, 0, 1)
        except:
            x8 = 0.0
        x.append(x8)
        
        # 9) Bias term
        x9 = 1.0
        x.append(x9)
        
        # 10) Interaction feature
        x10 = x1 * x2  # Signal × Throughput
        x.append(x10)
        
        # Ensure exactly context_dim features
        while len(x) < self.context_dim:
            x.append(0.0)
        x = x[:self.context_dim]
        
        # Convert to column vector
        context = np.array(x).reshape((-1, 1))
        
        return context
    
    def _calculate_distance(self, pos1, pos2):
        """Calculate 3D Euclidean distance in meters"""
        try:
            x1, y1, z1 = map(float, pos1.split(','))
            x2, y2, z2 = map(float, pos2.split(','))
            return np.sqrt((x2 - x1)**2 + (y2 - y1)**2 + (z2 - z1)**2)
        except:
            return float('inf')
    
    def estimate_parameters(self, action):
        """
        STEP 3: Parameter Estimation
        
        For each action a: θ̂_a = A_a⁻¹ b_a
        
        This is ridge regression (online).
        
        Args:
            action: Action (0 or 1)
            
        Returns:
            theta: Parameter estimate (10×1 vector)
        """
        A = self.A[action]
        b = self.b[action]
        
        # θ̂ = A⁻¹ b
        A_inv = np.linalg.inv(A)
        theta = np.dot(A_inv, b)
        
        return theta
    
    def compute_ucb(self, context, action):
        """
        STEP 4: Decision Rule (UCB)
        
        For current context x, compute:
        UCB_a(x) = θ̂_aᵀ x + α √(xᵀ A_a⁻¹ x)
        
        Args:
            context: Context vector (10×1)
            action: Action (0 or 1)
            
        Returns:
            ucb: Upper confidence bound value
            expected_reward: θ̂ᵀ x
            confidence: α √(xᵀ A⁻¹ x)
        """
        # STEP 3: Parameter Estimation
        theta = self.estimate_parameters(action)
        
        # Expected reward: θ̂ᵀ x
        expected_reward = np.dot(theta.T, context)[0, 0]
        
        # Confidence width: α √(xᵀ A⁻¹ x)
        A = self.A[action]
        A_inv = np.linalg.inv(A)
        xTAinvx = np.dot(np.dot(context.T, A_inv), context)[0, 0]
        confidence = self.alpha * np.sqrt(xTAinvx)
        
        # UCB = expected + confidence
        ucb = expected_reward + confidence
        
        return ucb, expected_reward, confidence
    
    def decide_action(self, context):
        """
        STEP 4: Decision Rule (UCB) - Action Selection
        
        Decision: a* = argmax_a UCB_a(x)
        
        If a* = 0 → Stay
        If a* = 1 → Handover
        
        Args:
            context: Context vector (10×1)
            
        Returns:
            action: Chosen action (0 or 1)
            ucb_values: Dictionary with UCB values for both actions
        """
        # Compute UCB for both actions
        ucb_stay, exp_stay, conf_stay = self.compute_ucb(context, 0)
        ucb_handover, exp_handover, conf_handover = self.compute_ucb(context, 1)
        
        # Decision: a* = argmax_a UCB_a(x)
        if ucb_handover > ucb_stay:
            action = 1  # Handover
        else:
            action = 0  # Stay
        
        ucb_values = {
            'ucb_stay': ucb_stay,
            'ucb_handover': ucb_handover,
            'expected_stay': exp_stay,
            'expected_handover': exp_handover,
            'confidence_stay': conf_stay,
            'confidence_handover': conf_handover,
            'ucb_difference': ucb_handover - ucb_stay,
            'action': action,
            'action_name': self.action_names[action]
        }
        
        return action, ucb_values
    
    def compute_reward(self, metrics, action, distance_to_current_ap=None):
        """
        STEP 6: Compute Reward
        
        Design reward to be approximately linear:
        reward = + w1 * throughput
                - w2 * latency
                - w3 * packet_loss
                - w4 * handover_cost (if action = handover)
        
        Args:
            metrics: Network metrics (should be from the AP we're evaluating)
            action: Action taken (0 or 1)
            distance_to_current_ap: Distance to the AP in km (optional, should be distance to the AP we're evaluating)
            
        Returns:
            reward: Scalar reward value
        """
        reward = 0.0
        
        # Signal strength component
        signal_level = metrics.get('Signal_Level', '-100 dBm')
        if isinstance(signal_level, list):
            signal_level = signal_level[0] if signal_level else '-100 dBm'
        try:
            signal = float(str(signal_level).replace(' dBm', '').strip())
            signal_reward = np.clip((signal + 100) / 70, 0, 1)
            reward += signal_reward * 2.0
        except:
            pass
        
        # Throughput component (w1)
        throughput_val = metrics.get('Throughput', 0)
        if isinstance(throughput_val, list):
            throughput_val = throughput_val[0] if throughput_val else 0
        throughput = float(throughput_val)
        throughput_reward = min(throughput / 50, 1.0)
        reward += throughput_reward * 3.0  # w1 = 3.0
        
        # Latency component (w2, inverted)
        latency_val = metrics.get('Latency', 1000)
        if isinstance(latency_val, list):
            latency_val = latency_val[0] if latency_val else 1000
        latency = float(latency_val)
        latency_reward = max(1.0 - (latency / 500), 0)
        reward += latency_reward * 2.0  # w2 = 2.0
        
        # Packet loss component (w3, inverted)
        packet_loss_val = metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss_val, list):
            packet_loss_val = packet_loss_val[0] if packet_loss_val else 100
        packet_loss = float(packet_loss_val)
        packet_loss_reward = max(1.0 - (packet_loss / 100), 0)
        reward += packet_loss_reward * 2.0  # w3 = 2.0
        
        # Jitter component
        jitter_val = metrics.get('Jitter', 100)
        if isinstance(jitter_val, list):
            jitter_val = jitter_val[0] if jitter_val else 100
        jitter = float(jitter_val)
        jitter_reward = max(1.0 - (jitter / 50), 0)
        reward += jitter_reward * 1.0
        
        # Distance component (important: closer = better)
        if distance_to_current_ap is not None:
            distance_reward = max(0, 1.0 - (distance_to_current_ap / 100.0))
            reward += distance_reward * 2.5
        
        # Handover cost (w4) - small penalty for handover action
        if action == 1:  # Handover
            handover_cost = 0.2  # w4 = 0.2 (small penalty)
            reward -= handover_cost
        
        return reward
    
    def update_model(self, context, action, reward):
        """
        STEP 7: Update LinUCB Model
        
        Only update the model of the chosen action a*:
        A_a* ← A_a* + x xᵀ
        b_a* ← b_a* + reward · x
        
        Do NOT update the other action.
        
        Args:
            context: Context vector (10×1)
            action: Action taken (0 or 1)
            reward: Observed reward
        """
        # A_a* ← A_a* + x xᵀ
        xxT = np.dot(context, context.T)
        self.A[action] += xxT
        
        # b_a* ← b_a* + reward · x
        self.b[action] += reward * context
        
        # Store history
        self.rewards_history.append(reward)
    
    def decide_handover(self, metrics, current_ap, alternative_ap,
                       auv_position, rov_positions, auv_name=None, current_time=None):
        """
        Main decision function - combines all steps
        
        STEP 1: Build context vector
        STEP 4: Decide action using UCB
        STEP 5: Execute action (return decision)
        STEP 6: Compute reward (for later update)
        STEP 7: Update model (after observing reward)
        
        Args:
            metrics: Current network metrics
            current_ap: Current AP name
            alternative_ap: Alternative AP name
            auv_position: AUV position
            rov_positions: ROV positions dictionary
            auv_name: AUV name (optional)
            current_time: Current time step (optional)
            
        Returns:
            should_handover: Boolean
            target_ap: Target AP name
            context: Context vector
            action: Action taken (0 or 1)
            ucb_values: Dictionary with UCB values
        """
        # STEP 1: Build the 10D Context Vector
        context = self.build_context_vector(metrics, current_ap, alternative_ap,
                                           auv_position, rov_positions)
        
        # STEP 4: Decision Rule (UCB)
        action, ucb_values = self.decide_action(context)
        
        # STEP 5: Execute Action
        should_handover = (action == 1)
        target_ap = alternative_ap if should_handover else current_ap
        
        # Store decision
        self.decision_history.append({
            'action': action,
            'ucb_stay': ucb_values['ucb_stay'],
            'ucb_handover': ucb_values['ucb_handover'],
            'time': current_time
        })
        
        return should_handover, target_ap, context, action, ucb_values
    
    def update(self, context, action, reward, auv_name=None, current_time=None):
        """
        STEP 7: Update LinUCB Model
        
        Called after observing reward from executed action.
        
        Args:
            context: Context vector used for decision
            action: Action that was taken
            reward: Observed reward
            auv_name: AUV name (optional)
            current_time: Current time step (optional)
        """
        self.update_model(context, action, reward)
    
    def save_model(self, filepath):
        """Save model to file"""
        model_data = {
            'A': {k: v.tolist() for k, v in self.A.items()},
            'b': {k: v.tolist() for k, v in self.b.items()},
            'alpha': self.alpha,
            'lambda_reg': self.lambda_reg,
            'context_dim': self.context_dim,
            'decision_history': self.decision_history,
            'rewards_history': self.rewards_history
        }
        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)
    
    def load_model(self, filepath):
        """Load model from file"""
        if not os.path.exists(filepath):
            return False
        try:
            with open(filepath, 'rb') as f:
                model_data = pickle.load(f)
            self.A = {k: np.array(v) for k, v in model_data['A'].items()}
            self.b = {k: np.array(v) for k, v in model_data['b'].items()}
            self.alpha = model_data.get('alpha', self.alpha)
            self.lambda_reg = model_data.get('lambda_reg', self.lambda_reg)
            self.context_dim = model_data.get('context_dim', self.context_dim)
            self.decision_history = model_data.get('decision_history', [])
            self.rewards_history = model_data.get('rewards_history', [])
            return True
        except Exception as e:
            print(f"Error loading model: {e}")
            return False
    
    def print_statistics(self):
        """Print model statistics"""
        stats = {
            'total_decisions': len(self.decision_history),
            'stay_count': sum(1 for d in self.decision_history if d['action'] == 0),
            'handover_count': sum(1 for d in self.decision_history if d['action'] == 1),
            'avg_reward': np.mean(self.rewards_history) if self.rewards_history else 0.0,
            'cumulative_reward': np.sum(self.rewards_history) if self.rewards_history else 0.0
        }
        print(f"\nCustomized LinUCB Statistics:")
        print(f"  Total Decisions: {stats['total_decisions']}")
        print(f"  Stay Actions: {stats['stay_count']}")
        print(f"  Handover Actions: {stats['handover_count']}")
        print(f"  Average Reward: {stats['avg_reward']:.3f}")
        print(f"  Cumulative Reward: {stats['cumulative_reward']:.2f}")



This implementation follows a step-by-step approach as specified:
- One LinUCB model per action (Stay/Handover)
- 10D context vector with specific normalization
- Ridge regression with λ = 1.0
- Online learning with UCB decision rule
"""

import numpy as np
import pickle
import os
from collections import defaultdict


class CustomizedLinUCB:
    """
    Customized LinUCB for underwater handover decisions
    
    STEP-BY-STEP IMPLEMENTATION:
    - Step 0: Problem Setup (Stay vs Handover)
    - Step 1: Build 10D Context Vector
    - Step 2: Initialize LinUCB Models (Per Action)
    - Step 3: Parameter Estimation
    - Step 4: Decision Rule (UCB)
    - Step 5: Execute Action
    - Step 6: Compute Reward
    - Step 7: Update LinUCB Model
    - Step 8: Repeat Online
    """
    
    def __init__(self, alpha=1.0, lambda_reg=1.0, context_dim=10):
        """
        Initialize Customized LinUCB
        
        Args:
            alpha: Exploration coefficient (0.3-1.0)
            lambda_reg: Ridge regularization parameter (λ = 1.0)
            context_dim: Context vector dimension (d = 10)
        """
        self.alpha = alpha
        self.lambda_reg = lambda_reg
        self.context_dim = context_dim
        
        # STEP 2: Initialize LinUCB Models (Per Action)
        # For each action a ∈ {0,1}:
        # A_a = λ I_d (10×10 matrix)
        # b_a = 0_d (10×1 vector)
        self.A = {
            0: lambda_reg * np.identity(context_dim),  # Stay action
            1: lambda_reg * np.identity(context_dim)    # Handover action
        }
        self.b = {
            0: np.zeros((context_dim, 1)),  # Stay action
            1: np.zeros((context_dim, 1))   # Handover action
        }
        
        # Statistics
        self.decision_history = []
        self.rewards_history = []
        self.ucb_history = []
        
        # Action names
        self.action_names = {0: "Stay", 1: "Handover"}
    
    def build_context_vector(self, metrics, current_ap, alternative_ap, 
                            auv_position, rov_positions):
        """
        STEP 1: Build the 10D Context Vector x
        
        Given real-time underwater link measurements, construct normalized
        context vector with all entries in [0, 1].
        
        Args:
            metrics: Current network metrics
            current_ap: Current AP name
            alternative_ap: Alternative AP name
            auv_position: AUV position string "x,y,z"
            rov_positions: Dictionary of ROV positions
            
        Returns:
            x: Context vector (10×1 numpy array)
        """
        x = []
        
        # 1) Signal strength (dBm)
        signal_str = metrics.get('Signal_Level', '-100 dBm')
        if isinstance(signal_str, list):
            signal_str = signal_str[0] if signal_str else '-100 dBm'
        try:
            signal = float(str(signal_str).replace(' dBm', '').strip())
            x1 = np.clip((signal + 100) / 70, 0, 1)
        except:
            x1 = 0.0
        x.append(x1)
        
        # 2) Throughput (Mbps)
        throughput_val = metrics.get('Throughput', 0)
        if isinstance(throughput_val, list):
            throughput_val = throughput_val[0] if throughput_val else 0
        throughput = float(throughput_val)
        x2 = min(throughput / 100, 1)
        x.append(x2)
        
        # 3) Latency (ms)
        latency_val = metrics.get('Latency', 1000)
        if isinstance(latency_val, list):
            latency_val = latency_val[0] if latency_val else 1000
        latency = float(latency_val)
        x3 = max(1 - latency / 500, 0)
        x.append(x3)
        
        # 4) Packet loss (%)
        packet_loss_val = metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss_val, list):
            packet_loss_val = packet_loss_val[0] if packet_loss_val else 100
        packet_loss = float(packet_loss_val)
        x4 = max(1 - packet_loss / 100, 0)
        x.append(x4)
        
        # 5) Distance to current AP (km)
        dist_current = self._calculate_distance(auv_position, rov_positions[current_ap])
        dist_current_km = dist_current / 1000.0  # Convert meters to km
        x5 = max(1 - dist_current_km / 100, 0)
        x.append(x5)
        
        # 6) Distance to alternative AP (km)
        dist_alt = self._calculate_distance(auv_position, rov_positions[alternative_ap])
        dist_alt_km = dist_alt / 1000.0  # Convert meters to km
        x6 = max(1 - dist_alt_km / 100, 0)
        x.append(x6)
        
        # 7) Jitter (ms)
        jitter_val = metrics.get('Jitter', 100)
        if isinstance(jitter_val, list):
            jitter_val = jitter_val[0] if jitter_val else 100
        jitter = float(jitter_val)
        x7 = max(1 - jitter / 50, 0)
        x.append(x7)
        
        # 8) Link quality (0–70)
        link_quality = metrics.get('Link_Quality', '0/70')
        if isinstance(link_quality, list):
            link_quality = link_quality[0] if link_quality else '0/70'
        try:
            quality_val = float(str(link_quality).split('/')[0]) / 70
            x8 = np.clip(quality_val, 0, 1)
        except:
            x8 = 0.0
        x.append(x8)
        
        # 9) Bias term
        x9 = 1.0
        x.append(x9)
        
        # 10) Interaction feature
        x10 = x1 * x2  # Signal × Throughput
        x.append(x10)
        
        # Ensure exactly context_dim features
        while len(x) < self.context_dim:
            x.append(0.0)
        x = x[:self.context_dim]
        
        # Convert to column vector
        context = np.array(x).reshape((-1, 1))
        
        return context
    
    def _calculate_distance(self, pos1, pos2):
        """Calculate 3D Euclidean distance in meters"""
        try:
            x1, y1, z1 = map(float, pos1.split(','))
            x2, y2, z2 = map(float, pos2.split(','))
            return np.sqrt((x2 - x1)**2 + (y2 - y1)**2 + (z2 - z1)**2)
        except:
            return float('inf')
    
    def estimate_parameters(self, action):
        """
        STEP 3: Parameter Estimation
        
        For each action a: θ̂_a = A_a⁻¹ b_a
        
        This is ridge regression (online).
        
        Args:
            action: Action (0 or 1)
            
        Returns:
            theta: Parameter estimate (10×1 vector)
        """
        A = self.A[action]
        b = self.b[action]
        
        # θ̂ = A⁻¹ b
        A_inv = np.linalg.inv(A)
        theta = np.dot(A_inv, b)
        
        return theta
    
    def compute_ucb(self, context, action):
        """
        STEP 4: Decision Rule (UCB)
        
        For current context x, compute:
        UCB_a(x) = θ̂_aᵀ x + α √(xᵀ A_a⁻¹ x)
        
        Args:
            context: Context vector (10×1)
            action: Action (0 or 1)
            
        Returns:
            ucb: Upper confidence bound value
            expected_reward: θ̂ᵀ x
            confidence: α √(xᵀ A⁻¹ x)
        """
        # STEP 3: Parameter Estimation
        theta = self.estimate_parameters(action)
        
        # Expected reward: θ̂ᵀ x
        expected_reward = np.dot(theta.T, context)[0, 0]
        
        # Confidence width: α √(xᵀ A⁻¹ x)
        A = self.A[action]
        A_inv = np.linalg.inv(A)
        xTAinvx = np.dot(np.dot(context.T, A_inv), context)[0, 0]
        confidence = self.alpha * np.sqrt(xTAinvx)
        
        # UCB = expected + confidence
        ucb = expected_reward + confidence
        
        return ucb, expected_reward, confidence
    
    def decide_action(self, context):
        """
        STEP 4: Decision Rule (UCB) - Action Selection
        
        Decision: a* = argmax_a UCB_a(x)
        
        If a* = 0 → Stay
        If a* = 1 → Handover
        
        Args:
            context: Context vector (10×1)
            
        Returns:
            action: Chosen action (0 or 1)
            ucb_values: Dictionary with UCB values for both actions
        """
        # Compute UCB for both actions
        ucb_stay, exp_stay, conf_stay = self.compute_ucb(context, 0)
        ucb_handover, exp_handover, conf_handover = self.compute_ucb(context, 1)
        
        # Decision: a* = argmax_a UCB_a(x)
        if ucb_handover > ucb_stay:
            action = 1  # Handover
        else:
            action = 0  # Stay
        
        ucb_values = {
            'ucb_stay': ucb_stay,
            'ucb_handover': ucb_handover,
            'expected_stay': exp_stay,
            'expected_handover': exp_handover,
            'confidence_stay': conf_stay,
            'confidence_handover': conf_handover,
            'ucb_difference': ucb_handover - ucb_stay,
            'action': action,
            'action_name': self.action_names[action]
        }
        
        return action, ucb_values
    
    def compute_reward(self, metrics, action, distance_to_current_ap=None):
        """
        STEP 6: Compute Reward
        
        Design reward to be approximately linear:
        reward = + w1 * throughput
                - w2 * latency
                - w3 * packet_loss
                - w4 * handover_cost (if action = handover)
        
        Args:
            metrics: Network metrics (should be from the AP we're evaluating)
            action: Action taken (0 or 1)
            distance_to_current_ap: Distance to the AP in km (optional, should be distance to the AP we're evaluating)
            
        Returns:
            reward: Scalar reward value
        """
        reward = 0.0
        
        # Signal strength component
        signal_level = metrics.get('Signal_Level', '-100 dBm')
        if isinstance(signal_level, list):
            signal_level = signal_level[0] if signal_level else '-100 dBm'
        try:
            signal = float(str(signal_level).replace(' dBm', '').strip())
            signal_reward = np.clip((signal + 100) / 70, 0, 1)
            reward += signal_reward * 2.0
        except:
            pass
        
        # Throughput component (w1)
        throughput_val = metrics.get('Throughput', 0)
        if isinstance(throughput_val, list):
            throughput_val = throughput_val[0] if throughput_val else 0
        throughput = float(throughput_val)
        throughput_reward = min(throughput / 50, 1.0)
        reward += throughput_reward * 3.0  # w1 = 3.0
        
        # Latency component (w2, inverted)
        latency_val = metrics.get('Latency', 1000)
        if isinstance(latency_val, list):
            latency_val = latency_val[0] if latency_val else 1000
        latency = float(latency_val)
        latency_reward = max(1.0 - (latency / 500), 0)
        reward += latency_reward * 2.0  # w2 = 2.0
        
        # Packet loss component (w3, inverted)
        packet_loss_val = metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss_val, list):
            packet_loss_val = packet_loss_val[0] if packet_loss_val else 100
        packet_loss = float(packet_loss_val)
        packet_loss_reward = max(1.0 - (packet_loss / 100), 0)
        reward += packet_loss_reward * 2.0  # w3 = 2.0
        
        # Jitter component
        jitter_val = metrics.get('Jitter', 100)
        if isinstance(jitter_val, list):
            jitter_val = jitter_val[0] if jitter_val else 100
        jitter = float(jitter_val)
        jitter_reward = max(1.0 - (jitter / 50), 0)
        reward += jitter_reward * 1.0
        
        # Distance component (important: closer = better)
        if distance_to_current_ap is not None:
            distance_reward = max(0, 1.0 - (distance_to_current_ap / 100.0))
            reward += distance_reward * 2.5
        
        # Handover cost (w4) - small penalty for handover action
        if action == 1:  # Handover
            handover_cost = 0.2  # w4 = 0.2 (small penalty)
            reward -= handover_cost
        
        return reward
    
    def update_model(self, context, action, reward):
        """
        STEP 7: Update LinUCB Model
        
        Only update the model of the chosen action a*:
        A_a* ← A_a* + x xᵀ
        b_a* ← b_a* + reward · x
        
        Do NOT update the other action.
        
        Args:
            context: Context vector (10×1)
            action: Action taken (0 or 1)
            reward: Observed reward
        """
        # A_a* ← A_a* + x xᵀ
        xxT = np.dot(context, context.T)
        self.A[action] += xxT
        
        # b_a* ← b_a* + reward · x
        self.b[action] += reward * context
        
        # Store history
        self.rewards_history.append(reward)
    
    def decide_handover(self, metrics, current_ap, alternative_ap,
                       auv_position, rov_positions, auv_name=None, current_time=None):
        """
        Main decision function - combines all steps
        
        STEP 1: Build context vector
        STEP 4: Decide action using UCB
        STEP 5: Execute action (return decision)
        STEP 6: Compute reward (for later update)
        STEP 7: Update model (after observing reward)
        
        Args:
            metrics: Current network metrics
            current_ap: Current AP name
            alternative_ap: Alternative AP name
            auv_position: AUV position
            rov_positions: ROV positions dictionary
            auv_name: AUV name (optional)
            current_time: Current time step (optional)
            
        Returns:
            should_handover: Boolean
            target_ap: Target AP name
            context: Context vector
            action: Action taken (0 or 1)
            ucb_values: Dictionary with UCB values
        """
        # STEP 1: Build the 10D Context Vector
        context = self.build_context_vector(metrics, current_ap, alternative_ap,
                                           auv_position, rov_positions)
        
        # STEP 4: Decision Rule (UCB)
        action, ucb_values = self.decide_action(context)
        
        # STEP 5: Execute Action
        should_handover = (action == 1)
        target_ap = alternative_ap if should_handover else current_ap
        
        # Store decision
        self.decision_history.append({
            'action': action,
            'ucb_stay': ucb_values['ucb_stay'],
            'ucb_handover': ucb_values['ucb_handover'],
            'time': current_time
        })
        
        return should_handover, target_ap, context, action, ucb_values
    
    def update(self, context, action, reward, auv_name=None, current_time=None):
        """
        STEP 7: Update LinUCB Model
        
        Called after observing reward from executed action.
        
        Args:
            context: Context vector used for decision
            action: Action that was taken
            reward: Observed reward
            auv_name: AUV name (optional)
            current_time: Current time step (optional)
        """
        self.update_model(context, action, reward)
    
    def save_model(self, filepath):
        """Save model to file"""
        model_data = {
            'A': {k: v.tolist() for k, v in self.A.items()},
            'b': {k: v.tolist() for k, v in self.b.items()},
            'alpha': self.alpha,
            'lambda_reg': self.lambda_reg,
            'context_dim': self.context_dim,
            'decision_history': self.decision_history,
            'rewards_history': self.rewards_history
        }
        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)
    
    def load_model(self, filepath):
        """Load model from file"""
        if not os.path.exists(filepath):
            return False
        try:
            with open(filepath, 'rb') as f:
                model_data = pickle.load(f)
            self.A = {k: np.array(v) for k, v in model_data['A'].items()}
            self.b = {k: np.array(v) for k, v in model_data['b'].items()}
            self.alpha = model_data.get('alpha', self.alpha)
            self.lambda_reg = model_data.get('lambda_reg', self.lambda_reg)
            self.context_dim = model_data.get('context_dim', self.context_dim)
            self.decision_history = model_data.get('decision_history', [])
            self.rewards_history = model_data.get('rewards_history', [])
            return True
        except Exception as e:
            print(f"Error loading model: {e}")
            return False
    
    def print_statistics(self):
        """Print model statistics"""
        stats = {
            'total_decisions': len(self.decision_history),
            'stay_count': sum(1 for d in self.decision_history if d['action'] == 0),
            'handover_count': sum(1 for d in self.decision_history if d['action'] == 1),
            'avg_reward': np.mean(self.rewards_history) if self.rewards_history else 0.0,
            'cumulative_reward': np.sum(self.rewards_history) if self.rewards_history else 0.0
        }
        print(f"\nCustomized LinUCB Statistics:")
        print(f"  Total Decisions: {stats['total_decisions']}")
        print(f"  Stay Actions: {stats['stay_count']}")
        print(f"  Handover Actions: {stats['handover_count']}")
        print(f"  Average Reward: {stats['avg_reward']:.3f}")
        print(f"  Cumulative Reward: {stats['cumulative_reward']:.2f}")
