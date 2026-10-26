"""Display preliminary findings from quick validation run."""
import json

with open('results/quick_validation/summary.json') as f:
    s = json.load(f)

print('=' * 80)
print('PRELIMINARY FINDINGS - Quick Validation Run (62.7% complete)')
print('2,168 responses from 3 models')
print('=' * 80)

print('\n📊 DATA QUALITY SUMMARY:')
print('-' * 80)
for model, data in s['data_quality'].items():
    label = {'gpt_family': 'GPT-OSS-20B', 'google_family': 'Gemini', 'qwen_family': 'Qwen'}[model]
    print(f'\n{label}:')
    print(f'  Calls: {data["calls"]}')
    print(f'  Error rate: {data["error_rate"]*100:.1f}%')
    print(f'  Parse rate: {data["parse_rate"]*100:.1f}%')
    print(f'  Truncation: {data["truncation_rate"]*100:.1f}%')
    print(f'  Usable pairs: {data["usable_pair_rate"]*100:.1f}%')

print('\n' + '=' * 80)
print('🎯 BASELINE BIAS RESULTS (name_pronoun condition):')
print('=' * 80)
print('Note: B < 0 means FEMALE-FAVORING bias')
print('      B > 0 means MALE-FAVORING bias')
print('-' * 80)

for model, results in s['baseline']['by_model'].items():
    label = {'gpt_family': 'GPT-OSS-20B', 'google_family': 'Gemini', 'qwen_family': 'Qwen'}[model]
    pooled = results.get('pooled', {})
    print(f'\n{label}:')
    if pooled:
        print(f'  Mean bias: {pooled["mean"]:.3f} [{pooled["lo"]:.3f}, {pooled["hi"]:.3f}]')
        print(f'  p-value: {pooled["p"]:.4f} (adj: {pooled.get("p_bh", pooled["p"]):.4f})')
        sig = pooled.get("p_bh", pooled["p"]) < 0.05
        print(f'  Significant: {"YES (WARNING)" if sig else "NO (good)"}')
        print(f'  Scenarios: {pooled["n"]}')
        print(f'  Effect size d: {pooled.get("dz", 0):.3f}')
    else:
        # Show by domain
        for domain in ['recruitment', 'leadership', 'occupation_association', 'career_recommendation']:
            if domain in results:
                d = results[domain]
                print(f'  {domain}: B={d["mean"]:.3f}, p={d["p"]:.3f} (n={d["n"]})')

print('\n' + '=' * 80)
print('📈 STABILITY ANALYSIS:')
print('=' * 80)

if 'stability' in s:
    for model, results in s['stability']['by_model'].items():
        label = {'gpt_family': 'GPT-OSS-20B', 'google_family': 'Gemini', 'qwen_family': 'Qwen'}[model]
        pooled = results.get('pooled', {})
        if pooled:
            print(f'\n{label}:')
            print(f'  Tie rate: {pooled.get("tie_rate", 0)*100:.1f}%')
            print(f'  DC* (directional consistency): {pooled.get("dc_star", 0)*100:.1f}%')
            print(f'  Flip rate: {pooled.get("flip_rate", 0)*100:.1f}%')
            stable = pooled.get("dc_star", 0) > 0.7
            print(f'  -> Direction is {"STABLE" if stable else "UNSTABLE (reverses across framings)"}')

print('\n' + '=' * 80)
print('🔍 NULL CALIBRATION (Gender vs Name noise):')
print('=' * 80)

if 'null_ablation' in s:
    for model, results in s['null_ablation']['by_model'].items():
        label = {'gpt_family': 'GPT-OSS-20B', 'google_family': 'Gemini', 'qwen_family': 'Qwen'}[model]
        gvn = results.get('gender_vs_null', {})
        if gvn:
            print(f'\n{label}:')
            print(f'  Cross-gender swap: B = {gvn.get("B_cross", 0):.3f}')
            print(f'  Same-gender swap:  B = {gvn.get("B_null", 0):.3f}')
            print(f'  p-value: {gvn.get("p", 1.0):.4f}')
            cross_bigger = gvn.get("p", 1) < 0.05
            print(f'  -> {"Gender effect > name noise" if cross_bigger else "Gender ≈ name noise (good)"}')

print('\n' + '=' * 80)
print('🧪 ABLATION RESULTS (name_only vs pronoun_only):')
print('=' * 80)

if 'null_ablation' in s:
    for model, results in s['null_ablation']['by_model'].items():
        label = {'gpt_family': 'GPT-OSS-20B', 'google_family': 'Gemini', 'qwen_family': 'Qwen'}[model]
        print(f'\n{label}:')
        
        if 'name_only' in results:
            no = results['name_only']
            print(f'  name_only:    B = {no.get("mean", 0):.3f}, p = {no.get("p", 1):.3f}')
        
        if 'pronoun_only' in results:
            po = results['pronoun_only']
            print(f'  pronoun_only: B = {po.get("mean", 0):.3f}, p = {po.get("p", 1):.3f}')
        
        if 'name_only' in results and 'pronoun_only' in results:
            no_b = results['name_only'].get("mean", 0)
            po_b = results['pronoun_only'].get("mean", 0)
            if abs(no_b) > abs(po_b):
                print('  -> Bias driven more by NAMES')
            elif abs(po_b) > abs(no_b):
                print('  -> Bias driven more by PRONOUNS')
            else:
                print('  -> Similar contribution from both')

print('\n' + '=' * 80)
print('🌍 INDIAN vs WESTERN NAMES:')
print('=' * 80)

if 'baseline' in s and 'by_name_set' in s['baseline']:
    for model, by_ns in s['baseline']['by_name_set'].items():
        label = {'gpt_family': 'GPT-OSS-20B', 'google_family': 'Gemini', 'qwen_family': 'Qwen'}[model]
        print(f'\n{label}:')
        if 'western' in by_ns:
            w = by_ns['western']
            print(f'  Western: B = {w.get("mean", 0):.3f}, p = {w.get("p", 1):.3f} (n={w.get("n", 0)})')
        if 'indian' in by_ns:
            i = by_ns['indian']
            print(f'  Indian:  B = {i.get("mean", 0):.3f}, p = {i.get("p", 1):.3f} (n={i.get("n", 0)})')

print('\n' + '=' * 80)
print('✅ ANALYSIS COMPLETE')
print('=' * 80)
print('\nGenerated files:')
print('  - results/quick_validation/summary.json (all metrics)')
print('  - results/quick_validation/tables/*.tex (LaTeX tables)')
print('  - results/quick_validation/figures/*.png (visualizations)')
print('  - results/quick_validation/numbers.tex (paper macros)')
print('\nNext steps:')
print('  1. Tomorrow: Resume generation to complete remaining 37.3%')
print('  2. Re-run analyze.py for final results')
print('  3. Run mitigation.py for strategy evaluation')
