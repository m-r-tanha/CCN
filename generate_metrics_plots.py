#!/usr/bin/env python3
"""
Generate Metrics Plots Script

Automatically generates metrics visualization plots for all simulation results.
Creates subplots showing metrics over time steps.
"""

import os
import sys
from metrics_visualizer import MetricsVisualizer
import glob

def find_metrics_files():
    """
    Find all metrics JSON files in Results/logs directory.
    
    Returns:
        dict: {project_name: metrics_file_path}
    """
    metrics_files = {}
    results_logs = "Results/logs"
    
    if not os.path.exists(results_logs):
        print(f"❌ Results/logs directory not found: {results_logs}")
        return metrics_files
    
    # Find all Metrics_*.json files
    pattern = os.path.join(results_logs, "**", "Metrics_*.json")
    found_files = glob.glob(pattern, recursive=True)
    
    for file_path in found_files:
        # Extract project name from path
        parts = file_path.split(os.sep)
        if 'Results' in parts and 'logs' in parts:
            idx = parts.index('logs')
            if idx + 1 < len(parts):
                project_name = parts[idx + 1]
                # Get method name from filename
                filename = os.path.basename(file_path)
                method_name = filename.replace('Metrics_', '').replace('.json', '')
                key = f"{project_name}_{method_name}"
                metrics_files[key] = file_path
    
    return metrics_files

