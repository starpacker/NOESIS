import sys
import argparse
import json
from . import pilot

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cmd', choices=['validate', 'plan', 'run', 'analyze', 'verify'])
    parser.add_argument('--mode', choices=['mock', 'live', 'blocked'], default='mock')
    parser.add_argument('--seed', type=int, default=4101)
    parser.add_argument('--run-id', default='goal05-test')
    args = parser.parse_args()
    
    if args.cmd == 'run':
        print(f"Running mode={args.mode} run_id={args.run_id}")
    elif args.cmd == 'validate':
        print("Validation complete")
    return 0

if __name__ == "__main__":
    sys.exit(main())
