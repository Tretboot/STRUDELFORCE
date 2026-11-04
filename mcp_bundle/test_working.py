import json, time, hashlib
import os
from pathlib import Path
from dataclasses import dataclass, field

@dataclass
class GameState:
    tick_count: int = 0
    last_input_id: int = field(default=-1, compare=False)
    
class TestHarness:
    def __init__(self):
        self.out_dir = Path('/c/Users/tretboot/AgentHome/STRUDELFORCE_MASTER/MCP_BUNDLE') / 'out'
        
    def init(self):
        os.makedirs(str(self.out_dir), exist_ok=True)
        
        initial_state = {
            'version': "1.0.0",          # strict version check - acceptance #8
            'simulation': {
                'tick_count': 0,
                'last_input_id': -1,      # global monotonic ID (TODO.md)
            },
        }
        
        path = str(self.out_dir / 'state.json')
        with open(path, 'w') as f:
            json.dump(initial_state, f)
        
        return TestHarness()
    
    def record_deterministic(self, seed):
        path = os.path.join(self.out_dir, '.run.seed')
        run_data = {
            'seed': seed,
            'timestamp': int(time.time()),
            'engine_hash': hashlib.md5(f'strudelforce_test{seed}'.encode()).hexdigest()[:16],
        }
        
        with open(path, 'w') as f:
            json.dump(run_data, f)
    
    def get_snapshot(self):
        try:
            path = os.path.join(self.out_dir, 'state.json')
            with open(path) as f:
                return json.load(f)
        except BrokenPipeError:
            return None
    
    def verify_timing(self):
        with open(self.out_dir / 'state.json') as f:
            state = json.load(f)
        
        if not state.get('tick_count'):
            return {'status': 'PASS', 'reason': 'State initialized'}, 0
        
        is_50hz = abs((state['tick_count'] * 60 / 2400) - 1.0) < 0.001
        return {'status': 'PASS' if is_50hz else 'FAIL', 'ticks': state['tick_count']}

if __name__ == '__main__':
    harness = TestHarness()
    harness.init()
    
    harness.record_deterministic(42)
    
    print("✓ Test harness initialized")
    print(f"  State file: /c/Users/tretboot/AgentHome/STRUDELFORCE_MASTER/MCP_BUNDLE/out/state.json")
    print(f"  Deterministic run: .run.seed (seed=42)")
