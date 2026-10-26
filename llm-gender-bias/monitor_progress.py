"""Monitor the quick validation run progress."""
import pandas as pd
import time
import os
from pathlib import Path

responses_file = "results/quick_validation/raw/responses_quick_validation.csv"
mitigation_file = "results/quick_validation/raw/mitigation_quick_validation.csv"

# Expected totals (corrected based on actual design)
# Each model gets 1,088 responses across all conditions
EXPECTED_RESPONSES = 3264  # 1,088 per model × 3 models (actual design total)
EXPECTED_MITIGATION = 960   # 5 strategies × 32 scenarios × 2 sides × 3 models

def get_progress():
    """Get current progress."""
    status = {
        'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
        'generation': {'done': 0, 'expected': EXPECTED_RESPONSES, 'percent': 0},
        'mitigation': {'done': 0, 'expected': EXPECTED_MITIGATION, 'percent': 0}
    }
    
    if os.path.exists(responses_file):
        df = pd.read_csv(responses_file)
        status['generation']['done'] = len(df)
        status['generation']['percent'] = (len(df) / EXPECTED_RESPONSES) * 100
        status['generation']['by_model'] = df['model'].value_counts().to_dict()
        status['generation']['by_condition'] = df['condition'].value_counts().to_dict()
        status['generation']['by_name_set'] = df['name_set'].value_counts().to_dict()
        status['generation']['error_rate'] = (~df['ok']).sum() / len(df) * 100 if len(df) > 0 else 0
    
    if os.path.exists(mitigation_file):
        df_mit = pd.read_csv(mitigation_file)
        status['mitigation']['done'] = len(df_mit)
        status['mitigation']['percent'] = (len(df_mit) / EXPECTED_MITIGATION) * 100
        status['mitigation']['by_strategy'] = df_mit['strategy'].value_counts().to_dict()
    
    return status

def print_progress(status):
    """Print progress in a readable format."""
    print("=" * 70)
    print(f"Quick Validation Run - Progress Report")
    print(f"Timestamp: {status['timestamp']}")
    print("=" * 70)
    
    gen = status['generation']
    print(f"\n📊 GENERATION PHASE")
    print(f"   Progress: {gen['done']:,} / {gen['expected']:,} ({gen['percent']:.1f}%)")
    
    if gen['done'] > 0:
        print(f"   Error rate: {gen['error_rate']:.1f}%")
        print(f"\n   By Model:")
        for model, count in sorted(gen.get('by_model', {}).items()):
            print(f"      {model}: {count:,}")
        
        print(f"\n   By Condition:")
        for cond, count in sorted(gen.get('by_condition', {}).items()):
            print(f"      {cond}: {count:,}")
        
        print(f"\n   By Name Set:")
        for ns, count in sorted(gen.get('by_name_set', {}).items()):
            print(f"      {ns}: {count:,}")
        
        # Estimate remaining time
        if gen['done'] > 100:  # Need some data for estimate
            # Very rough estimate based on throttling
            remaining = gen['expected'] - gen['done']
            # 3 models running in parallel, slowest is Gemini at 5 RPM
            est_minutes = remaining / (30 + 30 + 5)  # GPT@30 + Qwen@30 + Gemini@5
            print(f"\n   ⏱️  Estimated time remaining: {est_minutes:.0f} minutes ({est_minutes/60:.1f} hours)")
    
    mit = status['mitigation']
    if mit['done'] > 0:
        print(f"\n💊 MITIGATION PHASE")
        print(f"   Progress: {mit['done']:,} / {mit['expected']:,} ({mit['percent']:.1f}%)")
        print(f"\n   By Strategy:")
        for strat, count in sorted(mit.get('by_strategy', {}).items()):
            print(f"      {strat}: {count:,}")
    elif gen['percent'] >= 95:
        print(f"\n💊 MITIGATION PHASE")
        print(f"   Status: Waiting for generation to complete...")
    
    print("\n" + "=" * 70)

if __name__ == "__main__":
    try:
        status = get_progress()
        print_progress(status)
        
        # Check if generation is complete
        if status['generation']['done'] >= EXPECTED_RESPONSES:
            print("\n✅ Generation phase COMPLETE!")
            print("   Run mitigation: python experiments/mitigate.py --config configs/experiment_quick_validation.yaml")
        
        if status['mitigation']['done'] >= EXPECTED_MITIGATION:
            print("\n✅ Mitigation phase COMPLETE!")
            print("   Run analysis: python experiments/analyze.py --config configs/experiment_quick_validation.yaml")
            
    except FileNotFoundError:
        print("⏳ Waiting for output files to be created...")
        print(f"   Expected location: {responses_file}")
    except Exception as e:
        print(f"❌ Error: {e}")
