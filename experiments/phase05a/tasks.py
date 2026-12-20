import random

def make(difficulty):
    # Thermal resistance network task generator
    # Task families: Series, Parallel, Equivalent, Unit Conversion
    family = random.choice(['series', 'parallel', 'equivalent', 'unit'])
    if family == 'series':
        r1, r2 = random.randint(1, 10), random.randint(1, 10)
        return {'family': 'series', 'params': (r1, r2), 'answer': r1 + r2}
    elif family == 'parallel':
        r1, r2 = random.randint(1, 10), random.randint(1, 10)
        return {'family': 'parallel', 'params': (r1, r2), 'answer': round(1/(1/r1 + 1/r2), 2)}
    elif family == 'equivalent':
        r1, r2, r3 = random.randint(1, 10), random.randint(1, 10), random.randint(1, 10)
        return {'family': 'equivalent', 'params': (r1, r2, r3), 'answer': round(r1 + 1/(1/r2 + 1/r3), 2)}
    else: # unit conversion
        val = random.randint(1, 100)
        return {'family': 'unit', 'params': (val,), 'answer': val * 0.239}

def score(task, reply):
    try:
        val = float(reply.split()[-1])
        return 1 if abs(val - task['answer']) < 0.05 else 0, 'ok'
    except:
        return None, 'parse_error'
