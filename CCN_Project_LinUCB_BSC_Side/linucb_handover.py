"""
LinUCB (Linear Upper Confidence Bound) Contextual Bandit for Handover

This implements a contextual bandit approach for handover decisions in
underwater SDN networks. LinUCB balances exploration and exploitation
by maintaining confidence bounds on the expected reward for each action.

Key Features:
- Contextual decision making (uses network state)
- Theoretical regret bounds
- No training phase needed
- Adaptive learning
- Fast decisions

Algorithm:
For each decision:
1. Observe context (network metrics)
2. Compute UCB for each action (stay/handover)
3. Choose action with highest UCB
4. Observe reward
5. Update model parameters

Reference: 
Li, L., Chu, W., Langford, J., & Schapire, R. E. (2010). 
A contextual-bandit approach to personalized news article recommendation.
"""

import numpy as np
import math
import pickle
import os
from collections import defaultdict

class LinUCBHandover:
    """
    LinUCB Contextual Bandit for Handover Decisions
    
    Maintains a linear model for each action (stay/handover) and selects
    actions based on upper confidence bounds.
    """
    
    def __init__(self, alpha=1.0, context_dim=10, hysteresis_margin=2.0, handover_cooldown=2, 
                 exploration_boost_threshold=10):
        """
        Initialize LinUCB handover controller
        
        Args:
            alpha: Exploration parameter (higher = more exploration)
            context_dim: Dimension of context vector
            hysteresis_margin: UCB difference required for handover (prevents ping-pong)
            handover_cooldown: Minimum time steps between handovers for same AUV
            exploration_boost_threshold: If handover action hasn't been tried in this many steps, boost exploration
        """
        self.alpha = alpha  # Exploration parameter
        self.base_alpha = alpha  # Store original alpha for reset
        self.context_dim = context_dim
        self.hysteresis_margin = hysteresis_margin  # Prevent ping-pong
        self.handover_cooldown = handover_cooldown  # Cooldown period
        self.exploration_boost_threshold = exploration_boost_threshold
        self.last_handover_action_time = {}  # Track when handover action was last taken per AUV
        
        # For each action (0=stay, 1=handover), maintain:
        # A: design matrix (d x d)
        # b: response vector (d x 1)
        self.A = {
            0: np.identity(context_dim),  # Stay
            1: np.identity(context_dim)   # Handover
        }
        
        # PERMANENT FIX: Optimistic Initialization for b[1] (handover action)
        # Problem: If b[1] = 0, then θ[1] = A[1]⁻¹b[1] = 0, so Expected(Handover) = 0
        # Solution: Initialize b[1] with optimistic values so handover can be explored from the start
        # Since A[1] = I, we have θ[1] = I⁻¹b[1] = b[1]
        # Initialize b vectors to be competitive from the start
        # b[0] (Stay) starts low - will learn quickly from rewards (~10-12)
        # b[1] (Handover) starts higher to make it competitive initially
        # This ensures handover action can be selected even before learning
        init_value_stay = 0.02  # Small value for stay (will learn quickly)
        init_value_handover = 1.0  # Higher value for handover (makes it competitive)
        self.b = {
            0: np.ones((context_dim, 1)) * init_value_stay,  # Stay: small initialization
            1: np.ones((context_dim, 1)) * init_value_handover   # Handover: higher initialization to be competitive
        }
        
        print(f"    🔧 COMPETITIVE INITIALIZATION:")
        print(f"       b[0] (Stay) = {init_value_stay} per feature → Expected ≈ 0.15")
        print(f"       b[1] (Handover) = {init_value_handover} per feature → Expected ≈ 5.0")
        print(f"       This makes handover action competitive from the start, allowing handovers when conditions favor it")
        
        # Statistics
        self.decision_history = []
        self.handover_history = []
        self.rewards_history = []
        self.ucb_history = []
        
        # Ping-pong prevention: Track last handover time per AUV
        self.last_handover_time = {}  # {auv_name: time_step}
        
        # Action names
        self.action_names = {0: "Stay", 1: "Handover"}
    
    def extract_context(self, metrics, current_ap, alternative_ap, 
                       auv_position, rov_positions, alternative_metrics=None):
        """
        Extract context vector from current state
        
        Args:
            metrics: Current network metrics (for current AP)
            current_ap: Current AP name
            alternative_ap: Alternative AP name
            auv_position: AUV position
            rov_positions: ROV positions
            alternative_metrics: Optional theoretical metrics for alternative AP
                                 If None, uses current metrics (old behavior)
            
        Returns:
            context: numpy array of shape (context_dim, 1)
        """
        # If alternative_metrics provided, use them for signal/throughput/latency/packet_loss/jitter/link_quality
        # Otherwise, use current metrics (for backward compatibility)
        effective_metrics = alternative_metrics if alternative_metrics else metrics
        # Extract and normalize features
        features = []
        
        # 1. Signal strength (normalized to 0-1) - handle both string and list
        signal_str = effective_metrics.get('Signal_Level', '-100 dBm')
        if isinstance(signal_str, list):
            signal_str = signal_str[0] if signal_str else '-100 dBm'
        try:
            signal = float(str(signal_str).replace(' dBm', '').strip())
            signal_norm = (signal + 100) / 70  # -100 to -30 -> 0 to 1
        except:
            signal_norm = 0.0
        features.append(signal_norm)
        
        # 2. Throughput (normalized) - handle both numeric and list
        throughput_val = effective_metrics.get('Throughput', 0)
        if isinstance(throughput_val, list):
            throughput_val = throughput_val[0] if throughput_val else 0
        throughput = float(throughput_val)
        throughput_norm = min(throughput / 100, 1.0)
        features.append(throughput_norm)
        
        # 3. Latency (normalized and inverted) - handle both numeric and list
        latency_val = effective_metrics.get('Latency', 1000)
        if isinstance(latency_val, list):
            latency_val = latency_val[0] if latency_val else 1000
        latency = float(latency_val)
        latency_norm = max(1.0 - (latency / 500), 0)
        features.append(latency_norm)
        
        # 4. Packet loss (normalized and inverted) - handle both numeric and list
        packet_loss_val = effective_metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss_val, list):
            packet_loss_val = packet_loss_val[0] if packet_loss_val else 100
        packet_loss = float(packet_loss_val)
        packet_loss_norm = max(1.0 - (packet_loss / 100), 0)
        features.append(packet_loss_norm)
        
        # 5. Distance to current AP (normalized and inverted)
        # NOTE: calculate_distance returns distance in METERS (since positions are in meters)
        # Convert to kilometers before normalization (normalization expects km, max ~100 km)
        dist_current = self.calculate_distance(auv_position, rov_positions[current_ap])
        dist_current_km = dist_current / 1000.0  # Convert meters to kilometers
        dist_current_norm = max(1.0 - (dist_current_km / 100), 0)
        features.append(dist_current_norm)
        
        # 6. Distance to alternative AP (normalized and inverted)
        dist_alt = self.calculate_distance(auv_position, rov_positions[alternative_ap])
        dist_alt_km = dist_alt / 1000.0  # Convert meters to kilometers
        dist_alt_norm = max(1.0 - (dist_alt_km / 100), 0)
        features.append(dist_alt_norm)
        
        # 7. Jitter (normalized and inverted) - handle both numeric and list
        jitter_val = effective_metrics.get('Jitter', 100)
        if isinstance(jitter_val, list):
            jitter_val = jitter_val[0] if jitter_val else 100
        jitter = float(jitter_val)
        jitter_norm = max(1.0 - (jitter / 50), 0)
        features.append(jitter_norm)
        
        # 8. Link quality (if available) - handle both string and list
        link_quality = effective_metrics.get('Link_Quality', '0/70')
        if isinstance(link_quality, list):
            link_quality = link_quality[0] if link_quality else '0/70'
        try:
            quality_val = float(str(link_quality).split('/')[0]) / 70
        except:
            quality_val = 0.0
        features.append(quality_val)
        
        # 9-10. Bias and interaction terms
        features.append(1.0)  # Bias term
        features.append(features[0] * features[1])  # Signal × Throughput interaction
        
        # Ensure exactly context_dim features
        while len(features) < self.context_dim:
            features.append(0.0)
        features = features[:self.context_dim]
        
        # Convert to column vector
        context = np.array(features).reshape((-1, 1))
        
        return context
    
    def compute_ucb(self, context, action, distance_penalty=None, verbose=False):
        """
        Compute Upper Confidence Bound for an action
        
        UCB = θᵀx + α√(xᵀA⁻¹x) - distance_penalty
        where θ = A⁻¹b is the parameter estimate
        
        Args:
            context: Context vector (d x 1)
            action: Action (0 or 1)
            distance_penalty: Optional penalty for large distance (in km)
            verbose: If True, print detailed formula breakdown
            
        Returns:
            ucb: Upper confidence bound value
        """
        A = self.A[action]
        b = self.b[action]
        
        # Compute parameter estimate: θ = A⁻¹b
        A_inv = np.linalg.inv(A)
        theta = np.dot(A_inv, b)
        
        # Expected reward: θᵀx
        expected_reward = np.dot(theta.T, context)[0, 0]
        
        # Confidence width: α√(xᵀA⁻¹x)
        xTAinvx = np.dot(np.dot(context.T, A_inv), context)[0, 0]
        confidence = self.alpha * np.sqrt(xTAinvx)
        
        # UCB = expected + confidence
        # NOTE: Distance is already encoded in context (features 5-6), and reward includes distance
        # The model should learn distance preferences naturally - no need for separate penalty
        ucb = expected_reward + confidence
        
        if verbose:
            action_name = "Stay" if action == 0 else "Handover"
            print(f"    📐 UCB Formula for {action_name} (Action {action}):")
            print(f"       θᵀx = {expected_reward:.6f} (expected reward)")
            print(f"       α√(xᵀA⁻¹x) = {self.alpha:.3f} * √({xTAinvx:.6f}) = {confidence:.6f} (confidence)")
            print(f"       UCB = {expected_reward:.6f} + {confidence:.6f} = {ucb:.6f}")
            if distance_penalty is not None:
                print(f"       (Distance in context: {distance_penalty:.3f} km - learned via context/reward, not penalty)")
            print(f"       Context features: {[f'{x[0]:.3f}' for x in context[:5]]}... (showing first 5)")
        
        return ucb, expected_reward, confidence
    
    def decide_handover(self, metrics, current_ap, alternative_ap,
                       auv_position, rov_positions, alternative_metrics=None, auv_name=None, current_time=None):
        """
        Make handover decision using LinUCB with ping-pong prevention
        
        Args:
            metrics: Current network metrics (for current AP)
            current_ap: Current AP name
            alternative_ap: Alternative AP name
            auv_position: AUV position
            rov_positions: ROV positions
            alternative_metrics: Optional metrics for alternative AP (for proper context building)
            auv_name: AUV name (for cooldown tracking)
            current_time: Current time step (for cooldown tracking)
            
        Returns:
            tuple: (should_handover, target_ap, context, action, ucb_values)
        """
        # Extract context for STAY action (using current AP metrics)
        context_stay = self.extract_context(metrics, current_ap, alternative_ap,
                                           auv_position, rov_positions, alternative_metrics=None)
        
        # Extract context for HANDOVER action (using alternative AP metrics if available)
        context_handover = self.extract_context(metrics, current_ap, alternative_ap,
                                               auv_position, rov_positions, alternative_metrics=alternative_metrics)
        
        # Calculate distances (used in context and reward, not as constraint)
        dist_current = self.calculate_distance(auv_position, rov_positions[current_ap])
        dist_current_km = dist_current / 1000.0
        dist_alt = self.calculate_distance(auv_position, rov_positions[alternative_ap])
        dist_alt_km = dist_alt / 1000.0
        
        # Compute UCB for both actions using their respective contexts
        # Distance is a FACTOR in context and reward, not a hard constraint
        print(f"    📏 Distances: Current={dist_current_km:.3f} km, Alternative={dist_alt_km:.3f} km")
        print(f"    📐 Computing UCB(Stay) using current AP context:")
        ucb_stay, exp_stay, conf_stay = self.compute_ucb(context_stay, 0, distance_penalty=None, verbose=True)
        print(f"    📐 Computing UCB(Handover) using alternative AP context:")
        ucb_handover, exp_handover, conf_handover = self.compute_ucb(context_handover, 1, distance_penalty=None, verbose=True)
        
        # PURE UCB DECISION: Handover based solely on UCB comparison
        # Distance is already factored into context and reward - no separate constraint needed
        ucb_difference = ucb_handover - ucb_stay
        
        # STABILITY: Use hysteresis and cooldown to prevent ping-pong handovers
        # Check cooldown period
        in_cooldown = False
        if auv_name and current_time is not None and self.handover_cooldown > 0:
            last_handover = self.last_handover_time.get(auv_name, -999)
            if last_handover >= 0:
                # Handle case where current_time might be before last_handover (e.g., after loading old model)
                if current_time < last_handover:
                    # Reset if time is inconsistent
                    self.last_handover_time[auv_name] = -1
                else:
                    time_since_handover = current_time - last_handover
                    if time_since_handover < self.handover_cooldown:
                        in_cooldown = True
        
        # Apply hysteresis: require UCB difference to be significant
        effective_hysteresis = self.hysteresis_margin
        required_ucb_diff = effective_hysteresis
        
        # Decision: handover if UCB(handover) > UCB(stay) + hysteresis AND not in cooldown
        print(f"    🔍 UCB DECISION: ucb_difference={ucb_difference:.6f}, required_diff={required_ucb_diff:.6f}, in_cooldown={in_cooldown}")
        
        if ucb_handover > (ucb_stay + required_ucb_diff) and not in_cooldown:
            action = 1  # Handover
            should_handover = True
            target_ap = alternative_ap
            context = context_handover  # Use handover context for model update
            print(f"    ✅ HANDOVER: UCB(Handover)={ucb_handover:.6f} > UCB(Stay)={ucb_stay:.6f}")
            
            # Update last handover time and action time (for tracking only, not for cooldown)
            if auv_name and current_time is not None:
                self.last_handover_time[auv_name] = current_time
                self.last_handover_action_time[auv_name] = current_time
        else:
            action = 0  # Stay
            should_handover = False
            target_ap = current_ap
            context = context_stay  # Use stay context for model update
            print(f"    ❌ STAY: UCB(Handover)={ucb_handover:.6f} <= UCB(Stay)={ucb_stay:.6f}")
        
        # Store UCB values for analysis
        if in_cooldown:
            decision_reason = f"Stay (Cooldown active, {current_time - self.last_handover_time.get(auv_name, current_time)} steps since last handover)"
        elif ucb_handover <= (ucb_stay + required_ucb_diff):
            decision_reason = f"Stay (UCB diff={ucb_difference:.6f} <= required={required_ucb_diff:.6f})"
        else:
            decision_reason = f"Handover (UCB diff={ucb_difference:.6f} > required={required_ucb_diff:.6f})"
        
        ucb_values = {
            'ucb_stay': ucb_stay,
            'ucb_handover': ucb_handover,
            'expected_stay': exp_stay,
            'expected_handover': exp_handover,
            'confidence_stay': conf_stay,
            'confidence_handover': conf_handover,
            'ucb_difference': ucb_difference,
            'hysteresis_margin': self.hysteresis_margin,
            'effective_hysteresis': effective_hysteresis,
            'in_cooldown': in_cooldown,
            'decision_reason': decision_reason
        }
        
        return should_handover, target_ap, context, action, ucb_values
    
    def update(self, context, action, reward, auv_name=None, current_time=None):
        """
        Update LinUCB model parameters
        
        Updates:
        A ← A + xxᵀ
        b ← b + rx
        
        Args:
            context: Context vector (d x 1)
            action: Action taken (0 or 1)
            reward: Observed reward
            auv_name: AUV name (for tracking handover actions)
            current_time: Current time step (for tracking handover actions)
        """
        # Update design matrix: A ← A + xxᵀ
        self.A[action] += np.dot(context, context.T)
        
        # Update response vector: b ← b + rx
        self.b[action] += reward * context
        
        # Store history
        self.rewards_history.append(reward)
        
        # Track handover action for exploration boost
        if action == 1 and auv_name and current_time is not None:
            self.last_handover_action_time[auv_name] = current_time
    
    def calculate_reward(self, metrics, distance_to_current_ap=None, distance_to_alternative_ap=None):
        """
        Calculate reward from metrics
        
        Args:
            metrics: Network metrics
            distance_to_current_ap: Distance to current AP in km (optional)
            distance_to_alternative_ap: Distance to alternative AP in km (optional)
            
        Returns:
            reward: Scalar reward value
        """
        reward = 0.0
        
        # Signal strength component (handle both string and list)
        signal_level = metrics.get('Signal_Level', '-100 dBm')
        if isinstance(signal_level, list):
            signal_level = signal_level[0] if signal_level else '-100 dBm'
        try:
            signal = float(str(signal_level).replace(' dBm', '').strip())
        except:
            signal = -100.0
        signal_reward = (signal + 100) / 70
        reward += signal_reward * 2.0
        
        # Throughput component (handle both numeric and list)
        throughput_val = metrics.get('Throughput', 0)
        if isinstance(throughput_val, list):
            throughput_val = throughput_val[0] if throughput_val else 0
        throughput = float(throughput_val)
        throughput_reward = min(throughput / 50, 1.0)
        reward += throughput_reward * 3.0
        
        # Latency component (lower is better)
        latency_val = metrics.get('Latency', 1000)
        if isinstance(latency_val, list):
            latency_val = latency_val[0] if latency_val else 1000
        latency = float(latency_val)
        latency_reward = max(1.0 - (latency / 500), 0)
        reward += latency_reward * 2.0
        
        # Packet loss component (lower is better)
        packet_loss_val = metrics.get('Packet_Loss', 100)
        if isinstance(packet_loss_val, list):
            packet_loss_val = packet_loss_val[0] if packet_loss_val else 100
        packet_loss = float(packet_loss_val)
        packet_loss_reward = max(1.0 - (packet_loss / 100), 0)
        reward += packet_loss_reward * 2.0
        
        # Jitter component
        jitter_val = metrics.get('Jitter', 100)
        if isinstance(jitter_val, list):
            jitter_val = jitter_val[0] if jitter_val else 100
        jitter = float(jitter_val)
        jitter_reward = max(1.0 - (jitter / 50), 0)
        reward += jitter_reward * 1.0
        
        # Distance component (NEW): Incentivize being closer to AP
        # This helps the model learn that handovers to closer APs are beneficial
        if distance_to_current_ap is not None:
            # Normalize distance (assuming max range ~100 km, closer = better)
            # Inverse relationship: closer AP = higher reward
            distance_reward = max(0, 1.0 - (distance_to_current_ap / 100.0))
            reward += distance_reward * 2.5  # Significant weight to encourage proximity
        
        return reward
    
    def make_decision(self, auv, ROVs, auv_dict_info, auv_position=None, rov_positions=None, current_time=None):
        """
        Make handover decision using LinUCB
        
        This method is called by Network.py to make handover decisions.
        
        Args:
            auv: AUV node object
            ROVs: List of ROV access point nodes
            auv_dict_info: Dictionary containing current metrics and AP info
            auv_position: AUV position string "x,y,z" (optional)
            rov_positions: Dictionary of ROV positions (optional)
            current_time: Current time step (optional)
            
        Returns:
            dict: Decision dictionary with keys:
                - handover_decision: Target AP name ('rov_ap1' or 'rov_ap2')
                - decision_reason: Reason for the decision
        """
        # Get current AP from auv_dict_info
        current_ap = auv_dict_info.get('current_ap', 'rov_ap1')
        
        # Determine alternative AP
        alternative_ap = 'rov_ap2' if current_ap == 'rov_ap1' else 'rov_ap1'
        
        # Try to get positions from various sources
        if not auv_position:
            try:
                auv_position = auv.params.get('position', None)
            except:
                pass
        
        if not rov_positions:
            rov_positions = {}
            try:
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
        
        # Make LinUCB decision
        should_handover, target_ap, context, action, ucb_values = \
            self.decide_handover(
                auv_dict_info,
                current_ap,
                alternative_ap,
                auv_position,
                rov_positions,
                auv_name=auv.name,
                current_time=current_time
            )
        
        # Calculate reward
        reward = self.calculate_reward(auv_dict_info)
        
        # Update LinUCB model
        self.update(context, action, reward)
        
        # Store decision history
        self.decision_history.append({
            'time': current_time,
            'auv': auv.name,
            'action': action,
            'reward': reward
        })
        
        if should_handover:
            self.handover_history.append({
                'time': current_time,
                'auv': auv.name,
                'from_ap': current_ap,
                'to_ap': target_ap
            })
        
        # Build decision reason
        if ucb_values['in_cooldown']:
            decision_reason = "Cooldown period active"
        elif should_handover:
            decision_reason = f"LinUCB improvement: UCB difference {ucb_values['ucb_difference']:.3f}"
        else:
            decision_reason = f"LinUCB insufficient: UCB difference {ucb_values['ucb_difference']:.3f} < threshold"
        
        return {
            'handover_decision': target_ap,
            'decision_reason': decision_reason,
            'ucb_stay': ucb_values['ucb_stay'],
            'ucb_handover': ucb_values['ucb_handover'],
            'ucb_difference': ucb_values['ucb_difference'],
            'action': action,
            'reward': reward
        }
    
    def calculate_distance(self, pos1, pos2):
        """Calculate Euclidean distance between two 3D positions"""
        try:
            x1, y1, z1 = map(float, pos1.split(','))
            x2, y2, z2 = map(float, pos2.split(','))
            return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
        except:
            return 50.0  # Default
    
    def save_model(self, filepath):
        """Save LinUCB model"""
        model_data = {
            'A': self.A,
            'b': self.b,
            'alpha': self.alpha,
            'context_dim': self.context_dim,
            'hysteresis_margin': self.hysteresis_margin,
            'handover_cooldown': self.handover_cooldown,
            'last_handover_time': self.last_handover_time,
            'decision_history': self.decision_history,
            'handover_history': self.handover_history,
            'rewards_history': self.rewards_history
        }
        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)
        print(f"LinUCB model saved to {filepath}")
    
    def load_model(self, filepath):
        """Load LinUCB model"""
        if os.path.exists(filepath):
            with open(filepath, 'rb') as f:
                model_data = pickle.load(f)
            
            # Convert lists back to numpy arrays if needed (from old save format)
            if isinstance(model_data['A'], dict):
                self.A = {
                    0: np.array(model_data['A'][0]) if isinstance(model_data['A'][0], list) else model_data['A'][0],
                    1: np.array(model_data['A'][1]) if isinstance(model_data['A'][1], list) else model_data['A'][1]
                }
                self.b = {
                    0: np.array(model_data['b'][0]).reshape((-1, 1)) if isinstance(model_data['b'][0], list) else model_data['b'][0],
                    1: np.array(model_data['b'][1]).reshape((-1, 1)) if isinstance(model_data['b'][1], list) else model_data['b'][1]
                }
            else:
                self.A = model_data['A']
                self.b = model_data['b']
            
            # PERMANENT FIX: Check if loaded b vectors have zero bias (from old models)
            # If so, re-initialize with competitive values
            b0_is_zero = np.allclose(self.b[0], 0.0)
            b1_is_zero = np.allclose(self.b[1], 0.0)
            if b0_is_zero or b1_is_zero:
                init_value_stay = 0.02
                init_value_handover = 1.0
                if b0_is_zero:
                    self.b[0] = np.ones((self.context_dim, 1)) * init_value_stay
                if b1_is_zero:
                    self.b[1] = np.ones((self.context_dim, 1)) * init_value_handover
                print(f"    🔧 COMPETITIVE RE-INITIALIZATION: Loaded b vectors had zeros")
                print(f"       b[0] re-initialized with {init_value_stay}, b[1] with {init_value_handover} per feature")
                print(f"       This makes handover action competitive from the start")
            
            self.alpha = model_data['alpha']
            self.context_dim = model_data['context_dim']
            self.hysteresis_margin = model_data.get('hysteresis_margin', 2.0)
            self.handover_cooldown = model_data.get('handover_cooldown', 2)
            self.last_handover_time = model_data.get('last_handover_time', {})
            self.decision_history = model_data.get('decision_history', [])
            self.handover_history = model_data.get('handover_history', [])
            self.rewards_history = model_data.get('rewards_history', [])
            print(f"LinUCB model loaded from {filepath}")
            return True
        return False
    
    def get_statistics(self):
        """Get performance statistics"""
        if not self.decision_history:
            return {
                'total_decisions': 0,
                'total_handovers': 0,
                'avg_reward': 0.0
            }
        
        return {
            'total_decisions': len(self.decision_history),
            'total_handovers': len(self.handover_history),
            'handover_rate': len(self.handover_history) / len(self.decision_history) * 100,
            'avg_reward': np.mean(self.rewards_history) if self.rewards_history else 0.0,
            'cumulative_reward': np.sum(self.rewards_history) if self.rewards_history else 0.0,
            'reward_std': np.std(self.rewards_history) if self.rewards_history else 0.0
        }
    
    def print_statistics(self):
        """Print statistics"""
        stats = self.get_statistics()
        print("\n" + "="*60)
        print("LinUCB HANDOVER CONTROLLER STATISTICS")
        print("="*60)
        print(f"Total Decisions: {stats['total_decisions']}")
        print(f"Total Handovers: {stats['total_handovers']}")
        if stats['total_decisions'] > 0:
            print(f"Handover Rate: {stats['handover_rate']:.1f}%")
        print(f"Average Reward: {stats['avg_reward']:.3f}")
        print(f"Cumulative Reward: {stats['cumulative_reward']:.2f}")
        print(f"Reward Std Dev: {stats['reward_std']:.3f}")
        print("="*60 + "\n")

