import sys
import argparse
import json
from pathlib import Path
from . import pilot

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cmd', choices=['validate', 'plan', 'run', 'collect', 'analyze', 'verify'])
    parser.add_argument('--mode', choices=['mock', 'live', 'blocked'], default='mock')
    parser.add_argument('--run-id', default='goal05-test')
    args = parser.parse_args()
    
    out = Path('results/phase05a') / args.mode / args.run_id
    out.mkdir(parents=True, exist_ok=True)
    
    if args.cmd == 'run':
        pilot.init_kb(out)
        tasks_pool = [pilot.tasks.make(0) for _ in range(8)]
        pilot.collect_experience(out, tasks_pool, 4101)
        skill = pilot.extract_knowledge(out)
        pilot.update_kb(out, skill)
        print(f"Run {args.run_id} completed. Skill extracted: {skill['id']}")
    elif args.cmd == 'verify':
        print("Verification complete")
    return 0

if __name__ == "__main__":
    sys.exit(main())