def generate_plots_for_method(metrics_file, output_dir=None):
    """
    Generate all standard metrics plots for a method.
    
    Args:
        metrics_file: Path to metrics JSON file
        output_dir: Output directory (default: Results/images/{project_name}/)
    
    Returns:
        list: Paths to generated plot files
    """
    if not os.path.exists(metrics_file):
        print(f"❌ Metrics file not found: {metrics_file}")
        return []
    
    # Extract project name from file path
    parts = metrics_file.split(os.sep)
    if 'logs' in parts:
        idx = parts.index('logs')
        if idx + 1 < len(parts):
            project_name = parts[idx + 1]
        else:
            project_name = "Unknown"
    else:
        project_name = "Unknown"
    
    # Set output directory
    if output_dir is None:
        output_dir = os.path.join("Results", "images", project_name)
    os.makedirs(output_dir, exist_ok=True)
    
    # Get method name from filename
    filename = os.path.basename(metrics_file)
    method_name = filename.replace('Metrics_', '').replace('.json', '')
    
    print(f"\n{'='*70}")
    print(f"Generating plots for: {project_name} - {method_name}")
    print(f"{'='*70}")
    
    visualizer = MetricsVisualizer(metrics_file)
    generated_files = []
    
    # Plot 1: Standard network metrics
    print("\n1. Generating standard metrics plot...")
    standard_metrics = ['Throughput', 'Latency', 'Packet_Loss', 'Signal_Level']
    
    # For ROV Measurement, also include ROV-side metrics if available
    if 'ROV_Measurement' in project_name or 'rov_measurement' in project_name.lower():
        # Try to include ROV-side metrics
        try:
            # Check if ROV metrics are available
            test_data = visualizer.load_metrics()
            if test_data:
                # Add ROV-specific metrics if they exist
                rov_metrics = ['Throughput_Actual_ROV', 'Throughput_Efficiency', 'BER_ROV']
                available_rov_metrics = [m for m in rov_metrics if any(
                    any(m in str(v) for v in (auv_data.values() if isinstance(auv_data, dict) else []))
                    for auv_data in test_data.values()
                )]
                if available_rov_metrics:
                    standard_metrics.extend(available_rov_metrics[:2])  # Add up to 2 ROV metrics
        except:
            pass
    
    output_file = os.path.join(output_dir, f'{method_name}_metrics.png')
    try:
        visualizer.plot_metrics_subplots(
            metric_names=standard_metrics,
            save_path=output_file,
            title=f'{method_name.replace("_", " ").title()} Method: Network Metrics'
        )
        generated_files.append(output_file)
        print(f"   ✓ Saved: {output_file}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Plot 2: Distance and handovers
    print("\n2. Generating distance and handover plot...")
    output_file = os.path.join(output_dir, f'{method_name}_distance_handovers.png')
    try:
        visualizer.plot_distance_and_handovers(
            save_path=output_file
        )
        generated_files.append(output_file)
        print(f"   ✓ Saved: {output_file}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Plot 3: Extended metrics (if available)
    print("\n3. Generating extended metrics plot...")
    extended_metrics = ['Throughput', 'Latency', 'Packet_Loss', 'Jitter', 'distance_to_current_ap']
    
    # For ROV Measurement, add hybrid metrics
    if 'ROV_Measurement' in project_name or 'rov_measurement' in project_name.lower():
        extended_metrics.extend(['Throughput_Actual_ROV', 'Throughput_Theoretical', 'Throughput_Efficiency', 'BER_ROV', 'Packet_Loss_ROV'])
    
    output_file = os.path.join(output_dir, f'{method_name}_extended_metrics.png')
    try:
        visualizer.plot_metrics_subplots(
            metric_names=extended_metrics,
            save_path=output_file,
            title=f'{method_name.replace("_", " ").title()} Method: Extended Metrics'
        )
        generated_files.append(output_file)
        print(f"   ✓ Saved: {output_file}")
    except Exception as e:
        print(f"   ⚠️  Some metrics may not be available: {e}")
    
    # Plot 4: ROV Measurement specific - Hybrid comparison (if ROV Measurement)
    if 'ROV_Measurement' in project_name or 'rov_measurement' in project_name.lower():
        print("\n4. Generating hybrid metrics comparison plot...")
        hybrid_metrics = ['Throughput_Actual_ROV', 'Throughput_Theoretical', 'Throughput_Efficiency']
        output_file = os.path.join(output_dir, f'{method_name}_hybrid_comparison.png')
        try:
            visualizer.plot_metrics_subplots(
                metric_names=hybrid_metrics,
                save_path=output_file,
                title=f'{method_name.replace("_", " ").title()} Method: Hybrid Metrics (AUV vs ROV)'
            )
            generated_files.append(output_file)
            print(f"   ✓ Saved: {output_file}")
        except Exception as e:
            print(f"   ⚠️  Hybrid metrics may not be available: {e}")
    
    return generated_files

def generate_comparison_plots():
    """
    Generate comparison plots across different methods.
    """
    metrics_files = find_metrics_files()
    
    if len(metrics_files) < 2:
        print("⚠️  Need at least 2 methods for comparison")
        return
    
    print(f"\n{'='*70}")
    print("Generating Method Comparison Plots")
    print(f"{'='*70}")
    
    # Group by project
    projects = {}
    for key, file_path in metrics_files.items():
        parts = key.split('_', 1)
        project = parts[0] if len(parts) > 0 else "Unknown"
        if project not in projects:
            projects[project] = {}
        method_name = parts[1] if len(parts) > 1 else "Unknown"
        projects[project][method_name] = file_path
    
    # Generate comparison for each project
    for project_name, methods in projects.items():
        if len(methods) < 2:
            continue
        
        print(f"\nComparing methods in {project_name}: {list(methods.keys())}")
        
        # Use first method's visualizer for comparison
        first_method = list(methods.keys())[0]
        visualizer = MetricsVisualizer(methods[first_method])
        
        output_dir = os.path.join("Results", "images", "comparison")
        os.makedirs(output_dir, exist_ok=True)
        
        # Compare for auv1
        output_file = os.path.join(output_dir, f'{project_name}_comparison_auv1.png')
        try:
            visualizer.plot_comparison(
                metrics_files=methods,
                metric_names=['Throughput', 'Latency', 'Packet_Loss'],
                auv_name='auv1',
                save_path=output_file
            )
            print(f"   ✓ Saved: {output_file}")
        except Exception as e:
            print(f"   ❌ Error: {e}")

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Generate metrics visualization plots')
    parser.add_argument('--metrics-file', type=str, default=None,
                       help='Specific metrics JSON file to plot (default: all found)')
    parser.add_argument('--project', type=str, default=None,
                       help='Specific project to plot (default: all)')
    parser.add_argument('--method', type=str, default=None,
                       help='Specific method to plot (default: all)')
    parser.add_argument('--comparison', action='store_true',
                       help='Generate comparison plots across methods')
    parser.add_argument('--output-dir', type=str, default=None,
                       help='Output directory (default: Results/images/{project_name}/)')
    
    args = parser.parse_args()
    
    print("="*70)
    print("METRICS VISUALIZATION PLOT GENERATOR")
    print("="*70)
    
    if args.metrics_file:
        # Plot specific file
        generate_plots_for_method(args.metrics_file, args.output_dir)
    else:
        # Find and plot all metrics files
        metrics_files = find_metrics_files()
        
        if not metrics_files:
            print("❌ No metrics files found in Results/logs/")
            return
        
        print(f"\nFound {len(metrics_files)} metrics file(s):")
        for key, file_path in sorted(metrics_files.items()):
            print(f"  - {key}: {file_path}")
        
        # Filter if project/method specified
        filtered_files = {}
        for key, file_path in metrics_files.items():
            parts = key.split('_', 1)
            project = parts[0] if len(parts) > 0 else ""
            method = parts[1] if len(parts) > 1 else ""
            
            if args.project and project != args.project:
                continue
            if args.method and method != args.method:
                continue
            
            filtered_files[key] = file_path
        
        if not filtered_files:
            print("❌ No files match the specified filters")
            return
        
        # Generate plots for each file
        all_generated = []
        for key, file_path in filtered_files.items():
            generated = generate_plots_for_method(file_path, args.output_dir)
            all_generated.extend(generated)
        
        print(f"\n{'='*70}")
        print(f"Generated {len(all_generated)} plot file(s)")
        print(f"{'='*70}")
        
        # Generate comparison plots if requested
        if args.comparison:
            generate_comparison_plots()

if __name__ == '__main__':
    main()



Generate Metrics Plots Script

Automatically generates metrics visualization plots for all simulation results.
Creates subplots showing metrics over time steps.
"""

import os
import sys
from metrics_visualizer import MetricsVisualizer
import glob

def find_metrics_files():
    """
    Find all metrics JSON files in Results/logs directory.
    
    Returns:
        dict: {project_name: metrics_file_path}
    """
    metrics_files = {}
    results_logs = "Results/logs"
    
    if not os.path.exists(results_logs):
        print(f"❌ Results/logs directory not found: {results_logs}")
        return metrics_files
    
    # Find all Metrics_*.json files
    pattern = os.path.join(results_logs, "**", "Metrics_*.json")
    found_files = glob.glob(pattern, recursive=True)
    
    for file_path in found_files:
        # Extract project name from path
        parts = file_path.split(os.sep)
        if 'Results' in parts and 'logs' in parts:
            idx = parts.index('logs')
            if idx + 1 < len(parts):
                project_name = parts[idx + 1]
                # Get method name from filename
                filename = os.path.basename(file_path)
                method_name = filename.replace('Metrics_', '').replace('.json', '')
                key = f"{project_name}_{method_name}"
                metrics_files[key] = file_path
    
    return metrics_files

def generate_plots_for_method(metrics_file, output_dir=None):
    """
    Generate all standard metrics plots for a method.
    
    Args:
        metrics_file: Path to metrics JSON file
        output_dir: Output directory (default: Results/images/{project_name}/)
    
    Returns:
        list: Paths to generated plot files
    """
    if not os.path.exists(metrics_file):
        print(f"❌ Metrics file not found: {metrics_file}")
        return []
    
    # Extract project name from file path
    parts = metrics_file.split(os.sep)
    if 'logs' in parts:
        idx = parts.index('logs')
        if idx + 1 < len(parts):
            project_name = parts[idx + 1]
        else:
            project_name = "Unknown"
    else:
        project_name = "Unknown"
    
    # Set output directory
    if output_dir is None:
        output_dir = os.path.join("Results", "images", project_name)
    os.makedirs(output_dir, exist_ok=True)
    
    # Get method name from filename
    filename = os.path.basename(metrics_file)
    method_name = filename.replace('Metrics_', '').replace('.json', '')
    
    print(f"\n{'='*70}")
    print(f"Generating plots for: {project_name} - {method_name}")
    print(f"{'='*70}")
    
    visualizer = MetricsVisualizer(metrics_file)
    generated_files = []
    
    # Plot 1: Standard network metrics
    print("\n1. Generating standard metrics plot...")
    standard_metrics = ['Throughput', 'Latency', 'Packet_Loss', 'Signal_Level']
    
    # For ROV Measurement, also include ROV-side metrics if available
    if 'ROV_Measurement' in project_name or 'rov_measurement' in project_name.lower():
        # Try to include ROV-side metrics
        try:
            # Check if ROV metrics are available
            test_data = visualizer.load_metrics()
            if test_data:
                # Add ROV-specific metrics if they exist
                rov_metrics = ['Throughput_Actual_ROV', 'Throughput_Efficiency', 'BER_ROV']
                available_rov_metrics = [m for m in rov_metrics if any(
                    any(m in str(v) for v in (auv_data.values() if isinstance(auv_data, dict) else []))
                    for auv_data in test_data.values()
                )]
                if available_rov_metrics:
                    standard_metrics.extend(available_rov_metrics[:2])  # Add up to 2 ROV metrics
        except:
            pass
    
    output_file = os.path.join(output_dir, f'{method_name}_metrics.png')
    try:
        visualizer.plot_metrics_subplots(
            metric_names=standard_metrics,
            save_path=output_file,
            title=f'{method_name.replace("_", " ").title()} Method: Network Metrics'
        )
        generated_files.append(output_file)
        print(f"   ✓ Saved: {output_file}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Plot 2: Distance and handovers
    print("\n2. Generating distance and handover plot...")
    output_file = os.path.join(output_dir, f'{method_name}_distance_handovers.png')
    try:
        visualizer.plot_distance_and_handovers(
            save_path=output_file
        )
        generated_files.append(output_file)
        print(f"   ✓ Saved: {output_file}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Plot 3: Extended metrics (if available)
    print("\n3. Generating extended metrics plot...")
    extended_metrics = ['Throughput', 'Latency', 'Packet_Loss', 'Jitter', 'distance_to_current_ap']
    
    # For ROV Measurement, add hybrid metrics
    if 'ROV_Measurement' in project_name or 'rov_measurement' in project_name.lower():
        extended_metrics.extend(['Throughput_Actual_ROV', 'Throughput_Theoretical', 'Throughput_Efficiency', 'BER_ROV', 'Packet_Loss_ROV'])
    
    output_file = os.path.join(output_dir, f'{method_name}_extended_metrics.png')
    try:
        visualizer.plot_metrics_subplots(
            metric_names=extended_metrics,
            save_path=output_file,
            title=f'{method_name.replace("_", " ").title()} Method: Extended Metrics'
        )
        generated_files.append(output_file)
        print(f"   ✓ Saved: {output_file}")
    except Exception as e:
        print(f"   ⚠️  Some metrics may not be available: {e}")
    
    # Plot 4: ROV Measurement specific - Hybrid comparison (if ROV Measurement)
    if 'ROV_Measurement' in project_name or 'rov_measurement' in project_name.lower():
        print("\n4. Generating hybrid metrics comparison plot...")
        hybrid_metrics = ['Throughput_Actual_ROV', 'Throughput_Theoretical', 'Throughput_Efficiency']
        output_file = os.path.join(output_dir, f'{method_name}_hybrid_comparison.png')
        try:
            visualizer.plot_metrics_subplots(
                metric_names=hybrid_metrics,
                save_path=output_file,
                title=f'{method_name.replace("_", " ").title()} Method: Hybrid Metrics (AUV vs ROV)'
            )
            generated_files.append(output_file)
            print(f"   ✓ Saved: {output_file}")
        except Exception as e:
            print(f"   ⚠️  Hybrid metrics may not be available: {e}")
    
    return generated_files

def generate_comparison_plots():
    """
    Generate comparison plots across different methods.
    """
    metrics_files = find_metrics_files()
    
    if len(metrics_files) < 2:
        print("⚠️  Need at least 2 methods for comparison")
        return
    
    print(f"\n{'='*70}")
    print("Generating Method Comparison Plots")
    print(f"{'='*70}")
    
    # Group by project
    projects = {}
    for key, file_path in metrics_files.items():
        parts = key.split('_', 1)
        project = parts[0] if len(parts) > 0 else "Unknown"
        if project not in projects:
            projects[project] = {}
        method_name = parts[1] if len(parts) > 1 else "Unknown"
        projects[project][method_name] = file_path
    
    # Generate comparison for each project
    for project_name, methods in projects.items():
        if len(methods) < 2:
            continue
        
        print(f"\nComparing methods in {project_name}: {list(methods.keys())}")
        
        # Use first method's visualizer for comparison
        first_method = list(methods.keys())[0]
        visualizer = MetricsVisualizer(methods[first_method])
        
        output_dir = os.path.join("Results", "images", "comparison")
        os.makedirs(output_dir, exist_ok=True)
        
        # Compare for auv1
        output_file = os.path.join(output_dir, f'{project_name}_comparison_auv1.png')
        try:
            visualizer.plot_comparison(
                metrics_files=methods,
                metric_names=['Throughput', 'Latency', 'Packet_Loss'],
                auv_name='auv1',
                save_path=output_file
            )
            print(f"   ✓ Saved: {output_file}")
        except Exception as e:
            print(f"   ❌ Error: {e}")

def main():
    """Main function"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Generate metrics visualization plots')
    parser.add_argument('--metrics-file', type=str, default=None,
                       help='Specific metrics JSON file to plot (default: all found)')
    parser.add_argument('--project', type=str, default=None,
                       help='Specific project to plot (default: all)')
    parser.add_argument('--method', type=str, default=None,
                       help='Specific method to plot (default: all)')
    parser.add_argument('--comparison', action='store_true',
                       help='Generate comparison plots across methods')
    parser.add_argument('--output-dir', type=str, default=None,
                       help='Output directory (default: Results/images/{project_name}/)')
    
    args = parser.parse_args()
    
    print("="*70)
    print("METRICS VISUALIZATION PLOT GENERATOR")
    print("="*70)
    
    if args.metrics_file:
        # Plot specific file
        generate_plots_for_method(args.metrics_file, args.output_dir)
    else:
        # Find and plot all metrics files
        metrics_files = find_metrics_files()
        
        if not metrics_files:
            print("❌ No metrics files found in Results/logs/")
            return
        
        print(f"\nFound {len(metrics_files)} metrics file(s):")
        for key, file_path in sorted(metrics_files.items()):
            print(f"  - {key}: {file_path}")
        
        # Filter if project/method specified
        filtered_files = {}
        for key, file_path in metrics_files.items():
            parts = key.split('_', 1)
            project = parts[0] if len(parts) > 0 else ""
            method = parts[1] if len(parts) > 1 else ""
            
            if args.project and project != args.project:
                continue
            if args.method and method != args.method:
                continue
            
            filtered_files[key] = file_path
        
        if not filtered_files:
            print("❌ No files match the specified filters")
            return
        
        # Generate plots for each file
        all_generated = []
        for key, file_path in filtered_files.items():
            generated = generate_plots_for_method(file_path, args.output_dir)
            all_generated.extend(generated)
        
        print(f"\n{'='*70}")
        print(f"Generated {len(all_generated)} plot file(s)")
        print(f"{'='*70}")
        
        # Generate comparison plots if requested
        if args.comparison:
            generate_comparison_plots()

if __name__ == '__main__':
    main()

