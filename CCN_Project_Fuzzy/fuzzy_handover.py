"""
Fuzzy Logic Based Handover Controller for SDN Underwater AUV Networks

This module implements a Mamdani Fuzzy Inference System (FIS) for intelligent
handover decisions in underwater acoustic networks using Software-Defined Networking.

The fuzzy controller considers multiple uncertain and time-varying parameters:
- Signal Strength (RSSI)
- Throughput
- Latency  
- Packet Loss
- Residual Energy (simulated based on usage)

Using linguistic variables and IF-THEN fuzzy rules, it computes a fitness score
for each available access point and makes optimal handover decisions.

Reference: FL-SDUAN (Fuzzy Logic-Based Software-Defined Underwater Acoustic Network)
"""

import numpy as np
import math
import pickle
import os
from collections import defaultdict

class FuzzyHandoverController:
    """
    Fuzzy Logic Controller for AUV Handover Decisions
    
    Uses Mamdani Fuzzy Inference System with:
    - 5 input variables (signal, throughput, latency, packet_loss, energy)
    - 1 output variable (fitness)
    - Triangular and trapezoidal membership functions
    - 27 fuzzy rules (3^3 for main factors)
    """
    
    def __init__(self):
        """Initialize Fuzzy Logic Controller with membership functions and rules"""
        
        # Initialize statistics
        self.decision_history = []
        self.handover_history = []
        self.fitness_history = []
        
        # Energy tracking (simulated - decreases with usage)
        self.node_energy = {}  # {auv_name: energy_percentage}
        
        # Define membership functions for each input
        self.setup_membership_functions()
        
        # Define fuzzy rules
        self.setup_fuzzy_rules()
        
    def setup_membership_functions(self):
        """
        Define membership functions for all input and output variables
        
        Linguistic Variables:
        - Signal Strength: Very_Poor, Poor, Fair, Good, Excellent
        - Throughput: Very_Low, Low, Medium, High, Very_High
        - Latency: Very_Low, Low, Medium, High, Very_High
        - Packet_Loss: Very_Low, Low, Medium, High, Very_High
        - Energy: Very_Low, Low, Medium, High, Very_High
        - Fitness (Output): Very_Unfit, Unfit, Moderate, Fit, Very_Fit
        """
        
        # Signal Strength membership functions (-100 to -30 dBm)
        self.signal_mf = {
            'Very_Poor': ('trap', [-100, -100, -85, -75]),
            'Poor': ('tri', [-85, -70, -60]),
            'Fair': ('tri', [-65, -55, -45]),
            'Good': ('tri', [-50, -42, -35]),
            'Excellent': ('trap', [-40, -32, -30, -30])
        }
        
        # Throughput membership functions (0 to 100 Mbps)
        self.throughput_mf = {
            'Very_Low': ('trap', [0, 0, 10, 20]),
            'Low': ('tri', [15, 25, 35]),
            'Medium': ('tri', [30, 45, 60]),
            'High': ('tri', [55, 70, 85]),
            'Very_High': ('trap', [80, 90, 100, 100])
        }
        
        # Latency membership functions (0 to 500 ms)
        self.latency_mf = {
            'Very_Low': ('trap', [0, 0, 20, 50]),
            'Low': ('tri', [30, 75, 120]),
            'Medium': ('tri', [100, 175, 250]),
            'High': ('tri', [225, 325, 425]),
            'Very_High': ('trap', [400, 450, 500, 500])
        }
        
        # Packet Loss membership functions (0 to 100%)
        self.packet_loss_mf = {
            'Very_Low': ('trap', [0, 0, 2, 5]),
            'Low': ('tri', [3, 10, 20]),
            'Medium': ('tri', [15, 35, 55]),
            'High': ('tri', [50, 70, 90]),
            'Very_High': ('trap', [85, 95, 100, 100])
        }
        
        # Residual Energy membership functions (0 to 100%)
        self.energy_mf = {
            'Very_Low': ('trap', [0, 0, 10, 20]),
            'Low': ('tri', [15, 30, 45]),
            'Medium': ('tri', [40, 55, 70]),
            'High': ('tri', [65, 80, 90]),
            'Very_High': ('trap', [85, 92, 100, 100])
        }
        
        # Fitness (Output) membership functions (0 to 100)
        self.fitness_mf = {
            'Very_Unfit': ('trap', [0, 0, 15, 25]),
            'Unfit': ('tri', [20, 35, 50]),
            'Moderate': ('tri', [45, 55, 65]),
            'Fit': ('tri', [60, 75, 85]),
            'Very_Fit': ('trap', [80, 90, 100, 100])
        }
    
    def setup_fuzzy_rules(self):
        """
        Define fuzzy IF-THEN rules for handover decision
        
        Rules follow the pattern:
        IF Signal IS X AND Throughput IS Y AND Energy IS Z THEN Fitness IS W
        
        Total: 125 possible combinations (5^3), but we define key rules
        and use default reasoning for others
        """
        
        # Fuzzy rules: (signal, throughput, latency, packet_loss, energy) -> fitness
        self.fuzzy_rules = [
            # Excellent conditions
            (['Excellent', 'Very_High', 'Very_Low', 'Very_Low', 'Very_High'], 'Very_Fit'),
            (['Excellent', 'High', 'Very_Low', 'Very_Low', 'High'], 'Very_Fit'),
            (['Good', 'Very_High', 'Low', 'Very_Low', 'Very_High'], 'Very_Fit'),
            
            # Good conditions
            (['Good', 'High', 'Low', 'Low', 'High'], 'Fit'),
            (['Good', 'Medium', 'Medium', 'Low', 'High'], 'Fit'),
            (['Fair', 'High', 'Low', 'Low', 'Very_High'], 'Fit'),
            (['Excellent', 'Medium', 'Medium', 'Low', 'Medium'], 'Fit'),
            
            # Moderate conditions
            (['Fair', 'Medium', 'Medium', 'Medium', 'Medium'], 'Moderate'),
            (['Good', 'Low', 'Medium', 'Medium', 'Medium'], 'Moderate'),
            (['Fair', 'Medium', 'Low', 'Low', 'High'], 'Moderate'),
            (['Poor', 'High', 'Low', 'Low', 'Very_High'], 'Moderate'),
            
            # Poor conditions
            (['Poor', 'Low', 'High', 'High', 'Low'], 'Unfit'),
            (['Fair', 'Low', 'High', 'Medium', 'Low'], 'Unfit'),
            (['Poor', 'Medium', 'Medium', 'High', 'Medium'], 'Unfit'),
            
            # Very poor conditions
            (['Very_Poor', 'Very_Low', 'Very_High', 'Very_High', 'Very_Low'], 'Very_Unfit'),
            (['Very_Poor', 'Low', 'High', 'High', 'Low'], 'Very_Unfit'),
            (['Poor', 'Very_Low', 'Very_High', 'High', 'Very_Low'], 'Very_Unfit'),
            
            # Energy-critical rules (low energy reduces fitness)
            (['Excellent', 'Very_High', 'Very_Low', 'Very_Low', 'Very_Low'], 'Unfit'),
            (['Good', 'High', 'Low', 'Low', 'Low'], 'Unfit'),
            
            # Mixed conditions - signal dominates
            (['Excellent', 'Low', 'Medium', 'Low', 'Medium'], 'Fit'),
            (['Good', 'Low', 'Low', 'Very_Low', 'Very_High'], 'Fit'),
            (['Fair', 'Very_High', 'Low', 'Very_Low', 'High'], 'Fit'),
            
            # Latency-critical rules
            (['Good', 'High', 'Very_High', 'Low', 'High'], 'Moderate'),
            (['Fair', 'Medium', 'Very_High', 'Low', 'Medium'], 'Unfit'),
            
            # Packet loss critical rules
            (['Good', 'High', 'Low', 'Very_High', 'High'], 'Moderate'),
            (['Fair', 'Medium', 'Medium', 'Very_High', 'Medium'], 'Unfit'),
            
            # Balanced poor conditions
            (['Poor', 'Medium', 'High', 'Medium', 'Medium'], 'Unfit'),
        ]
    
    def triangular_mf(self, x, params):
        """
        Triangular membership function
        
        Args:
            x: Input value
            params: [a, b, c] where a <= b <= c
                    a: left foot
                    b: peak
                    c: right foot
        
        Returns:
            Membership degree [0, 1]
        """
        a, b, c = params
        if x <= a or x >= c:
            return 0.0
        elif a < x <= b:
            return (x - a) / (b - a)
        else:  # b < x < c
            return (c - x) / (c - b)
    
    def trapezoidal_mf(self, x, params):
        """
        Trapezoidal membership function
        
        Args:
            x: Input value
            params: [a, b, c, d] where a <= b <= c <= d
                    a: left foot
                    b: left shoulder
                    c: right shoulder
                    d: right foot
        
        Returns:
            Membership degree [0, 1]
        """
        a, b, c, d = params
        if x <= a or x >= d:
            return 0.0
        elif a < x < b:
            return (x - a) / (b - a)
        elif b <= x <= c:
            return 1.0
        else:  # c < x < d
            return (d - x) / (d - c)
    
    def fuzzify(self, value, membership_functions):
        """
        Fuzzification: Convert crisp input to fuzzy linguistic variables
        
        Args:
            value: Crisp input value
            membership_functions: Dictionary of membership functions
        
        Returns:
            Dictionary of {linguistic_term: membership_degree}
        """
        fuzzy_values = {}
        for term, (mf_type, params) in membership_functions.items():
            if mf_type == 'tri':
                fuzzy_values[term] = self.triangular_mf(value, params)
            elif mf_type == 'trap':
                fuzzy_values[term] = self.trapezoidal_mf(value, params)
        return fuzzy_values
    
    def apply_fuzzy_rules(self, fuzzy_inputs):
        """
        Apply fuzzy IF-THEN rules using Mamdani inference
        
        Args:
            fuzzy_inputs: Dictionary of fuzzified inputs
        
        Returns:
            Aggregated fuzzy output
        """
        # Initialize output fuzzy set
        output_fuzzy = {term: 0.0 for term in self.fitness_mf.keys()}
        
        # Apply each rule
        for rule_inputs, rule_output in self.fuzzy_rules:
            # Calculate rule firing strength (minimum of antecedents)
            signal_term, throughput_term, latency_term, loss_term, energy_term = rule_inputs
            
            firing_strength = min(
                fuzzy_inputs['signal'].get(signal_term, 0),
                fuzzy_inputs['throughput'].get(throughput_term, 0),
                fuzzy_inputs['latency'].get(latency_term, 0),
                fuzzy_inputs['packet_loss'].get(loss_term, 0),
                fuzzy_inputs['energy'].get(energy_term, 0)
            )
            
            # Update output fuzzy set (maximum aggregation)
            output_fuzzy[rule_output] = max(output_fuzzy[rule_output], firing_strength)
        
        return output_fuzzy
    
    def defuzzify(self, fuzzy_output):
        """
        Defuzzification: Convert fuzzy output to crisp value
        Uses Center of Gravity (CoG) method
        
        Args:
            fuzzy_output: Dictionary of {linguistic_term: membership_degree}
        
        Returns:
            Crisp fitness value [0, 100]
        """
        numerator = 0.0
        denominator = 0.0
        
        # Sample points for integration
        x_range = np.linspace(0, 100, 1000)
        
        for x in x_range:
            # Calculate membership at this point
            membership_at_x = 0.0
            
            for term, activation_level in fuzzy_output.items():
                if activation_level > 0:
                    mf_type, params = self.fitness_mf[term]
                    if mf_type == 'tri':
                        mf_value = self.triangular_mf(x, params)
                    else:  # trap
                        mf_value = self.trapezoidal_mf(x, params)
                    
                    # Apply activation level (clipping)
                    membership_at_x = max(membership_at_x, min(activation_level, mf_value))
            
            numerator += x * membership_at_x
            denominator += membership_at_x
        
        if denominator == 0:
            return 50.0  # Default moderate fitness
        
        return numerator / denominator
    
    def calculate_distance(self, pos1, pos2):
        """Calculate Euclidean distance between two 3D positions"""
        x1, y1, z1 = map(float, pos1.split(','))
        x2, y2, z2 = map(float, pos2.split(','))
        return math.sqrt((x2-x1)**2 + (y2-y1)**2 + (z2-z1)**2)
    
    def extract_signal_strength(self, signal_level_str):
        """Extract numerical signal strength from string"""
        try:
            return float(signal_level_str.replace(' dBm', '').strip())
        except:
            return -100.0
    
    def update_node_energy(self, node_name, usage=0.5):
        """
        Update node energy based on usage
        
        Args:
            node_name: Node identifier
            usage: Energy consumed this cycle (percentage)
        """
        if node_name not in self.node_energy:
            self.node_energy[node_name] = 100.0  # Start with full energy
        
        # Decrease energy
        self.node_energy[node_name] = max(0, self.node_energy[node_name] - usage)
    
    def get_node_energy(self, node_name):
        """Get current energy level of a node"""
        if node_name not in self.node_energy:
            self.node_energy[node_name] = 100.0
        return self.node_energy[node_name]
    
    def compute_fitness(self, metrics, node_name):
        """
        Compute fitness score for an AP using fuzzy logic
        
        Args:
            metrics: Network metrics dictionary
            node_name: Node/AP name
        
        Returns:
            fitness_score: Crisp fitness value [0, 100]
        """
        # Extract metrics
        signal = self.extract_signal_strength(metrics.get('Signal_Level', '-100 dBm'))
        throughput = float(metrics.get('Throughput', 0))
        latency = float(metrics.get('Latency', 1000))
        packet_loss = float(metrics.get('Packet_Loss', 100))
        energy = self.get_node_energy(node_name)
        
        # Fuzzify inputs
        fuzzy_inputs = {
            'signal': self.fuzzify(signal, self.signal_mf),
            'throughput': self.fuzzify(throughput, self.throughput_mf),
            'latency': self.fuzzify(latency, self.latency_mf),
            'packet_loss': self.fuzzify(packet_loss, self.packet_loss_mf),
            'energy': self.fuzzify(energy, self.energy_mf)
        }
        
        # Apply fuzzy rules
        fuzzy_output = self.apply_fuzzy_rules(fuzzy_inputs)
        
        # Defuzzify to get crisp fitness score
        fitness_score = self.defuzzify(fuzzy_output)
        
        # Update energy (transmission costs energy)
        self.update_node_energy(node_name, usage=0.3)
        
        return fitness_score, fuzzy_inputs, fuzzy_output
    
    def decide_handover(self, current_metrics, alternative_metrics, current_ap, alternative_ap):
        """
        Decide whether to perform handover using fuzzy logic
        
        Args:
            current_metrics: Metrics for current AP
            alternative_metrics: Metrics for alternative AP
            current_ap: Current AP name
            alternative_ap: Alternative AP name
        
        Returns:
            tuple: (should_handover, target_ap, fitness_current, fitness_alternative, decision_info)
        """
        # Compute fitness for both APs
        fitness_current, fuzzy_current, output_current = self.compute_fitness(current_metrics, current_ap)
        fitness_alternative, fuzzy_alt, output_alt = self.compute_fitness(alternative_metrics, alternative_ap)
        
        # Decision: Handover if alternative is significantly better
        # Apply hysteresis to avoid ping-pong effect
        # Load hysteresis threshold from config.json
        try:
            import os
            import sys
            import json
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if parent_dir not in sys.path:
                sys.path.insert(0, parent_dir)
            from shared_config_loader import get_fuzzy_config, load_config
            config = load_config()
            fuzzy_config = get_fuzzy_config(config)
            HYSTERESIS_THRESHOLD = fuzzy_config.get('hysteresis_threshold', 5.0)
        except Exception as e:
            # Fallback to default if config loading fails
            HYSTERESIS_THRESHOLD = 5.0
        
        should_handover = fitness_alternative > (fitness_current + HYSTERESIS_THRESHOLD)
        target_ap = alternative_ap if should_handover else current_ap
        
        # Store decision info
        decision_info = {
            'fitness_current': fitness_current,
            'fitness_alternative': fitness_alternative,
            'should_handover': should_handover,
            'fitness_difference': fitness_alternative - fitness_current,
            'fuzzy_inputs_current': {k: {kk: float(vv) for kk, vv in v.items()} 
                                    for k, v in fuzzy_current.items()},
            'fuzzy_inputs_alternative': {k: {kk: float(vv) for kk, vv in v.items()} 
                                        for k, v in fuzzy_alt.items()}
        }
        
        # Log decision
        self.decision_history.append(decision_info)
        
        if should_handover:
            self.handover_history.append({
                'from_ap': current_ap,
                'to_ap': alternative_ap,
                'fitness_gain': fitness_alternative - fitness_current
            })
        
        self.fitness_history.append({
            'current': fitness_current,
            'alternative': fitness_alternative
        })
        
        return should_handover, target_ap, fitness_current, fitness_alternative, decision_info
    
    def make_decision(self, auv, ROVs, auv_dict_info, auv_position=None, rov_positions=None, current_time=None):
        """
        Make handover decision using Fuzzy Logic
        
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
        
        # Use current metrics for both (in real scenario, would probe alternative AP)
        current_metrics = auv_dict_info.copy()
        alternative_metrics = auv_dict_info.copy()  # Simplified - use same metrics
        
        # Make fuzzy logic decision
        should_handover, target_ap, fitness_current, fitness_alternative, decision_info = \
            self.decide_handover(current_metrics, alternative_metrics, current_ap, alternative_ap)
        
        # Build decision reason
        if should_handover:
            decision_reason = f"Fuzzy fitness improvement: {decision_info['fitness_difference']:.2f}"
        else:
            decision_reason = f"Fuzzy fitness insufficient: {decision_info['fitness_difference']:.2f} < threshold"
        
        return {
            'handover_decision': target_ap,
            'decision_reason': decision_reason,
            'fitness_current': fitness_current,
            'fitness_alternative': fitness_alternative,
            'fitness_difference': decision_info['fitness_difference']
        }
    
    def save_model(self, filepath):
        """Save fuzzy controller state"""
        model_data = {
            'node_energy': self.node_energy,
            'decision_history': self.decision_history,
            'handover_history': self.handover_history,
            'fitness_history': self.fitness_history
        }
        with open(filepath, 'wb') as f:
            pickle.dump(model_data, f)
        print(f"Fuzzy controller state saved to {filepath}")
    
    def load_model(self, filepath):
        """Load fuzzy controller state"""
        if os.path.exists(filepath):
            with open(filepath, 'rb') as f:
                model_data = pickle.load(f)
            self.node_energy = model_data.get('node_energy', {})
            self.decision_history = model_data.get('decision_history', [])
            self.handover_history = model_data.get('handover_history', [])
            self.fitness_history = model_data.get('fitness_history', [])
            print(f"Fuzzy controller state loaded from {filepath}")
            return True
        return False
    
    def get_statistics(self):
        """Get controller statistics"""
        if not self.decision_history:
            return {
                'total_decisions': 0,
                'total_handovers': 0,
                'avg_fitness_current': 0,
                'avg_fitness_alternative': 0
            }
        
        fitness_curr = [h['current'] for h in self.fitness_history]
        fitness_alt = [h['alternative'] for h in self.fitness_history]
        
        return {
            'total_decisions': len(self.decision_history),
            'total_handovers': len(self.handover_history),
            'handover_rate': len(self.handover_history) / len(self.decision_history) * 100,
            'avg_fitness_current': np.mean(fitness_curr) if fitness_curr else 0,
            'avg_fitness_alternative': np.mean(fitness_alt) if fitness_alt else 0,
            'avg_fitness_gain': np.mean([h['fitness_gain'] for h in self.handover_history]) if self.handover_history else 0
        }
    
    def print_statistics(self):
        """Print controller statistics"""
        stats = self.get_statistics()
        print("\n" + "="*60)
        print("FUZZY LOGIC HANDOVER CONTROLLER STATISTICS")
        print("="*60)
        print(f"Total Decisions Made: {stats['total_decisions']}")
        print(f"Total Handovers: {stats['total_handovers']}")
        if stats['total_decisions'] > 0:
            print(f"Handover Rate: {stats['handover_rate']:.1f}%")
        print(f"Avg Fitness (Current AP): {stats['avg_fitness_current']:.2f}")
        print(f"Avg Fitness (Alternative AP): {stats['avg_fitness_alternative']:.2f}")
        if stats['total_handovers'] > 0:
            print(f"Avg Fitness Gain from Handover: {stats['avg_fitness_gain']:.2f}")
        print("="*60 + "\n")

