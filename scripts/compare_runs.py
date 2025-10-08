#!/usr/bin/env python3
"""Compare two deterministic runs to verify reproducibility"""

import json
import sys

def compare_runs(file1, file2):
    """Compare two run result files"""
    run1 = json.load(open(file1))
    run2 = json.load(open(file2))

    print("=" * 80)
    print("DETERMINISTIC RUN COMPARISON")
    print("=" * 80)

    # Compare metadata
    print("\n1. METADATA:")
    print(f"   Run 1 seed: {run1['metadata'].get('seed')}")
    print(f"   Run 2 seed: {run2['metadata'].get('seed')}")
    print(f"   Run 1 timestamp: {run1['metadata'].get('timestamp')}")
    print(f"   Run 2 timestamp: {run2['metadata'].get('timestamp')}")

    # Compare summaries
    print("\n2. SUMMARY STATISTICS:")
    s1 = run1['summary']
    s2 = run2['summary']

    print(f"   Total cases: Run1={run1['metadata']['total_cases']}, Run2={run2['metadata']['total_cases']}")
    print(f"   Passes:      Run1={run1['metadata']['passes']}, Run2={run2['metadata']['passes']}")
    print(f"   Failures:    Run1={run1['metadata']['failures']}, Run2={run2['metadata']['failures']}")
    print(f"   Pass rate:   Run1={s1['pass_rate']:.2%}, Run2={s2['pass_rate']:.2%}")

    # Check if counts match
    same_counts = (run1['metadata']['failures'] == run2['metadata']['failures'])
    print(f"\n   ✓ Same failure count: {same_counts}")

    # Compare raw failures
    print("\n3. RAW FAILURES COMPARISON:")
    failures1 = run1['raw_failures']
    failures2 = run2['raw_failures']

    print(f"   Number of failures: Run1={len(failures1)}, Run2={len(failures2)}")

    # Compare ALL failures in detail
    min_failures = min(len(failures1), len(failures2))

    all_match = True
    mismatches = []

    for i in range(min_failures):
        f1_vars = failures1[i]['variables']
        f2_vars = failures2[i]['variables']

        match = (f1_vars == f2_vars)
        all_match = all_match and match

        if not match:
            mismatches.append((i, f1_vars, f2_vars))
        elif i < 5:  # Show first 5 matching
            print(f"   ✓ Failure {i} matches: {f1_vars}")

    # Show all mismatches
    if mismatches:
        print(f"\n   ⨯ Found {len(mismatches)} mismatches:")
        for i, f1_vars, f2_vars in mismatches[:10]:  # Show first 10 mismatches
            print(f"\n   ⨯ Failure {i} MISMATCH:")
            print(f"      Run1: {f1_vars}")
            print(f"      Run2: {f2_vars}")
        if len(mismatches) > 10:
            print(f"\n   ... and {len(mismatches) - 10} more mismatches")
    else:
        print(f"\n   ✓ All {min_failures} failures match perfectly!")

    if min_failures > 5:
        print(f"\n   (Checked all {min_failures} failures)")

    # Compare shrunk results
    print("\n4. SHRUNK FAILURES COMPARISON:")
    cluster1 = run1['failure_clusters'][0]
    cluster2 = run2['failure_clusters'][0]

    shrunk1 = [f['shrunk_variables'] for f in cluster1['failures'][:5]]
    shrunk2 = [f['shrunk_variables'] for f in cluster2['failures'][:5]]

    print(f"   First 5 shrunk results from Run1:")
    for i, sv in enumerate(shrunk1):
        print(f"      {i}: {sv}")

    print(f"\n   First 5 shrunk results from Run2:")
    for i, sv in enumerate(shrunk2):
        print(f"      {i}: {sv}")

    shrunk_match = (shrunk1 == shrunk2)
    print(f"\n   ✓ First 5 shrunk results match: {shrunk_match}")

    # Final verdict
    print("\n" + "=" * 80)
    print("DETERMINISM VERDICT:")
    print("=" * 80)

    is_deterministic = (
        same_counts and
        all_match and
        shrunk_match
    )

    if is_deterministic:
        print("✓ PASS: Runs are identical (deterministic)")
    else:
        print("⨯ FAIL: Runs differ (non-deterministic)")
        if not same_counts:
            print("  - Different failure counts")
        if not all_match:
            print("  - Different failure cases")
        if not shrunk_match:
            print("  - Different shrunk results")

    return is_deterministic

if __name__ == '__main__':
    if len(sys.argv) != 3:
        print("Usage: compare_runs.py <run1_detailed.json> <run2_detailed.json>")
        sys.exit(1)

    result = compare_runs(sys.argv[1], sys.argv[2])
    sys.exit(0 if result else 1)
